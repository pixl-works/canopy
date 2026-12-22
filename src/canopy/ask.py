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
PLAIN = 2  # up to this many words, a question is short enough to take an ordinary word for a name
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
_NOBODY = (
    r"\b(nobody|no one|unused|uncalled|dead|(?:never|not|isn't|aren't) (?:being )?(?:called|used)"
    r"|(?:no|without) (?:any )?(?:callers?|users?))\b"
)
_DEAD = re.compile(rf"(route|endpoint|api)s?\b.*{_NOBODY}|{_NOBODY}.*(route|endpoint|api)", re.I)
_TOP = re.compile(r"\b(tallest|most (used|important|depended)|leans? on|load.?bearing|hotspots?)\b", re.I)
_USES = re.compile(r"\b(who|what|where|which)\b.*\b(calls?|uses?|used|called)\b|\bany(?:thing|one|body)\s+(?:use|call)\b", re.I)
_FAR = re.compile(r"\b(through|indirect(ly)?|eventually|transitive(ly)?)\b", re.I)
_WAYS = (
    re.compile(
        r"\bhow (?:does|do|is|are|can|could)\s+(.+?)\s+(?:eventually |finally |ever )?"
        r"(?:reach|connect(?:ed)? to|connect with|talk to|get to|use|depend on|related to|call|lead to|end up (?:in|at|calling))"
        r"\s+(.+?)[?.!]*$",
        re.I,
    ),
    re.compile(
        r"\b(?:chain|path|way|route|steps?|flow|trace|link|connection)s?\b.*?\b(?:from|between)\s+(.+?)"
        r"\s+(?:to|and|into)\s+(.+?)[?.!]*$",
        re.I,
    ),
    re.compile(r"^(?:from\s+)?(\S+)\s*(?:->|→|=>|\bto\b)\s*(\S+?)[?.!]*$", re.I),
)
_VERBS = (
    r"(?:call|use|depend (?:up)?on|rely (?:up)?on|need|import|lean on|talk to|go through|invoke"
    r"|require|render|trigger|run|execute|hit|consume)"
)
_DOES = r"(?:calls|uses|needs|imports|invokes|requires|renders|triggers|runs|depends on|relies on|leans on|talks to)"
_KIND = r"(?:python|java|react|function|class|method|file|module|route|component|hook|service|helper|script|test)s?"
_SORT = re.compile(rf"{_KIND}$", re.I)
_HERE = re.compile(r"\s+(?:in|within|inside|of) (?:this|the|our|my) (?:project|repo|repository|code|codebase|app)\b", re.I)
_END = r"(?:\s+(?:\w+ly|itself|here))*[?.!]*$"
# Who does the calling stands between "does" and the verb, or before "calls" at the very end.
_OUT = (
    re.compile(rf"\b(?:what|who|which)\b.*?\b(?:does|do|can|will|would)\s+(?!{_VERBS}\b)(.+?)\s+{_VERBS}\b", re.I),
    re.compile(rf"\bwhat\s+((?:(?:the|{_KIND})\s+)*\S+)\s+(?:\w+ly\s+)?{_DOES}{_END}", re.I),
    re.compile(rf"^(\S+)\s+{_DOES}\s+(?:what|which)\b", re.I),
    re.compile(
        r"\b(?:what|which\b.*?|everything)\s+(?:(?:is|are|gets?)\s+)?(?:\w+ly\s+)?(?:called|used|needed|invoked)"
        rf"\s+(?:by|from|in|inside)\s+(.+?){_END}",
        re.I,
    ),
    re.compile(rf"\b(?:dependenc(?:y|ies)|callees|outgoing calls)\s+(?:of|from|for)\s+(.+?){_END}", re.I),
    re.compile(rf"\b(?:everything|all|functions|things)\s+(?:that\s+)?(\S+)\s+(?:\w+ly\s+)?{_VERBS}s?{_END}", re.I),
)
_ANYONE = {
    "i",
    "we",
    "you",
    "it",
    "this",
    "that",
    "they",
    "everything",
    "everyone",
    "anything",
    "anyone",
    "most",
    "all",
    "others",
}
# "What does a change to X need" is about those who use X, not about what X uses.
_TURNED = re.compile(
    r"(?<![\w./])(callers?|users?|consumers?|change|changes|changing|editing|removing|deleting|renaming|refactoring|if|when)(?![\w/]|\.\w)",
    re.I,
)
_CODE = re.compile(r"[a-z][A-Z]|_|\.\w|/|#|::")
_SEEK = re.compile(r"\b(already|find|search|somewhere|anything(?!\s+(?:use|call|need|import|depend))|where is|where are)\b", re.I)


