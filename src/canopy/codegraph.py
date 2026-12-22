"""The only place that knows CodeGraph (https://github.com/colbymchenry/codegraph, MIT).

Its index is an internal format, so Canopy pins one exact version and checks the schema number before reading.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path
from typing import TYPE_CHECKING

from canopy.bundle import File, Symbol, is_test
from canopy.store import without_secrets

if TYPE_CHECKING:
    from canopy.bundle import Bundle

VERSION = "1.6.7"
PACKAGE = f"@colbymchenry/codegraph@{VERSION}"
SCHEMA = 17
_LINKS = "('calls','references','instantiates','extends','implements')"
_KEEP = {"function", "method", "class", "interface", "component", "struct", "trait", "enum", "object"}


class CodeGraphError(Exception):
    """Carries the tool's own words."""


def find(home: Path) -> str | None:
    """The CodeGraph command: from CANOPY_CODEGRAPH, or the copy `install` put into Canopy's folder."""
    named = os.environ.get("CANOPY_CODEGRAPH")
    if named:
        return named if Path(named).is_file() else None
    name = "codegraph.cmd" if os.name == "nt" else "codegraph"
    path = home / "codegraph" / "node_modules" / ".bin" / name
    return str(path) if path.is_file() else None


def install(home: Path) -> str:
    """Install the pinned version with npm into Canopy's own folder. Uses npm's own registry and proxy settings."""
    npm = shutil.which("npm")
    if not npm:
        raise CodeGraphError("npm was not found. Install Node.js 22 or newer, or set CANOPY_CODEGRAPH.")
    place = home / "codegraph"
    place.mkdir(parents=True, exist_ok=True)
    (place / "package.json").write_text('{"name":"canopy-parser","private":true}\n')
    argv = [npm, "install", "--no-audit", "--no-fund", "--save-exact", "--ignore-scripts", PACKAGE]
    try:
        done = subprocess.run(argv, cwd=place, stdin=subprocess.DEVNULL, capture_output=True, timeout=900, check=False)  # noqa: S603
    except subprocess.TimeoutExpired as err:
        raise CodeGraphError("npm did not finish within 15 minutes.") from err
    if done.returncode:
        raise CodeGraphError((done.stderr or done.stdout).decode("utf-8", "replace").strip()[-1200:])
    path = find(home)
    if not path:
        raise CodeGraphError(f"npm finished, but {place} has no codegraph command.")
    return path


def trouble(command: str) -> str:
    """Why the parser cannot run here, or nothing when it can."""
    try:
        done = subprocess.run([command, "--version"], stdin=subprocess.DEVNULL, capture_output=True, timeout=60, check=False)  # noqa: S603
    except (OSError, subprocess.TimeoutExpired) as err:
        return f"It does not start: {err}"
    return (
        (done.stderr or done.stdout).decode("utf-8", "replace").strip()[-300:] or "It does not start." if done.returncode else ""
    )


def index(command: str, checkout: Path, home: Path, timeout: int = 1800) -> Path:
    """Index a checkout and return the path of the database."""
    own = home / "codegraph" / "home"
    own.mkdir(parents=True, exist_ok=True)
    env = {
        **without_secrets(strict=True),
        "HOME": str(own),
        "USERPROFILE": str(own),
        "DO_NOT_TRACK": "1",
        "CODEGRAPH_TELEMETRY": "0",
        "CODEGRAPH_NO_DAEMON": "1",
        "NO_COLOR": "1",
    }
    argv = [command, "init", "--yes"]
    try:
        done = subprocess.run(  # noqa: S603 - fixed argv, no shell
            argv, cwd=checkout, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as err:
        raise CodeGraphError(f"Indexing did not finish within {timeout // 60} minutes.") from err
    except OSError as err:
        raise CodeGraphError(f"CodeGraph could not start: {err}") from err
    database = checkout / ".codegraph" / "codegraph.db"
    if done.returncode or not database.is_file():
        words = (done.stderr + done.stdout).decode("utf-8", "replace").strip()
        raise CodeGraphError(words[-1200:] or "CodeGraph wrote no index.")
    return database


def fill(database: Path, bundle: Bundle) -> None:
    """Copy files, symbols and links from a CodeGraph database into a bundle."""
    with closing(sqlite3.connect(database)) as db:
        found = db.execute("select max(version) from schema_versions").fetchone()[0]
        if found != SCHEMA:
            raise CodeGraphError(f"CodeGraph's index has schema {found}, Canopy expects {SCHEMA} (version {VERSION}).")
        place: dict[str, int] = {}
        for path, language in db.execute("select path, language from files order by path"):
            place[path] = len(bundle.files)
            bundle.files.append(File(path, language, is_test(path)))
        links = db.execute(
            f"select distinct source, target from edges where kind in {_LINKS} and source <> target"  # noqa: S608
        ).fetchall()
        used = {node for link in links for node in link}
        number: dict[str, int] = {}
        rows = db.execute("select id, name, file_path, start_line, end_line, kind from nodes order by file_path, start_line, id")
        for node, name, path, start, end, kind in rows:
            if path not in place or kind in ("route", "import") or (node not in used and kind not in _KEEP):
                continue
            number[node] = len(bundle.symbols)
            label = path.rsplit("/", 1)[-1] if kind == "file" else name
            bundle.symbols.append(Symbol(label, place[path], start or 1, end or start or 1, kind))
        bundle.edges += [(number[a], number[b]) for a, b in links if a in number and b in number]
    bundle.parser = f"codegraph {VERSION}"
