"""HTTP and the page.

On your own machine it only answers requests addressed to that machine, and there is no login.
A shared Canopy has a setup: then everybody signs in, and every route asks for a role.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, nullcontext
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field, SecretStr
from starlette.exceptions import HTTPException
from starlette.types import Scope

from canopy import __version__, codegraph, decide, shapes
from canopy.access import NotAllowedError, NotSignedInError, People, Person, Setup
from canopy.service import Canopy
from canopy.store import Source, Store

if TYPE_CHECKING:
    from mcp.server import MCPServer
    from mcp.server.mcpserver import Context

WEB = Path(__file__).parent / "web"
_OPEN = TransportSecuritySettings(enable_dns_rebinding_protection=False)  # the guard below checks the name already
_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "object-src 'none'; base-uri 'none'; frame-ancestors 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class Named(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class Address(BaseModel):
    address: str = Field(min_length=1, max_length=2000)


class NewLogin(BaseModel):
    address: str = Field(min_length=1, max_length=500)
    token: SecretStr = Field(min_length=1, max_length=4000)
    user: str = Field(default="", max_length=200)
    ca: str = Field(default="", max_length=1000)


class Plans(BaseModel):
    """Work to compare: named plans with their targets, and the ids of open changes."""

    plans: dict[str, list[str]] = Field(default_factory=dict)
    changes: list[str] = Field(default_factory=list)


class Options(BaseModel):
    hotspots: list[str] | None = Field(default=None, max_length=200)


class Role(BaseModel):
    person: str = Field(min_length=1, max_length=300)
    role: str = Field(default="", max_length=20)


class NewModel(BaseModel):
    address: str = Field(min_length=1, max_length=500)
    name: str = Field(default="", max_length=200)
    key: SecretStr = Field(default=SecretStr(""), max_length=4000)
    ca: str = Field(default="", max_length=500)


class Allowed(BaseModel):
    on: bool


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class Admin(BaseModel):
    person: str = Field(min_length=1, max_length=300)
    admin: bool


class Done(BaseModel):
    ok: bool = True


class Page(StaticFiles):
    """The built page. Its own addresses, such as /p/shop/changes, all load the same file."""

    async def check_config(self) -> None:
        """A missing folder is answered below, in words, instead of with a crash on the first request."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        if not (WEB / "index.html").is_file():
            return PlainTextResponse("The page is not built yet. Run scripts/build.sh, or install the released package.", 404)
        try:
            return await super().get_response(path, scope)
        except HTTPException as err:
            # Windows hands the path over with backslashes.
            if err.status_code != 404 or path.replace("\\", "/").startswith(("api/", "assets/")):
                raise
            return await super().get_response("index.html", scope)


class Readers:
    """Reads repos in the background, two at a time."""

    def __init__(self, canopy: Canopy) -> None:
        self.canopy = canopy
        self.pool = ThreadPoolExecutor(2, "reader")

    def start(self, project: str, source: Source) -> None:
        source.state, source.note = "waiting", ""
        self.canopy.store.save_source(project, source)
        self.pool.submit(self.canopy.read, project, source.key)

    def resume(self) -> None:
        """Pick up what was still being read when the last run was closed."""
        for project in self.canopy.store.projects():
            for source in self.canopy.store.sources(project):
                if source.state in ("waiting", "reading"):
                    self.start(project, source)


class Gate:
    """Asks who is there and what they may do. Without a setup, whoever sits at this machine may do everything."""

    def __init__(self, setup: Setup | None, people: People | None) -> None:
        self.setup, self.people = setup, people
        self.cookie = ("__Host-canopy" if setup.secure else "canopy") if setup else ""

    def who(self, request: Request) -> Person:
        if self.people is None:
            return Person("", "", admin=True)
        return self.people.by_session(request.cookies.get(self.cookie, ""))

    def crowd(self) -> People:
        if self.people is None:
            raise KeyError("This Canopy runs for one person only, so there are no people and keys. See: canopy serve --shared")
        return self.people

    def project(self, role: str) -> Any:  # noqa: ANN401 - FastAPI types it like this
        def check(request: Request, project: str) -> None:
            person = self.who(request)
            if not person.may(project, "look"):
                raise KeyError(f"There is no project called {project}.")
            if not person.may(project, role):
                raise NotAllowedError(f"This needs the role {role} in this project. An admin of the project can give it to you.")

        return Depends(check)

    def admin(self) -> Any:  # noqa: ANN401
        def check(request: Request) -> None:
            if not self.who(request).admin:
                raise NotAllowedError("Only an admin of this Canopy may do that.")

        return Depends(check)

    def by_key(self, headers: Mapping[str, str]) -> Person:
        """For coding agents: a personal key instead of a session."""
        kind, _, secret = headers.get("authorization", "").partition(" ")
        if self.people is None or kind.lower() != "bearer":
            raise NotSignedInError("Send a Canopy key: Authorization: Bearer canopy_...")
        return self.people.by_key(secret.strip())