def count(number: int, one: str, more: str = "") -> str:
    return f"{number} {one if number == 1 else more or one + 's'}"


def _plain(question: str, kind: str, title: str, text: str, rows: list[Row] | None = None) -> Answer:
    return {
        "q": question, "kind": kind, "title": title, "text": text, "label": "",
        "roots": [], "hits": [], "rows": rows or [], "groups": [], "same": [], "repos": [], "loose": False,
    }  # fmt: skip


def answer(graph: Graph, question: str) -> Answer:
    question = " ".join(question.split())[:400]
    if _DEAD.search(question):
        return _dead(graph, question)
    way = _both(question)
    out = None if way else next((m for m in (w.search(_HERE.sub("", question)) for w in _OUT) if m), None)
    user = _subject(graph, out[1]) if out else None
    if user:
        return _needs(graph, question, user)
    if _TOP.search(question):
        return _top(graph, question)
    found = _way(graph, question, *way) if way else None
    if found:
        return found
    target = find(graph, question) or _object(graph, question)
    if (_SEEK.search(question) and not _USES.search(question)) or not target:
        return _seek(graph, question)
    return follow(graph, question, target, direct=bool(_USES.search(question)) and not _FAR.search(question))


def _both(question: str) -> tuple[str, str] | None:
    """The two ends in a question about the way from one thing to another."""
    way = next((m for m in (w.search(question) for w in _WAYS) if m), None)
    return (_bare(way[1]), _bare(way[2])) if way else None


def _subject(graph: Graph, text: str) -> Target | None:
    """Who does the calling in `the React component MapView` or `the method Canopy.ask in service.py`."""
    if re.match(r"an?\s+[a-z]+$", text.strip()):  # "what does a worker call when ..." means any worker, not the function worker
        return None
    text = _bare(text)
    if text.lower() in _ANYONE or _TURNED.search(text):
        return None
    if "/" in text or " " not in text:
        return find(graph, text)
    placed = _placed(graph, text)
    if placed:
        return placed
    for word in reversed(re.findall(r"[\w$][\w$.:#-]*", text)):  # the name comes last: the Python function describe
        if word.lower() not in _STOP | _ANYONE and not _SORT.match(word):
            found = graph.resolve(word) or graph.near_name(word)
            if found:
                return found
    return find(graph, text)


def _object(graph: Graph, question: str) -> Target | None:
    """`who calls code?`, where the name is an ordinary word that `find` passes over."""
    last = re.search(r"\b(?:calls?|uses?|used|change|edit|touch)\s+`?([\w$.:#-]+?)`?[?.!]*$", question, re.I)
    return graph.resolve(last[1]) if last and last[1].lower() not in _ANYONE else None


def _placed(graph: Graph, text: str) -> Target | None:
    """`ask in cli.py` is `cli.ask`."""
    m = re.search(r"([\w$.:#]+)`?\s+(?:in|from|inside)\s+(?:the\s+)?`?([\w$./-]*\w)", text)
    if not m:
        return None
    file = re.sub(r"[.][a-z]{1,5}$", "", m[2])
    found = graph.resolve(f"{file}.{m[1]}")
    plain = m[1].lower() in _STOP  # `find in ask.py` can be a name, but only when that file really has it
    return None if plain and (file == m[2] or (found and found.asked)) else found


def _spaced(graph: Graph, text: str) -> Target | None:
    """`my repo:src/my file.py:5`, a place as Canopy itself writes it. Everything else here splits at spaces."""
    whole = max((place for place in graph.spaced if place in text), key=len, default="")
    line = re.match(r":\d+", text.partition(whole)[2]) if whole else None
    return graph.resolve(whole + (line[0] if line else "")) if whole else None


