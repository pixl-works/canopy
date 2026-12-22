"""Who may see and do what on a shared Canopy.

The login provider says who somebody is. Roles are given here, per project, by the admins of Canopy or of that project.
Without a role a project does not exist for that person. On your own machine none of this is used.
"""

from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import os
import re
import secrets
import sys
import threading
import time
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from canopy import model as models
from canopy.hosts import plain

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

ROLES = ("look", "manage", "admin")  # each one may also do what the ones before it may
KEY_DAYS = 90
_KEYS_EACH = 20


class NotSignedInError(Exception):
    """Nobody is signed in, or the session or key has ended."""


class NotAllowedError(Exception):
    """Signed in, but this needs another role."""


@dataclass(frozen=True)
class Setup:
    """How a shared Canopy is set up. Comes from the environment only, so nobody can change it through the page."""

    url: str
    issuer: str
    client: str
    client_secret: str = field(repr=False)
    secret: str = field(repr=False)
    admins: frozenset[str] = frozenset()
    git_hosts: tuple[str, ...] = ()
    hours: int = 10
    model: models.Model | None = None

    @property
    def secure(self) -> bool:
        return self.url.startswith("https://")

    def person_id(self, claims: Mapping[str, Any]) -> str:
        """Entra gives `sub` per app and `oid` per person. Never the mail address: that can change hands."""
        entra = (urlsplit(self.issuer).hostname or "").startswith("login.microsoftonline.")
        found = claims.get("oid") if entra else claims.get("sub")
        if not isinstance(found, str) or not found:
            raise NotSignedInError("The login provider did not say who you are.")
        return found


def setup(env: Mapping[str, str] = os.environ) -> Setup:
    """Read the settings, and name everything that is missing at once."""
    names = ("CANOPY_URL", "CANOPY_LOGIN_ISSUER", "CANOPY_LOGIN_CLIENT_ID", "CANOPY_LOGIN_CLIENT_SECRET", "CANOPY_SECRET")
    got = {name: env.get(name, "").strip() for name in names}
    wrong = [f"{name} is not set." for name, value in got.items() if not value]
    url, issuer = got["CANOPY_URL"].rstrip("/"), got["CANOPY_LOGIN_ISSUER"]
    for name, value in (("CANOPY_URL", url), ("CANOPY_LOGIN_ISSUER", issuer)):
        parts = urlsplit(value)
        if value and parts.scheme != "https" and parts.hostname not in ("localhost", "127.0.0.1"):
            wrong.append(f"{name} has to start with https://.")
    if urlsplit(url).path:
        wrong.append("CANOPY_URL has to be a name of its own, without a path behind it.")
    if re.search(r"/(common|organizations|consumers)(/|$)", issuer):
        wrong.append("CANOPY_LOGIN_ISSUER has to name your own tenant. Otherwise people of any company could sign in.")
    if got["CANOPY_SECRET"] and len(got["CANOPY_SECRET"]) < 32:
        wrong.append("CANOPY_SECRET is too short. Make one with: openssl rand -hex 32")
    try:
        found = models.from_env(env)
    except ValueError as err:
        wrong.append(f"CANOPY_MODEL_URL and CANOPY_MODEL_NAME: {err}")
    hours = env.get("CANOPY_SESSION_HOURS", "").strip() or "10"
    if not hours.isascii() or not hours.isdigit() or not 1 <= int(hours) <= 720:
        wrong.append("CANOPY_SESSION_HOURS has to be a whole number from 1 to 720.")
    if wrong:
        raise ValueError("A shared Canopy needs its settings from the environment.\n" + "\n".join(wrong))
    return Setup(
        url=url,
        issuer=issuer,
        client=got["CANOPY_LOGIN_CLIENT_ID"],
        client_secret=got["CANOPY_LOGIN_CLIENT_SECRET"],
        secret=got["CANOPY_SECRET"],
        admins=frozenset(_list(env.get("CANOPY_ADMINS", ""))),
        git_hosts=tuple(_host(a) for a in _list(env.get("CANOPY_GIT_HOSTS", ""))),
        hours=int(hours),
        model=found,
    )


def _host(text: str) -> str:
    """People write bitbucket.example.com and mean https. git@bitbucket.example.com stays what it is."""
    return plain(text if "://" in text or "@" in text else f"https://{text}").rstrip("/")


def close_memory() -> None:
    """Programs of the same user can read the environment of this process, and with it every secret. On Linux, stop that."""
    if sys.platform == "linux":
        ctypes.CDLL(None).prctl(4, 0, 0, 0, 0)  # PR_SET_DUMPABLE


def _list(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]


@dataclass
class Person:
    id: str
    name: str
    mail: str = ""
    admin: bool = False  # of the whole Canopy
    roles: dict[str, str] = field(default_factory=dict)  # project -> role
    seen: str = ""

    def may(self, project: str, role: str) -> bool:
        own = self.roles.get(project)
        return self.admin or (own in ROLES and ROLES.index(own) >= ROLES.index(role))


@dataclass
class Key:
    """A key for a coding agent. Only its fingerprint is kept. It may look and ask, never more."""

    id: str
    person: str
    name: str
    mark: str
    until: float


