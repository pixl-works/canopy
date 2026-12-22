"""A shared Canopy: signing in, roles on every route, tokens per project, and agents with a personal key."""

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

import jwt
import pytest
import uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.testclient import TestClient
from httpx import Response

from canopy import access
from canopy.access import Box, People, Setup
from canopy.hosts import Host
from canopy.server import create_app
from canopy.service import Canopy
from canopy.store import Store

URL = "https://canopy.example.com"
GIT = "https://bitbucket.example.com"
RIGHT, WRONG = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))


class Provider:
    """A login provider with real signatures. `who` is the person at the keyboard, `bend` forges the ticket."""

    def __init__(self) -> None:
        self.who, self.bend = "ann", {}  # type: tuple[str, dict[str, Any]]
        self.key = RIGHT
        self.codes: dict[str, dict[str, str]] = {}
        self.url = ""
        self.app = FastAPI()
        self.app.get("/.well-known/openid-configuration")(self.about)
        self.app.get("/authorize")(self.authorize)
        self.app.post("/token")(self.token)
        self.app.get("/keys")(self.keys)

    def about(self) -> dict[str, Any]:
        return {
            "issuer": self.url,
            "authorization_endpoint": f"{self.url}/authorize",
            "token_endpoint": f"{self.url}/token",
            "jwks_uri": f"{self.url}/keys",
            "id_token_signing_alg_values_supported": ["RS256"],
            "response_types_supported": ["code"],
        }

    def keys(self) -> dict[str, Any]:
        own = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(RIGHT.public_key()))
        return {"keys": [{**own, "kid": "one", "use": "sig", "alg": "RS256"}]}

    def authorize(self, request: Request) -> RedirectResponse:
        asked = dict(request.query_params)
        assert asked["code_challenge_method"] == "S256"
        code = f"code-{len(self.codes)}"
        self.codes[code] = asked
        return RedirectResponse(f"{asked['redirect_uri']}?{urlencode({'code': code, 'state': asked['state']})}", 302)

    async def token(self, request: Request) -> dict[str, Any]:
        sent = {k: v[0] for k, v in parse_qs((await request.body()).decode()).items()}
        asked = self.codes.pop(sent["code"])
        proof = base64.urlsafe_b64encode(hashlib.sha256(sent["code_verifier"].encode()).digest()).rstrip(b"=").decode()
        assert proof == asked["code_challenge"]
        assert sent["redirect_uri"] == asked["redirect_uri"]
        now = int(time.time())
        claims = {"iss": self.url, "aud": "canopy", "sub": self.who, "name": self.who.title(), "email": f"{self.who}@example.com"}
        claims |= {"iat": now, "exp": now + 300, "nonce": asked["nonce"], **self.bend}
        return {"access_token": "x", "token_type": "Bearer", "id_token": jwt.encode(claims, self.key, "RS256", {"kid": "one"})}