def find(graph: Graph, text: str) -> Target | None:
    """The one thing a sentence is about."""
    if graph.spaced and (written := _spaced(graph, text)):
        return written
    exact = None if re.search(r"\s", re.sub(r"^[A-Z]+ /", "/", text.strip())) else graph.resolve(text) or graph.near_name(text)
    if exact:
        return exact
    placed = _placed(graph, text)
    if placed:
        return placed
    route = re.search(r"(?:\b(GET|POST|PUT|PATCH|DELETE)\s+)?(/[\w\-/{}.:]*\w[\w\-/{}]*)", text, re.I)
    if route:
        address = f"{route[1] or ''} {route[2]}".strip()
        found = graph.resolve(address) or graph.near_route(address)
        if found:
            return found
    words = [w.rstrip(".:-/") for w in re.findall(r"[\w$][\w$./:#-]*", text)]
    words = [w for w in words if w.lower() not in _STOP and len(w) >= 3]
    best: tuple[int, Target] | None = None
    for name in words:
        # In a longer sentence an ordinary word is just a word, even when some function happens to be called `worker`.
        coded = bool(_CODE.search(name)) or f"`{name}`" in text
        found = (graph.resolve(name) or graph.near_name(name)) if coded or len(words) <= PLAIN else None
        if found:
            score = 400 * coded + len(name) * 10 + min(sum(len(graph.users[s]) for s in found.roots[:1]), 60)
            if best is None or score > best[0]:
                best = (score, found)
    return best[1] if best else None


def follow(graph: Graph, question: str, target: Target, direct: bool = False) -> Answer:
    """Who uses a thing (direct), or everything a change to it can reach."""
    found = graph.impact(target.roots, 1) if direct else graph.impact(target.roots)
    hits = [h for h in found if not graph.is_test(h.symbol)]
    tests = {graph.symbols[h.symbol].file for h in graph.impact(target.roots) if graph.is_test(h.symbol)}
    groups = Counter(graph.bundles[graph.repo(h.symbol)].repo for h in hits)
    if not hits:
        title = f"The map shows nothing that {'uses' if direct else 'depends on'} {target.label}"
    elif direct:
        title = f"{count(len(hits), 'place')} {'uses' if len(hits) == 1 else 'use'} {target.label}"
    else:
        title = f"Changing {target.label} can reach {count(len(hits), 'place')}"
    parts = [_ending(target)] if target.asked else []
    parts.append(", ".join(f"{n} in {repo}" for repo, n in groups.most_common()) + "." if hits else "That is a hint, not proof.")
    parts.append(
        f"{count(len(tests), 'test file')} {'covers' if len(tests) == 1 else 'cover'} it."
        if tests
        else "The map sees no test for it."
    )
    doubt = _guessed([h.sure for h in hits])
    parts += [doubt] if doubt else []
    if target.others and target.roots:
        here = graph.about(target.roots[0])
        parts.append(f"{len(target.others) + 1} things share this name. This is the one in {here['repo']}, {here['path']}.")
    return {
        **_plain(question, "uses" if direct else "impact", title, " ".join(parts)),
        "label": target.label,
        "roots": [graph.about(s) for s in target.roots[:60]],
        "hits": [hit(graph, h) for h in hits[:SHOWN]],
        "groups": [{"repo": repo, "count": n} for repo, n in groups.most_common()],
        "same": [_row(graph, s) for s in target.others[:8]],
    }


def _ending(target: Target) -> str:
    return f"The map has no {target.asked}, so this is {target.label}, which ends the same way."


def hit(graph: Graph, hit: Hit) -> HitRow:
    route = graph.route(hit.route)["label"] if hit.route >= 0 else ""
    return {**graph.about(hit.symbol), "steps": hit.steps, "via": hit.via, "route": route, "sure": hit.sure}


def _guessed(sure: list[bool]) -> str:
    unsure = sure.count(False)
    if not unsure:
        return ""
    some = f"{unsure} of them {'is' if unsure == 1 else 'are'}"
    who = "This is" if len(sure) == 1 else "All of them are" if unsure == len(sure) else some
    return f"{who} not sure: an address fits only in part, or more than one repo serves it."


def _row(graph: Graph, symbol: int) -> Row:
    row = graph.about(symbol)
    return {
        "label": row["name"],
        "sub": f"{row['repo']}, {row['path']}:{row['line']}",
        "ask": f"{row['repo']}:{row['path']}:{row['line']}",
        "file": row["file"],
    }


def _needs(graph: Graph, question: str, target: Target) -> Answer:
    """What a thing itself calls and uses, one step."""
    roots = set(target.roots)
    whole_file = any(graph.symbols[s].kind == "file" for s in roots)
    found: dict[int, tuple[int, bool]] = {}
    for root in target.roots:
        for used, route, sure in graph.uses[root]:
            inside = used in roots or (whole_file and graph.symbols[used].file == graph.symbols[root].file)
            better = used not in found or (sure and not found[used][1])
            if better and not inside and graph.symbols[used].kind not in ("file", "parameter"):
                found[used] = (route, sure)
    other = [_ending(target)] if target.asked else []
    if not found:
        text = " ".join([*other, "That is a hint, not proof."])
        return _plain(question, "list", f"The map shows nothing that {target.label} calls or uses", text)
    rows: list[Row] = []
    for used, (route, sure) in list(found.items())[:SHOWN]:
        row = _row(graph, used)
        through = f" through {graph.route(route)['label']}" if route >= 0 else ""
        rows.append({**row, "sub": f"{row['sub']}{through}", "sure": sure})
    doubt = _guessed([sure for _, sure in found.values()])
    text = " ".join([*other, "One step from it. Calls to outside libraries are not in the map.", doubt]).strip()
    return _plain(question, "list", f"{target.label} calls or uses {count(len(found), 'thing')}", text, rows)


