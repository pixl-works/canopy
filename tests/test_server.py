import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from canopy import server
from canopy.server import create_app
from canopy.service import Canopy


@pytest.fixture
def client(canopy: Canopy) -> TestClient:
    return TestClient(create_app(canopy.store.folder), base_url="http://localhost")


def test_only_this_machine_may_ask(client: TestClient) -> None:
    assert client.get("/api/projects").status_code == 200
    assert client.get("/api/projects", headers={"Host": "evil.example"}).status_code == 403
    refused = client.post("/api/projects", json={"name": "x"}, headers={"Origin": "https://evil.example"})
    assert refused.status_code == 403
    assert [p["key"] for p in client.get("/api/projects").json()] == ["shop"]


def test_the_page_gets_what_it_draws(client: TestClient) -> None:
    found = client.get("/api/projects/shop/map").json()
    assert [repo["name"] for repo in found["repos"]] == ["api", "web"]
    assert [(b["user"], b["used"], len(b["routes"])) for b in found["between"]] == [("web", "api", 1)]
    assert client.get("/api/projects/shop/ask", params={"q": "who uses load_user"}).json()["hits"]
    assert client.get("/api/projects/shop/search", params={"q": "load"}).json()[0]["label"] == "load_user"


def test_side_by_side(client: TestClient) -> None:
    body = {"plans": {"page": ["Profile"], "api": ["get_user"], "new": ["nothing.py"]}, "changes": ["tidy"]}
    found = client.post("/api/projects/shop/parallel", json=body).json()
    assert found["waves"] == [["api", "tidy"], ["page"]]
    assert found["by_hand"] == ["new"]


def test_errors_are_words(client: TestClient) -> None:
    assert client.get("/api/projects/nope").status_code == 404
    one = client.post("/api/projects/shop/parallel", json={"plans": {"a": ["Profile"]}})
    assert (one.status_code, one.json()["error"]) == (400, "Name at least two pieces of work to compare.")
    assert client.post("/api/projects/shop/repos", json={"address": "ext::sh -c id"}).status_code == 400


def test_projects_stay_apart(client: TestClient) -> None:
    other = client.post("/api/projects", json={"name": "Other"}).json()["key"]
    assert client.get(f"/api/projects/{other}/map").json()["files"] == []
    assert client.get(f"/api/projects/{other}/ask", params={"q": "load_user"}).json()["kind"] == "none"


@pytest.mark.parametrize("name", ["..", "../..", "a/../../b", "....", "/etc", "C:\\x"])
def test_a_project_name_never_leaves_the_folder(client: TestClient, canopy: Canopy, name: str) -> None:
    client.post("/api/projects", json={"name": name})
    client.delete(f"/api/projects/{name}")
    folder = canopy.store.folder
    assert sorted(p.name for p in folder.parent.iterdir()) == [folder.name]


def test_without_a_built_page_it_says_so(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(server, "WEB", tmp_path / "missing")
    found = client.get("/p/shop")
    assert (found.status_code, "not built" in found.text) == (404, True)


def test_page_addresses_all_load_the_page(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "index.html").write_text("the page")
    monkeypatch.setattr(server, "WEB", tmp_path)
    page = TestClient(create_app(tmp_path / "home"), base_url="http://localhost")
    assert page.get("/p/shop/changes").text == "the page"
    assert page.get("/api/nope").status_code == 404
    assert page.get("/assets/nope.js").status_code == 404


@pytest.mark.skipif(sys.version_info[:2] != (3, 12), reason="other versions word the description differently")
def test_the_types_of_the_page_match_the_server(tmp_path: Path) -> None:
    kept = Path(__file__).parents[1] / "web/src/api/openapi.json"
    assert json.loads(kept.read_text("utf-8")) == create_app(tmp_path).openapi(), "Run scripts/write_openapi.py"


def test_a_normal_install_starts_without_the_libraries_for_sharing() -> None:
    """They come along with the test tools, so a stray import would only show on somebody else's machine."""
    code = (
        "import sys\n"
        "for name in ('authlib', 'itsdangerous', 'joserfc'): sys.modules[name] = None\n"
        "from pathlib import Path\n"
        "import canopy.cli\n"
        "from canopy.server import create_app\n"
        "create_app(Path(sys.argv[1]))\n"
    )
    with tempfile.TemporaryDirectory() as folder:
        done = subprocess.run([sys.executable, "-c", code, folder], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