def create_app(folder: Path, setup: Setup | None = None) -> FastAPI:
    canopy = Canopy(Store(folder), setup)
    readers = Readers(canopy)
    people = People(folder, setup.admins, setup.hours) if setup else None
    gate = Gate(setup, people)
    agents = _agents(canopy, gate) if setup else None

    @asynccontextmanager
    async def life(_: FastAPI) -> AsyncIterator[None]:
        readers.resume()
        async with agents.session_manager.run() if agents else nullcontext():
            yield
        readers.pool.shutdown(wait=False, cancel_futures=True)

    paths: dict[str, Any] = {"docs_url": None, "redoc_url": None, "openapi_url": None} if setup else {}
    app = FastAPI(title="Canopy", version=__version__, lifespan=life, **paths)
    if setup and people:
        # These need libraries that only a shared Canopy installs.
        from starlette.middleware.sessions import SessionMiddleware  # noqa: PLC0415

        from canopy import signin  # noqa: PLC0415

        app.add_middleware(
            SessionMiddleware,
            secret_key=signin.cookie_secret(setup),
            session_cookie="canopy_signin",
            max_age=600,
            https_only=setup.secure,
        )
        app.include_router(signin.router(setup, people))
    app.middleware("http")(_guard(setup, gate))
    app.add_exception_handler(RequestValidationError, _unreadable)
    app.add_exception_handler(NotSignedInError, _nobody)
    app.add_exception_handler(NotAllowedError, _refused)
    app.add_exception_handler(KeyError, _missing)
    app.add_exception_handler(ValueError, _wrong)

    @app.get("/api/health")
    def health() -> shapes.Health:
        return {
            "status": "ok",
            "version": __version__,
            "parser": bool(codegraph.find(folder)),
            "folder": "" if setup else str(folder),
        }

    app.include_router(_people(canopy, gate))
    app.include_router(_keys(gate))
    app.include_router(_hosts(canopy, gate))
    app.include_router(_model(canopy, gate))
    app.include_router(_projects(canopy, gate))
    app.include_router(_repos(canopy, readers, gate))
    app.include_router(_answers(canopy, gate))
    if agents:
        app.router.routes.extend(
            agents.streamable_http_app(json_response=True, stateless_http=True, transport_security=_OPEN).routes
        )
    app.mount("/", Page(directory=WEB, html=True, check_dir=False), name="web")
    return app


def _agents(canopy: Canopy, gate: Gate) -> MCPServer:
    from canopy import agents  # noqa: PLC0415 - slow to load, and only a shared Canopy answers agents over HTTP

    def mine(ctx: Context) -> dict[str, str]:
        person = gate.by_key(ctx.headers or {})
        return {k: n for k, n in canopy.store.projects().items() if person.may(k, "look")}

    return agents.create(canopy, mine=mine)


def _guard(setup: Setup | None, gate: Gate) -> Callable[[Request, Callable[[Request], Awaitable[Response]]], Awaitable[Response]]:
    allowed = {"127.0.0.1", "localhost", "::1", *filter(None, os.environ.get("CANOPY_HOSTS", "").split(","))}
    if setup:
        allowed = {urlsplit(setup.url).hostname or ""}

    async def guard(request: Request, forward: Callable[[Request], Awaitable[Response]]) -> Response:
        """Other websites open in the same browser must not be able to use this server."""
        host = request.headers.get("host", "")
        name = urlsplit(f"//{host}").hostname or ""
        origin = request.headers.get("origin")
        if name not in allowed and not (setup and request.url.path == "/api/health"):  # a cluster asks by number
            return JSONResponse({"error": f"This server does not answer to the name {name}. Set CANOPY_HOSTS to allow it."}, 403)
        if request.method not in ("GET", "HEAD") and (
            request.headers.get("sec-fetch-site") == "cross-site"
            or (origin and (origin != setup.url if setup else urlsplit(origin).netloc != host))
        ):
            return JSONResponse({"error": "This request came from another website."}, 403)
        if setup and request.url.path == "/mcp":
            try:
                gate.by_key(request.headers)
            except NotSignedInError as err:
                return JSONResponse({"error": str(err)}, 401, {"WWW-Authenticate": "Bearer"})
        response = await forward(request)
        response.headers.update(_HEADERS)
        if setup and setup.secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        if not request.url.path.startswith("/assets/"):
            response.headers["Cache-Control"] = "no-store" if setup and request.url.path.startswith("/api/") else "no-cache"
        return response

    return guard


