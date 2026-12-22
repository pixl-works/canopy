"""HTTP and the page. Made to run on your own machine: it only answers requests addressed to this machine."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, SecretStr
from starlette.exceptions import HTTPException
from starlette.types import Scope

from canopy import __version__, codegraph, decide, shapes
from canopy.service import Canopy
from canopy.store import Source, Store

WEB = Path(__file__).parent / "web"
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


def create_app(folder: Path) -> FastAPI:
    canopy = Canopy(Store(folder))
    readers = Readers(canopy)

    @asynccontextmanager
    async def life(_: FastAPI) -> AsyncIterator[None]:
        readers.resume()
        yield
        readers.pool.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(title="Canopy", version=__version__, lifespan=life)
    app.middleware("http")(
        _guard({"127.0.0.1", "localhost", "::1", *filter(None, os.environ.get("CANOPY_HOSTS", "").split(","))})
    )
    app.add_exception_handler(KeyError, _missing)
    app.add_exception_handler(ValueError, _wrong)

    @app.get("/api/health")
    def health() -> shapes.Health:
        return {"status": "ok", "version": __version__, "parser": bool(codegraph.find(folder)), "folder": str(folder)}

    app.include_router(_hosts(canopy))
    app.include_router(_projects(canopy))
    app.include_router(_repos(canopy, readers))
    app.include_router(_answers(canopy))
    app.mount("/", Page(directory=WEB, html=True, check_dir=False), name="web")
    return app


def _guard(allowed: set[str]) -> Callable[[Request, Callable[[Request], Awaitable[Response]]], Awaitable[Response]]:
    async def guard(request: Request, forward: Callable[[Request], Awaitable[Response]]) -> Response:
        """Other websites open in the same browser must not be able to use this server."""
        host = request.headers.get("host", "")
        name = urlsplit(f"//{host}").hostname or ""
        origin = request.headers.get("origin")
        if name not in allowed:
            return JSONResponse({"error": f"This server does not answer to the name {name}. Set CANOPY_HOSTS to allow it."}, 403)
        if request.method not in ("GET", "HEAD") and origin and urlsplit(origin).netloc != host:
            return JSONResponse({"error": "This request came from another website."}, 403)
        response = await forward(request)
        response.headers.update(_HEADERS)
        if not request.url.path.startswith("/assets/"):
            response.headers["Cache-Control"] = "no-cache"
        return response

    return guard


async def _missing(_: Request, err: Exception) -> Response:
    return JSONResponse({"error": str(err.args[0]) if err.args else "Not found"}, 404)


async def _wrong(_: Request, err: Exception) -> Response:
    return JSONResponse({"error": str(err)}, 400)


def _hosts(canopy: Canopy) -> APIRouter:
    router = APIRouter(prefix="/api/hosts")

    @router.get("")
    def logins() -> list[shapes.HostRow]:
        return canopy.logins()

    @router.post("")
    def login(body: NewLogin) -> shapes.Login:
        return canopy.login(body.address, body.token.get_secret_value(), body.user, body.ca)

    @router.delete("")
    def logout(address: str) -> Done:
        canopy.logout(address)
        return Done()

    return router


def _projects(canopy: Canopy) -> APIRouter:
    router, store = APIRouter(prefix="/api/projects"), canopy.store

    @router.get("")
    def projects() -> list[shapes.ProjectRow]:
        return [{"key": k, "name": n, "repos": len(store.sources(k))} for k, n in store.projects().items()]

    @router.post("")
    def add_project(body: Named) -> shapes.ProjectRow:
        key = store.add_project(body.name)
        return {"key": key, "name": store.projects()[key], "repos": len(store.sources(key))}

    @router.delete("/{project}")
    def remove_project(project: str) -> Done:
        store.remove_project(project)
        return Done()

    @router.get("/{project}")
    def show_project(project: str) -> shapes.Project:
        return {
            "key": project,
            "version": canopy.version(project),
            "name": store.projects().get(project, project),
            "sources": store.sources(project),
            "hotspots": canopy.hotspots(project),
        }

    @router.patch("/{project}")
    def set_options(project: str, body: Options) -> shapes.Project:
        wanted = decide.HOTSPOTS if body.hotspots is None else [x.strip() for x in body.hotspots if x.strip()]
        store.set_options(project, hotspots=wanted)
        return show_project(project)

    return router


def _repos(canopy: Canopy, readers: Readers) -> APIRouter:
    router, store = APIRouter(prefix="/api/projects/{project}"), canopy.store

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


def _answers(canopy: Canopy) -> APIRouter:
    router = APIRouter(prefix="/api/projects/{project}")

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