def _mark(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


class People:
    """People, their roles, their agent keys, and who is signed in right now."""

    def __init__(self, folder: Path, admins: frozenset[str] = frozenset(), hours: int = 10) -> None:
        self.path = folder / "people.json"
        self.admins = admins
        self.hours = hours
        self._lock = threading.RLock()
        self._sessions: dict[str, tuple[str, float]] = {}
        body = json.loads(self.path.read_text("utf-8")) if self.path.is_file() else {}
        self._people = {row["id"]: Person(**row) for row in body.get("people", [])}
        self._keys = {row["id"]: Key(**row) for row in body.get("keys", [])}

    def _save(self) -> None:
        from canopy.store import write_private  # noqa: PLC0415 - the store does not need to know about people

        body = {"people": [asdict(p) for p in self._people.values()], "keys": [asdict(k) for k in self._keys.values()]}
        write_private(self.path, json.dumps(body, indent=2, ensure_ascii=False).encode())

    def _now(self, person: Person) -> Person:
        """A copy, with what the setup says about admins. Callers never hold the kept one."""
        return replace(person, admin=person.admin or person.id in self.admins, roles=dict(person.roles))

    # ---- signing in ----

    def sign_in(self, person: str, name: str, mail: str) -> str:
        """Remember the person and return a new session. Somebody new has no role anywhere."""
        with self._lock:
            known = self._people.get(person) or Person(person, name)
            known.name, known.mail, known.seen = (
                name or known.name or person,
                mail,
                datetime.now(UTC).isoformat(timespec="seconds"),
            )
            self._people[person] = known
            self._save()
            now = time.time()
            self._sessions = {k: v for k, v in self._sessions.items() if v[1] > now}
            session = secrets.token_urlsafe(32)
            self._sessions[_mark(session)] = (person, now + self.hours * 3600)
            return session

    def sign_out(self, session: str) -> None:
        with self._lock:
            self._sessions.pop(_mark(session), None)

    def by_session(self, session: str) -> Person:
        with self._lock:
            person, until = self._sessions.get(_mark(session), ("", 0.0))
            if until < time.time() or person not in self._people:
                raise NotSignedInError("Sign in first.")
            return self._now(self._people[person])

    # ---- roles ----

    def all(self) -> list[Person]:
        with self._lock:
            return sorted((self._now(p) for p in self._people.values()), key=lambda p: (p.name.lower(), p.id))

    def _get(self, person: str) -> Person:
        if person not in self._people:
            raise KeyError("Nobody with this id has signed in yet.")
        return self._people[person]

    def set_role(self, person: str, project: str, role: str) -> None:
        """An empty role takes the project away from that person."""
        if role and role not in ROLES:
            raise ValueError(f"There is no role called {role}. Known: {', '.join(ROLES)}.")
        with self._lock:
            known = self._get(person)
            known.roles.pop(project, None)
            if role:
                known.roles[project] = role
            self._save()

    def set_admin(self, person: str, admin: bool) -> None:
        with self._lock:
            known = self._get(person)
            if not admin and person in self.admins:
                raise ValueError(f"{known.name} is an admin through CANOPY_ADMINS. Change it there.")
            known.admin = admin
            self._save()

    def remove(self, person: str) -> None:
        """Ends every session and key too. Signing in again starts without any role."""
        with self._lock:
            self._get(person)
            del self._people[person]
            self._keys = {k: v for k, v in self._keys.items() if v.person != person}
            self._sessions = {k: v for k, v in self._sessions.items() if v[0] != person}
            self._save()

    def forget_project(self, project: str) -> None:
        """A new project with an old name must not inherit the people of the old one."""
        with self._lock:
            for person in self._people.values():
                person.roles.pop(project, None)
            self._save()

    # ---- keys for agents ----

    def add_key(self, person: str, name: str) -> tuple[Key, str]:
        """The key and its secret. The secret is shown this once."""
        with self._lock:
            self._get(person)
            self._keys = {k: v for k, v in self._keys.items() if v.until > time.time()}
            if sum(k.person == person for k in self._keys.values()) >= _KEYS_EACH:
                raise ValueError(f"{_KEYS_EACH} keys are the limit. Delete one you no longer use.")
            secret = "canopy_" + secrets.token_urlsafe(32)
            key = Key(secrets.token_hex(6), person, name.strip() or "Agent", _mark(secret), time.time() + KEY_DAYS * 86400)
            self._keys[key.id] = key
            self._save()
            return key, secret

    def keys(self, person: str) -> list[Key]:
        with self._lock:
            return [k for k in self._keys.values() if k.person == person and k.until > time.time()]

    def remove_key(self, person: str, key: str) -> None:
        with self._lock:
            if key not in self._keys or self._keys[key].person != person:
                raise KeyError("There is no such key.")
            del self._keys[key]
            self._save()

    def by_key(self, secret: str) -> Person:
        """The person behind an agent key, but only with the right to look."""
        mark = _mark(secret)
        with self._lock:
            key = next((k for k in self._keys.values() if secrets.compare_digest(k.mark, mark)), None)
            if not key or key.until < time.time() or key.person not in self._people:
                raise NotSignedInError("This key is not valid, or it has ended. Make a new one in Canopy under Settings.")
            return self._now(self._people[key.person])


class Box:
    """Keeps git tokens unreadable on disk. The key comes from CANOPY_SECRET, which is never stored next to them."""

    def __init__(self, secret: str) -> None:
        from cryptography.fernet import Fernet  # noqa: PLC0415 - only a shared Canopy needs it

        raw = hashlib.scrypt(secret.encode(), salt=b"canopy git tokens", n=2**14, r=8, p=1, dklen=32)
        self._fernet = Fernet(base64.urlsafe_b64encode(raw))

    def close(self, text: str) -> str:
        return "box:" + self._fernet.encrypt(text.encode()).decode()

    def open(self, text: str) -> str:
        from cryptography.fernet import InvalidToken  # noqa: PLC0415

        try:
            return self._fernet.decrypt(text.removeprefix("box:").encode()).decode()
        except InvalidToken as err:
            raise ValueError(
                "A saved git token cannot be opened, because CANOPY_SECRET has changed. Save the token again."
            ) from err
