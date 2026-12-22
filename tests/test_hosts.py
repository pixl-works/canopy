"""A small stand-in for a private Bitbucket Data Center: repos, its data addresses, and a token that opens both."""

import base64
import http.server
import json
import os
import stat
import subprocess
import sys
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from canopy import git, hosts
from canopy.hosts import Host, Hosts
from canopy.service import Canopy
from canopy.store import Store, without_secrets

TOKEN = "a-token-for-tests"  # noqa: S105 - only opens the stand-in below
REPOS = ["api", "web", "tools"]


class Bitbucket(http.server.SimpleHTTPRequestHandler):
    root: Path
    seen: list[tuple[str, str]]

    def __init__(self, *args: Any, **more: Any) -> None:  # noqa: ANN401 - handed on
        super().__init__(*args, directory=str(self.root), **more)

    def do_GET(self) -> None:
        path, login = urlsplit(self.path), self.headers.get("Authorization", "")
        self.seen.append((path.path, login))
        if path.path.startswith("/moved/"):
            self.send_response(302)
            self.send_header("Location", "/scm/" + self.path.removeprefix("/moved/"))
            self.end_headers()
        elif path.path == "/rest/api/1.0/application-properties":
            self._data({"version": "9.4.0", "displayName": "Bitbucket"})
        elif not path.path.startswith(("/scm/", "/rest/")):
            self._send(200, b"<html>Log in</html>", "text/html")
        elif login != f"Bearer {TOKEN}":
            self._send(401, b"", "text/plain")
        elif path.path.startswith("/scm/"):
            super().do_GET()
        elif path.path == "/rest/api/1.0/projects":
            self._data({"values": [], "isLastPage": True})
        elif path.path == "/rest/api/1.0/projects/SHOP/repos":
            start = int(parse_qs(path.query)["start"][0])  # two per page, so a second page is needed
            rows = [{"slug": name, "archived": name == "tools"} for name in REPOS]
            last = start + 2 >= len(rows)
            self._data({"values": rows[start : start + 2], "isLastPage": last, "nextPageStart": None if last else start + 2})
        else:
            self._send(404, b"{}", "application/json")

    def _data(self, body: dict[str, Any]) -> None:
        self._send(200, json.dumps(body).encode(), "application/json")

    def _send(self, status: int, body: bytes, kind: str) -> None:
        self.send_response(status)
        if status == 401:
            self.send_header("WWW-Authenticate", 'Basic realm="Atlassian Bitbucket"')
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: ANN401 - as in the standard library
        """Keep quiet."""


@pytest.fixture
def bitbucket(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[str, list[tuple[str, str]]]]:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("NO_PROXY", "*")
    source = tmp_path / "source"
    source.mkdir()
    (source / "app.py").write_text("def one():\n    return 1\n")
    for args in (
        ["init", "-q", "-b", "main"],
        ["add", "."],
        ["-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-qm", "x"],
    ):
        subprocess.run(["git", *args], cwd=source, check=True)
    for name in REPOS:
        bare = tmp_path / "www/scm/shop" / f"{name}.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(source), str(bare)], check=True)
        subprocess.run(["git", "update-server-info"], cwd=bare, check=True)
    kind = type("Here", (Bitbucket,), {"root": tmp_path / "www", "seen": []})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), kind)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", kind.seen
    server.shutdown()
    server.server_close()


@pytest.fixture
def empty(tmp_path: Path) -> Canopy:
    store = Store(tmp_path / "home")
    store.add_project("Shop")
    return Canopy(store)


B = "https://bitbucket.example.com"


@pytest.mark.parametrize(
    ("pasted", "wanted"),
    [
        (f"{B}/projects/SHOP/repos/api/browse", f"{B}/scm/shop/api.git"),
        (f"{B}/projects/SHOP/repos/api/browse/src/app.py?at=refs%2Fheads%2Fmain#12", f"{B}/scm/shop/api.git"),
        (f"{B}/projects/SHOP/repos/api", f"{B}/scm/shop/api.git"),
        (f"{B}/projects/SHOP/repos/api/pull-requests/7/overview", f"{B}/scm/shop/api.git"),
        (f"{B}/users/Jane/repos/notes/browse", f"{B}/scm/~jane/notes.git"),
        ("https://example.com/bitbucket/projects/SHOP/repos/api/browse", "https://example.com/bitbucket/scm/shop/api.git"),
        ("https://jane@bitbucket.example.com/scm/shop/api.git", f"{B}/scm/shop/api.git"),
        ("https://github.com/shop/api/tree/main/src", "https://github.com/shop/api"),
        ("https://git.example.com/projects/api.git", "https://git.example.com/projects/api.git"),
        ("ssh://git@bitbucket.example.com:7999/shop/api.git", "ssh://git@bitbucket.example.com:7999/shop/api.git"),
        ("git@github.com:shop/api.git", "git@github.com:shop/api.git"),
    ],
)
def test_pages_become_clone_addresses(pasted: str, wanted: str) -> None:
    assert git.check_address(pasted) == wanted


