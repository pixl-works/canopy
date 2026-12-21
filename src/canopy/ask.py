"""Answers to questions in plain words, straight from the map. No model involved."""

from __future__ import annotations

import re
from collections import Counter
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from canopy.graph import Graph, Hit, Target
    from canopy.rows import Suggestion
    from canopy.shapes import Answer, HitRow, Row

SHOWN = 400
_STOP = frozenset(
    [
        "what",
        "who",
        "whom",
        "where",
        "which",
        "how",
        "when",
        "why",
        "does",
        "do",
        "did",
        "is",
        "are",
        "was",
        "were",
        "the",
        "a",
        "an",
        "in",
        "on",
        "of",
        "to",
        "it",
        "its",
        "if",
        "i",
        "we",
        "you",
        "me",
        "my",
        "our",
        "and",
        "or",
        "for",
        "with",
        "from",
        "this",
        "that",
        "these",
        "those",
        "happens",
        "happen",
        "break",
        "breaks",
        "broken",
        "change",
        "changes",
        "changed",
        "changing",
        "call",
        "calls",
        "called",
        "use",
        "uses",
        "used",
        "using",
        "touch",
        "touches",
        "affect",
        "affects",
        "depend",
        "depends",
        "hello",
        "hi",
        "there",
        "please",
        "show",
        "find",
        "can",
        "could",
        "would",
        "should",
        "reach",
        "reaches",
        "get",
        "gets",
        "through",
        "connect",
        "connects",
        "connected",
        "talk",
        "talks",
        "function",
        "method",
        "class",
        "file",
        "files",
        "route",
        "routes",
        "endpoint",
        "code",
        "something",
        "already",
        "solve",
        "solved",
        "wer",
        "wo",
        "wie",
        "wenn",
        "ich",
        "ändere",
        "kaputt",
        "nutzt",
        "benutzt",
        "ruft",
        "auf",
        "der",
        "die",
        "das",
        "ein",
        "eine",
    ]
)
_DEAD = re.compile(
    r"(route|endpoint|api)s?\b.*\b(nobody|no one|unused|not used|dead)|\b(nobody|unused|dead)\b.*(route|endpoint|api)", re.I
)
_TOP = re.compile(r"\b(tallest|most (used|important|depended)|leans? on|load.?bearing|hotspots?)\b", re.I)
_USES = re.compile(r"\b(who|what|where|which)\b.*\b(calls?|uses?|used|called)\b", re.I)
_WAY = re.compile(
    r"\bhow (?:does|do|is|are)\s+(.+?)\s+"
    r"(?:reach|connect(?:ed)? to|connect with|talk to|get to|use|depend on|related to)\s+(.+?)[?.!]*$",
    re.I,
)
_SEEK = re.compile(r"\b(already|find|search|somewhere|anything|where is|where are)\b", re.I)


def count(number: int, one: str, more: str = "") -> str:
    return f"{number} {one if number == 1 else more or one + 's'}"


def _plain(question: str, kind: str, title: str, text: str, rows: list[Row] | None = None) -> Answer:
    return {
        "q": question, "kind": kind, "title": title, "text": text, "label": "",
        "roots": [], "hits": [], "rows": rows or [], "groups": [], "same": [], "repos": [],
    }  # fmt: skip


def answer(graph: Graph, question: str) -> Answer:
    question = " ".join(question.split())[:400]
    if _DEAD.search(question):
        return _dead(graph, question)
    if _TOP.search(question):
        return _top(graph, question)
    way = _WAY.search(question)
    if way:
        found = _way(graph, question, way[1], way[2])
        if found:
            return found
    target = find(graph, question)
    if (_SEEK.search(question) and not _USES.search(question)) or not target:
        return _seek(graph, question)
    return follow(graph, question, target, direct=bool(_USES.search(question)))


