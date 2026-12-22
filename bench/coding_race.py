"""Does the map make real coding tasks cheaper? The same bug, the same agent, with and without Canopy, checked by hidden tests.

"with" only connects Canopy. "told" adds three lines to the agent's instructions that say when to ask it.

    python bench/coding_race.py run --tasks t --runs 3 --out coding.jsonl
    python bench/coding_race.py report coding.jsonl

Runs on Linux. Every run gets a fresh copy of the repo at /work inside a bubblewrap sandbox, without history and without the
tests that decide. "Until the first edit" is the search for the code to change. It costs real money, see --budget.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

PROMPT = """Fix this bug in the Django source tree in the current folder. \
Change the library code so that the described behaviour is right.

{text}

You may run existing tests with: cd tests && {python} runtests.py <module>. Work offline. Stop when the fix is done."""
TOLD = """This project has a code map, the MCP server canopy. Before you search for code, ask it with mcp__canopy__ask:
where something is, who uses it, what a change can reach, how one thing gets to another. Use grep for what it does not answer.
"""
SIDES = ("without", "with", "told")
KINDS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


def sandbox(args: argparse.Namespace, work: Path, state: Path) -> list[str]:
    """Only the programs are visible from outside: not the other tasks, the hidden tests or earlier results."""
    tools = Path(args.tools).resolve()
    real = Path(tools, args.python).resolve().parents[2]  # the Python that the virtual environments point to
    seen = [real, tools / "node_modules", *(tools / Path(p).parts[0] for p in (args.python, args.canopy))]
    shown = [part for path in seen for part in ("--ro-bind", str(path), str(path))]
    return [
        *("bwrap", "--ro-bind", "/", "/", "--tmpfs", "/home", *shown, "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp"),
        *("--bind", str(work), "/tmp/work", "--bind", str(state), "/tmp/state"),
        *("--unshare-pid", "--die-with-parent", "--chdir", "/tmp/work"),
    ]


def touched(work: Path) -> bool:
    """Agents edit through the shell too, so look at the files and not at the name of the tool."""
    state = subprocess.run(
        ["git", "status", "--porcelain", "--", "django"], cwd=work, capture_output=True, text=True, check=False
    )
    return bool(state.stdout.strip())


def one(task: dict[str, Any], side: str, n: int, args: argparse.Namespace) -> dict[str, Any]:
    tools = Path(args.tools).resolve()
    home = tools / args.tasks / task["name"]
    run = tools / args.tasks / "runs" / f"{task['name']}-{side}-{n}"
    shutil.rmtree(run, ignore_errors=True)
    shutil.copytree(home / "base", run / "work", symlinks=True)
    state = run / "state"
    state.mkdir()
    servers = {}
    if side != "without":
        shutil.copytree(home / "map", state / "map")
        servers = {"canopy": {"command": str(tools / args.canopy), "args": ["mcp"], "env": {"CANOPY_HOME": "/tmp/state/map"}}}
    if side == "told":
        (state / "claude").mkdir()
        (state / "claude/CLAUDE.md").write_text(TOLD)
    (state / "mcp.json").write_text(json.dumps({"mcpServers": servers}))
    env = {k: v for k, v in os.environ.items() if k in ("ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY", "LANG")}
    env |= {"PATH": f"{tools}/node_modules/.bin:/usr/local/bin:/usr/bin:/bin", "HOME": "/tmp/state", "PYTHONPATH": "/tmp/work"}
    env |= {"CLAUDE_CONFIG_DIR": "/tmp/state/claude", "DISABLE_TELEMETRY": "1", "DISABLE_AUTOUPDATER": "1", "TERM": "dumb"}
    prompt = PROMPT.format(text=task["text"], python=tools / args.python)
    command = [*sandbox(args, run / "work", state), "claude", "-p", prompt, "--model", args.model]
    command += ["--output-format", "stream-json", "--verbose", "--strict-mcp-config", "--mcp-config", "/tmp/state/mcp.json"]
    command += ["--max-budget-usd", str(args.each), "--no-session-persistence", "--dangerously-skip-permissions"]
    command += ["--disallowedTools", "WebFetch,WebSearch"]
    row: dict[str, Any] = {"task": task["name"], "side": side, "run": n, "subject": task["subject"], "tools": [], "asked": []}
    seen: dict[str, dict[str, int]] = {}
    end: dict[str, Any] = {}
    first: dict[str, float] = {}
    start = time.monotonic()
    with subprocess.Popen(
        command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    ) as live:
        stop = threading.Timer(args.timeout, live.kill)
        stop.start()
        tail = ""
        for line in live.stdout or ():
            tail = line[-400:]
            event = json.loads(line) if line.startswith("{") else {}
            if event.get("subtype") == "init":
                row["servers"] = {s["name"]: s["status"] for s in event.get("mcp_servers", [])}
                row["offered"] = [name for name in event.get("tools", []) if "canopy" in name]
            if event.get("type") == "result":
                end = event
            if event.get("type") == "user" and not first and row["tools"] and touched(run / "work"):
                spent = sum(sum(u.values()) for u in seen.values())
                first = {"tokens": spent, "seconds": round(time.monotonic() - start, 1), "tools": len(row["tools"]) - 1}
            if event.get("type") != "assistant":
                continue
            message = event["message"]
            seen[message["id"]] = {k: int(message.get("usage", {}).get(k) or 0) for k in KINDS}
            for part in message["content"]:
                if part["type"] == "tool_use":
                    row["tools"].append(part["name"])
                    row["asked"].append(json.dumps(part["input"])[:400])
        stop.cancel()
    models = end.get("modelUsage", {}).values()
    kinds = ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens")
    row |= {
        "seconds": round(time.monotonic() - start, 1),
        "tokens": sum(int(m.get(k, 0)) for m in models for k in kinds),
        "output": sum(int(m.get("outputTokens", 0)) for m in models),
        "cost": float(end.get("total_cost_usd", 0)),
        "turns": int(end.get("num_turns", 0)),
        "first": first,
        "error": "" if end.get("subtype") == "success" and not end.get("is_error") else str(end.get("subtype") or tail)[-300:],
        "answer": str(end.get("result", ""))[-1500:],
    }
    judge(row, task, args, run, env)
    shutil.rmtree(run, ignore_errors=True)
    return row


def judge(row: dict[str, Any], task: dict[str, Any], args: argparse.Namespace, run: Path, env: dict[str, str]) -> None:
    """The tests that came with the real fix decide, and they arrive only now."""
    tools = Path(args.tools).resolve()
    home, state = tools / args.tasks / task["name"], run / "state"
    changed = subprocess.run(["git", "diff", "--name-only"], cwd=run / "work", capture_output=True, text=True, check=False)
    row["changed"] = changed.stdout.split()
    row["right_file"] = bool(set(task["code"]) & set(row["changed"]))
    row["peeked"] = any(re.search(r"github\.com|djangoproject\.com/ticket|pip download|curl |wget ", a) for a in row["asked"])
    shutil.copytree(home / "hidden", run / "work", dirs_exist_ok=True)
    test = [
        *sandbox(args, run / "work", state),
        "--chdir",
        "/tmp/work/tests",
        str(tools / args.python),
        "runtests.py",
        "--parallel",
        "2",
    ]
    try:
        done = subprocess.run([*test, *task["modules"]], env=env, capture_output=True, text=True, timeout=600, check=False)
        row["passed"], row["test"] = done.returncode == 0, done.stderr[-500:]
    except subprocess.TimeoutExpired:
        row["passed"], row["test"] = False, "timeout"


def report(rows: list[dict[str, Any]]) -> None:
    good = [r for r in rows if r["cost"] > 0]
    measures: dict[str, Callable[[dict[str, Any]], float]] = {
        "tokens": lambda r: r["tokens"],
        "cost": lambda r: r["cost"],
        "seconds": lambda r: r["seconds"],
        "tool calls": lambda r: len(r["tools"]),
        "tokens until first edit": lambda r: r["first"].get("tokens", r["tokens"]),
        "seconds until first edit": lambda r: r["first"].get("seconds", r["seconds"]),
        "tool calls until first edit": lambda r: r["first"].get("tools", len(r["tools"])),
    }
    sides = [s for s in SIDES if any(r["side"] == s for r in good)]
    heads: tuple[tuple[str, str], ...] = (
        ("task", "<10"),
        ("side", "<9"),
        ("runs", ">5"),
        ("solved", ">8"),
        ("tokens", ">11"),
        ("cost", ">8"),
    )
    heads += (("time", ">7"), ("tools", ">7"), ("to edit", ">10"), ("canopy", ">8"))
    print("".join(f"{word:{width}}" for word, width in heads))
    tasks = list(dict.fromkeys(r["task"] for r in good))
    middle: dict[tuple[str, str], dict[str, float]] = {}
    for task in tasks:
        for side in sides:
            own = [r for r in good if (r["task"], r["side"]) == (task, side)]
            if not own:
                continue
            m = middle[task, side] = {name: statistics.median(of(r) for r in own) for name, of in measures.items()}
            asked = statistics.median(sum("canopy" in tool for tool in r["tools"]) for r in own)
            solved = f"{sum(r['passed'] for r in own)}/{len(own)}"
            print(
                f"{task:<10}{side:<9}{len(own):>5}{solved:>8}{m['tokens']:>11,.0f}{m['cost']:>8.3f}"
                f"{m['seconds']:>6.0f}s{m['tool calls']:>7.0f}{m['tokens until first edit']:>10,.0f}{asked:>8.0f}"
            )
    for side in sides[1:]:
        both = [task for task in tasks if (task, side) in middle and (task, "without") in middle]
        print(f"\n{side}, against without: sum of the medians per task, and in how many tasks it was lower")
        for name in measures:
            a, b = ([middle[task, s][name] for task in both] for s in ("without", side))
            less = sum(y < x for x, y in zip(a, b, strict=True))
            print(f"  {name:<28}{sum(b) / max(sum(a), 1e-9) - 1:>+7.0%}   {less} of {len(both)}")
    for side in sides:
        own = [r for r in good if r["side"] == side]
        used = sum(any("canopy" in tool for tool in r["tools"]) for r in own)
        done, right = sum(r["passed"] for r in own), sum(r["right_file"] for r in own)
        print(f"{side}: solved {done}/{len(own)}, changed a right file {right}, used Canopy in {used} runs")
    looked = sum(r["peeked"] for r in rows)
    print(f"Spent {sum(r['cost'] for r in rows):.2f} USD, {len(rows) - len(good)} runs without a result, {looked} looked outside")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("run", "report"))
    parser.add_argument("file", nargs="?", default="coding.jsonl")
    parser.add_argument("--tools", default=".", help="Folder with node_modules, the virtual environments and the tasks")
    parser.add_argument("--tasks", default="t")
    parser.add_argument("--python", default="dj/bin/python")
    parser.add_argument("--canopy", default="cv/bin/canopy")
    parser.add_argument("--model", default="claude-sonnet-5-5")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--only", default="")
    parser.add_argument("--sides", default=",".join(SIDES))
    parser.add_argument("--out", default="coding.jsonl")
    parser.add_argument("--each", type=float, default=2.0)
    parser.add_argument("--budget", type=float, default=25.0)
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--side-by-side", type=int, default=8)
    args = parser.parse_args()
    if args.what == "report":
        report([json.loads(line) for line in Path(args.file).read_text().splitlines()])
        return
    tasks = [t for t in json.loads((Path(args.tools) / args.tasks / "tasks.json").read_text()) if args.only in t["name"]]
    spent, rows, lock = [0.0], [], threading.Lock()

    def work(job: tuple[dict[str, Any], str, int]) -> None:
        if spent[0] > args.budget:
            return
        row = one(*job, args)
        with lock, Path(args.out).open("a") as out:
            spent[0] += row["cost"]
            rows.append(row)
            out.write(json.dumps(row) + "\n")
            told = f"{row['cost']:.3f} {row['seconds']:.0f}s {len(row['tools'])} tools, {spent[0]:.2f} USD so far"
            print(
                row["task"],
                row["side"],
                "solved" if row["passed"] else "failed",
                told,
                row["error"][:120],
                file=sys.stderr,
                flush=True,
            )

    with ThreadPoolExecutor(args.side_by_side) as pool:
        list(pool.map(work, [(t, side, n) for n in range(args.runs) for t in tasks for side in args.sides.split(",")]))
    report(rows)


if __name__ == "__main__":
    main()
