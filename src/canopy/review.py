"""What to know about an open change before reviewing it: its size, plain facts, and how far it would spread.

There is no risk level on purpose. Replayed on public history (bench/risk_replay.py), a ranking built from past fixes
and fixed rules did not find more bad changes than sorting by size. So size sorts the list and the rest is context.
"""

from __future__ import annotations

import re
from bisect import bisect_left
from dataclasses import dataclass, field
from fnmatch import fnmatch
from typing import TYPE_CHECKING

from canopy.bundle import is_test
from canopy.decide import HOTSPOTS
from canopy.git import counts_as_code

if TYPE_CHECKING:
    from collections.abc import Sequence

    from canopy.bundle import Change, Touched
    from canopy.decide import Work
    from canopy.graph import Graph

ACCESS = frozenset(
    [
        "auth",
        "authn",
        "authz",
        "authentication",
        "authorization",
        "login",
        "logout",
        "oauth",
        "oidc",
        "saml",
        "jwt",
        "session",
        "sessions",
        "permission",
        "permissions",
        "rbac",
        "acl",
        "security",
        "crypto",
        "password",
        "secret",
        "secrets",
    ]
)
ENOUGH = 20  # past changes needed before "bigger than usual" means anything


@dataclass
class Look:
    """One open change with what a reviewer should know."""

    id: str
    title: str
    kind: str
    repo: str
    url: str
    updated: int
    files: int
    lines: int
    places: int = 0  # how much code outside the change uses what it touches
    facts: list[str] = field(default_factory=list)
    spread: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _count(number: int, one: str) -> str:
    return f"{number} {one}{'' if number == 1 else 's'}"


def _names(items: Sequence[str], limit: int = 3) -> str:
    items = list(dict.fromkeys(items))
    if len(items) > limit:
        return f"{', '.join(items[:limit])} and {len(items) - limit} more"
    return " and ".join(filter(None, [", ".join(items[:-1]), *items[-1:]]))


def _file(path: str) -> str:
    return path.rsplit("/", 1)[-1]


def _words(path: str) -> set[str]:
    return {w.lower() for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", path)}


def size_fact(lines: int, past: Sequence[int]) -> list[str]:
    """`past` is the sorted size of earlier commits in the same repo."""
    if len(past) < ENOUGH:
        return []
    share = bisect_left(past, lines) / len(past)
    return [f"Bigger than {int(share * 100)}% of past commits here"] if share >= 0.75 and lines >= 20 else []


def trouble_fact(files: Sequence[Touched], history: dict[str, tuple[int, int]]) -> list[str]:
    fixed = sorted(((history.get(f.path, (0, 0))[1], _file(f.path)) for f in files if not is_test(f.path)), reverse=True)
    worst = [f"{name} {n} times" for n, name in fixed if n >= 3][:2]
    return [f"Fixed before in the last two years: {' and '.join(worst)}"] if worst else []


def rule_facts(files: Sequence[Touched], hotspots: Sequence[str]) -> list[str]:
    code = [f for f in files if not is_test(f.path)]
    out = []
    access = [_file(f.path) for f in code if counts_as_code(f.path) and _words(f.path) & ACCESS]
    if access:
        out.append(f"Touches login or permission code: {_names(access)}")
    ordered = [_file(f.path) for f in code if any(fnmatch(f"/{f.path}", pattern) for pattern in hotspots)]
    if ordered:
        out.append(f"Touches files where order matters: {_names(ordered)}")
    gone = [_file(f.path) for f in files if is_test(f.path) and f.status == "gone"]
    if gone:
        out.append(f"Deletes tests: {_names(gone)}")
    return out


def _spread(graph: Graph, repo: int, work: Work, look: Look) -> None:
    code = {s for s in work.roots if not graph.is_test(s)}
    hits = graph.impact(code)
    places = [h.symbol for h in hits if not graph.is_test(h.symbol)]
    look.places = len(places)
    called: dict[str, set[str]] = {}
    for link in graph.links:
        if (
            link.repo != repo
            and graph.routes[link.route].handler in code
            and not (link.caller >= 0 and graph.is_test(link.caller))
        ):
            called.setdefault(graph.route(link.route)["label"], set()).add(graph.bundles[link.repo].repo)
    look.spread += [
        f"Changes the code behind {label}, which {_names(sorted(users))} calls" for label, users in list(called.items())[:3]
    ]
    if len(called) > 3:
        look.spread.append(f"{len(called) - 3} more routes that other repos call")
    named = set().union(*called.values()) if called else set()
    others = sorted({graph.bundles[graph.repo(s)].repo for s in places if graph.repo(s) != repo} - named)
    if others:
        look.spread.append(f"Reaches into {_names(others)}")
    if places:
        files = len({graph.symbols[s].file for s in places})
        look.spread.append(f"Can reach {_count(len(places), 'place')} in {_count(files, 'file')}")
    if code and not any(graph.is_test(h.symbol) for h in hits):
        look.notes.append("The map sees no test that reaches the changed code.")


def look_at(graph: Graph, repo: int, change: Change, work: Work, hotspots: Sequence[str] = HOTSPOTS) -> Look:
    bundle = graph.bundles[repo]
    lines = sum(f.added + f.removed for f in change.files if counts_as_code(f.path))
    look = Look(change.id, change.title, change.kind, bundle.repo, change.url, change.updated, len(change.files), lines)
    look.facts += size_fact(lines, bundle.sizes) + trouble_fact(change.files, bundle.history) + rule_facts(change.files, hotspots)
    _spread(graph, repo, work, look)
    if work.unknown:
        look.notes.append(f"{_count(len(work.unknown), 'new file')} not in the map yet.")
    return look