def find(graph: Graph, text: str) -> Target | None:
    """The one thing a sentence is about."""
    exact = graph.resolve(text)
    if exact:
        return exact
    route = re.search(r"(?:\b(GET|POST|PUT|PATCH|DELETE)\s+)?(/[\w\-/{}.:]*\w[\w\-/{}]*)", text, re.I)
    if route:
        address = f"{route[1] or ''} {route[2]}".strip()
        found = graph.resolve(address) or graph.near_route(address)
        if found:
            return found
    best: tuple[int, Target] | None = None
    for word in re.findall(r"[\w$][\w$./:#-]*", text):
        name = word.rstrip(".:-/")
        if name.lower() in _STOP or len(name) < 3:
            continue
        found = graph.resolve(name)
        if found:
            shape = 400 if re.search(r"[a-z][A-Z]|_|\.|/|#", name) else 0
            score = shape + len(name) * 10 + min(sum(len(graph.users[s]) for s in found.roots[:1]), 60)
            if best is None or score > best[0]:
                best = (score, found)
    return best[1] if best else None


def follow(graph: Graph, question: str, target: Target, direct: bool = False) -> Answer:
    """Who uses a thing (direct), or everything a change to it can reach."""
    found = graph.impact(target.roots, 1) if direct else graph.impact(target.roots)
    hits = [h for h in found if not graph.is_test(h.symbol)]
    tests = {graph.symbols[h.symbol].file for h in found if graph.is_test(h.symbol)}
    groups = Counter(graph.bundles[graph.repo(h.symbol)].repo for h in hits)
    if not hits:
        title = f"Nothing in this project {'uses' if direct else 'depends on'} {target.label}"
    elif direct:
        title = f"{count(len(hits), 'place')} {'uses' if len(hits) == 1 else 'use'} {target.label}"
    else:
        title = f"Changing {target.label} can reach {count(len(hits), 'place')}"
    parts = [_ending(target)] if target.asked else []
    parts.append(
        ", ".join(f"{n} in {repo}" for repo, n in groups.most_common()) + "."
        if hits
        else "No callers in the map is a hint, not proof."
    )
    parts.append(
        f"{count(len(tests), 'test file')} {'covers' if len(tests) == 1 else 'cover'} it."
        if tests
        else "The map sees no test for it."
    )
    if target.others and target.roots:
        here = graph.about(target.roots[0])
        parts.append(f"{len(target.others) + 1} things share this name. This is the one in {here['repo']}, {here['path']}.")
    return {
        **_plain(question, "uses" if direct else "impact", title, " ".join(parts)),
        "label": target.label,
        "roots": [graph.about(s) for s in target.roots[:60]],
        "hits": [_hit(graph, h) for h in hits[:SHOWN]],
        "groups": [{"repo": repo, "count": n} for repo, n in groups.most_common()],
        "same": [_row(graph, s) for s in target.others[:8]],
    }


def _ending(target: Target) -> str:
    return f"The map has no {target.asked}, so this is {target.label}, which ends the same way."


def _hit(graph: Graph, hit: Hit) -> HitRow:
    route = graph.route(hit.route)["label"] if hit.route >= 0 else ""
    return {**graph.about(hit.symbol), "steps": hit.steps, "via": hit.via, "route": route}


def _row(graph: Graph, symbol: int) -> Row:
    row = graph.about(symbol)
    return {
        "label": row["name"],
        "sub": f"{row['repo']}, {row['path']}:{row['line']}",
        "ask": f"{row['repo']}:{row['path']}:{row['line']}",
        "file": row["file"],
    }


def _dead(graph: Graph, question: str) -> Answer:
    called = {link.route for link in graph.links if link.caller < 0 or not graph.is_test(link.caller)}
    dead = [i for i in range(len(graph.routes)) if i not in called]
    title = f"{count(len(dead), 'route')} nothing in this project calls"
    text = "They may still have callers the map cannot see, such as webhooks, health checks, other teams or scripts."
    rows: list[Row] = [
        {"label": r["label"], "sub": f"{r['repo']}, {r['path']}:{r['line']}", "ask": r["label"], "file": graph.routes[i].file}
        for i, r in ((i, graph.route(i)) for i in dead[:SHOWN])
    ]
    return _plain(question, "list", title, text, rows)


