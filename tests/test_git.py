import subprocess
from pathlib import Path

import pytest

from canopy import git


def run(place: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=T", "-c", "user.email=t@example.com", *args], cwd=place, capture_output=True, check=True
    )
    return done.stdout.decode()


def write(place: Path, path: str, text: str) -> None:
    (place / path).parent.mkdir(parents=True, exist_ok=True)
    (place / path).write_text(text, "utf-8", newline="\n")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    place = tmp_path / "shop"
    place.mkdir()
    run(place, "init", "-q", "-b", "main")
    write(place, "app.py", "def one():\n    return 1\n\n\ndef two():\n    return 2\n")
    run(place, "add", ".")
    run(place, "commit", "-qm", "first")
    write(place, "app.py", "def one():\n    return 1\n\n\ndef two():\n    return 22\n")
    run(place, "commit", "-qam", "fix: two was wrong")
    run(place, "checkout", "-qb", "merged")
    run(place, "checkout", "-qb", "feature")
    write(place, "app.py", "def one():\n    return 11\n\n\ndef two():\n    return 22\n")
    run(place, "commit", "-qam", "Change one")
    run(place, "checkout", "-q", "main")
    return place


def test_open_branches_without_the_merged_ones(repo: Path, tmp_path: Path) -> None:
    ref = git.clone(str(repo), tmp_path / "copy")
    (change,) = git.open_branches(tmp_path / "copy", ref)
    assert (change.id, change.title) == ("feature", "Change one")
    assert [(f.path, f.added, f.removed, f.ranges) for f in change.files] == [("app.py", 1, 1, [(2, 2)])]


def test_history_counts_fixes(repo: Path, tmp_path: Path) -> None:
    ref = git.clone(str(repo), tmp_path / "copy")
    seen, sizes = git.history(tmp_path / "copy", ref)
    assert seen["app.py"] == (2, 1)
    assert len(sizes) == 2


def test_uncommitted_edits_are_seen_and_the_repo_stays_as_it_was(repo: Path, tmp_path: Path) -> None:
    write(repo, "app.py", "def one():\n    return 1\n\n\ndef two():\n    return 3\n")
    before = run(repo, "status", "--porcelain") + run(repo, "for-each-ref")
    copy = tmp_path / "copy"
    ref = git.clone(str(repo), copy)
    (change,) = git.uncommitted(repo, copy, git.commit_of(copy, ref))
    assert [f.path for f in change.files] == ["app.py"]
    assert run(repo, "status", "--porcelain") + run(repo, "for-each-ref") == before


def test_hooks_of_a_repo_never_run(repo: Path, tmp_path: Path) -> None:
    hook = repo / ".git" / "hooks" / "post-checkout"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(f"#!/bin/sh\ntouch '{tmp_path / 'ran'}'\n")
    hook.chmod(0o755)
    git.clone(str(repo), tmp_path / "copy")
    assert not (tmp_path / "ran").exists()


@pytest.mark.parametrize("address", ["--upload-pack=touch x", "ext::sh -c id", "-x", ""])
def test_addresses_that_could_run_something_are_refused(address: str) -> None:
    with pytest.raises((ValueError, git.GitError)):
        git.check_address(address)


def test_a_folder_of_repos(repo: Path) -> None:
    assert git.find_repos(repo.parent) == [repo]