def test_a_whole_project_is_not_a_repo() -> None:
    assert hosts.project_of(f"{B}/projects/SHOP") == (B, "SHOP")
    assert hosts.project_of(f"{B}/projects/SHOP/") == (B, "SHOP")
    assert hosts.project_of(f"{B}/users/jane") == (B, "~jane")
    assert hosts.project_of(f"{B}/projects/SHOP/repos/api") is None
    assert hosts.project_of(f"{B}/scm/shop/api.git") is None


@pytest.mark.parametrize(
    ("typed", "host"),
    [
        ("bitbucket.example.com", B),
        (f"{B}/", B),
        (f"{B}/projects/SHOP/repos/api/browse", B),
        (f"{B}/scm/shop/api.git", B),
        ("https://example.com/bitbucket/dashboard", "https://example.com/bitbucket"),
    ],
)
def test_the_host_of_a_login(typed: str, host: str) -> None:
    assert hosts.clean_host(typed) == host


@pytest.mark.parametrize("typed", ["", "file:///etc", "https://me:secret@example.com", "https://a b"])
def test_a_host_that_is_none(typed: str) -> None:
    with pytest.raises(ValueError, match="Write the host like"):
        hosts.clean_host(typed)


def test_a_login_only_fits_its_own_host(tmp_path: Path) -> None:
    kept = Hosts(tmp_path)
    kept.save(Host("https://git.example.com", "one"))
    kept.save(Host("https://git.example.com/inner", "two"))
    assert [h.token if (h := kept.of(a)) else None for a in (
        "https://git.example.com/scm/a/b.git",
        "https://git.example.com/inner/scm/a/b.git",
        "https://git.example.com.evil.example/scm/a/b.git",
        "http://git.example.com/scm/a/b.git",
        "ssh://git@git.example.com/a/b.git",
    )] == ["one", "two", None, None, None]  # fmt: skip


@pytest.mark.skipif(sys.platform == "win32", reason="Windows keeps rights in another way")
def test_only_the_owner_may_read_the_file(tmp_path: Path) -> None:
    kept = Hosts(tmp_path)
    kept.save(Host(B, TOKEN))
    kept.save(Host(B, "newer"))
    assert stat.S_IMODE(kept.path.stat().st_mode) == 0o600
    assert [h.token for h in kept.all()] == ["newer"]


def test_a_private_repo_opens_with_the_token(bitbucket: tuple[str, list[tuple[str, str]]], empty: Canopy, tmp_path: Path) -> None:
    base, seen = bitbucket
    page = f"{base}/projects/SHOP/repos/api/browse"
    address = git.check_address(page)
    with pytest.raises(git.GitError, match=r"wants a login(.|\n)*could not read Username"):
        git.clone(address, tmp_path / "no")
    found = empty.login(page, TOKEN)
    assert (found["tested"], found["host"]["kind"], found["host"]["address"]) == (True, "bitbucket", base)
    assert TOKEN not in json.dumps(empty.logins())
    git.clone(address, tmp_path / "yes", empty.hosts_of("shop").of(address))
    assert (tmp_path / "yes/app.py").is_file()
    assert TOKEN not in (tmp_path / "yes/.git/config").read_text()
    assert ("/rest/api/1.0/application-properties", "") in seen, "the first question goes out without the token"


def test_a_refused_token_is_not_saved(bitbucket: tuple[str, list[tuple[str, str]]], empty: Canopy, tmp_path: Path) -> None:
    base, _ = bitbucket
    with pytest.raises(ValueError, match="refused this token"):
        empty.login(base, "wrong")
    assert empty.logins() == []
    with pytest.raises(git.GitError, match="did not accept the saved token") as problem:
        git.clone(f"{base}/scm/shop/api.git", tmp_path / "no", Host(base, "expired-token", "bitbucket"))
    assert "expired-token" not in str(problem.value)


def test_a_whole_project_adds_its_repos(bitbucket: tuple[str, list[tuple[str, str]]], empty: Canopy) -> None:
    base, _ = bitbucket
    with pytest.raises(ValueError, match="canopy login"):
        empty.add("shop", f"{base}/projects/SHOP")
    empty.login(base, TOKEN)
    assert [s.address for s in empty.add("shop", f"{base}/projects/SHOP")] == [f"{base}/scm/shop/{n}.git" for n in ("api", "web")]


def test_a_redirect_never_gets_the_token(bitbucket: tuple[str, list[tuple[str, str]]], tmp_path: Path) -> None:
    base, seen = bitbucket
    with pytest.raises(git.GitError):
        git.clone(f"{base}/moved/shop/api.git", tmp_path / "no", Host(base, TOKEN, "bitbucket"))
    assert not [path for path, _ in seen if path.startswith("/scm/")]


