"""The canopy command. Same answers as the page, as text for people or as JSON for coding agents."""

from __future__ import annotations

import json
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from importlib.util import find_spec
from typing import Annotated, Any

import typer
import uvicorn
from fastapi.encoders import jsonable_encoder
from rich.console import Console
from rich.markup import escape

from canopy import __version__, access, codegraph, git
from canopy.ask import count
from canopy.server import create_app
from canopy.service import Canopy
from canopy.store import Store, home

app = typer.Typer(
    no_args_is_help=True, add_completion=False, help="A map of your code across many repos.", pretty_exceptions_enable=False
)
out, err = Console(highlight=False, soft_wrap=True), Console(stderr=True, highlight=False, soft_wrap=True)

ProjectOption = Annotated[str, typer.Option("--project", "-p", help="Which project. Not needed if there is only one.")]
JsonOption = Annotated[bool, typer.Option("--json", help="Print JSON, for coding agents.")]
DEMO = [
    "https://github.com/gothinkster/angular-realworld-example-app",
    "https://github.com/gothinkster/react-redux-realworld-example-app",
    "https://github.com/gothinkster/spring-boot-realworld-example-app",
]


def _canopy() -> Canopy:
    return Canopy(Store(home()))


def _pick(canopy: Canopy, project: str) -> str:
    known = canopy.store.projects()
    if project:
        for key, name in known.items():
            if project.lower() in (key, name.lower()):
                return key
        raise ValueError(f"There is no project called {project}. Known: {', '.join(known.values()) or 'none'}.")
    if len(known) == 1:
        return next(iter(known))
    if not known:
        raise ValueError("There is no project yet. Start with: canopy add <repo or folder>")
    raise ValueError(f"Name the project with --project. Known: {', '.join(known)}.")


def _print_json(body: Any) -> None:  # noqa: ANN401 - any answer
    typer.echo(json.dumps(jsonable_encoder(body), indent=2, ensure_ascii=False))


@app.command()
def serve(
    port: Annotated[int, typer.Option(help="Port on this machine.")] = 7117,
    show: Annotated[bool, typer.Option("--open/--no-open", help="Open the page in the browser.")] = True,
    shared: Annotated[
        bool, typer.Option("--shared", help="For many people, with a login. Needs its setup in the environment.")
    ] = False,
) -> None:
    """Start the page on this machine, or for a whole team with --shared."""
    if shared:
        if missing := [name for name in ("authlib", "httpx", "itsdangerous", "cryptography") if not find_spec(name)]:
            raise ValueError(f"A shared Canopy needs more libraries ({', '.join(missing)}). Install canopy-codegraph[shared].")
        settings = access.setup()
        access.close_memory()
        out.print(f"Canopy {__version__} answers at {escape(settings.url)}, on port {port}.")
        if not settings.admins:
            out.print("Nobody is an admin yet. Sign in once, then put the id you see there into CANOPY_ADMINS.")
        uvicorn.run(create_app(home(), settings), host="0.0.0.0", port=port, log_level="warning")  # noqa: S104 - a container
        return
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise ValueError(f"Port {port} is already in use. Is Canopy running already? Otherwise try --port {port + 1}.")
    address = f"http://localhost:{port}"
    out.print(f"Canopy {__version__} runs at [bold]{address}[/bold]. Stop it with Ctrl+C.\nIts data is in {escape(str(home()))}.")
    if show:
        threading.Timer(1.2, webbrowser.open, [address]).start()
    uvicorn.run(create_app(home()), host="127.0.0.1", port=port, log_level="warning")


@app.command()
def login(
    address: Annotated[
        str, typer.Argument(help="The git host, like https://bitbucket.example.com. Leave it out to list logins.")
    ] = "",
    user: Annotated[str, typer.Option(help="Only for hosts that want a name next to the token. Bitbucket does not.")] = "",
    ca: Annotated[str, typer.Option(help="Certificate file, if the host uses a company certificate.")] = "",
) -> None:
    """Save an access token for a git host. Asks for it, or takes it from a pipe."""
    canopy = _canopy()
    if not address:
        if not canopy.logins():
            out.print("No login saved yet. Example: canopy login https://bitbucket.example.com")
        for row in canopy.logins():
            out.print(f"{escape(row['address'])}  [dim]{escape(row['kind'])}[/dim]")
        return
    token = typer.prompt("Access token (stays hidden)", hide_input=True) if sys.stdin.isatty() else sys.stdin.readline()
    found = canopy.login(address, token, user, ca)
    out.print(f"{escape(found['host']['address'])}  {escape(found['said'])}")


@app.command()
def logout(address: str) -> None:
    """Forget the token for a git host."""
    _canopy().logout(address)
    out.print("The token is deleted here. Revoke it on the host too if nobody needs it any more.")


