"""Logins for git hosts, and what to make of the addresses people copy from a browser.

A token reaches git through the environment of that one call. It is never part of an address, an argument or an error.
"""

from __future__ import annotations

import base64
import json
import os
import re
import ssl
import threading
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, replace
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, urlsplit

from canopy.store import write_private

if TYPE_CHECKING:
    from http.client import HTTPMessage
    from pathlib import Path
    from typing import IO

    from canopy.access import Box

LIMIT = 300  # repos taken from one project
_WRITING = threading.RLock()  # two people saving a login at once must not lose one
_FORBIDDEN = 403
_BITBUCKET = re.compile(
    r"^(?P<base>https?://[^/?#]+(?:/[^/?#]+)*?)/(?P<kind>projects|users)/(?P<owner>[^/?#]+)"
    r"(?:/repos/(?P<repo>[^/?#]+)(?:[/?#].*)?|(?:/repos)?/?(?:\?.*)?)$"
)
_GITHUB = re.compile(r"^(https://github\.com/[^/?#]+/[^/?#]+)/(?:tree|blob|pull|pulls|issues|commits?|actions|releases)\b.*$")


class HostError(ValueError):
    """The host said no, or could not be reached. Carries its own words."""

    def __init__(self, said: str, status: int = 0) -> None:
        super().__init__(said)
        self.status = status


@dataclass(frozen=True)
class Host:
    address: str  # https://bitbucket.example.com, with a path if the host lives below one
    token: str
    kind: str = "other"  # bitbucket | github | other
    user: str = ""  # only for hosts that want a name next to the token
    ca: str = ""  # a certificate file, for hosts with a company certificate

    def header(self) -> str:
        """Bitbucket takes project and repo tokens only as Bearer, GitHub takes tokens for git only as Basic."""
        user = self.user or ("x-access-token" if self.kind == "github" else "")
        if user:
            return "Basic " + base64.b64encode(f"{user}:{self.token}".encode()).decode()
        return f"Bearer {self.token}"

    def hide(self, text: str) -> str:
        """Take the token out of what a host or git said, in both forms it is sent in."""
        for secret in (self.token, self.header().partition(" ")[2]) if self.token else ():
            text = text.replace(secret, "(token)")
        return text

    def env(self) -> dict[str, str]:
        """Settings for one git call. Needs git 2.31 or newer. Keeps settings that already come in this way."""
        settings = [
            ("credential.helper", ""),  # only the login given here counts, not one this machine happens to have
            ("http.followRedirects", "false"),  # a redirect must not carry the token somewhere else
            (f"http.{self.address}/.followRedirects", "false"),  # also if the own git config allows it for this host
        ]
        if self.token:
            settings.append((f"http.{self.address}/.extraHeader", f"Authorization: {self.header()}"))
        if self.ca:
            settings.append((f"http.{self.address}/.sslCAInfo", self.ca))
        start = int(os.environ.get("GIT_CONFIG_COUNT") or 0)
        out = {"GIT_CONFIG_COUNT": str(start + len(settings))}
        for number, (key, value) in enumerate(settings, start):
            out[f"GIT_CONFIG_KEY_{number}"], out[f"GIT_CONFIG_VALUE_{number}"] = key, value
        return out


def plain(address: str) -> str:
    """Host names ignore case, and :443 says nothing new. Without this, two spellings of one host would differ."""
    parts = urlsplit(address) if "://" in address else None
    if not parts or not parts.hostname:
        return address
    name = parts.netloc.lower().removesuffix(":443" if parts.scheme.lower() == "https" else ":80")
    return address.replace(address[: address.index("://") + 3 + len(parts.netloc)], f"{parts.scheme.lower()}://{name}", 1)


def clean_host(address: str) -> str:
    """The part of an address that a login belongs to. Accepts a bare name, or any page of a Bitbucket."""
    text = address.strip().strip("\"'")
    text = plain(text if "://" in text else f"https://{text}")
    parts = urlsplit(text)
    if parts.scheme not in ("https", "http") or not parts.hostname or "@" in parts.netloc or re.search(r"\s", text):
        raise ValueError("Write the host like https://bitbucket.example.com, without a name or token in it.")
    found = _BITBUCKET.match(text)
    if found:
        return found["base"]
    path = re.split(r"/(?:scm|rest|dashboard|login|plugins|projects|users)(?:/|$)", parts.path)[0].rstrip("/")
    return f"{parts.scheme}://{parts.netloc}{path}"


class Hosts:
    """The saved logins: one file that only its owner may read."""

    def __init__(self, folder: Path, box: Box | None = None) -> None:
        self.path = folder / "hosts.json"
        self.box = box

    def all(self) -> list[Host]:
        if not self.path.is_file():
            return []
        body = json.loads(self.path.read_text("utf-8"))
        return [Host(**row) for row in body["hosts"]]

    def _keep(self, hosts: list[Host]) -> None:
        write_private(self.path, json.dumps({"hosts": [asdict(h) for h in hosts]}, indent=2).encode())

    def save(self, host: Host) -> None:
        if self.box:
            host = replace(host, token=self.box.close(host.token))
        with _WRITING:
            self._keep(sorted([*(h for h in self.all() if h.address != host.address), host], key=lambda h: h.address))

    def remove(self, address: str) -> None:
        with _WRITING:
            known = self.all()
            kept = [h for h in known if h.address != address]
            if len(kept) == len(known):
                raise KeyError(f"There is no login for {address}.")
            self._keep(kept)

    def of(self, address: str) -> Host | None:
        """The login for an address. The longest match wins, and only at a slash, so names that merely start alike differ."""
        fits = [h for h in self.all() if address == h.address or address.startswith(h.address + "/")]
        best = max(fits, key=lambda h: len(h.address), default=None)
        return replace(best, token=self.box.open(best.token)) if best and self.box else best


