"""Signing in through the company's login provider: OpenID Connect, with a code, PKCE, state and nonce.

Made for Entra and tested with Keycloak. The browser only ever gets a random session number, never a token of the provider.
"""

from __future__ import annotations

import hashlib
import html
import logging
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from authlib.integrations.base_client import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Request, Response  # noqa: TC002 - FastAPI reads the types while running
from fastapi.responses import HTMLResponse, RedirectResponse

from canopy.access import NotSignedInError

if TYPE_CHECKING:
    from canopy.access import People, Setup

_log = logging.getLogger("canopy")


def cookie_name(setup: Setup) -> str:
    """The prefix makes browsers insist on https and on this exact host."""
    return "__Host-canopy" if setup.secure else "canopy"


def cookie_secret(setup: Setup) -> str:
    return hashlib.sha256(b"canopy sign-in cookie" + setup.secret.encode()).hexdigest()


def safe_next(wanted: str) -> str:
    """Only a page of this Canopy, never another website."""
    parts = urlsplit(wanted)
    fine = (
        wanted.startswith("/")
        and not wanted.startswith(("//", "/\\", "/login", "/api"))
        and not parts.scheme
        and not parts.netloc
    )
    return wanted if fine and wanted.isprintable() and "\\" not in wanted else "/"


def _sorry(said: str, status: int) -> Response:
    """A plain page, because this answer is opened by the browser itself."""
    return HTMLResponse(
        "<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Canopy</title>"
        "<body style='font:17px/1.5 system-ui;max-width:34em;margin:15vh auto;padding:0 20px'><h1>You are not signed in</h1>"
        f"<p>{html.escape(said)}</p><p><a href='/login'>Try again</a></p>",
        status,
    )


def router(setup: Setup, people: People) -> APIRouter:
    out = APIRouter(include_in_schema=False)
    oauth = OAuth()
    oauth.register(
        "provider",
        client_id=setup.client,
        client_secret=setup.client_secret,
        server_metadata_url=f"{setup.issuer.rstrip('/')}/.well-known/openid-configuration",
        client_kwargs={"scope": "openid profile email", "code_challenge_method": "S256", "timeout": 20},
    )
    provider: Any = oauth.provider
    checks = {"iss": {"essential": True, "value": setup.issuer}, "aud": {"essential": True, "value": setup.client}}

    @out.get("/login")
    async def login(request: Request, next: str = "/") -> Response:
        request.session.clear()
        try:
            back: Response = await provider.authorize_redirect(request, f"{setup.url}/login/back")
        except Exception:  # noqa: BLE001 - logged in full, and people get a page instead of a crash
            _log.exception("The login provider could not be reached")
            return _sorry("The login provider could not be reached. The log of this Canopy says why.", 502)
        request.session["next"] = safe_next(next)
        return back

    @out.get("/login/back")
    async def back(request: Request) -> Response:
        onward = safe_next(str(request.session.get("next", "/")))
        try:
            token = await provider.authorize_access_token(request, claims_options=checks)
            claims = token.get("userinfo") or {}
            person = setup.person_id(claims)
        except (OAuthError, NotSignedInError) as err:
            _log.warning("Sign-in refused: %s", err)
            return _sorry(f"The login provider said no, or the sign-in took too long. {err}", 401)
        except Exception:  # noqa: BLE001 - logged in full, and people get a page instead of a crash
            _log.exception("Sign-in failed")
            return _sorry("The answer of the login provider could not be checked. The log of this Canopy says why.", 502)
        finally:
            request.session.clear()
        name, mail = str(claims.get("name") or ""), str(claims.get("email") or claims.get("preferred_username") or "")
        session = people.sign_in(person, name[:200] or mail[:200], mail[:200])
        answer = RedirectResponse(onward, 303)
        answer.set_cookie(
            cookie_name(setup), session, max_age=setup.hours * 3600, path="/", secure=setup.secure, httponly=True, samesite="lax"
        )
        return answer

    @out.post("/logout")
    def logout(request: Request) -> Response:
        people.sign_out(request.cookies.get(cookie_name(setup), ""))
        answer = RedirectResponse("/", 303)
        answer.delete_cookie(cookie_name(setup), path="/", secure=setup.secure, httponly=True, samesite="lax")
        return answer

    return out