async def _missing(_: Request, err: Exception) -> Response:
    return JSONResponse({"error": str(err.args[0]) if err.args else "Not found"}, 404)


async def _unreadable(_: Request, err: Exception) -> Response:
    """Says which field is wrong, but never repeats what was sent: it could be a token."""
    rows = err.errors() if isinstance(err, RequestValidationError) else []
    said = "; ".join(f"{'.'.join(str(p) for p in row['loc'][1:])}: {row['msg']}" for row in rows)
    return JSONResponse({"error": said or "This request cannot be read."}, 422)


async def _nobody(_: Request, err: Exception) -> Response:
    return JSONResponse({"error": str(err)}, 401)


async def _refused(_: Request, err: Exception) -> Response:
    return JSONResponse({"error": str(err)}, 403)


async def _wrong(_: Request, err: Exception) -> Response:
    return JSONResponse({"error": str(err)}, 400)


def _people(canopy: Canopy, gate: Gate) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/me")
    def me(request: Request) -> shapes.Me:
        person = gate.who(request)
        return {
            "shared": gate.people is not None,
            "id": person.id,
            "name": person.name,
            "mail": person.mail,
            "admin": person.admin,
        }

    @router.get("/projects/{project}/people", dependencies=[gate.project("admin")])
    def members(project: str) -> list[shapes.Member]:
        return [
            {
                "id": p.id,
                "name": p.name,
                "mail": p.mail,
                "admin": p.admin,
                "role": p.roles.get(project, ""),
                "seen": p.seen,
            }
            for p in gate.crowd().all()
        ]

    @router.post("/projects/{project}/people", dependencies=[gate.project("admin")])
    def give(project: str, body: Role) -> Done:
        canopy.store.place(project)
        gate.crowd().set_role(body.person, project, body.role)
        return Done()

    @router.post("/people/admin", dependencies=[gate.admin()])
    def set_admin(body: Admin) -> Done:
        gate.crowd().set_admin(body.person, body.admin)
        return Done()

    @router.delete("/people", dependencies=[gate.admin()])
    def remove(person: str) -> Done:
        gate.crowd().remove(person)
        return Done()

    return router


def _keys(gate: Gate) -> APIRouter:
    router = APIRouter(prefix="/api/keys", dependencies=[Depends(gate.who)])

    @router.get("")
    def keys(request: Request) -> list[shapes.KeyRow]:
        return [{"id": k.id, "name": k.name, "until": k.until} for k in gate.crowd().keys(gate.who(request).id)]

    @router.post("")
    def add_key(request: Request, body: Named) -> shapes.NewKey:
        key, secret = gate.crowd().add_key(gate.who(request).id, body.name)
        return {"key": {"id": key.id, "name": key.name, "until": key.until}, "secret": secret}

    @router.delete("/{key}")
    def remove_key(request: Request, key: str) -> Done:
        gate.crowd().remove_key(gate.who(request).id, key)
        return Done()

    return router


def _hosts(canopy: Canopy, gate: Gate) -> APIRouter:
    router = APIRouter(prefix="/api/projects/{project}/hosts", dependencies=[gate.project("admin")])

    @router.get("")
    def logins(project: str) -> list[shapes.HostRow]:
        return canopy.logins(project)

    @router.post("")
    def login(project: str, body: NewLogin) -> shapes.Login:
        return canopy.login(body.address, body.token.get_secret_value(), body.user, body.ca, project)

    @router.delete("")
    def logout(project: str, address: str) -> Done:
        canopy.logout(address, project)
        return Done()

    return router


