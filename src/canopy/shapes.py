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
    role: str  # look | manage | admin
    model: str  # the model this project may ask, or empty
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
    loose: bool  # only names were matched, the question itself was not understood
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


class Me(TypedDict):
    """Who is asking. On your own machine there are no people, and everything is allowed."""

    shared: bool
    id: str
    name: str
    mail: str
    admin: bool


class Member(TypedDict):
    """Somebody who has signed in before, and what they may do in one project."""

    id: str
    name: str
    mail: str
    admin: bool
    role: str  # empty: the project does not exist for this person
    seen: str


class KeyRow(TypedDict):
    id: str
    name: str
    until: float


class NewKey(TypedDict):
    key: KeyRow
    secret: str


class ModelRow(TypedDict):
    """The connected model, without its key. An empty name means that there is none."""

    name: str
    address: str
    fixed: bool  # set by whoever runs this Canopy, so the page cannot change it


class Told(TypedDict):
    """What the model said, after everything the map does not know was taken out."""

    q: str
    model: str
    lines: list[str]  # [1] points at the first place
    places: list[Row]
    looked: list[str]
    left_out: int
    version: str
