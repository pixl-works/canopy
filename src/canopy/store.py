"""Where Canopy keeps things: a folder per project, and in it a folder per repo. Plain files, no database."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from canopy.bundle import Bundle

_KEY = re.compile(r"^[a-z0-9][a-z0-9._-]{0,79}$")
_FILES = {"project.json", "hosts.json"}  # lie next to the repos of a project, so no repo can have these names


@dataclass
class Source:
    key: str
    name: str
    address: str
    state: str = "waiting"  # waiting | reading | ready | failed
    note: str = ""  # the current step, or the raw error
    read_at: str = ""


def home() -> Path:
    return Path(os.environ.get("CANOPY_HOME") or Path.home() / ".canopy")


def without_secrets(strict: bool = False) -> dict[str, str]:
    """The environment for git and the parser. They touch code of strangers, so they get none of Canopy's own settings.

    `strict` also drops everything that sounds like a secret. Git may need such a variable for its own login.
    """
    secret = re.compile(r"^CANOPY_" + (r"|TOKEN|SECRET|PASSW|CREDENTIAL|API_?KEY|PRIVATE" if strict else ""), re.IGNORECASE)
    return {name: value for name, value in os.environ.items() if not secret.search(name)}


def key_of(name: str) -> str:
    key = re.sub(r"[^a-z0-9._-]+", "-", name.strip().lower()).strip("-._")[:80]
    if not key:
        raise ValueError("Give it a name with at least one letter or number.")
    return key


def _read(path: Path) -> dict[str, Any]:
    body = json.loads(path.read_text("utf-8"))
    return body if isinstance(body, dict) else {}


def _write(path: Path, raw: bytes) -> None:
    """Write next to the target and swap, so a reader never sees half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=".new-")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(raw)
            file.flush()
            os.fsync(handle)  # otherwise a power cut right after the swap can leave an empty file
        Path(name).replace(path)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def write_private(path: Path, raw: bytes) -> None:
    """For files with secrets or people in them. A temporary file is only readable by its owner from the start."""
    _write(path, raw)


def _json(body: dict[str, Any]) -> bytes:
    return json.dumps(body, indent=2, ensure_ascii=False).encode()


class Store:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._lock = threading.RLock()  # people and readers change the same files at the same time

    # ---- projects ----

    def place(self, project: str) -> Path:
        path = self.folder / "projects" / project
        if not _KEY.match(project) or not (path / "project.json").is_file():
            raise KeyError(f"There is no project called {project}.")
        return path

    def projects(self) -> dict[str, str]:
        """key -> name"""
        found = sorted((self.folder / "projects").glob("*/project.json"))
        return {path.parent.name: str(_read(path).get("name") or path.parent.name) for path in found}

    def add_project(self, name: str) -> str:
        key = key_of(name)
        path = self.folder / "projects" / key / "project.json"
        if not path.exists():
            _write(path, _json({"name": name.strip()}))
        return key

    def remove_project(self, project: str) -> None:
        shutil.rmtree(self.place(project))

    def options(self, project: str) -> dict[str, Any]:
        return _read(self.place(project) / "project.json")

    def set_options(self, project: str, **changed: Any) -> dict[str, Any]:  # noqa: ANN401 - plain JSON values
        with self._lock:
            body = {**self.options(project), **changed}
            _write(self.place(project) / "project.json", _json(body))
        return body

    # ---- repos ----

    def sources(self, project: str) -> list[Source]:
        return [Source(**_read(path)) for path in sorted(self.place(project).glob("*/source.json"))]

    def source(self, project: str, key: str) -> Source:
        path = self.place(project) / key / "source.json"
        if not _KEY.match(key) or not path.is_file():
            raise KeyError(f"There is no repo called {key} in this project.")
        return Source(**_read(path))

    def add_source(self, project: str, name: str, address: str) -> Source:
        """The same address twice is the same repo. Another repo with the same name gets a number."""
        with self._lock:
            known = self.sources(project)
            same = next((s for s in known if s.address == address), None)
            if same:
                return same
            taken, wanted = {s.key for s in known} | _FILES, key_of(name)
            number = next(n for n in range(1, len(taken) + 2) if (wanted if n == 1 else f"{wanted}-{n}") not in taken)
            end = "" if number == 1 else f"-{number}"
            source = Source(wanted + end, name + end, address)
            _write(self.place(project) / source.key / "source.json", _json(asdict(source)))
        return source

    def save_source(self, project: str, source: Source) -> None:
        """Only for a repo that is still there. Otherwise one removed while it is read would come back."""
        with self._lock:
            self.source(project, source.key)
            _write(self.place(project) / source.key / "source.json", _json(asdict(source)))

    def remove_source(self, project: str, key: str) -> None:
        with self._lock:
            self.source(project, key)
            shutil.rmtree(self.place(project) / key)

    # ---- indexes ----

    def save_bundle(self, project: str, key: str, bundle: Bundle) -> None:
        with self._lock:
            self.source(project, key)
            _write(self.place(project) / key / "bundle.gz", bundle.dump())

    def commit(self, project: str, key: str) -> str:
        """The commit a repo was read at, or nothing."""
        place = self.place(project) / key / "bundle.gz"
        return Bundle.load(place.read_bytes()).commit if place.exists() else ""

    def bundles(self, project: str) -> list[Bundle]:
        return [Bundle.load(path.read_bytes()) for path in sorted(self.place(project).glob("*/bundle.gz"))]

    def stamp(self, project: str) -> tuple[tuple[str, int], ...]:
        """Changes whenever an index was added, replaced or removed. The page uses it to know when to load again."""
        found = sorted(self.place(project).glob("*/bundle.gz"))
        return tuple((path.parent.name, path.stat().st_mtime_ns) for path in found)
