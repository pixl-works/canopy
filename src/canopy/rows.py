"""Small typed rows the graph hands out."""

from __future__ import annotations

from typing import NotRequired

from typing_extensions import TypedDict


class About(TypedDict):
    id: int
    name: str
    kind: str
    repo: str
    path: str
    line: int
    file: int
    test: bool


class Hop(About):
    """One stop on the way from a user to what it uses."""

    route: str


class RouteRow(TypedDict):
    label: str
    repo: str
    path: str
    line: int
    handler: int


class LinkedRoute(RouteRow):
    sure: bool
    callers: list[About]


class Between(TypedDict):
    user: str
    used: str
    packages: list[str]
    routes: list[LinkedRoute]


class Suggestion(TypedDict):
    type: str  # route | symbol | file
    label: str
    target: str
    repo: str
    path: str
    file: NotRequired[int]
