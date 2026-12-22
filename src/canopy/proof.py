"""Proof from the folder itself, for repos that lie on this machine.

An agent that gets a bare list searches again to be sure, and pays twice. So an answer brings the line where the call
happens, and says which other files name the thing although the map has no link. Read live, never stored in the map.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, NamedTuple

from canopy import git

if TYPE_CHECKING:
    from pathlib import Path

    from canopy.graph import Graph

_CALLS = re.compile(r"\b(get|post|put|patch|delete|fetch|request|query|mutate|exchange|retrieve)\b\s*[<(.]", re.I)
_REMARK = re.compile(r"\s*(//|/?\*|#|<!--|--\s)")
_BIG = 2_000_000
_WIDE = 110
COMMON = 25  # a name found in more files than this is an ordinary word, not a clue


class Mention(NamedTuple):
    file: int
    line: int
    text: str


class Folders:
    """The checkouts of one project. Only files the map knows are read, and only below their own folder."""

    def __init__(self, graph: Graph, places: dict[str, Path]) -> None:
        self.graph = graph
        self.places = places
        self._read: dict[int, list[str]] = {}

    def lines(self, file: int) -> list[str]:
        if file not in self._read:
            self._read[file] = self._load(file)
        return self._read[file]

    def _load(self, file: int) -> list[str]:
        place = self.places.get(self.graph.bundles[self.graph.repo_of[file]].repo)
        if not place:
            return []
        path = (place / self.graph.files[file].path).resolve()
        if place not in path.parents or not path.is_file() or path.stat().st_size > _BIG:
            return []
        return path.read_text("utf-8", "replace").splitlines()

    def call(self, user: int, used: int, by_route: bool) -> str:
        """The line in `user` where it uses `used`, or nothing if that cannot be shown."""
        s = self.graph.symbols[user]
        name = rf"(?<![\w$]){re.escape(self.graph.symbols[used].name)}(?![\w$])"
        body = [(n, x) for n, x in enumerate(self.lines(s.file)[s.start - 1 : s.end], s.start) if not _REMARK.match(x)]
        body = body if s.end == s.start else [(n, x) for n, x in body if n > s.start or "=" in x]
        for wanted in [_CALLS] if by_route else [re.compile(rf"{name}\s*[(<\[]"), re.compile(name)]:
            for number, text in body:
                if wanted.search(text):
                    return f"{number}: {tidy(text)}"
        return ""

    def mentions(self, word: str, whole: bool = True) -> list[Mention] | None:
        """Where production code names something. None when it is too common to mean anything."""
        graph = self.graph
        known = {(graph.bundles[graph.repo_of[i]].repo, f.path): i for i, f in enumerate(graph.files)}
        out: list[Mention] = []
        for repo, place in self.places.items():
            flags = ["-nIF", "--untracked", "--max-count=20", *(["-w"] if whole else [])]
            try:
                found = git.git("grep", *flags, "-e", word, cwd=place, timeout=20, ok=(0, 1))
            except git.GitError:
                continue
            for row in found.splitlines():
                path, _, rest = row.partition(":")
                line, _, text = rest.partition(":")
                file = known.get((repo, path), -1)
                if file >= 0 and line.isdigit() and not graph.files[file].test and not _REMARK.match(text):
                    out.append(Mention(file, int(line), tidy(text)))
        return None if len({m.file for m in out}) > COMMON else out


def tidy(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= _WIDE else text[: _WIDE - 3] + "..."
