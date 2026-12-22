"""One project in memory: the symbols of every repo, joined by code links and by declared routes."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, NamedTuple

from canopy.contracts import clean

if TYPE_CHECKING:
    from canopy.bundle import Bundle, Call, File, Symbol
    from canopy.rows import About, Between, LinkedRoute, RouteRow, Suggestion

CODE = {"function", "method", "component"}
TYPES = {"class", "interface", "struct", "trait", "enum", "object"}
DEPTH = 4
_COMMON = re.compile(r"^/((api/)?(health|healthz|livez|readyz|ready|live|metrics|status|version|info))?$")


class Use(NamedTuple):
    symbol: int
    route: int  # -1 for a plain code link, else the route it goes through
    sure: bool = True


class Hit(NamedTuple):
    symbol: int
    steps: int
    via: int
    route: int
    sure: bool = True  # False when any link on the way here is a guess


class Served(NamedTuple):
    repo: int
    method: str
    path: str
    handler: int
    file: int
    line: int


class Link(NamedTuple):
    """A call that lands on a route. `sure` is False when only the end of the path matched, or several repos serve it."""

    repo: int
    caller: int
    route: int
    sure: bool


@dataclass
class Target:
    label: str
    roots: list[int]
    files: list[int] = field(default_factory=list)
    others: list[int] = field(default_factory=list)  # more things with the same name
    asked: str = ""  # the address as typed, when only its end matches a route


_ROUTE = re.compile(r"^(?:(GET|POST|PUT|PATCH|DELETE|ANY)\s+)?(/\S*)$", re.I)


def _fits(asked: str, served: str) -> bool:
    return asked == served or "ANY" in (asked, served)


def _parts(path: str) -> list[str]:
    return [p for p in path.split("/") if p]


class Graph:
    def __init__(self, bundles: list[Bundle]) -> None:
        self.bundles = bundles
        self.files: list[File] = []
        self.repo_of: list[int] = []  # file -> repo
        self.symbols: list[Symbol] = []  # with project-wide file numbers
        self.users: list[list[Use]] = []
        self.uses: list[list[Use]] = []
        self.routes: list[Served] = []
        self.links: list[Link] = []
        self.file_at: dict[tuple[int, str], int] = {}
        self.inside: dict[int, list[int]] = defaultdict(list)
        calls: list[tuple[int, Call, int]] = []
        for repo, bundle in enumerate(bundles):
            files, symbols = len(self.files), len(self.symbols)
            self.file_at.update({(repo, f.path): files + i for i, f in enumerate(bundle.files)})
            self.files += bundle.files
            self.repo_of += [repo] * len(bundle.files)
            for i, symbol in enumerate(bundle.symbols):
                self.inside[symbol.file + files].append(symbols + i)
                self.symbols.append(symbol._replace(file=symbol.file + files))
                self.users.append([])
                self.uses.append([])
            for user, used in bundle.edges:
                self._join(user + symbols, used + symbols, -1)
            for x in bundle.routes:
                handler = x.handler + symbols if x.handler >= 0 else -1
                self.routes.append(Served(repo, x.method, x.path, handler, x.file + files, x.line))
            calls += [(repo, c, c.caller + symbols if c.caller >= 0 else -1) for c in bundle.calls]
        whole = [f"{bundles[repo].repo}:{file.path}" for repo, file in zip(self.repo_of, self.files, strict=True)]
        self.spaced = {place: i for i, place in enumerate(whole) if " " in place}  # `my repo:src/my file.py`
        self._connect(calls)
        leaning: list[set[int]] = [set() for _ in self.files]
        for used, users in enumerate(self.users):
            home = self.symbols[used].file
            leaning[home].update(self.symbols[u.symbol].file for u in users)
        self.height = [len(s - {i}) for i, s in enumerate(leaning)]  # how many other files lean on a file

    def _join(self, user: int, used: int, route: int, sure: bool = True) -> None:
        self.users[used].append(Use(user, route, sure))
        self.uses[user].append(Use(used, route, sure))

    # ---- routes across repos ----

    def _connect(self, calls: list[tuple[int, Call, int]]) -> None:
        exact: dict[str, list[int]] = defaultdict(list)
        length: dict[int, list[int]] = defaultdict(list)
        for i, route in enumerate(self.routes):
            exact[route.path].append(i)
            length[len(_parts(route.path))].append(i)
        known: dict[tuple[int, str, str], tuple[list[int], bool]] = {}
        for repo, call, caller in calls:
            key = (repo, call.method, call.path)
            if key not in known:
                known[key] = self._landing(repo, call, exact, length)
            found, sure = known[key]
            for i in found:
                self.links.append(Link(repo, caller, i, sure))
                handler = self.routes[i].handler
                if caller >= 0 and handler >= 0 and caller != handler:
                    self._join(caller, handler, i, sure)

    def _landing(
        self, repo: int, call: Call, exact: dict[str, list[int]], length: dict[int, list[int]]
    ) -> tuple[list[int], bool]:
        """The routes a call means, and whether that is certain."""
        parts = _parts(call.path)
        found = [i for i in exact[call.path] if _fits(call.method, self.routes[i].method)]
        if not found:
            same = [i for i in length[len(parts)] if _fits(call.method, self.routes[i].method)]
            found = [i for i in same if all(r in (c, "{}") for c, r in zip(parts, _parts(self.routes[i].path), strict=True))]
        sure = bool(found)
        if not found and any(len(p) > 2 and p != "{}" for p in parts) and not _COMMON.match(call.path):
            found = [
                i
                for i, r in enumerate(self.routes)
                if _fits(call.method, r.method) and len(r.path) > 3 and (r.path.endswith(call.path) or call.path.endswith(r.path))
            ]
            if len(found) != 1:
                return [], False
        own = [i for i in found if self.routes[i].repo == repo]
        if own:
            return own, sure
        homes = {self.routes[i].repo for i in found}
        if len(homes) > 1 and (len(homes) > 3 or _COMMON.match(call.path)):
            return [], False
        return found, sure and len(homes) == 1

    def between(self) -> list[Between]:
        """Every pair of repos that is connected, with the routes and packages behind it."""
        routes: dict[tuple[int, int], dict[int, tuple[bool, set[int]]]] = defaultdict(dict)
        for link in self.links:
            home = self.routes[link.route].repo
            if link.repo == home or (link.caller >= 0 and self.is_test(link.caller)):
                continue
            _, callers = routes[link.repo, home].setdefault(link.route, (link.sure, set()))
            callers |= {link.caller} if link.caller >= 0 else set()
        packages: dict[tuple[int, int], list[str]] = defaultdict(list)
        for a, one in enumerate(self.bundles):
            for b, two in enumerate(self.bundles):
                shared = sorted(set(one.needs) & set(two.provides)) if a != b else []
                if shared:
                    packages[a, b] = shared
        out: list[Between] = []
        for a, b in sorted({*routes, *packages}):
            found = sorted(routes.get((a, b), {}).items(), key=lambda x: self.routes[x[0]].path)
            rows: list[LinkedRoute] = [
                {**self.route(i), "sure": sure, "callers": [self.about(s) for s in sorted(callers)]}
                for i, (sure, callers) in found
            ]
            names = self.bundles[a].repo, self.bundles[b].repo
            out.append({"user": names[0], "used": names[1], "packages": packages.get((a, b), []), "routes": rows})
        return out

    # ---- describing things ----

    def repo(self, symbol: int) -> int:
        return self.repo_of[self.symbols[symbol].file]

    def is_test(self, symbol: int) -> bool:
        return self.files[self.symbols[symbol].file].test

    def about(self, symbol: int) -> About:
        s = self.symbols[symbol]
        return {
            "id": symbol,
            "name": s.name,
            "kind": s.kind,
            "repo": self.bundles[self.repo_of[s.file]].repo,
            "path": self.files[s.file].path,
            "line": s.start,
            "file": s.file,
            "test": self.files[s.file].test,
        }

    def route(self, route: int) -> RouteRow:
        r = self.routes[route]
        return {
            "label": f"{r.method} {r.path}",
            "repo": self.bundles[r.repo].repo,
            "path": self.files[r.file].path,
            "line": r.line,
            "handler": r.handler,
        }

    # ---- finding things ----

    def resolve(self, text: str) -> Target | None:
        """What a person or an agent means: a route, a file, lines of a file, or a name."""
        text = text.strip().strip("`'\"").removesuffix("()")
        return self._as_route(text) or self._as_file(text) or self._as_name(text) or self._as_stem(text)

    def _as_route(self, text: str) -> Target | None:
        match = _ROUTE.match(text)
        if not match:
            return None
        method, path = (match[1] or "ANY").upper(), clean(match[2])
        found = [r for r in self.routes if r.path == path and _fits(method, r.method)]
        roots = [r.handler for r in found if r.handler >= 0]
        label = ", ".join(dict.fromkeys(f"{r.method} {r.path}" for r in found))
        return Target(label, list(dict.fromkeys(roots)), sorted({r.file for r in found})) if found else None

    def near_route(self, text: str) -> Target | None:
        """A route whose address only ends like this one, because a base path is often added in settings.

        Fine for a question, where the answer names the route it used. Comparing work never uses it: a guess is not a match.
        """
        match = _ROUTE.match(text.strip())
        if not match:
            return None
        method, path = (match[1] or "ANY").upper(), clean(match[2])
        if not any(len(part) > 2 and part != "{}" for part in _parts(path)):
            return None
        near = {
            r.path
            for r in self.routes
            if _fits(method, r.method) and len(r.path) > 3 and (r.path.endswith(path) or path.endswith(r.path))
        }
        gap = min((abs(len(p) - len(path)) for p in near), default=0)
        best = [p for p in near if abs(len(p) - len(path)) == gap]
        found = self._as_route(f"{method} {best[0]}") if len(best) == 1 else None
        if found:
            found.asked = f"{match[1] or ''} {match[2]}".strip()
        return found

    def _as_file(self, text: str) -> Target | None:
        text = re.sub(r"\\+", "/", text)  # src\\canopy\\graph.py, as Windows writes it
        spaced = re.match(r"^()(.+?)(?::(\d+)(?:-(\d+))?)?$", text) if " " in text else None
        known = self.spaced.get(spaced[2]) if spaced else None
        match = spaced if known is not None else re.match(r"^(?:([\w.-]+):)?([^\s:]*[./][^\s:]*?)(?::(\d+)(?:-(\d+))?)?$", text)
        if not match:
            return None
        repo, path = match[1], match[2].removeprefix("./")
        found = (
            [known]
            if known is not None
            else [
                i
                for i, f in enumerate(self.files)
                if (f.path == path or f.path.endswith("/" + path)) and (not repo or self.bundles[self.repo_of[i]].repo == repo)
            ]
        )
        if not found:
            return None
        file = min(found, key=lambda i: (self.files[i].path != path, len(self.files[i].path)))
        if match[3]:
            start = float(match[3])
            roots = self.at_lines(file, start, float(match[4] or start))
        else:
            roots = [s for s in self.inside[file] if self.symbols[s].kind in CODE | TYPES | {"file"}]
        name = f"{self.files[file].path}{':' + match[3] if match[3] else ''}"
        return Target(name, roots, [file])

    def _as_name(self, text: str, strict: bool = True) -> Target | None:
        owner, _, name = text.replace("::", ".").replace("#", ".").rpartition(".")
        exact = [i for i, s in enumerate(self.symbols) if s.name == name and s.kind != "file"]
        found = exact or [i for i, s in enumerate(self.symbols) if s.name.lower() == name.lower() and s.kind != "file"]
        if not found or not name:
            return None
        wanted = [part for part in re.split(r"[./:]+", owner) if part]

        def fit(i: int) -> int:
            """How well a thing belongs to the owner somebody named. Every part has to be there, as a whole word."""
            file = self.files[self.symbols[i].file].path.lower()
            around = {self.symbols[o].name for o in self.around(i) if self.symbols[o].kind != "file"}
            small = {name.lower() for name in around}
            stem = set(file.rpartition("/")[2].split("."))
            places = small | stem | set(file.split("/")) | {self.bundles[self.repo(i)].repo.lower()}
            if not all(part.lower() in places for part in wanted):
                return 0
            last = wanted[-1]
            return 4 if last in around else 3 if last.lower() in small else 2 if last.lower() in stem else 1

        def rank(i: int) -> tuple[int, bool, bool, int]:
            return fit(i) if wanted else 0, not self.is_test(i), self.symbols[i].kind in CODE | TYPES, len(self.users[i])

        best, *others = sorted(found, key=rank, reverse=True)
        if not wanted or fit(best):
            return Target(text, self.whole(best), [self.symbols[best].file], others)
        if strict:  # nothing of that name belongs to the owner somebody named
            return None
        return Target(name, self.whole(best), [self.symbols[best].file], others, asked=text)

    def near_name(self, text: str) -> Target | None:
        """`thing.save` where the map knows a `save` but no `thing`. Like `near_route`, for questions only."""
        return self._as_name(text.strip(), strict=False) if re.fullmatch(r"[\w$]+([.#]|::)[\w$.#:]+", text.strip()) else None

    def _as_stem(self, text: str) -> Target | None:
        """A file named without its ending, such as lease_store."""
        found = [f for f in self.files if f.path.rsplit("/", 1)[-1].split(".")[0].lower() == text.lower() and not f.test]
        return self._as_file(min(found, key=lambda f: len(f.path)).path) if found else None

    def around(self, symbol: int) -> list[int]:
        s = self.symbols[symbol]
        return [
            o for o in self.inside[s.file] if o != symbol and self.symbols[o].start <= s.start and self.symbols[o].end >= s.end
        ]

    def whole(self, symbol: int) -> list[int]:
        """A type stands for itself and its members."""
        s = self.symbols[symbol]
        if s.kind not in TYPES:
            return [symbol]
        own = [o for o in self.inside[s.file] if self.symbols[o].kind in CODE and s.start <= self.symbols[o].start <= s.end]
        return [symbol, *(o for o in own if o != symbol)]

    def all_called(self, target: Target) -> list[int]:
        """Everything the name could mean, tests left out."""
        more = [o for o in target.others if not self.is_test(o) and self.symbols[o].kind in CODE | TYPES][:20]
        return [*target.roots, *(i for o in more for i in self.whole(o))]

    def at_lines(self, file: int, start: float, end: float) -> list[int]:
        """The innermost functions or types those lines belong to, or the file itself."""
        near = [s for s in self.inside[file] if self.symbols[s].start <= end and self.symbols[s].end >= start]
        code = [s for s in near if self.symbols[s].kind in CODE]
        rest = [s for s in near if self.symbols[s].kind not in CODE | {"file", "parameter"}]

        def holds(a: int, b: int) -> bool:
            x, y = self.symbols[a], self.symbols[b]
            return a != b and x.start <= y.start and x.end >= y.end and (x.end - x.start) > (y.end - y.start)

        inner = [s for s in code if not any(holds(s, o) for o in code)]
        inner += [s for s in rest if not any(holds(s, o) or holds(o, s) for o in code) and not any(holds(s, o) for o in rest)]
        return inner or [s for s in self.inside[file] if self.symbols[s].kind == "file"]

    def search(self, text: str, limit: int = 12) -> list[Suggestion]:
        words = text.strip().lower()
        if len(words) < 2:
            return []
        out: list[tuple[int, Suggestion]] = []
        for i, r in enumerate(self.routes):
            label = f"{r.method} {r.path}"
            if words in label.lower():
                home = self.route(i)
                out.append(
                    (
                        500 - len(r.path),
                        {
                            "type": "route",
                            "label": label,
                            "target": label,
                            "repo": home["repo"],
                            "path": home["path"],
                            "file": r.file,
                        },
                    )
                )
        for i, s in enumerate(self.symbols):
            name = s.name.lower()
            if words not in name or s.kind in ("file", "parameter") or self.is_test(i):
                continue
            score = (900 if name == words else 300 if name.startswith(words) else 0) + min(len(self.users[i]), 99)
            row = self.about(i)
            target = f"{row['repo']}:{row['path']}:{s.start}"
            out.append(
                (
                    score,
                    {
                        "type": "symbol",
                        "label": s.name,
                        "target": target,
                        "repo": row["repo"],
                        "path": row["path"],
                        "file": s.file,
                    },
                )
            )
        for i, f in enumerate(self.files):
            if words in f.path.lower():
                score = (400 if words in f.path.lower().rsplit("/", 1)[-1] else 20) + min(self.height[i], 60) - 200 * f.test
                repo = self.bundles[self.repo_of[i]].repo
                label = f.path.rsplit("/", 1)[-1]
                out.append(
                    (
                        score,
                        {"type": "file", "label": label, "target": f"{repo}:{f.path}", "repo": repo, "path": f.path, "file": i},
                    )
                )
        return [row for _, row in sorted(out, key=lambda x: -x[0])[:limit]]

    # ---- following links ----

    def impact(self, roots: list[int] | set[int], depth: int = DEPTH) -> list[Hit]:
        """Everything that uses the roots, step by step, across repos. Nearest first."""
        seen, ring, out = set(roots), [(root, True) for root in sorted(roots)], list[Hit]()
        for steps in range(1, depth + 1):
            following = []
            for used, known in sorted(ring, key=lambda at: not at[1]):  # certain ways first, so a guess never hides one
                for user, route, sure in sorted(self.users[used], key=lambda use: not use.sure):
                    if user not in seen:
                        seen.add(user)
                        following.append((user, known and sure))
                        out.append(Hit(user, steps, used, route, known and sure))
            ring = following
        return out

    def path(self, start: list[int], goal: list[int], depth: int = 10) -> list[Hit]:
        """The shortest way `start` comes to use `goal`. Empty when there is none."""
        wanted, by = set(start), {h.symbol: h for h in self.impact(goal, depth)}
        ends = [h for h in by.values() if h.symbol in wanted]
        if not ends:
            return []
        out = [min(ends, key=lambda h: h.steps)]
        while out[-1].via in by:
            out.append(by[out[-1].via])
        return out
