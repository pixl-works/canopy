"""Routes and calls in Python code, read from the syntax tree. The code is parsed, never imported."""

from __future__ import annotations

import ast
import re
import warnings
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Iterator

VERBS = {"get", "post", "put", "patch", "delete"}
_CLIENT = re.compile(r"(requests|httpx|client|session|http|api)", re.I)
_MAKERS = {"APIRouter", "FastAPI", "Flask", "Blueprint", "Starlette"}
_PATH = re.compile(r"^(https?://[^/]+|\{x\})?/[\w{]")

Key = tuple[str, str]  # (file, "function.variable" for a router built in a function, ".variable" at module level)
Found = tuple[str, str, str, str, int]  # method, path, handler, file, line
Made = tuple[str, str, str, int]  # method, path, file, line


class Mount(NamedTuple):
    host: Key
    child: Key
    prefix: str


def text_of(node: ast.expr | None, names: dict[str, str]) -> str | None:  # noqa: PLR0911 - one line per kind of node
    """A string, with {x} for every part that is only known at run time."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return names.get(node.id)
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        return names.get(f"{node.value.id}.{node.attr}")  # wire.CLAIM_PATH
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
        return text_of(node.func.value, names)  # its {placeholders} stay placeholders
    if isinstance(node, ast.FormattedValue):
        return text_of(node.value, names) or "{x}"
    if isinstance(node, ast.JoinedStr):
        return "".join(text_of(v, names) or "" for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = text_of(node.left, names), text_of(node.right, names)
        if left is not None or right is not None:
            return (left if left is not None else "{x}") + (right if right is not None else "{x}")
    return None


def _called(call: ast.Call) -> str:
    name = call.func.attr if isinstance(call.func, ast.Attribute) else call.func.id if isinstance(call.func, ast.Name) else ""
    return name.lstrip("_")


class _File:
    """What one file says about routers."""

    def __init__(self, path: str, tree: ast.Module) -> None:
        self.path = path
        self.tree = tree
        self.names: dict[str, str] = {}  # module-level text constants
        self.imports: dict[str, tuple[str, str]] = {}  # local name -> (module, name in it)
        self.routers: dict[str, str] = {}  # scope.variable -> own prefix
        self.factories: dict[str, str] = {}  # function -> the router it returns
        self.routes: list[tuple[str, str, str, str, int]] = []  # router, method, path, handler, line
        self.mounts: list[tuple[str, str, ast.expr, str]] = []  # scope, host variable, what is mounted, prefix
        self.calls: list[Made] = []
        self.helpers: dict[str, tuple[int, str, int]] = {}  # own function that sends a request: path argument, method
        for node in tree.body:
            value = node.value if isinstance(node, ast.Assign | ast.AnnAssign) else None
            targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
            text = text_of(value, self.names)
            if text is not None and isinstance(targets[0], ast.Name):
                self.names[targets[0].id] = text
        for part in ast.walk(tree):
            if isinstance(part, ast.ImportFrom):
                for alias in part.names:
                    self.imports[alias.asname or alias.name] = ("." * part.level + (part.module or ""), alias.name)
            elif isinstance(part, ast.Import):
                for alias in part.names:
                    self.imports[alias.asname or alias.name] = (alias.name, "")

    def read(self) -> None:
        functions = [n for n in ast.walk(self.tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
        for _ in range(3):  # a helper may go through another helper
            for node in functions:
                self._helper(node)
        self._walk(self.tree, [])

    def _walk(self, node: ast.AST, scopes: list[str]) -> None:
        for child in ast.iter_child_nodes(node):
            inner, outer = scopes, self.names
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                inner = [*scopes, child.name]
                self.names = dict(outer)  # what a function assigns stays in that function
            elif isinstance(child, ast.Assign | ast.AnnAssign):
                self._assign(child, scopes)
            elif isinstance(child, ast.Return) and isinstance(child.value, ast.Name) and scopes:
                self.factories[scopes[-1]] = self.router(child.value.id, scopes) or self.factories.get(scopes[-1], "")
            elif isinstance(child, ast.Call):
                self._call(child, scopes)
            self._walk(child, inner)
            self.names = outer
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                self._decorators(child, scopes)

    def router(self, variable: str, scopes: list[str]) -> str | None:
        """The router a variable means here: the closest scope first, then the only one with that name in the file."""
        for scope in [*reversed(scopes), ""]:
            if f"{scope}.{variable}" in self.routers:
                return f"{scope}.{variable}"
        same = [key for key in self.routers if key.endswith(f".{variable}")]
        return same[0] if len(same) == 1 else None

    def _keyword(self, call: ast.Call, *names: str) -> str:
        return next((text_of(k.value, self.names) or "" for k in call.keywords if k.arg in names), "")

    def _assign(self, node: ast.Assign | ast.AnnAssign, scopes: list[str]) -> None:
        for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
            pairs = [(target, node.value)]
            if isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple) and len(target.elts) == len(node.value.elts):
                pairs = list(zip(target.elts, node.value.elts, strict=True))  # router, store = APIRouter(), Store()
            read = [
                (name.id, text_of(value, self.names), self._maker(value)) for name, value in pairs if isinstance(name, ast.Name)
            ]
            for name, text, prefix in read:  # Python works out the whole right side first
                self.names.pop(name, None)
                if text is not None:
                    self.names[name] = text
                if prefix is not None:
                    self.routers[f"{scopes[-1] if scopes else ''}.{name}"] = prefix

    def _maker(self, value: ast.expr | None) -> str | None:
        """The prefix of a new router, or None when this is no router."""
        if isinstance(value, ast.Call) and _called(value) in _MAKERS:
            return self._keyword(value, "prefix", "url_prefix")
        return None

    def _decorators(self, node: ast.FunctionDef | ast.AsyncFunctionDef, scopes: list[str]) -> None:
        for mark in node.decorator_list:
            if not isinstance(mark, ast.Call) or not isinstance(mark.func, ast.Attribute):
                continue
            verb, host = mark.func.attr, mark.func.value
            path = text_of(mark.args[0], self.names) if mark.args else self._keyword(mark, "path", "rule") or None
            router = self.router(host.id, scopes) if isinstance(host, ast.Name) else None
            if path is None or router is None or verb not in VERBS | {"route", "api_route"}:
                continue
            for method in [verb.upper()] if verb in VERBS else self._methods(mark):
                self.routes.append((router, method, path, node.name, node.lineno))

    def _methods(self, mark: ast.Call) -> list[str]:
        given = next((k.value for k in mark.keywords if k.arg == "methods"), None)
        if isinstance(given, ast.List | ast.Tuple | ast.Set):
            return [v.upper() for v in (text_of(x, self.names) for x in given.elts) if v]
        return ["GET"]

    def _request(self, node: ast.Call) -> tuple[str, ast.expr] | None:
        """(method, path argument) when this sends an HTTP request through something that looks like a client."""
        if not isinstance(node.func, ast.Attribute):
            return None
        verb, at = node.func.attr, 1 if node.func.attr in ("request", "stream") else 0
        if (verb not in VERBS and not at) or len(node.args) <= at or not _CLIENT.search(ast.unparse(node.func.value)[-60:]):
            return None
        return ((text_of(node.args[0], self.names) or "ANY") if at else verb).upper(), node.args[at]

    def _sent(self, node: ast.Call) -> tuple[str, ast.expr] | None:
        """Like _request, but also through this file's own helper functions."""
        name = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else ""
        if name in self.helpers and len(node.args) > self.helpers[name][0]:
            return self.helpers[name][1], node.args[self.helpers[name][0]]
        return self._request(node)

    def _helper(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        """`def _post(self, path)` that passes `path` on: then every caller of _post is a caller of a route."""
        params = [a.arg for a in node.args.args if a.arg not in ("self", "cls")]
        for inner in ast.walk(node):
            sent = self._sent(inner) if isinstance(inner, ast.Call) else None
            used = {n.id for n in ast.walk(sent[1]) if isinstance(n, ast.Name)} if sent else set()
            at = next((i for i, name in enumerate(params) if name in used), None)
            if sent and at is not None:
                self.helpers[node.name] = (at, sent[0], node.lineno)

    def _call(self, node: ast.Call, scopes: list[str]) -> None:
        name = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else ""
        if name in ("include_router", "register_blueprint", "mount") and node.args and isinstance(node.func, ast.Attribute):
            mount, host = name == "mount" and len(node.args) > 1, node.func.value
            prefix = (text_of(node.args[0], self.names) or "") if mount else self._keyword(node, "prefix", "url_prefix")
            router = self.router(host.id, scopes) if isinstance(host, ast.Name) else None
            self.mounts.append((scopes[-1] if scopes else "", router or "", node.args[1 if mount else 0], prefix))
            return
        sent = self._sent(node)
        path = text_of(sent[1], self.names) if sent else None
        if sent and path and _PATH.match(path) and " " not in path:
            self.calls.append((sent[0], path, self.path, node.lineno))


class _Files(dict[str, _File]):
    """All files of a repo, with a quick way to find the one a module name means."""

    def __init__(self) -> None:
        super().__init__()
        self.ends: dict[str, list[str]] = {}

    def add(self, file: _File) -> None:
        self[file.path] = file
        last = file.path.removesuffix(".py").removesuffix("/__init__").rsplit("/", 1)[-1]
        self.ends.setdefault(last, []).append(file.path)


def _dotted(module: str, name: str) -> str:
    return f"{module}{'' if module.endswith('.') or not module else '.'}{name}" if name else module


def scan(sources: dict[str, str]) -> tuple[list[Found], list[Made]]:
    files = _Files()
    for path, text in sources.items():
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # a repo's own odd escapes are not our news
                files.add(_File(path, ast.parse(text)))
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
    own = {path: dict(file.names) for path, file in files.items()}
    for file in files.values():
        for local, (module, name) in file.imports.items():
            home = _module(module, file.path, files) if name.isupper() or name.startswith("_") else None
            if home and name in own[home.path]:
                file.names.setdefault(local, own[home.path][name])
            source = _module(_dotted(module, name), file.path, files)
            for constant, text in own[source.path].items() if source else ():
                file.names.setdefault(f"{local}.{constant}", text)
        file.read()
    parents: dict[Key, list[Mount]] = {}
    for mount in (m for f in files.values() for m in _mounts(f, files)):
        parents.setdefault(mount.child, []).append(mount)
    routes = [
        (method, prefix + route, handler, path, line)
        for path, file in files.items()
        for router, method, route, handler, line in file.routes
        for prefix in _prefixes((path, router), files, parents, 0)
    ]
    return routes, [c for f in files.values() for c in f.calls]


def _prefixes(key: Key, files: _Files, parents: dict[Key, list[Mount]], depth: int) -> list[str]:
    own = files[key[0]].routers.get(key[1], "")
    above = parents.get(key, [])
    if not above or depth > 5:
        return [own]
    found = [up + m.prefix + own for m in above for up in _prefixes(m.host, files, parents, depth + 1)]
    return list(dict.fromkeys(found))[:4]


def _mounts(file: _File, files: _Files) -> Iterator[Mount]:
    for scope, host, target, prefix in file.mounts:
        child = _resolve(target, scope, file, files)
        if child and child != (file.path, host):
            yield Mount((file.path, host), child, prefix)


def _resolve(target: ast.expr, scope: str, file: _File, files: _Files) -> Key | None:
    """Which router `router`, `pause.router` or `build_router(...)` means."""
    made = isinstance(target, ast.Call)
    node = target.func if isinstance(target, ast.Call) else target
    home: _File | None = file
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        module, name = file.imports.get(node.value.id, ("", ""))
        home, wanted = _module(_dotted(module, name), file.path, files), node.attr
    elif isinstance(node, ast.Name) and node.id in file.imports:
        module, wanted = file.imports[node.id]
        home = _module(module, file.path, files)
    elif isinstance(node, ast.Name):
        wanted = node.id
    else:
        return None
    if home is None:
        return None
    router = home.factories.get(wanted) if made else home.router(wanted, [scope] if home is file else [])
    return (home.path, router) if router else None


def _module(name: str, near: str, files: _Files) -> _File | None:
    level = len(name) - len(name.lstrip("."))
    tail = name.lstrip(".").replace(".", "/")
    if level:
        spot = "/".join([*near.split("/")[:-level], *([tail] if tail else [])])
        return next((files[f] for f in (f"{spot}.py", f"{spot}/__init__.py") if f in files), None)
    if not tail:
        return None
    fits = [f for f in files.ends.get(tail.rsplit("/", 1)[-1], []) if f"/{f}".endswith((f"/{tail}.py", f"/{tail}/__init__.py"))]
    return files[min(fits, key=len)] if fits else None