def test_settings_from_outside_stay(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    made = Host(B, TOKEN).env()
    assert made["GIT_CONFIG_COUNT"] == "5"
    assert "GIT_CONFIG_KEY_0" not in made
    assert f"http.{B}/.extraHeader" in made.values()


def test_github_wants_a_name_next_to_the_token() -> None:
    sent = Host("https://github.com", TOKEN, "github").header()
    assert base64.b64decode(sent.removeprefix("Basic ")).decode() == f"x-access-token:{TOKEN}"


def test_an_unreachable_host_is_saved_but_says_so(empty: Canopy) -> None:
    found = empty.login("http://127.0.0.1:9", TOKEN)
    assert not found["tested"]
    assert found["said"].startswith("Saved, but not tested")


# ---- found by review ----


@pytest.mark.parametrize(
    "address", ["https://:secret@git.example.com", "https://ann@git.example.com", "https://ann:secret@git.example.com"]
)
def test_no_name_or_password_hides_in_a_host(address: str) -> None:
    with pytest.raises(ValueError, match="without a name or token"):
        hosts.clean_host(address)


def test_two_people_saving_at_once_lose_nothing(tmp_path: Path) -> None:
    addresses = [f"https://git{n}.example.com" for n in range(24)]
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda a: Hosts(tmp_path).save(Host(a, "t")), addresses))
    assert {h.address for h in Hosts(tmp_path).all()} == set(addresses)
    assert [p.name for p in tmp_path.iterdir()] == ["hosts.json"]


def test_a_token_is_hidden_in_both_forms() -> None:
    host = Host(B, "very-secret", "github")
    said = hosts.explain(f"error: 403 {host.token} {host.header()}", B, host)
    assert "very-secret" not in said
    assert host.header().split()[1] not in said


def test_redirects_stay_off_even_if_the_own_git_config_allows_them(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.write_text(f'[http "{B}/"]\n\tfollowRedirects = true\n')
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    said = git.git("config", "--get-urlmatch", "http.followRedirects", f"{B}/scm/shop/api.git", extra=Host(B, "t").env())
    assert said.strip() == "false"


def test_a_token_for_one_repo_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(status: int) -> None:
        def answer(*_: object) -> None:
            raise hosts.HostError("no", status)

        monkeypatch.setattr(hosts, "_get", answer)

    refuse(403)
    tested, said = hosts.try_login(Host(B, "t", "bitbucket"))
    assert not tested
    assert "one repo" in said
    refuse(401)
    with pytest.raises(hosts.HostError):
        hosts.try_login(Host(B, "t", "bitbucket"))


@pytest.mark.parametrize(
    "address", ["https://BitBucket.Example.com:443/scm/a/b.git", "HTTPS://bitbucket.example.com/scm/a/b.git"]
)
def test_the_spelling_of_a_host_does_not_matter(address: str) -> None:
    assert hosts.clone_address(address) == "https://bitbucket.example.com/scm/a/b.git"
    assert hosts.clean_host(address) == "https://bitbucket.example.com"


def test_the_list_of_repos_is_the_page_of_a_project_too() -> None:
    assert hosts.project_of("https://bitbucket.example.com/projects/ABC/repos") == ("https://bitbucket.example.com", "ABC")
    assert hosts.clean_host("https://bitbucket.example.com/projects/ABC/settings") == "https://bitbucket.example.com"


def test_a_huge_project_is_not_cut_off_silently(monkeypatch: pytest.MonkeyPatch) -> None:
    page = {"values": [{"slug": f"r{n}"} for n in range(100)], "isLastPage": False}
    monkeypatch.setattr(hosts, "_get", lambda _host, path: {**page, "nextPageStart": int(path.rpartition("=")[2]) + 100})
    with pytest.raises(hosts.HostError, match="more than 300"):
        hosts.repos_of(hosts.Host("https://bitbucket.example.com", "x", "bitbucket"), "ABC")


def test_git_and_the_parser_get_no_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("CANOPY_SECRET", "CANOPY_LOGIN_CLIENT_SECRET", "CANOPY_MODEL_KEY", "GITHUB_TOKEN", "OPENAI_API_KEY"):
        monkeypatch.setenv(name, "do-not-pass-on")
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example.com:8080")
    for_git, for_parser = without_secrets(), without_secrets(strict=True)
    assert not [name for name in for_git if name.startswith("CANOPY_")]
    assert "do-not-pass-on" not in for_parser.values()
    assert for_git["GITHUB_TOKEN"]  # an own credential helper may need it
    assert for_parser["HTTPS_PROXY"]
    assert "CANOPY_" not in git.git("-c", "alias.show-env=!env", "show-env")