def _top(graph: Graph, question: str) -> Answer:
    files = sorted((i for i, f in enumerate(graph.files) if not f.test and graph.height[i]), key=lambda i: -graph.height[i])[:12]
    rows: list[Row] = []
    for i in files:
        path, repo, height = graph.files[i].path, graph.bundles[graph.repo_of[i]].repo, graph.height[i]
        lean = f"{count(height, 'file')} {'leans' if height == 1 else 'lean'} on it"
        rows.append({"label": path, "sub": f"{repo}, {lean}", "ask": f"{repo}:{path}", "file": i})
    text = "Counted in files that use something from this one, tests included."
    return _plain(question, "list", "The files most others lean on", text, rows)


def _way(graph: Graph, question: str, one: str, two: str) -> Answer | None:
    names = {b.repo.lower(): b.repo for b in graph.bundles}
    a, b = (re.sub(r"^the\s+", "", x.strip(" '\"`"), flags=re.I) for x in (one, two))
    if a.lower() in names and b.lower() in names:
        return _repos(graph, question, names[a.lower()], names[b.lower()])
    start, goal = find(graph, a), find(graph, b)
    if not start or not goal:
        return None
    path, turned = graph.path(start.roots, goal.roots), False
    if not path:
        path, turned = graph.path(goal.roots, start.roots), True
    if not path:  # maybe another thing with the same name was meant
        path, turned = graph.path(graph.all_called(start), graph.all_called(goal)), False
    if not path:
        path, turned = graph.path(graph.all_called(goal), graph.all_called(start)), True
    if not path:
        title = f"No known path between {start.label} and {goal.label}"
        return _plain(question, "none", title, "They may still share data, config or a queue. A code map cannot see that.")
    if turned:
        start, goal = goal, start
    text = f"It is the other way round: {start.label} uses {goal.label}." if turned else ""
    text = " ".join([*(_ending(t) for t in (start, goal) if t.asked), text]).strip()
    last = path[-1]
    return {
        **_plain(question, "path", f"{start.label} reaches {goal.label} in {count(len(path), 'step')}", text),
        "label": goal.label,
        "roots": [graph.about(last.via)],
        "hits": [_hit(graph, h) for h in reversed(path)],
    }


def _repos(graph: Graph, question: str, a: str, b: str) -> Answer:
    links = [x for x in graph.between() if {x["user"], x["used"]} == {a, b}]
    rows: list[Row] = [
        {
            "label": r["label"],
            "sub": f"served by {x['used']}, called from {count(len(r['callers']), 'place')} in {x['user']}",
            "ask": r["label"],
            "sure": r["sure"],
        }
        for x in links
        for r in x["routes"]
    ]
    packages = [f"{x['user']} uses the package {p.split(':', 1)[-1]} from {x['used']}." for x in links for p in x["packages"]]
    if not links:
        return _plain(
            question,
            "none",
            f"The map sees no link between {a} and {b}",
            "It only counts routes and packages, never guesses from similar names.",
        )
    title = f"{a} and {b} meet at {count(len(rows), 'route')}" if rows else f"{a} and {b} share a package"
    unsure = sum(not r["sure"] for x in links for r in x["routes"])
    if unsure:
        packages.append(
            f"{'All' if unsure == len(rows) else unsure} of them are marked as not sure: several repos serve the same address, "
            "or only the end of it matches."
        )
    return {**_plain(question, "list", title, " ".join(packages), rows), "repos": [a, b]}


def _seek(graph: Graph, question: str) -> Answer:
    words = [w for w in re.findall(r"[\w$]{3,}", question) if w.lower() not in _STOP]
    score: Counter[str] = Counter()
    rows: dict[str, Suggestion] = {}
    for word in words:
        stem = re.sub(r"(ing|ies|es|s|ed)$", "", word.lower()) if len(word) > 5 else word
        for place, row in enumerate(graph.search(stem, 60)):
            score[row["target"]] += 100 - place
            rows[row["target"]] = row
    best = [rows[t] for t, _ in score.most_common(12)]
    if not best:
        return _plain(
            question, "none", "I could not find that in the map", "Try a function, a file or a route, for example GET /api/users."
        )
    found: list[Row] = [
        {"label": r["label"], "sub": f"{r['repo']}, {r['path']}", "ask": r["target"], "file": r.get("file", -1)} for r in best
    ]
    text = "Found by name and path only. The map does not know what code means."
    return _plain(question, "list", "Closest matches by name", text, found)
