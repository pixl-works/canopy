"""Which HTTP routes a repo serves, which ones it calls, and which packages it shares.

Repos are only ever joined through these declared contracts, never because two names look alike.
Everything here reads text. Nothing from the repo is imported or executed.
"""

from __future__ import annotations

import json
import re
import tomllib
from typing import TYPE_CHECKING, NamedTuple

import yaml

from canopy import js_addresses, python_routes
from canopy.bundle import Call, Route, is_test

if TYPE_CHECKING:
    from pathlib import Path

    from canopy.bundle import Bundle

METHODS = ("get", "post", "put", "patch", "delete")
_VERB = "GET|POST|PUT|PATCH|DELETE"
_SKIP = re.compile(r"(^|/)(node_modules|dist|build|target|vendor|\.venv|\.git)/|\.min\.js$|\.d\.ts$|\.gen\.|(^|/)schema\.ts$")
MAX_FILE = 1_000_000


class Served(NamedTuple):
    method: str
    path: str
    handler: str
    file: str
    line: int


class Called(NamedTuple):
    method: str
    path: str
    file: str
    line: int


def clean(path: str) -> str:
    """One spelling per path: no host, no query, no trailing slash, and every placeholder is {}."""
    path = re.sub(r"^[a-z]+://[^/]*", "", path.strip())
    path = re.sub(r"\$\{[^}]*\}|\{[^}]*\}|<[^>]*>|(?<=/):\w+(\([^)]*\))?", "{}", path)
    path = re.split(r"[?#]", path)[0]
    path = re.sub(r"^(\{\})+(?=/)", "", path)  # `${BASE}/api/x`: the base is an address, not a segment
    path = re.sub(r"(?<=[^/{}])\{\}$", "", path)  # `/runs${query}`: a glued-on ending is a query string
    return "/" + "/".join(part for part in path.split("/") if part)


def join(*parts: str) -> str:
    return "/" + "/".join(p for part in parts for p in part.split("/") if p)


def line_of(text: str, at: int) -> int:
    return text.count("\n", 0, at) + 1


# ---- TypeScript and JavaScript -------------------------------------------------------------------------------------

_TEXT = r"[`'\"]((?:\$\{[^}]*\}|https?://)?/?[^`'\"\n]*)[`'\"]"
_JS_SERVER = re.compile(rf"\b(app|server|fastify|router|\w*Router)\.(get|post|put|patch|delete)\(\s*{_TEXT}\s*,")
_JS_VERB = re.compile(rf"\b([\w$]+(?:\(\))?)\s*\.\s*({_VERB}|get|post|put|patch|delete)\s*(?:<[^;(]*?>)?\(\s*(?=[`'\"\w$(])")
_JS_PLAIN = re.compile(
    r"\b((?:\w*(?:[Ff]etch|[Rr]equest|[Aa]pi|[Hh]ttp|axios)\w*|get|post|put|patch|del)(?:Json|JSON)?)\s*(?:<[^;(]*?>)?\(\s*(?=[`'\"\w$(])"
)
_NEST_CLASS = re.compile(r"@Controller\(\s*(?:[`'\"]([^`'\"]*)[`'\"])?")
_NEST_VERB = re.compile(
    r"@(Get|Post|Put|Patch|Delete)\(\s*(?:[`'\"]([^`'\"]*)[`'\"])?\s*\)(?:\s*@\w+\([^)]*\))*\s*(?:async\s+)?(\w+)\s*\("
)
_SERVERS = {"app", "server", "fastify", "router"}
# export async function readJson(path: string, ...) or const readJson = async (url: string, ...) =>
_JS_SENDER = re.compile(
    r"\b(?:function[ \t]+([\w$]+)[ \t]*(?:<[^({]*>)?|(?:const|let)[ \t]+([\w$]+)[ \t]*=[ \t]*(?:async[ \t]*)?(?:<[^({]*>)?)"
    r"\(\s*(path|pathname|url|uri|endpoint|route|href|address)\b"
)
_JS_NEXT = re.compile(r"^(?:export\b|(?:async[ \t]+)?function\b|const\b|let\b|class\b)", re.M)


def _looks_like_path(text: str) -> bool:
    return bool(re.match(r"^(https?://[^/]+|\$\{[^}]*\})?/[\w{$:\[-]", text)) and " " not in re.sub(r"\$\{[^}]*\}", "", text)