@app.command()
def model(
    address: Annotated[str, typer.Argument(help="Like https://api.openai.com/v1. Leave it out to see what is connected.")] = "",
    name: Annotated[str, typer.Option(help="Name of the model, as your provider calls it.")] = "",
    ca: Annotated[str, typer.Option(help="Certificate file, if the service uses a company certificate.")] = "",
    remove: Annotated[bool, typer.Option("--remove", help="Disconnect the model.")] = False,
) -> None:
    """Connect a model for free questions. Asks for its key, or takes it from a pipe."""
    canopy = _canopy()
    if remove:
        canopy.drop_model()
        out.print("Disconnected. Canopy sends nothing anywhere any more.")
        return
    if address:
        secret = (
            typer.prompt("Key (stays hidden)", default="", show_default=False, hide_input=True)
            if sys.stdin.isatty()
            else sys.stdin.readline()
        )
        canopy.set_model(address, name, secret, ca)
    found = canopy.model()
    if not found["name"]:
        out.print("No model connected. Example: canopy model https://api.openai.com/v1 --name NAME")
        return
    out.print(f"{escape(found['name'])} at {escape(found['address'])}")
    out.print("Asked with: canopy ask --explain. It gets your question, names, paths, links and titles of open changes.")
    out.print("It never gets source code.")


@app.command()
def add(
    addresses: Annotated[
        list[str], typer.Argument(help="Git addresses, a Bitbucket project page, repo folders, or a folder full of repos.")
    ],
    project: ProjectOption = "",
) -> None:
    """Add repos to a project and read them."""
    canopy = _canopy()
    known = canopy.store.projects()
    key = (
        canopy.store.add_project(project)
        if project
        else next(iter(known))
        if len(known) == 1
        else canopy.store.add_project("My code")
    )
    keys = [source.key for address in addresses for source in canopy.add(key, address)]
    _read(canopy, [(key, repo) for repo in keys])


@app.command()
def read(
    project: ProjectOption = "",
    changed: Annotated[bool, typer.Option("--changed", help="Only repos whose main line has moved since.")] = False,
    everything: Annotated[bool, typer.Option("--all", help="Every project.")] = False,
) -> None:
    """Read every repo of a project again."""
    canopy = _canopy()
    projects = list(canopy.store.projects()) if everything else [_pick(canopy, project)]
    _read(canopy, [(key, source.key) for key in projects for source in canopy.store.sources(key)], changed)


@app.command()
def demo() -> None:
    """Fill a project called Demo with three public repos that share one API."""
    canopy = _canopy()
    key = canopy.store.add_project("Demo")
    _read(canopy, [(key, source.key) for address in DEMO for source in canopy.add(key, address)])


def _read(canopy: Canopy, repos: list[tuple[str, str]], changed: bool = False) -> None:
    failed = 0
    for project, key in repos:
        start, before = time.monotonic(), canopy.store.commit(project, key) if changed else ""
        with err.status(f"Reading {escape(key)}"):
            source = canopy.read(project, key, changed)
        good = source.state == "ready"
        failed += not good
        if good and changed and canopy.store.commit(project, key) == before:
            continue  # nothing new, so nothing to say
        text = f"{time.monotonic() - start:.0f} s. {source.note}".strip() if good else source.note
        out.print(f"{'[green]read[/green]  ' if good else '[red]failed[/red]'} {escape(source.name)}  {escape(text)}")
    if failed:
        raise typer.Exit(1)


@app.command()
def ask(
    question: list[str],
    project: ProjectOption = "",
    as_json: JsonOption = False,
    explain: Annotated[bool, typer.Option("--explain", help="Let the connected model answer in words.")] = False,
) -> None:
    """Ask in plain words, for example: canopy ask "who uses GET /api/users?"."""
    canopy = _canopy()
    if not explain:
        _show(canopy.ask(_pick(canopy, project), " ".join(question)), as_json)
        return
    told = canopy.explain(_pick(canopy, project), " ".join(question))
    if as_json:
        _print_json(told)
        return
    out.print(escape("\n".join(told["lines"]) or "Nothing was left after checking the names against the map."))
    for number, place in enumerate(told["places"], 1):
        out.print(f"  {escape(f'[{number}]')} {escape(place['label'])}  [dim]{escape(place['sub'])}[/dim]")
    cut = (
        f" {count(told['left_out'], 'sentence')} left out, because the map does not know the names in it."
        if told["left_out"]
        else ""
    )
    by = f"Written by {escape(told['model'])} from {count(len(told['looked']), 'lookup')}."
    out.print(f"[dim]{by} Names are checked, claims are not.{cut}[/dim]")


@app.command()
def impact(target: str, project: ProjectOption = "", as_json: JsonOption = False) -> None:
    """What a change to a route, function, file or line can reach."""
    canopy = _canopy()
    _show(canopy.ask(_pick(canopy, project), target), as_json)


