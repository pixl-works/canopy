"""Reads a real repo with the real parser, through the command people use. Skipped where the parser is not installed."""

import json
import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from canopy import codegraph
from canopy.cli import app
from canopy.store import home
from test_git import run, write

parser = codegraph.find(home())
needs_parser = pytest.mark.skipif(not parser and not os.environ.get("CANOPY_TEST_READ"), reason="the parser is not installed")


def make(place: Path, files: dict[str, str]) -> None:
    place.mkdir(parents=True)
    run(place, "init", "-q", "-b", "main")
    for path, text in files.items():
        write(place, path, text)
    run(place, "add", ".")
    run(place, "commit", "-qm", "first")


@needs_parser
def test_two_repos_become_one_map(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    make(
        tmp_path / "code/api",
        {
            "store.py": "def load_user(user_id):\n    return {'id': user_id}\n",
            "app.py": "from fastapi import FastAPI\nfrom store import load_user\n\napp = FastAPI()\n\n\n"
            "@app.get('/api/users/{user_id}')\ndef get_user(user_id: str):\n    return load_user(user_id)\n",
        },
    )
    make(
        tmp_path / "code/web",
        {
            "src/api.ts": "export async function fetchUser(id: string) {\n  return (await fetch(`/api/users/${id}`)).json()\n}\n",
            "src/page.ts": "import { fetchUser } from './api'\n\nexport function showProfile() {\n  return fetchUser('1')\n}\n",
        },
    )
    if parser:
        monkeypatch.setenv("CANOPY_CODEGRAPH", parser)
    monkeypatch.setenv("CANOPY_HOME", str(tmp_path / "home"))
    cli = CliRunner()
    added = cli.invoke(app, ["add", str(tmp_path / "code"), "--project", "Shop"])
    assert added.exit_code == 0, added.output
    found = json.loads(cli.invoke(app, ["ask", "what breaks if I change load_user", "--json"]).stdout)
    assert [hit["name"] for hit in found["hits"]] == ["get_user", "fetchUser", "showProfile"]
    assert list((tmp_path / "home/work").iterdir()) == [], "the copies must be gone"

    assert cli.invoke(app, ["read", "--all", "--changed"]).stdout == "", "nothing moved, so nothing is read"
    write(tmp_path / "code/web", "src/list.ts", "import { fetchUser } from './api'\nexport const first = () => fetchUser('1')\n")
    run(tmp_path / "code/web", "add", ".")
    run(tmp_path / "code/web", "commit", "-qm", "second")
    again = cli.invoke(app, ["read", "--all", "--changed"]).stdout
    assert "web" in again
    assert "api" not in again
    found = json.loads(cli.invoke(app, ["ask", "who uses fetchUser", "--json"]).stdout)
    assert {hit["name"] for hit in found["hits"]} == {"showProfile", "first"}