def senders(sources: dict[str, str]) -> dict[str, str]:
    """A repo's own helpers that send a request to the address they are given, with the method they always use.

    Many front ends never call `fetch` in a page but `readJson('/api/orders')`. A helper counts when its first parameter is
    an address and it hands that on to something that sends, or to another such helper.
    """
    bodies: dict[str, tuple[str, str, str]] = {}
    for text in sources.values():
        for m in _JS_SENDER.finditer(text):
            stop = _JS_NEXT.search(text, m.end())
            bodies[m[1] or m[2]] = (m[3], text[m.end() : stop.start() if stop else None], text)
    found: dict[str, str] = {}
    while True:
        known = "|".join(map(re.escape, sorted(found)))
        sends = rf"(?<![\w$])({known + '|' if known else ''}\w*(?:[Ff]etch|[Rr]equest|axios)\w*)\s*(?:<[^;(]*?>)?\(\s*"
        new = dict[str, str]()
        for name, (given, body, text) in bodies.items():
            hit = re.search(rf"{sends}{given}\b", body) if name not in found else None
            if hit:
                kept = re.search(r"\bmethod\s*:\s*([\w$]+)\b(?!\s*\()", body)
                constant = re.search(rf"\b{re.escape(kept[1])}\s*(?::[^=\n]*)?=\s*['\"]({_VERB})['\"]", text) if kept else None
                written = re.search(rf"\bmethod\s*:\s*['\"]({_VERB})['\"]", body)
                new[name] = written[1] if written else constant[1] if constant else found.get(hit[1], "")
        if not new:
            return found
        found |= new


def javascript(
    text: str, file: str, settings: dict[str, str] | None = None, own: dict[str, str] | None = None
) -> tuple[list[Served], list[Called]]:
    served, called, taken = list[Served](), list[Called](), set[int]()
    own = {name: method for name, method in (own or {}).items() if name in text}
    names_of_own = "|".join(map(re.escape, sorted(own)))
    helped = re.finditer(rf"(?<![\w$])({names_of_own})\s*(?:<[^;(]*?>)?\(\s*(?=[`'\"\w$(])", text) if own else ()
    for m in _JS_SERVER.finditer(text):
        if m[3].startswith("/"):
            served.append(Served(m[2].upper(), clean(m[3]), "", file, line_of(text, m.start())))
            taken.add(m.start(3) - 1)
    prefix = _NEST_CLASS.search(text)
    if prefix:
        for m in _NEST_VERB.finditer(text):
            path = clean(join(prefix[1] or "", m[2] or ""))
            served.append(Served(m[1].upper(), path, m[3], file, line_of(text, m.start(3))))
    names = js_addresses.Addresses(text, settings or {})
    for m in [*helped, *_JS_VERB.finditer(text), *_JS_PLAIN.finditer(text)]:
        if m.end() in taken or m[1] in _SERVERS:
            continue
        code = js_addresses.argument(text, m.end())
        for path in {names.read(choice, m.end()) for choice in js_addresses.choices(code)}:
            if not _looks_like_path(path):
                continue
            after = m.end() + len(code)
            method = m[2].upper() if m.re is _JS_VERB else _js_method(m[1], text[after : after + 240])
            if method == "GET" and m.re not in (_JS_VERB, _JS_PLAIN):
                method = own[m[1]] or method
            called.append(Called(method, clean(path), file, line_of(text, m.start())))
            taken.add(m.end())
    return served, called


def _js_method(name: str, rest: str) -> str:
    named = re.match(r"(post|put|patch|del|delete)", name)
    if named:
        return {"del": "DELETE"}.get(named[1], named[1].upper())
    second = re.match(rf"\s*,\s*[`'\"]({_VERB})[`'\"]", rest)  # a wrapper like `api(path, 'POST', body)`
    if second:
        return second[1].upper()
    ending = re.search(r"\n\s*\}?\s*\)|\)\s*;", rest)
    option = re.search(rf"\bmethod\s*:\s*[`'\"]({_VERB})", rest[: ending.end() if ending else None], re.I)
    return option[1].upper() if option else "GET"


# ---- Java and Kotlin -----------------------------------------------------------------------------------------------

_ARGS = r"(\((?:[^()\"]|\"[^\"]*\"|\([^()]*\))*\))?"
_SPRING = re.compile(rf"@(Get|Post|Put|Patch|Delete|Request)Mapping\b\s*{_ARGS}")
_JAXRS = re.compile(rf"@({_VERB})\b(?!\w)")
_JAX_PATH = re.compile(r"@Path\(\s*\"([^\"]*)\"\s*\)")
_NOTES = re.compile(rf"\s*@[\w.]+\s*{_ARGS}")
_REST = re.compile(r"\.(getFor\w+|postFor\w+|patchFor\w+|exchange|put|delete)\(\s*([^;]{0,240})")
_WEB = re.compile(r"\.(get|post|put|patch|delete)\(\)\s*\.uri\(\s*([^;]{0,240})")