@pytest.fixture(scope="module")
def running() -> Iterator[Provider]:
    provider = Provider()
    server = uvicorn.Server(uvicorn.Config(provider.app, port=0, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.01)
    provider.url = f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    yield provider
    server.should_exit = True


@pytest.fixture
def provider(running: Provider) -> Provider:
    running.who, running.bend, running.key = "ann", {}, RIGHT
    return running


@pytest.fixture
def shared(provider: Provider, canopy: Canopy) -> Iterator[FastAPI]:
    canopy.store.add_project("Secret")
    app = create_app(canopy.store.folder, Setup(URL, provider.url, "canopy", "s", "x" * 32, frozenset({"root"}), (GIT,)))
    with TestClient(app, base_url=URL):  # starts and stops what lives as long as the server
        yield app


def enter(app: FastAPI, provider: Provider, who: str, address: str = "/login") -> TestClient:
    """Walk through the sign-in like a browser does."""
    provider.who = who
    client = TestClient(app, base_url=URL, follow_redirects=False)
    away = client.get(address)
    assert away.status_code == 302, away.text
    with TestClient(provider.app, base_url=provider.url, follow_redirects=False) as there:
        home = there.get(away.headers["location"]).headers["location"]
    client.last = client.get(home)  # type: ignore[attr-defined]
    return client


def give(app: FastAPI, provider: Provider, who: str, role: str, project: str = "shop") -> TestClient:
    client = enter(app, provider, who)
    enter(app, provider, "root").post(f"/api/projects/{project}/people", json={"person": who, "role": role}).raise_for_status()
    return client


# ---- who may do what ----

RULES = {
    "GET /api/health": "open",
    "GET /api/me": "signed in",
    "GET /api/keys": "signed in",
    "GET /api/model": "signed in",
    "POST /api/model": "canopy admin",
    "DELETE /api/model": "canopy admin",
    "POST /api/projects/{project}/model": "admin",
    "POST /api/projects/{project}/explain": "look",
    "POST /api/keys": "signed in",
    "DELETE /api/keys/{key}": "signed in",
    "GET /api/projects": "signed in",
    "POST /api/projects": "canopy admin",
    "POST /api/people/admin": "canopy admin",
    "DELETE /api/people": "canopy admin",
    "GET /api/projects/{project}": "look",
    "GET /api/projects/{project}/map": "look",
    "GET /api/projects/{project}/files/{number}": "look",
    "GET /api/projects/{project}/search": "look",
    "GET /api/projects/{project}/ask": "look",
    "GET /api/projects/{project}/changes": "look",
    "POST /api/projects/{project}/parallel": "look",
    "PATCH /api/projects/{project}": "manage",
    "POST /api/projects/{project}/repos": "manage",
    "POST /api/projects/{project}/read": "manage",
    "POST /api/projects/{project}/repos/{key}/read": "manage",
    "DELETE /api/projects/{project}/repos/{key}": "manage",
    "DELETE /api/projects/{project}": "admin",
    "GET /api/projects/{project}/people": "admin",
    "POST /api/projects/{project}/people": "admin",
    "GET /api/projects/{project}/hosts": "admin",
    "POST /api/projects/{project}/hosts": "admin",
    "DELETE /api/projects/{project}/hosts": "admin",
}


def routes(app: FastAPI) -> set[str]:
    return {f"{method.upper()} {path}" for path, ways in app.openapi()["paths"].items() for method in ways}


def test_every_route_has_a_rule(shared: FastAPI) -> None:
    assert routes(shared) == set(RULES), "A new route needs a role, and a line in RULES"


def call(client: TestClient, rule: str) -> int:
    method, path = rule.split(" ")
    path = re.sub(r"\{(\w+)\}", lambda m: {"project": "shop", "number": "0", "key": "none"}[m[1]], path)
    body = {"POST": {}, "PATCH": {}}.get(method)
    return client.request(method, path, json=body).status_code


@pytest.mark.parametrize("rule", [r for r, role in RULES.items() if role != "open"])
def test_nobody_gets_in_without_the_role(shared: FastAPI, provider: Provider, rule: str) -> None:
    role = RULES[rule]
    assert call(TestClient(shared, base_url=URL), rule) == 401
    stranger = enter(shared, provider, "stranger")
    if role == "signed in":
        assert call(stranger, rule) not in (401, 403)
        return
    if role == "canopy admin":
        assert call(give(shared, provider, "boss", "admin"), rule) == 403
        return
    assert call(stranger, rule) == 404
    order = access.ROLES
    for own in order[: order.index(role)]:
        assert call(give(shared, provider, "low", own), rule) == 403
    enough = give(shared, provider, "high", role)
    assert enough.get("/api/projects/shop").json()["role"] == role
    assert call(enough, rule) not in (401, 403)


def test_without_a_role_a_project_does_not_exist(shared: FastAPI, provider: Provider) -> None:
    ann = give(shared, provider, "ann", "look")
    assert [p["key"] for p in ann.get("/api/projects").json()] == ["shop"]
    secret, missing = ann.get("/api/projects/secret"), ann.get("/api/projects/nothing")
    assert (secret.status_code, missing.status_code) == (404, 404)
    assert secret.json()["error"].replace("secret", "nothing") == missing.json()["error"]
    assert enter(shared, provider, "stranger").get("/api/projects").json() == []


def test_roles_count_at_once_and_end_at_once(shared: FastAPI, provider: Provider) -> None:
    ann, root = give(shared, provider, "ann", "manage"), enter(shared, provider, "root")
    secret = ann.post("/api/keys", json={"name": "laptop"}).json()["secret"]
    assert ann.get("/api/projects/shop").status_code == 200
    root.post("/api/projects/shop/people", json={"person": "ann", "role": ""})
    assert ann.get("/api/projects/shop").status_code == 404
    root.request("DELETE", "/api/people", params={"person": "ann"}).raise_for_status()
    assert ann.get("/api/me").status_code == 401
    assert ask(shared, secret).status_code == 401


def test_a_new_project_does_not_inherit_people(shared: FastAPI, provider: Provider) -> None:
    ann, root = give(shared, provider, "ann", "admin"), enter(shared, provider, "root")
    root.delete("/api/projects/shop").raise_for_status()
    root.post("/api/projects", json={"name": "Shop"}).raise_for_status()
    assert ann.get("/api/projects/shop").status_code == 404


def test_only_the_setup_can_take_back_its_admins(shared: FastAPI, provider: Provider) -> None:
    root = enter(shared, provider, "root")
    assert root.post("/api/people/admin", json={"person": "root", "admin": False}).status_code == 400
    ann = enter(shared, provider, "ann")
    root.post("/api/people/admin", json={"person": "ann", "admin": True}).raise_for_status()
    assert ann.get("/api/me").json()["admin"] is True


# ---- signing in ----


def test_signing_in(shared: FastAPI, provider: Provider) -> None:
    ann = enter(shared, provider, "ann", "/login?next=/p/shop/changes")
    cookie = ann.last.headers["set-cookie"]  # type: ignore[attr-defined]
    assert ann.last.headers["location"] == "/p/shop/changes"  # type: ignore[attr-defined]
    assert "__Host-canopy=" in cookie
    assert all(part in cookie for part in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"))
    assert ann.get("/api/me").json() == {"shared": True, "id": "ann", "name": "Ann", "mail": "ann@example.com", "admin": False}
    ann.post("/logout", headers={"Origin": URL})
    assert ann.get("/api/me").status_code == 401


@pytest.mark.parametrize(
    "bend", [{"iss": "https://evil.example"}, {"aud": "another-app"}, {"nonce": "old"}, {"exp": 1_700_000_000}, {"sub": ""}]
)
def test_a_forged_ticket_is_refused(shared: FastAPI, provider: Provider, bend: dict[str, Any]) -> None:
    provider.bend = bend
    client = enter(shared, provider, "ann")
    assert client.last.status_code in (401, 502)  # type: ignore[attr-defined]
    assert client.get("/api/me").status_code == 401


def test_a_ticket_with_another_signature_is_refused(shared: FastAPI, provider: Provider) -> None:
    provider.key = WRONG
    assert enter(shared, provider, "root").get("/api/me").status_code == 401


def test_an_answer_nobody_asked_for_is_refused(shared: FastAPI, provider: Provider) -> None:
    client = TestClient(shared, base_url=URL, follow_redirects=False)
    provider.codes["planted"] = {}
    assert client.get("/login/back?code=planted&state=made-up").status_code == 401
    assert client.get("/login/back?error=access_denied&error_description=<b>no</b>").text.count("<b>") == 0


@pytest.mark.parametrize(
    "away", ["https://evil.example", "//evil.example", "/\\evil.example", "/\t/evil.example", "javascript:x", "/login"]
)
def test_sign_in_never_leads_to_another_website(shared: FastAPI, provider: Provider, away: str) -> None:
    client = enter(shared, provider, "ann", f"/login?{urlencode({'next': away})}")
    assert client.last.headers["location"] == "/"  # type: ignore[attr-defined]


def test_other_websites_cannot_use_a_session(shared: FastAPI, provider: Provider) -> None:
    root = enter(shared, provider, "root")
    for origin in ("https://evil.example", "https://other.example.com", "http://canopy.example.com", "null"):
        assert root.post("/api/projects", json={"name": "x"}, headers={"Origin": origin}).status_code == 403
    assert root.get("/api/me", headers={"Host": "evil.example"}).status_code == 403
    assert root.get("/api/health", headers={"Host": "10.0.0.7:7117"}).json()["folder"] == ""


def test_a_session_ends(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    people = People(tmp_path, hours=1)
    session = people.sign_in("ann", "Ann", "")
    assert people.by_session(session).name == "Ann"
    later = time.time() + 3601
    monkeypatch.setattr(access.time, "time", lambda: later)
    with pytest.raises(access.NotSignedInError):
        people.by_session(session)


def test_people_and_roles_are_still_there_after_a_restart(tmp_path: Path) -> None:
    people = People(tmp_path)
    people.sign_in("ann", "Ann", "")
    people.set_role("ann", "shop", "manage")
    _, secret = people.add_key("ann", "laptop")
    again = People(tmp_path)
    assert again.by_key(secret).roles == {"shop": "manage"}
    assert secret not in people.path.read_text()


def test_the_setup_says_everything_that_is_missing() -> None:
    with pytest.raises(ValueError, match="CANOPY_URL is not set") as problem:
        access.setup({"CANOPY_LOGIN_ISSUER": "https://login.microsoftonline.com/common/v2.0", "CANOPY_SECRET": "short"})
    assert all(word in str(problem.value) for word in ("CLIENT_ID", "CLIENT_SECRET", "your own tenant", "too short"))


def test_entra_people_are_known_by_their_object() -> None:
    entra = Setup(URL, "https://login.microsoftonline.com/one/v2.0", "c", "s", "x" * 32)
    assert entra.person_id({"sub": "per-app", "oid": "object", "email": "a@example.com"}) == "object"
    with pytest.raises(access.NotSignedInError):
        entra.person_id({"sub": "per-app"})
    assert "x" * 32 not in repr(entra)


# ---- git tokens ----


@pytest.mark.usefixtures("shared")
def test_a_token_stays_in_its_project_and_unreadable(canopy: Canopy) -> None:
    setup = Setup(URL, "https://id.example.com", "c", "s", "x" * 32, git_hosts=(GIT,))
    service = Canopy(canopy.store, setup)
    service.hosts_of("shop").save(Host(GIT, "very-secret", "bitbucket"))
    assert service.logins("secret") == []
    kept = service.hosts_of("shop")
    assert "very-secret" not in kept.path.read_text()
    found = kept.of(f"{GIT}/scm/shop/api.git")
    assert found
    assert found.token == "very-secret"  # noqa: S105
    with pytest.raises(ValueError, match="CANOPY_SECRET has changed"):
        Box("y" * 32).open(kept.all()[0].token)


@pytest.mark.parametrize(
    "address",
    [
        "/etc",
        ".",
        "https://169.254.169.254/latest",
        "http://localhost:7117/x.git",
        f"{GIT}.evil.example/a.git",
        f"{GIT}:8443/a.git",
        "ssh://git@bitbucket.example.com/a.git",
        "git@github.com:a/b.git",
    ],
)
def test_a_shared_canopy_reads_only_from_its_git_hosts(shared: FastAPI, provider: Provider, address: str) -> None:
    ann = give(shared, provider, "ann", "admin")
    answer = ann.post("/api/projects/shop/repos", json={"address": address})
    assert answer.status_code == 400
    assert "existing folder" not in answer.json()["error"]
    if address.startswith("http"):
        assert ann.post("/api/projects/shop/hosts", json={"address": address, "token": "t"}).status_code == 400


# ---- agents ----


def ask(app: FastAPI, secret: str, project: str = "", question: str = "who uses load_user?") -> Response:
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "ask", "arguments": {"question": question, "project_name": project}},
    }
    headers = {"Authorization": f"Bearer {secret}", "Accept": "application/json, text/event-stream"}
    return TestClient(app, base_url=URL).post("/mcp", json=body, headers=headers)


def test_an_agent_sees_what_its_person_sees(shared: FastAPI, provider: Provider) -> None:
    ann, bob = give(shared, provider, "ann", "look"), enter(shared, provider, "bob")
    for_ann, for_bob = (c.post("/api/keys", json={"name": "agent"}).json()["secret"] for c in (ann, bob))
    assert "src/users.py" in ask(shared, for_ann).text
    assert "There is no project called secret" in ask(shared, for_ann, "secret").text
    assert "src/users.py" not in ask(shared, for_bob).text
    assert "shop" not in ask(shared, for_bob, "nothing").text
    assert ask(shared, "canopy_made-up").status_code == 401
    assert (
        TestClient(shared, base_url=URL, headers={"Authorization": f"Bearer {for_ann}"}).get("/api/projects").status_code == 401
    )


def test_without_a_setup_nothing_changes(canopy: Canopy) -> None:
    local = TestClient(create_app(canopy.store.folder), base_url="http://localhost")
    assert local.get("/api/me").json()["shared"] is False
    assert local.get("/api/projects/shop").json()["role"] == "admin"
    assert "location" not in local.get("/login").headers
    assert local.get("/api/keys").status_code == 404
    assert urlsplit(str(local.post("/mcp", json={}).url)).path == "/mcp"
    assert local.post("/mcp", json={}).status_code in (404, 405)


def test_a_bad_request_never_repeats_what_was_sent(shared: FastAPI, provider: Provider) -> None:
    root = enter(shared, provider, "root")
    for token in ("very-secret" * 500, {"value": "very-secret"}):
        answer = root.post("/api/projects/shop/hosts", json={"address": GIT, "token": token})
        assert answer.status_code == 422
        assert "token:" in answer.json()["error"]
        assert "very-secret" not in answer.text


def test_a_setup_is_forgiving_with_hosts_and_strict_with_hours() -> None:
    given = {
        "CANOPY_URL": URL,
        "CANOPY_LOGIN_ISSUER": "https://login.example.com",
        "CANOPY_LOGIN_CLIENT_ID": "canopy",
        "CANOPY_LOGIN_CLIENT_SECRET": "s",
        "CANOPY_SECRET": "x" * 32,
        "CANOPY_GIT_HOSTS": "bitbucket.example.com, HTTPS://Git.Example.com/, git@ssh.example.com",
    }
    wanted = ("https://bitbucket.example.com", "https://git.example.com", "git@ssh.example.com")
    assert access.setup(given).git_hosts == wanted
    for hours in ("abc", "0", "-5"):
        with pytest.raises(ValueError, match="CANOPY_SESSION_HOURS"):
            access.setup({**given, "CANOPY_SESSION_HOURS": hours})


def test_nobody_inherits_a_role_from_an_older_project(
    shared: FastAPI, provider: Provider, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, ann = enter(shared, provider, "root"), enter(shared, provider, "ann")
    root.post("/api/projects", json={"name": "Old"}).raise_for_status()
    root.delete("/api/projects/old").raise_for_status()
    with monkeypatch.context() as late:  # the role arrives in the same moment as the project goes away
        late.setattr(Store, "place", lambda self, _project: self.folder)
        root.post("/api/projects/old/people", json={"person": "ann", "role": "admin"}).raise_for_status()
    root.post("/api/projects", json={"name": "Old"}).raise_for_status()
    assert root.get("/api/projects/old").status_code == 200
    assert ann.get("/api/projects/old").status_code == 404


def test_people_who_only_look_see_no_words_of_git(shared: FastAPI, provider: Provider, canopy: Canopy) -> None:
    source = canopy.store.sources("shop")[0]
    source.state, source.note = "failed", "fatal: /data/work/read-x is broken"
    canopy.store.save_source("shop", source)
    root, ann = enter(shared, provider, "root"), enter(shared, provider, "ann")
    root.post("/api/projects/shop/people", json={"person": "ann", "role": "look"})
    assert "/data/work" not in ann.get("/api/projects/shop").text
    assert "/data/work" in root.get("/api/projects/shop").text


def test_the_page_about_the_routes_is_closed(shared: FastAPI) -> None:
    client = TestClient(shared, base_url=URL)
    for page in ("/docs", "/redoc", "/openapi.json"):
        assert "/api/projects" not in client.get(page).text
        assert "swagger" not in client.get(page).text.lower()


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux has this door")
def test_other_programs_cannot_read_the_secrets_of_the_server() -> None:
    code = "import time; from canopy import access; access.close_memory(); print('up', flush=True); time.sleep(20)"
    server = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, env={**os.environ, "CANOPY_SECRET": "hidden"})
    try:
        assert server.stdout
        server.stdout.readline()
        with pytest.raises(PermissionError):
            Path(f"/proc/{server.pid}/environ").read_bytes()
    finally:
        server.kill()
        server.wait()
