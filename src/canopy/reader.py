"""From an address to a bundle: copy, index, look for contracts, read the history, throw the copy away."""

from __future__ import annotations

import os
import shutil
import stat
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from canopy import codegraph, contracts, git
from canopy.bundle import Bundle

if TYPE_CHECKING:
    from collections.abc import Callable

    from canopy.hosts import Host


def read(  # noqa: PLR0913, PLR0917 - each one is simple
    name: str,
    address: str,
    home: Path,
    say: Callable[[str], None] = lambda _: None,
    host: Host | None = None,
    known: str = "",
) -> Bundle | None:
    """Read one repo. Nothing comes back when its main line is still at the `known` commit."""
    command = codegraph.find(home)
    if not command:
        say("Installing the code parser (only the first time)")
        command = codegraph.install(home)
    work = home / "work"
    work.mkdir(parents=True, exist_ok=True)
    place = Path(tempfile.mkdtemp(prefix="read-", dir=work))
    try:
        copy = place / "repo"
        say("Copying the repo")
        ref = git.clone(address, copy, host)
        if known and git.commit_of(copy, ref) == known:
            return None
        return _read(name, address, copy, ref, (command, home), say)
    finally:
        _remove(place)


def _read(  # noqa: PLR0913, PLR0917 - one step after the other
    name: str, address: str, copy: Path, ref: str, tool: tuple[str, Path], say: Callable[[str], None]
) -> Bundle:
    commit = git.commit_of(copy, ref)
    bundle = Bundle(name, commit, git.short(ref), datetime.now(UTC).isoformat(timespec="seconds"), "")
    say("Reading the code")
    codegraph.fill(codegraph.index(tool[0], copy, tool[1]), bundle)
    if not bundle.symbols:
        bundle.notes.append("No code was found that the parser understands.")
    say("Looking for routes and packages")
    contracts.scan(copy, bundle)
    say("Reading the history")
    bundle.history, bundle.sizes = git.history(copy, ref)
    say("Comparing open branches")
    bundle.changes = git.open_branches(copy, ref)
    if Path(address).is_dir():
        bundle.changes = git.uncommitted(Path(address), copy, commit) + bundle.changes
    return bundle


def _remove(place: Path) -> None:
    """Git marks its files read-only, and Windows refuses to delete those."""
    if os.name == "nt":
        for file in place.rglob("*"):
            if file.is_file():
                file.chmod(stat.S_IWRITE)
    shutil.rmtree(place, ignore_errors=True)