def _java_paths(args: str) -> list[str]:
    """The path strings of a mapping annotation, without produces, consumes, params and headers."""
    named = re.search(r"\b(?:value|path)\s*=\s*(\{[^}]*\}|\"[^\"]*\")", args)
    if named:
        return re.findall(r"\"([^\"]*)\"", named[1]) or [""]
    if re.match(r"\(\s*\w+\s*=", args):
        return [""]
    first = re.match(r"\(\s*(\{(?:\s*\"[^\"]*\"\s*,?)*\}|\"[^\"]*\")", args)
    return re.findall(r"\"([^\"]*)\"", first[1]) if first else [""]


def _java_method(kind: str, args: str) -> str:
    if kind != "Request":
        return kind.upper()
    named = re.search(r"\bmethod\s*=\s*\{?\s*(?:RequestMethod\.)?(\w+)", args)
    return named[1].upper() if named else "ANY"


def _java_next(text: str, at: int) -> tuple[bool, str]:
    """What an annotation sits on: (is it a type?, method name)."""
    while note := _NOTES.match(text, at):
        at = note.end()
    head = text[at : at + 400]
    kind = re.match(r"[\w\s]*\b(class|interface|object)\s+\w+", head)
    if kind and "(" not in kind[0]:
        return True, ""
    name = re.search(r"(\w+)\s*\(", head)
    return False, name[1] if name else ""


def java(text: str, file: str) -> tuple[list[Served], list[Called]]:
    served, called = list[Served](), list[Called]()
    prefixes, feign = [""], "@FeignClient" in text
    for m in _SPRING.finditer(text):
        args = m[2] or ""
        on_type, name = _java_next(text, m.end())
        if on_type:
            prefixes = _java_paths(args)
            continue
        for path in (clean(join(a, b)) for a in prefixes for b in _java_paths(args)):
            line = line_of(text, m.start())
            if feign:
                called.append(Called(_java_method(m[1], args), path, file, line))
            else:
                served.append(Served(_java_method(m[1], args), path, name, file, line))
    served += _jaxrs(text, file)
    for m in [*_REST.finditer(text), *_WEB.finditer(text)]:
        path = _java_text(m[2])
        if path:
            called.append(Called(_rest_method(m[1], m[2]), clean(path), file, line_of(text, m.start())))
    return served, called


def _jaxrs(text: str, file: str) -> list[Served]:
    if "@Path" not in text:
        return []
    first = _JAX_PATH.search(text)
    prefix = first[1] if first and _java_next(text, first.end())[0] else ""
    out = []
    for m in _JAXRS.finditer(text):
        start = max(text.rfind(c, 0, m.start()) for c in ";{}") + 1
        name = _java_next(text, m.end())[1]
        block = text[start : m.end() + 300].split(f" {name}(", maxsplit=1)[0] if name else text[start : m.end()]
        own = _JAX_PATH.search(block)
        out.append(Served(m[1], clean(join(prefix, own[1] if own else "")), name, file, line_of(text, m.start())))
    return out


def _java_text(args: str) -> str:
    """The first argument as a path: string pieces joined, anything else becomes a placeholder."""
    first = re.match(r"((?:\"[^\"]*\"|[^,\"()]|\((?:[^()]|\([^()]*\))*\))*)", args)
    pieces = [p.strip() for p in re.findall(r"\"[^\"]*\"|[^\"+]+", first[1] if first else "") if p.strip()]
    text = "".join(p.strip('"') if p.startswith('"') else "{x}" for p in pieces)
    return text if re.search(r"/\w", re.sub(r"^https?://", "", text)) and " " not in text else ""


def _rest_method(name: str, args: str) -> str:
    if name == "exchange":
        named = re.search(rf"HttpMethod\.({_VERB})", args)
        return named[1] if named else "ANY"
    return re.sub(r"For\w+", "", name).upper()


# ---- OpenAPI and packages ------------------------------------------------------------------------------------------


class Operation(NamedTuple):
    method: str
    path: str  # with the base path of the file
    name: str
    tag: str


