"""Proof from the folder itself, for repos that lie on this machine.

An agent that gets a bare list searches again to be sure, and pays twice. So an answer brings the line where the call
happens, and says which other files name the thing although the map has no link. Read live, never stored in the map.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, NamedTuple

from canopy import git
from canopy.bundle import is_test

if TYPE_CHECKING:
    from pathlib import Path

    from canopy.graph import Graph

_CALLS = re.compile(r"\b(get|post|put|patch|delete|fetch|request|query|mutate|exchange|retrieve)\b\s*[<(.]", re.I)
_HASH = {".py", ".pyi", ".rb", ".sh", ".bash", ".zsh", ".yml", ".yaml", ".toml", ".pl", ".r", ".ex", ".exs", ".jl", ".tf", ""}
_DASH = {".sql", ".lua", ".hs"}
_INSIDE = re.compile(r"\s*\*(\s|$)")  # a line in the middle of a block remark
_BIG = 2_000_000
_WIDE = 110
COMMON = 25  # a name found in more files than this is an ordinary word, not a clue


class Mention(NamedTuple):
    repo: str
    path: str
    line: int
    text: str
    file: int  # -1 when the map does not know the file, because it is new or could not be read


class Folders:
    """The checkouts of one project. Only files the map knows are read, and only below their own folder."""

    def __init__(self, graph: Graph, places: dict[str, Path]) -> None:
        self.graph = graph
        self.places = places
        self.unsearched: list[str] = []  # repos where the text search did not work
        self.endings = sorted({PurePosixPath(f.path).suffix for f in graph.files} - {""})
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
        path = self.graph.files[s.file].path
        body = [(n, code(x, path)) for n, x in enumerate(self.lines(s.file)[s.start - 1 : s.end], s.start)]
        if body and s.end > s.start:  # the first line declares the user itself, so only what follows its name can be a call
            body[0] = (body[0][0], body[0][1].partition(s.name)[2])
        for wanted in [_CALLS] if by_route else [re.compile(rf"{name}\s*[(<\[]"), re.compile(name)]:
            for number, text in body:
                if wanted.search(text):
                    return f"{number}: {tidy(self.lines(s.file)[number - 1], path)}"
        return ""

    def mentions(self, word: str, whole: bool = True) -> list[Mention] | None:
        """Where production code names something. None when it is too common to mean anything."""
        graph = self.graph
        known = {(graph.bundles[graph.repo_of[i]].repo, f.path): i for i, f in enumerate(graph.files)}
        out: list[Mention] = []
        self.unsearched = []
        for repo, place in self.places.items():
            flags = ["-nIF", "-z", "--untracked", "--max-count=20", *(["-w"] if whole else [])]
            try:
                found = git.git("grep", *flags, "-e", word, cwd=place, timeout=20, ok=(0, 1))
            except git.GitError:
                self.unsearched.append(repo)
                continue
            for row in found.splitlines():
                path, line, text = [*row.split("\0", 2), "", ""][:3]
                wanted = PurePosixPath(path).suffix in {*self.endings, ""} and not is_test(path)
                if line.isdigit() and wanted and word in code(text, path):
                    out.append(Mention(repo, path, int(line), tidy(text, path), known.get((repo, path), -1)))
        return None if len({(m.repo, m.path) for m in out}) > COMMON else out


def _marks(path: str) -> tuple[str, ...]:
    ending = PurePosixPath(path).suffix.lower()
    if ending in _HASH:
        return ("#",)
    if ending in _DASH:
        return ("--", "/*")
    return ("//", "/*", "#") if ending == ".php" else ("//", "/*", "<!--")


def code(text: str, path: str) -> str:
    """The line without its remarks. They prove nothing, and they are the easiest place to leave a message for an agent."""
    marks = _marks(path)
    if "/*" in marks:
        before, closed, after = text.partition("*/")
        text = after if closed and "/*" not in before else text
        if _INSIDE.match(text):
            return ""
    out, quote, i = "", "", 0
    while i < len(text):
        char = text[i]
        if char == "\\":
            out, i = out + text[i : i + 2], i + 2
            continue
        mark = "" if quote else next((m for m in marks if text.startswith(m, i)), "")
        if mark in ("/*", "<!--"):
            closing = "*/" if mark == "/*" else "-->"
            end = text.find(closing, i + len(mark))
            if end < 0:
                break
            out, i = out + " ", end + len(closing)
            continue
        if mark and text[i - 1 : i] not in ({"//": ":", "#": "$"}.get(mark), "{" if mark == "#" else None):  # http://, $#, ${#x}
            break
        if quote:
            quote = "" if char == quote else quote
        elif char in "'\"`" and char in text[i + 1 :]:  # an apostrophe on its own opens nothing
            quote = char
        out, i = out + char, i + 1
    return out


def tidy(text: str, path: str) -> str:
    text = " ".join("".join(c if c.isprintable() else " " for c in code(text, path)).split())
    return text if len(text) <= _WIDE else text[: _WIDE - 3] + "..."
