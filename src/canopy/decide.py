"""Which changes can run at the same time: one verdict per pair, with the reason and the path behind it."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from fnmatch import fnmatch
from itertools import combinations

from canopy.bundle import Change
from canopy.graph import Graph, Hit
from canopy.rows import Hop

STEPS = 3  # further away than this, nearly everything is connected to everything
HOTSPOTS = ["*/migrations/*", "*/alembic/versions/*", "*/db/migration/*", "*/db/changelog/*"]
_SOURCE = re.compile(r"\.(py|[cm]?[jt]sx?|java|kt|scala|go|rs|rb|php|cs|swift|c|h|cc|cpp|hpp|vue|svelte|dart|lua)$")


@dataclass
class Work:
    """A planned or running change, placed on the map."""

    id: str
    title: str
    kind: str = "plan"
    paths: set[tuple[int, str]] = field(default_factory=set)  # (repo, path)
    roots: set[int] = field(default_factory=set)
    unknown: list[str] = field(default_factory=list)  # code the map does not have
    reach: dict[int, Hit] = field(default_factory=dict)

    @property
    def blind(self) -> bool:
        """The map knows nothing about what this touches."""
        return bool(self.unknown) and not self.roots


@dataclass
class Verdict:
    a: str
    b: str
    verdict: str  # clash | linked | none | unknown
    why: str
    steps: int = 0
    first: str = ""  # which of the two the other one builds on
    trail: list[Hop] = field(default_factory=list)


def from_change(graph: Graph, repo: int, change: Change) -> Work:
    work = Work(change.id, change.title, change.kind)
    for touched in change.files:
        work.paths.add((repo, touched.path))
        file = graph.file_at.get((repo, touched.path))
        if file is None:
            if _SOURCE.search(touched.path):
                work.unknown.append(touched.path)
        elif touched.status == "gone":
            work.roots.update(graph.inside[file])
        else:
            for start, end in touched.ranges:
                work.roots.update(graph.at_lines(file, start, end))
    return _spread(graph, work)


def from_targets(graph: Graph, name: str, targets: Sequence[str]) -> Work:
    """A plan written as names: files, functions, routes, or lines of a file."""
    work = Work(name, ", ".join(targets))
    for text in targets:
        found = graph.resolve(text)
        if not found:
            work.unknown.append(text)
            continue
        work.roots.update(found.roots)
        work.paths.update((graph.repo_of[f], graph.files[f].path) for f in found.files)
    return _spread(graph, work)


def _spread(graph: Graph, work: Work) -> Work:
    code = {s for s in work.roots if not graph.is_test(s)}
    work.reach = {h.symbol: h for h in graph.impact(code, STEPS)}
    return work


def _names(items: Sequence[str], limit: int = 3) -> str:
    more = f" and {len(items) - limit} more" if len(items) > limit else ""
    return ", ".join(items[:limit]) + more


def compare(graph: Graph, a: Work, b: Work, hotspots: Sequence[str] = HOTSPOTS) -> Verdict:
    both = sorted(s for s in a.roots & b.roots if graph.symbols[s].kind != "file")
    if both:
        names = _names(list(dict.fromkeys(graph.symbols[s].name for s in both)))
        homes = _names(list(dict.fromkeys(graph.files[graph.symbols[s].file].path for s in both)), 1)
        return Verdict(a.id, b.id, "clash", f"Both change {names} in {homes}.")
    same = sorted(path for _, path in a.paths & b.paths)
    if same:
        return Verdict(a.id, b.id, "clash", f"Both change the same file{'s' if len(same) > 1 else ''}: {_names(same)}.")
    for pattern in hotspots:
        one, two = ({repo for repo, path in w.paths if fnmatch(f"/{path}", pattern)} for w in (a, b))
        if one & two:
            return Verdict(a.id, b.id, "clash", f"Both touch files where order matters ({pattern.strip('*/')}).")
    linked = _linked(graph, a, b)
    if linked:
        return linked
    blind = [w for w in (a, b) if w.blind]
    if blind:
        what = _names([p.rsplit("/", 1)[-1] for w in blind for p in w.unknown])
        return Verdict(a.id, b.id, "unknown", f"The map does not know {what} yet. Decide this one by hand.")
    fresh = len(a.unknown) + len(b.unknown)
    note = f" {fresh} new or unknown file{'s are' if fresh != 1 else ' is'} not in the map." if fresh else ""
    return Verdict(a.id, b.id, "none", f"The map sees no connection.{note}")


def _linked(graph: Graph, a: Work, b: Work) -> Verdict | None:
    ways = [
        (work.reach[s], work, other)
        for work, other in ((a, b), (b, a))
        for s in other.roots
        if s in work.reach and not graph.is_test(s)
    ]
    if not ways:
        return None
    hit, base, user = min(ways, key=lambda w: (w[0].steps, w[0].symbol))
    hits = [hit]
    while hits[-1].via in base.reach:
        hits.append(base.reach[hits[-1].via])
    end, start = graph.symbols[hits[-1].via].name, graph.symbols[hit.symbol].name
    route = next((graph.route(h.route)["label"] for h in hits if h.route >= 0), "")
    how = "directly" if hit.steps == 1 else f"in {hit.steps} steps"
    through = f" through {route}" if route else ""
    why = f"{start}, changed in {user.id}, uses {end}, changed in {base.id}, {how}{through}."
    trail: list[Hop] = [{**graph.about(h.symbol), "route": graph.route(h.route)["label"] if h.route >= 0 else ""} for h in hits]
    trail.append({**graph.about(hits[-1].via), "route": ""})
    return Verdict(a.id, b.id, "linked", why, hit.steps, base.id, trail)


def compare_all(graph: Graph, works: Sequence[Work], hotspots: Sequence[str] = HOTSPOTS) -> list[Verdict]:
    order = {"clash": 0, "linked": 1, "unknown": 2, "none": 3}
    found = [compare(graph, a, b, hotspots) for a, b in combinations(works, 2)]
    return sorted(found, key=lambda v: (order[v.verdict], v.steps))


def waves(works: Sequence[Work], verdicts: Sequence[Verdict]) -> list[list[str]]:
    """Groups with no known clash or link inside, each after what it builds on. A suggestion, not a promise.

    Work the map cannot place is left out: nobody should read "same group" as "checked".
    """
    names = [w.id for w in works if not w.blind]
    apart: dict[str, set[str]] = {name: set() for name in names}
    bases: dict[str, set[str]] = {name: set() for name in names}
    for v in verdicts:
        if v.verdict not in ("clash", "linked") or v.a not in apart or v.b not in apart:
            continue
        apart[v.a].add(v.b)
        apart[v.b].add(v.a)
        if v.first:
            bases[v.b if v.first == v.a else v.a].add(v.first)
    out: list[list[str]] = []
    at: dict[str, int] = {}
    while len(at) < len(names):
        left = [name for name in names if name not in at]
        # Two changes can build on each other in a circle. Then the one waiting for the fewest others starts.
        name = min(left, key=lambda n: len(bases[n] - at.keys()))
        after = max((at[base] + 1 for base in bases[name] & at.keys()), default=0)
        at[name] = next((i for i in range(after, len(out)) if not apart[name] & set(out[i])), len(out))
        if at[name] == len(out):
            out.append([])
        out[at[name]].append(name)
    return out
