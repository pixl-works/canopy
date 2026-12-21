"""The bundle: everything Canopy keeps about one repo. Names, paths, lines and links, never source code."""

from __future__ import annotations

import gzip
import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any, NamedTuple

FORMAT = 1

_TEST = re.compile(
    r"(^|/)(tests?|__tests__|e2e|spec|testing)/|\.(test|spec)\.[a-z]+$|(^|/)test_[^/]*$|_test\.(py|go)$"
    r"|(^|/)conftest\.py$|(Test|Tests|IT)\.(java|kt|scala)$"
)


def is_test(path: str) -> bool:
    return bool(_TEST.search(path))


class File(NamedTuple):
    path: str
    language: str
    test: bool


class Symbol(NamedTuple):
    name: str
    file: int
    start: int
    end: int
    kind: str


class Route(NamedTuple):
    """A route this repo serves. `handler` is a symbol index, or -1 when it could not be found."""

    method: str
    path: str
    handler: int
    file: int
    line: int


class Call(NamedTuple):
    """A place in this repo that calls a route somewhere. `caller` is a symbol index."""

    method: str
    path: str
    caller: int
    file: int
    line: int


class Touched(NamedTuple):
    """One file of a change. Ranges are line numbers in the indexed commit; x.5 means "inserted after line x"."""

    path: str
    added: int
    removed: int
    status: str  # changed | new | gone
    ranges: list[tuple[float, float]]


@dataclass
class Change:
    """Work that is not merged yet: a branch, a pull request or uncommitted edits."""

    id: str
    title: str
    kind: str  # branch | pull request | uncommitted
    updated: int
    files: list[Touched]
    url: str = ""


@dataclass
class Bundle:
    repo: str
    commit: str
    branch: str
    read_at: str
    parser: str
    files: list[File] = field(default_factory=list)
    symbols: list[Symbol] = field(default_factory=list)
    edges: list[tuple[int, int]] = field(default_factory=list)  # (user, used)
    routes: list[Route] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)
    provides: list[str] = field(default_factory=list)  # package names this repo publishes
    needs: list[str] = field(default_factory=list)  # package names it depends on
    history: dict[str, tuple[int, int]] = field(default_factory=dict)  # path -> (changes, fixes) in two years
    sizes: list[int] = field(default_factory=list)  # changed code lines of past commits, sorted
    changes: list[Change] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # what the reader could not do, in plain words

    def dump(self) -> bytes:
        body = {"format": FORMAT, **asdict(self)}
        return gzip.compress(json.dumps(body, separators=(",", ":")).encode(), 6)

    @classmethod
    def load(cls, raw: bytes) -> Bundle:
        body: dict[str, Any] = json.loads(gzip.decompress(raw))
        if body.pop("format", None) != FORMAT:
            raise ValueError("This index was written by another Canopy version. Read the repo again.")
        body["files"] = [File(*x) for x in body["files"]]
        body["symbols"] = [Symbol(*x) for x in body["symbols"]]
        body["edges"] = [(a, b) for a, b in body["edges"]]
        body["routes"] = [Route(*x) for x in body["routes"]]
        body["calls"] = [Call(*x) for x in body["calls"]]
        body["history"] = {k: (v[0], v[1]) for k, v in body["history"].items()}
        body["changes"] = [
            Change(**{**c, "files": [Touched(f[0], f[1], f[2], f[3], [(a, b) for a, b in f[4]]) for f in c["files"]]})
            for c in body["changes"]
        ]
        return cls(**body)