def openapi(path: Path) -> list[Operation]:
    """Every operation in an OpenAPI or Swagger file."""
    try:
        raw = path.read_text("utf-8", "replace")
        body = json.loads(raw) if path.suffix == ".json" else yaml.load(raw, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))  # noqa: S506
    except (OSError, ValueError, yaml.YAMLError, RecursionError):
        return []
    if not isinstance(body, dict) or not ("openapi" in body or "swagger" in body) or not isinstance(body.get("paths"), dict):
        return []
    servers = body.get("servers")
    first = servers[0].get("url", "") if isinstance(servers, list) and servers and isinstance(servers[0], dict) else ""
    base = str(body.get("basePath") or first or "")
    base = re.sub(r"^[a-z]+://[^/]*", "", base)
    out = []
    for route, operations in body["paths"].items():
        for method, detail in (operations or {}).items():
            if method in METHODS and isinstance(detail, dict):
                full = clean(join("" if "{" in base else base, str(route)))
                tags = detail.get("tags")
                tag = str(tags[0]) if isinstance(tags, list) and tags else ""
                out.append(Operation(method.upper(), full, str(detail.get("operationId") or ""), tag))
    return out


def with_openapi(served: list[Served], operations: list[Operation]) -> list[Served]:
    """Give routes found in code the full path from the OpenAPI file, matched by ending or by operation name.

    An operation without any handler in this repo is ignored: a client may carry the server's file just to read it.
    """
    known = {(s.method, s.path) for s in served}
    full = [op for op in operations if (op.method, op.path) not in known]
    out = []
    for route in served:
        fits = [op for op in full if op.method in (route.method, "ANY") and _same_route(route, op)]
        out.append(route._replace(path=fits[0].path) if len(fits) == 1 else route)
    return out


def _same_route(route: Served, op: Operation) -> bool:
    ends = route.path != "/" and op.path.endswith(route.path)
    named = bool(route.handler) and (op.name == route.handler or op.name.startswith(route.handler + "_"))
    return (ends and named) or (named and route.path == "/") or (ends and not op.name)


_GENERATED = re.compile(r"\b(?:class|object)\s+\w+[^{;]*?(?:\bimplements\b|:)[^{;]*?\b(\w+Api)(?:Delegate|Service)?\b[^{;]*\{")
_JAVA_METHOD = re.compile(r"\b(?:public|override|suspend)\s[^;={}()]*?\b(\w+)\s*\(")


def _plain(name: str) -> str:
    return re.sub(r"[\W_]", "", name).lower()


def contract_first(sources: dict[str, str], operations: list[Operation], served: list[Served]) -> list[Served]:
    """Routes that only the OpenAPI file declares: a controller implements the interface generated from it."""
    homes: dict[str, list[tuple[str, str, int]]] = {}
    for path, text in sources.items():
        kind = _GENERATED.search(text) if path.endswith((".java", ".kt")) and not is_test(path) else None
        for m in _JAVA_METHOD.finditer(text) if kind else ():
            homes.setdefault(_plain(m[1]), []).append((_plain(kind[1]) if kind else "", path, m.start(1)))
    known = {(s.method, s.path) for s in served}
    out = []
    for op in operations:
        found = homes.get(_plain(op.name), []) if op.name and (op.method, op.path) not in known else []
        tagged = [home for home in found if home[0] == _plain(op.tag) + "api"]
        found = tagged or found
        if len({path for _, path, _ in found}) == 1:
            _, path, at = found[0]
            name = re.match(r"\w+", sources[path][at:])
            out.append(Served(op.method, op.path, name[0] if name else "", path, line_of(sources[path], at)))
    return out


def packages(root: Path, files: list[str]) -> tuple[list[str], list[str]]:
    """Package names this repo publishes, and names it depends on."""
    gives, needs = set[str](), set[str]()
    for path in files:
        name = path.rsplit("/", 1)[-1]
        if _SKIP.search(path) or name not in ("package.json", "pyproject.toml", "pom.xml"):
            continue
        try:
            text = (root / path).read_text("utf-8", "replace")
            {"package.json": _npm, "pyproject.toml": _python, "pom.xml": _maven}[name](text, gives, needs)
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    return sorted(gives), sorted(needs - gives)


def _npm(text: str, gives: set[str], needs: set[str]) -> None:
    body = json.loads(text)
    if body.get("name"):
        gives.add(f"npm:{body['name']}")
    for group in ("dependencies", "devDependencies", "peerDependencies"):
        needs |= {f"npm:{name}" for name in body.get(group) or {}}


def _python(text: str, gives: set[str], needs: set[str]) -> None:
    project = tomllib.loads(text).get("project") or {}
    if project.get("name"):
        gives.add("pypi:" + re.sub(r"[-_.]+", "-", project["name"]).lower())
    for need in project.get("dependencies") or []:
        name = re.match(r"[\w.-]+", need)
        if name:
            needs.add("pypi:" + re.sub(r"[-_.]+", "-", name[0]).lower())


