"""A small shop: an API and a page that calls it. Built by hand, so no parser is needed."""

from pathlib import Path

import pytest

from canopy.bundle import Bundle, Call, Change, File, Route, Symbol, Touched
from canopy.graph import Graph
from canopy.service import Canopy
from canopy.store import Store


def _change(name: str, path: str, *ranges: tuple[float, float], lines: int = 4, status: str = "changed") -> Change:
    return Change(name, f"Title of {name}", "branch", 1_790_000_000, [Touched(path, lines, 0, status, list(ranges))])


def api() -> Bundle:
    return Bundle(
        "api",
        "a" * 40,
        "main",
        "2026-12-21T10:00:00+00:00",
        "test",
        files=[
            File("src/users.py", "python", False),
            File("src/store.py", "python", False),
            File("tests/test_users.py", "python", True),
        ],
        symbols=[
            Symbol("get_user", 0, 10, 20, "function"),
            Symbol("load_user", 1, 5, 15, "function"),
            Symbol("test_get_user", 2, 1, 5, "function"),
            Symbol("unrelated", 1, 40, 50, "function"),
        ],
        edges=[(0, 1), (2, 0)],
        routes=[Route("GET", "/api/users/{}", 0, 0, 9), Route("GET", "/health", 3, 1, 40)],
        sizes=[1] * 15 + [10] * 15,
        history={"src/store.py": (12, 5)},
        changes=[
            _change("store-rewrite", "src/store.py", (6, 8), lines=90),
            _change("tidy", "src/store.py", (41, 42)),
            _change("store-fix", "src/store.py", (9, 9)),
        ],
    )


def web() -> Bundle:
    return Bundle(
        "web",
        "b" * 40,
        "main",
        "2026-12-21T10:00:00+00:00",
        "test",
        files=[File("src/api.ts", "typescript", False), File("src/Profile.tsx", "tsx", False)],
        symbols=[Symbol("useUser", 0, 3, 8, "function"), Symbol("Profile", 1, 10, 40, "component")],
        edges=[(1, 0)],
        calls=[Call("GET", "/api/users/{}", 0, 0, 4)],
        changes=[_change("new-profile", "src/Profile.tsx", (12, 20))],
    )


@pytest.fixture
def graph() -> Graph:
    return Graph([api(), web()])


@pytest.fixture
def canopy(tmp_path: Path) -> Canopy:
    store = Store(tmp_path / "home")
    project = store.add_project("Shop")
    for bundle in (api(), web()):
        source = store.add_source(project, bundle.repo, f"https://git.example.com/{bundle.repo}.git")
        source.state = "ready"
        store.save_source(project, source)
        store.save_bundle(project, source.key, bundle)
    return Canopy(store)