def _dead(graph: Graph, question: str) -> Answer:
    called = {link.route for link in graph.links if link.caller < 0 or not graph.is_test(link.caller)}
    dead = [i for i in range(len(graph.routes)) if i not in called]
    if not graph.routes:
        return _plain(
            question,
            "none",
            "The map has no routes",
            "It knows routes of the web frameworks listed in the README, and OpenAPI files.",
        )
    if not dead:
        return _plain(
            question,
            "none",
            "Every route has a caller in the map",
            f"That is all {len(graph.routes)} of them, tests not counted.",
        )
    title = f"{count(len(dead), 'route')} without a caller in the map"
    text = (
        "They may still be in use: by webhooks, health checks, other teams and scripts, "
        "or by code that builds its addresses in a way the map cannot follow."
    )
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


def _bare(name: str) -> str:
    return re.sub(r"^the\s+", "", name.strip(" '\"`"), flags=re.I)


def ends(graph: Graph, question: str) -> tuple[Target, Target] | None:
    """Both things in a question like: how does A reach B?"""
    way = _both(question)
    start, goal = (find(graph, way[0]), find(graph, way[1])) if way else (None, None)
    return (start, goal) if start and goal else None


def _way(graph: Graph, question: str, one: str, two: str) -> Answer | None:
    names = {b.repo.lower(): b.repo for b in graph.bundles}
    a, b = _bare(one), _bare(two)
    if a.lower() in names and b.lower() in names:
        return _repos(graph, question, names[a.lower()], names[b.lower()])
    start, goal = find(graph, a), find(graph, b)
    if not start and not goal:
        return None
    if not start or not goal:
        lost = b if start else a
        return _plain(
            question, "none", f"I could not find {lost[:60]} in the map", "Try the name of a function, a file or a route."
        )
    path, turned = graph.path(start.roots, goal.roots), False
    if not path:
        path, turned = graph.path(goal.roots, start.roots), True
    swapped = ""
    if not path:  # maybe another thing with the same name was meant, but one that was named with its owner stays fixed
        ones, others = _named(graph, start, a), _named(graph, goal, b)
        path, turned = graph.path(ones, others), False
        if not path:
            path, turned = graph.path(others, ones), True
        if path:
            used, user = graph.about(path[-1].via), graph.about(path[0].symbol)
            swapped = f"Several things share these names. This way runs from {user['path']} to {used['path']}."
    if not path:
        title = f"No known path between {start.label} and {goal.label}"
        other = [_ending(t) for t in (start, goal) if t.asked]
        text = " ".join([*other, "They may still share data, config or a queue. A code map cannot see that."])
        return _plain(question, "none", title, text)
    if turned:
        start, goal = goal, start
    text = f"It is the other way round: {start.label} uses {goal.label}." if turned else ""
    text = " ".join([*(_ending(t) for t in (start, goal) if t.asked), text, swapped, _guessed([h.sure for h in path])]).strip()
    last = path[-1]
    return {
        **_plain(question, "path", f"{start.label} reaches {goal.label} in {count(len(path), 'step')}", text),
        "label": goal.label,
        "roots": [graph.about(last.via)],
        "hits": [hit(graph, h) for h in reversed(path)],
    }


def _named(graph: Graph, target: Target, text: str) -> list[int]:
    """All things of that name, unless somebody said which one."""
    return target.roots if re.search(r"[./#:]", text) else graph.all_called(target)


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
        text = "Try a function, a file or a route, for example GET /api/users."
        return {**_plain(question, "none", "I could not find that in the map", text), "loose": True}
    found: list[Row] = [
        {"label": r["label"], "sub": f"{r['repo']}, {r['path']}", "ask": r["target"], "file": r.get("file", -1)} for r in best
    ]
    text = "Found by name and path only. The map does not know what code means."
    return {**_plain(question, "list", "Closest matches by name", text, found), "loose": True}