def _maven(text: str, gives: set[str], needs: set[str]) -> None:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    pair = r"<groupId>\s*([^<\s]+)\s*</groupId>\s*<artifactId>\s*([^<\s]+)\s*</artifactId>"
    needs |= {f"maven:{g}:{a}" for g, a in re.findall(rf"<dependency>\s*{pair}", text)}
    parent = re.search(rf"<parent>\s*{pair}", text)
    own = re.sub(r"<(parent|dependencies|dependencyManagement|build|profiles)>.*?</\1>", "", text, flags=re.S)
    artifact, group = re.search(r"<artifactId>\s*([^<\s]+)", own), re.search(r"<groupId>\s*([^<\s]+)", own)
    if artifact:
        gives.add(f"maven:{group[1] if group else parent[1] if parent else ''}:{artifact[1]}")


# ---- Putting it into the bundle ------------------------------------------------------------------------------------


def scan(root: Path, bundle: Bundle) -> None:
    """Add routes, calls and packages to a bundle that already has files and symbols."""
    served, called, sources, operations = list[Served](), list[Called](), dict[str, str](), list[Operation]()
    for file in root.rglob("*"):
        path = file.relative_to(root).as_posix()
        if _SKIP.search(path) or not file.is_file() or file.stat().st_size > MAX_FILE * 5:
            continue
        if re.search(r"(openapi|swagger|api-docs)[^/]*\.(json|ya?ml)$|(^|/)api\.ya?ml$", path, re.I):
            operations += openapi(file)
        elif file.stat().st_size <= MAX_FILE and file.suffix in (".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".java", ".kt"):
            sources[path] = file.read_text("utf-8", "replace")
    pages = {p: t for p, t in sources.items() if not p.endswith((".py", ".java", ".kt")) and not is_test(p)}
    settings, own = js_addresses.shared(pages), senders(pages)
    for path, text in sources.items():
        if not path.endswith(".py"):
            one, two = java(text, path) if path.endswith((".java", ".kt")) else javascript(text, path, settings, own)
            served += one
            called += two
    routes, calls = python_routes.scan({p: t for p, t in sources.items() if p.endswith(".py")})
    served += [Served(m, clean(p), h, f, n) for m, p, h, f, n in routes]
    called += [Called(m, clean(p), f, n) for m, p, f, n in calls]
    served = with_openapi([s for s in served if not is_test(s.file)], operations)
    _attach(bundle, served + contract_first(sources, operations, served), called)
    names = [
        p for p in _manifests(root) if not is_test(p) and not re.search(r"(^|/)(fixtures?|examples?|samples?|templates?)/", p)
    ]
    bundle.provides, bundle.needs = packages(root, names)


def _manifests(root: Path) -> list[str]:
    """Package files at the top or up to two folders down, so monorepos count and buried sample projects do not."""
    names = ("package.json", "pyproject.toml", "pom.xml")
    return [p.relative_to(root).as_posix() for depth in ("", "*/", "*/*/") for n in names for p in root.glob(depth + n)]


def _attach(bundle: Bundle, served: list[Served], called: list[Called]) -> None:
    number = {f.path: i for i, f in enumerate(bundle.files)}
    inside: dict[int, list[int]] = {}
    for i, symbol in enumerate(bundle.symbols):
        inside.setdefault(symbol.file, []).append(i)

    def owner(file: int, line: int, name: str = "") -> int:
        own = [i for i in inside.get(file, []) if bundle.symbols[i].kind != "file"]
        if name:
            near = [i for i in own if bundle.symbols[i].name == name]
            if near:
                return min(near, key=lambda i: abs(bundle.symbols[i].start - line))
        around = [i for i in own if bundle.symbols[i].start <= line <= bundle.symbols[i].end]
        code = [i for i in around if bundle.symbols[i].kind in ("function", "method", "component")] or around
        if code:
            return min(code, key=lambda i: bundle.symbols[i].end - bundle.symbols[i].start)
        return next((i for i in inside.get(file, []) if bundle.symbols[i].kind == "file"), -1)

    for s in dict.fromkeys(served):
        if s.file in number:
            at = number[s.file]
            bundle.routes.append(Route(s.method, s.path, owner(at, s.line, s.handler), at, s.line))
    for c in dict.fromkeys(called):
        if c.file in number:
            at = number[c.file]
            bundle.calls.append(Call(c.method, c.path, owner(at, c.line), at, c.line))