# ---- addresses ----


def clone_address(address: str) -> str:
    """Turn a page of Bitbucket or GitHub into the address git needs. Anything else stays as it is."""
    address = plain(address)
    found = None if address.endswith(".git") else _BITBUCKET.match(address)
    if found and found["repo"]:
        return _scm(found["base"], _owner(found), found["repo"])
    page = _GITHUB.match(address)
    return page[1] if page else address


def project_of(address: str) -> tuple[str, str] | None:
    """(host, owner) if this is the page of a whole Bitbucket project or person."""
    found = None if address.endswith(".git") else _BITBUCKET.match(address)
    return (found["base"], _owner(found)) if found and not found["repo"] else None


def _owner(found: re.Match[str]) -> str:
    return ("~" if found["kind"] == "users" else "") + found["owner"]


def _scm(base: str, owner: str, repo: str) -> str:
    return f"{base}/scm/{owner.lower()}/{repo}.git"


# ---- asking the host ----


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(  # noqa: PLR0913, PLR0917 - the signature of the standard library
        self, req: urllib.request.Request, fp: IO[bytes], code: int, msg: str, headers: HTTPMessage, newurl: str
    ) -> None:
        """Never follow, for the same reason as in Host.env."""


def _get(host: Host, path: str) -> Any:  # noqa: ANN401 - plain JSON
    request = urllib.request.Request(host.address + path, headers={"Accept": "application/json"})  # noqa: S310 - http(s) only
    if host.token:
        request.add_header("Authorization", host.header())
    try:
        trust = ssl.create_default_context(cafile=host.ca or None)
        opener = urllib.request.build_opener(Stay(), urllib.request.HTTPSHandler(context=trust))
        with opener.open(request, timeout=20) as answer:
            return json.loads(answer.read(20_000_000))
    except urllib.error.HTTPError as err:
        raise HostError(host.hide(f"{host.address} answered {err.code} {err.reason}"), err.code) from err
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise HostError(f"{host.address} could not be reached: {getattr(err, 'reason', None) or err}") from err
    except ValueError as err:
        raise HostError(f"{host.address} answered with a web page instead of data. It may want a login first.") from err


def recognise(host: Host) -> Host:
    """Find out what kind of host this is. Asks without the token, so a wrong address never gets to see it."""
    if urlsplit(host.address).hostname == "github.com":
        return replace(host, kind="github")
    for path, kind, field in (
        ("/rest/api/1.0/application-properties", "bitbucket", "displayName"),
        ("/api/v3/meta", "github", ""),
    ):
        try:
            body = _get(replace(host, token=""), path)
        except HostError:
            continue
        if isinstance(body, dict) and (not field or body.get(field) == "Bitbucket"):
            return replace(host, kind=kind)
    return host


def try_login(host: Host) -> tuple[bool, str]:
    """Use the token once. Returns whether that was possible and what to say, raises HostError when the host refuses it."""
    if host.kind == "bitbucket":
        try:
            _get(host, "/rest/api/1.0/projects?limit=1")
        except HostError as err:
            if err.status != _FORBIDDEN:
                raise
            return False, (
                "Saved, but not fully tested. Bitbucket knows this token, but it may not list projects. "
                "That is normal for a token of one repo or project. The first repo you add will show whether it works."
            )
        return True, "Bitbucket accepts this token."
    if host.kind == "github":
        base = "" if urlsplit(host.address).hostname != "github.com" else "https://api.github.com"
        _get(replace(host, address=base) if base else host, "/rate_limit" if base else "/api/v3/rate_limit")
        return True, "GitHub accepts this token."
    return False, "Saved, but not tested, because Canopy does not know this kind of host. The first repo you add will show it."


def repos_of(host: Host, owner: str) -> list[str]:
    """Clone addresses of all repos in a Bitbucket project, without archived ones."""
    out: list[str] = []
    start: int | None = 0
    while start is not None and len(out) < LIMIT:
        page = _get(host, f"/rest/api/1.0/projects/{quote(owner)}/repos?limit=100&start={start}")
        out += [_scm(host.address, owner, str(row["slug"])) for row in page.get("values", []) if not row.get("archived")]
        following = page.get("nextPageStart")
        start = following if not page.get("isLastPage", True) and isinstance(following, int) and following > start else None
    if len(out) > LIMIT or start is not None:
        raise HostError(f"It has more than {LIMIT} repos. Add the ones you need one by one.")
    return out


def explain(said: str, address: str, host: Host | None) -> str:
    """One sentence on what to do, then git's own words unchanged. A token never shows up in either."""
    where = "/".join(address.split("/")[:3])
    low, hint = said.lower(), ""
    if "could not read username" in low or "authentication failed" in low or "error: 401" in low:
        hint = (
            f"{host.address} did not accept the saved token. It may have expired. Enter a new one."
            if host and host.token
            else f"{where} wants a login. Add a token under Settings, or run: canopy login {where}"
        )
    elif "error: 403" in low:
        hint = f"{where} knows who you are, but this login may not read the repo."
    elif "certificate" in low and any(word in low for word in ("ssl", "verif", "schannel")):
        hint = f"{where} uses a certificate this machine does not trust. Name your company's certificate file with the login."
    elif "host key verification failed" in low:
        hint = "This machine has never talked to that host over SSH. Connect to it once by hand and check its key."
    elif "permission denied" in low and "publickey" in low:
        hint = "The host did not accept an SSH key of this machine. Add the key to your account there and to your SSH agent."
    text = f"{hint}\n{said}" if hint else said
    return host.hide(text) if host else text
