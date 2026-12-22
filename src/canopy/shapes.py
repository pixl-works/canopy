"""The shapes that leave Canopy as JSON. The page's types are generated from these."""

from __future__ import annotations

from typing import NotRequired

from typing_extensions import TypedDict

from canopy.decide import Verdict
from canopy.review import Look
from canopy.rows import About, Between, Hop, RouteRow, Suggestion
from canopy.store import Source

__all__ = ["About", "Between", "Hop", "RouteRow", "Suggestion"]


class Health(TypedDict):
    status: str
    version: str
    parser: bool
    folder: str


class ProjectRow(TypedDict):
    key: str
    name: str
    repos: int


class Project(TypedDict):
    key: str
    name: str
    version: str
    sources: list[Source]
    hotspots: list[str]


class MapRepo(TypedDict):
    name: str
    branch: str
    commit: str
    read_at: str
    files: int
    symbols: int
    routes: int
    languages: list[str]
    notes: list[str]


class MapFile(TypedDict):
    repo: int
    path: str
    height: int  # how many other files lean on it
    test: bool


class MapData(TypedDict):
    version: str
    repos: list[MapRepo]
    files: list[MapFile]
    between: list[Between]


class HitRow(About):
    steps: int
    via: int
    route: str
    sure: bool  # False when any link on the way is a guess


class Row(TypedDict):
    label: str
    sub: str
    ask: str
    file: NotRequired[int]
    sure: NotRequired[bool]


class Group(TypedDict):
    repo: str
    count: int


class Answer(TypedDict):
    q: str
    kind: str  # impact | uses | path | list | none
    title: str
    text: str
    label: str
    roots: list[About]
    hits: list[HitRow]
    rows: list[Row]
    groups: list[Group]
    same: list[Row]  # other things with the same name
    repos: list[str]
    version: NotRequired[str]


class FileSymbol(About):
    users: int


class FileInfo(TypedDict):
    repo: str
    path: str
    test: bool
    height: int
    changes: int
    fixes: int
    symbols: list[FileSymbol]


class ChangeList(TypedDict):
    version: str
    changes: list[Look]
    pairs: list[Verdict]
    cut: int


class WorkRow(TypedDict):
    id: str
    title: str
    kind: str
    unknown: list[str]
    files: list[int]
    places: int


class Parallel(TypedDict):
    version: str
    works: list[WorkRow]
    verdicts: list[Verdict]
    waves: list[list[str]]
    by_hand: list[str]  # the map cannot place these
    commits: dict[str, str]


class HostRow(TypedDict):
    """A saved login, without its token."""

    address: str
    kind: str
    user: str
    ca: str


class Login(TypedDict):
    host: HostRow
    tested: bool
    said: str