def _show(answer: Any, as_json: bool) -> None:  # noqa: ANN401 - an Answer
    if as_json:
        _print_json(answer)
        return
    out.print(f"[bold]{escape(answer['title'])}[/bold]\n{escape(answer['text'])}")
    for hit in answer["hits"]:
        steps = "direct " if hit["steps"] == 1 else f"{hit['steps']} steps"
        where = f"{hit['repo']}/{hit['path']}:{hit['line']}" + (f"  through {hit['route']}" if hit["route"] else "")
        out.print(f"  {steps}  {escape(hit['name'])}  [dim]{escape(where)}[/dim]")
    for row in answer["rows"]:
        out.print(f"  {escape(row['label'])}  [dim]{escape(row['sub'])}[/dim]")


@app.command()
def parallel(
    plans: Annotated[list[str], typer.Argument(help='Each piece of work as "name=target,target".')],
    project: ProjectOption = "",
    as_json: JsonOption = False,
) -> None:
    """Which pieces of work can run side by side."""
    canopy = _canopy()
    wanted: dict[str, list[str]] = {}
    for plan in plans:
        name, _, targets = plan.partition("=")
        if not targets:
            raise ValueError(f'Write each piece of work as "name=target,target". This one has no targets: {plan}')
        wanted[name.strip()] = [t.strip() for t in targets.split(",") if t.strip()]
    found = canopy.parallel(_pick(canopy, project), wanted)
    if as_json:
        _print_json(found)
        return
    for number, wave in enumerate(found["waves"], 1):
        out.print(f"[bold]Wave {number}[/bold]  {escape(', '.join(wave))}")
    if found["by_hand"]:
        out.print(f"[bold]Decide by hand[/bold]  {escape(', '.join(found['by_hand']))}")
    for v in found["verdicts"]:
        word = {"clash": "clash", "linked": "linked", "none": "no link found", "unknown": "unknown"}[v.verdict]
        out.print(f"  {word}: {escape(v.a)} and {escape(v.b)}. [dim]{escape(v.why)}[/dim]")


@app.command()
def changes(project: ProjectOption = "", as_json: JsonOption = False) -> None:
    """Open branches, biggest first, with what to know before reviewing them."""
    canopy = _canopy()
    found = canopy.changes(_pick(canopy, project))
    if as_json:
        _print_json(found)
        return
    for look in found["changes"]:
        out.print(f"[bold]{escape(look.id)}[/bold]  {escape(look.repo)}, {look.lines} changed lines of code")
        for line in (*look.facts, *look.spread, *look.notes):
            out.print(f"  [dim]{escape(line)}[/dim]")
    for pair in found["pairs"]:
        out.print(f"{pair.verdict}: {escape(pair.a)} and {escape(pair.b)}. [dim]{escape(pair.why)}[/dim]")


@app.command()
def mcp(project: ProjectOption = "") -> None:
    """Answer coding agents over MCP. The agent starts this itself, see the README."""
    from canopy import agents  # noqa: PLC0415 - the library is only needed here and slow to load

    agents.create(_canopy(), project).run("stdio")


@app.command()
def doctor() -> None:
    """Check that everything Canopy needs is on this machine."""
    folder, good = home(), True

    def line(ok: bool, what: str, note: str) -> None:
        nonlocal good
        good = good and ok
        out.print(f"{'[green]ok[/green]     ' if ok else '[red]missing[/red]'} {what}  [dim]{escape(note)}[/dim]")

    line(True, "Canopy", f"{__version__} on Python {sys.version.split()[0]}, {sys.platform}")
    found = _version("git")
    number = re.search(r"(\d+)\.(\d+)", found)
    old = bool(number) and (int(number[1]), int(number[2])) < (2, 31) if number else False
    line(
        bool(found) and not old,
        "git",
        f"{found} is too old for saved logins. Install 2.31 or newer." if old else found or "Install git.",
    )
    parser = codegraph.find(folder)
    if not parser:
        npm = shutil.which("npm")
        line(bool(npm), "npm", _version("npm") or "Install Node.js 22 or newer. The code parser runs on it.")
        if npm:
            with err.status("Installing the code parser, about 300 MB"):
                try:
                    parser = codegraph.install(folder)
                except codegraph.CodeGraphError as problem:
                    line(False, "code parser", str(problem))
    node = _version("node")
    line(bool(node), "node", node or "Install Node.js 22 or newer. The code parser runs on it.")
    if parser:
        trouble = codegraph.trouble(parser)
        line(not trouble, "code parser", trouble or f"CodeGraph {codegraph.VERSION}")
    out.print(f"Data folder: {escape(str(folder))}")
    if not good:
        raise typer.Exit(1)


def _version(name: str) -> str:
    path = shutil.which(name)
    if not path:
        return ""
    try:
        done = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=30, check=False)  # noqa: S603
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip()


def main() -> None:
    try:
        app()
    except (ValueError, KeyError, git.GitError, codegraph.CodeGraphError) as problem:
        err.print(f"[red]{escape(str(problem.args[0] if problem.args else problem))}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    main()