def _model(canopy: Canopy, gate: Gate) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/model", dependencies=[Depends(gate.who)])
    def show(request: Request) -> shapes.ModelRow:
        found = canopy.model()
        return found if gate.who(request).admin else {**found, "address": ""}  # names of company servers are not for everybody

    @router.post("/model", dependencies=[gate.admin()])
    def connect(body: NewModel) -> shapes.ModelRow:
        return canopy.set_model(body.address, body.name, body.key.get_secret_value(), body.ca)

    @router.delete("/model", dependencies=[gate.admin()])
    def disconnect() -> Done:
        canopy.drop_model()
        return Done()

    @router.post("/projects/{project}/model", dependencies=[gate.project("admin")])
    def allow(project: str, body: Allowed) -> Done:
        canopy.allow_model(project, body.on)
        return Done()

    @router.post("/projects/{project}/explain", dependencies=[gate.project("look")])
    def explain(project: str, body: Question) -> shapes.Told:
        return canopy.explain(project, body.question)

    return router


def _projects(canopy: Canopy, gate: Gate) -> APIRouter:
    router, store = APIRouter(prefix="/api/projects"), canopy.store

    @router.get("")
    def projects(request: Request) -> list[shapes.ProjectRow]:
        person = gate.who(request)
        return [
            {"key": k, "name": n, "repos": len(store.sources(k))} for k, n in store.projects().items() if person.may(k, "look")
        ]

    @router.post("", dependencies=[gate.admin()])
    def add_project(body: Named) -> shapes.ProjectRow:
        before = store.projects()
        key = store.add_project(body.name)
        if gate.people and key not in before:
            gate.people.forget_project(key)  # nobody inherits a role from an older project of that name
        return {"key": key, "name": store.projects()[key], "repos": len(store.sources(key))}

    @router.delete("/{project}", dependencies=[gate.project("admin")])
    def remove_project(project: str) -> Done:
        store.remove_project(project)
        if gate.people:
            gate.people.forget_project(project)
        return Done()

    @router.get("/{project}", dependencies=[gate.project("look")])
    def show_project(project: str, request: Request) -> shapes.Project:
        person = gate.who(request)
        role = "admin" if person.admin else person.roles.get(project, "")
        sources = store.sources(project)
        if role == "look":
            for source in sources:  # words of git and the parser are for people who can do something about them
                source.note = "Could not be read. People who manage this project see why." if source.state == "failed" else ""
        return {
            "key": project,
            "version": canopy.version(project),
            "name": store.projects().get(project, project),
            "sources": sources,
            "role": role,
            "model": found.name if (found := canopy.model_for(project)) else "",
            "hotspots": canopy.hotspots(project),
        }

    @router.patch("/{project}", dependencies=[gate.project("manage")])
    def set_options(project: str, body: Options, request: Request) -> shapes.Project:
        wanted = decide.HOTSPOTS if body.hotspots is None else [x.strip() for x in body.hotspots if x.strip()]
        store.set_options(project, hotspots=wanted)
        return show_project(project, request)

    return router


def _repos(canopy: Canopy, readers: Readers, gate: Gate) -> APIRouter:
    router = APIRouter(prefix="/api/projects/{project}", dependencies=[gate.project("manage")])
    store = canopy.store

    @router.post("/repos")
    def add_repo(project: str, body: Address) -> list[Source]:
        added = canopy.add(project, body.address)
        for source in added:
            if source.state not in ("reading", "ready"):
                readers.start(project, source)
        return added

    @router.post("/read")
    def read_all(project: str) -> Done:
        for source in store.sources(project):
            if source.state in ("ready", "failed"):
                readers.start(project, source)
        return Done()

    @router.post("/repos/{key}/read")
    def read_one(project: str, key: str) -> Done:
        source = store.source(project, key)
        if source.state in ("ready", "failed"):
            readers.start(project, source)
        return Done()

    @router.delete("/repos/{key}")
    def remove_repo(project: str, key: str) -> Done:
        store.remove_source(project, key)
        return Done()

    return router


def _answers(canopy: Canopy, gate: Gate) -> APIRouter:
    router = APIRouter(prefix="/api/projects/{project}", dependencies=[gate.project("look")])

    @router.get("/map")
    def show_map(project: str) -> shapes.MapData:
        return canopy.map(project)

    @router.get("/files/{number}")
    def show_file(project: str, number: int) -> shapes.FileInfo:
        return canopy.file(project, number)

    @router.get("/search")
    def search(project: str, q: str) -> list[shapes.Suggestion]:
        return canopy.search(project, q)

    @router.get("/ask")
    def ask(project: str, q: str) -> shapes.Answer:
        return canopy.ask(project, q)

    @router.get("/changes")
    def changes(project: str) -> shapes.ChangeList:
        return canopy.changes(project)

    @router.post("/parallel")
    def parallel(project: str, body: Plans) -> shapes.Parallel:
        return canopy.parallel(project, body.plans, body.changes)

    return router
