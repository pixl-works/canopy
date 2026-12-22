"""Several people and two readers use the same files at the same time."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

import pytest

from canopy.store import Store

if TYPE_CHECKING:
    from pathlib import Path


def test_a_repo_removed_while_it_is_read_stays_away(tmp_path: Path) -> None:
    store = Store(tmp_path)
    project = store.add_project("Shop")
    source = store.add_source(project, "api", "https://git.example.com/api.git")
    store.remove_source(project, source.key)
    with pytest.raises(KeyError):
        store.save_source(project, source)
    assert store.sources(project) == []


@pytest.mark.parametrize("name", ["hosts.json", "project.json"])
def test_a_repo_cannot_take_the_place_of_a_file(tmp_path: Path, name: str) -> None:
    store = Store(tmp_path)
    project = store.add_project("Shop")
    source = store.add_source(project, name, f"https://git.example.com/{name}.git")
    assert source.key != name
    assert [s.key for s in store.sources(project)] == [source.key]


def test_changes_at_the_same_time_all_arrive(tmp_path: Path) -> None:
    store = Store(tmp_path)
    project = store.add_project("Shop")
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda n: store.set_options(project, **{f"option{n}": n}), range(40)))
        list(pool.map(lambda n: store.add_source(project, "api", f"https://git.example.com/{n}/api.git"), range(20)))
    assert len(store.options(project)) == 41
    assert len({s.key for s in store.sources(project)}) == 20
