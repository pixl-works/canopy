"""Addresses in TypeScript and JavaScript calls, also when they are put together from constants and class fields.

`http.get(this.url + '/' + id)` with `url = environment.API + 'owners'` is an ordinary way to call a route.
Text is read, never run, and whatever is not a plain string becomes a placeholder.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import NamedTuple

_WHERE = re.compile(r"^([ \t]*)(?:[\w$]+[ \t]+)*?([\w$]+)[ \t]*(?::[ \t]*[\w$<>\[\]| ]+)?[ \t]*=[ \t\n]*(?=[`'\"\w$])", re.M)
# const at = (id: string) => `/users/${id}`, or a function that only returns that
_HELPER = re.compile(
    r"^([ \t]*)(?:export[ \t]+)?(?:(?:const|let)[ \t]+([\w$]+)[ \t]*=[ \t]*(\([^()\n]*\)|[\w$]+)[ \t]*(?::[ \t]*string[ \t]*)?"
    r"=>\s*"
    r"|function[ \t]+([\w$]+)(\([^()\n]*\))[^{\n]*\{\s*return[ \t]+)(?=[`'\"])",
    re.M,
)
_NOTE = re.compile(r"\s//[^\n'\"`]*")
_CALL = re.compile(r"([\w$]+)\(")
_ENTRY = re.compile(r"(?:^|[{,])\s*['\"]?([\w$]+)['\"]?\s*:\s*(['\"`])([^'\"`\n$]*/[^'\"`\n$]*)\2", re.M)
_NAME = re.compile(r"[\w$]+(?:\??\.[\w$]+)*$")
_FALLBACK = re.compile(r"(?:\?\?|\|\|)\s*('[^']*'|\"[^\"]*\"|`[^`]*`)$")
_OPEN, _CLOSE = "([{", ")]}"
MAX_ARGUMENT = 400


class _Kept(NamedTuple):
    at: int
    indent: int
    value: str


def _end(text: str, at: int, stop: str) -> int:
    """Where the code that starts at `at` ends: at a stop sign or closing bracket, minding strings and nested brackets."""
    depth, quote, i = 0, "", at
    end = min(len(text), at + MAX_ARGUMENT)
    while i < end:
        c = text[i]
        if quote:
            i += c == "\\"
            quote = "" if c == quote else quote
        elif c in "'\"`":
            quote = c
        elif not depth and (c in stop or c in _CLOSE):
            break
        else:
            depth += (c in _OPEN) - (c in _CLOSE)
        i += 1
    return min(i, end)


def argument(text: str, at: int) -> str:
    """The first argument of a call, from just after its bracket."""
    return text[at : _end(text, at, ",")].strip()


def others(text: str, at: int) -> str:
    """The rest of a call after its first argument, up to the bracket that closes it. The next call is not part of it."""
    return text[at : _end(text, at, "")]


def choices(code: str) -> list[str]:
    """All that `one ? 'a' : 'b'` can turn into, or just the code itself."""
    code = code.strip()
    while code[:1] == "(" and _end(code, 1, "") == len(code) - 1:
        code = code[1:-1].strip()
    ask, deep, i = -1, 0, 0
    while True:
        i = _end(code, i, "?:")
        if code[i : i + 2] in ("??", "?."):
            i += 2
            continue
        if code[i : i + 1] not in ("?", ":") or (code[i] == ":" and not deep):
            return [code]
        deep += 1 if code[i] == "?" else -1
        ask = i if ask < 0 else ask
        if not deep:
            return [*choices(code[ask + 1 : i]), *choices(code[i + 1 :])]
        i += 1


def _statement(text: str, at: int) -> str:
    """The value being assigned. It may go on over several lines as long as a plus joins them."""
    end = _end(text, at, ";,\n")
    while text[end : end + 1] == "\n" and (text[at:end].rstrip().endswith("+") or text[end:].lstrip().startswith("+")):
        end = _end(text, end + len(text[end:]) - len(text[end:].lstrip()), ";,\n")
    return _NOTE.sub("", text[at:end]).strip()


def _pieces(code: str, sign: str = "+") -> list[str]:
    """Split at every plus (or comma) that is not inside a string or a bracket."""
    out, at = list[str](), 0
    while at < len(code):
        end = _end(code, at, sign)
        out.append(code[at:end].strip())
        at = end + 1
    return out


def shared(sources: dict[str, str]) -> dict[str, str]:
    """Addresses kept in settings objects, such as `API_URL: 'https://x/api/'`. Only names that always mean one path."""
    found: dict[str, set[str]] = defaultdict(set)
    for text in sources.values():
        for m in _ENTRY.finditer(text):
            found[m[1]].add(re.sub(r"^[a-z]+://[^/]*", "", m[3]) or "/")
    return {name: values.pop() for name, values in found.items() if len(values) == 1}


class Addresses:
    """What the names in one file stand for."""

    def __init__(self, text: str, settings: dict[str, str]) -> None:
        self.text = text
        self.settings = settings
        self.kept: dict[str, list[_Kept]] = defaultdict(list)
        self.helpers: dict[str, list[tuple[_Kept, str]]] = defaultdict(list)
        self._given: dict[str, str | None] = {}  # parameters of the helper being read; None can be anything
        for m in _HELPER.finditer(text):
            kept = _Kept(m.start(), len(m[1]), _statement(text, m.end()))
            self.helpers[m[2] or m[4]].append((kept, m[3] or m[5]))
        for m in _WHERE.finditer(text):
            code = _statement(text, m.end())
            if "'" in code or '"' in code or "`" in code or _NAME.match(code):
                self.kept[m[2]].append(_Kept(m.start(), len(m[1]), code))

    def read(self, code: str, at: int, deep: int = 0) -> str:
        """The address some code stands for, or nothing when no part of it is a known string."""
        known, out = False, ""
        for piece in _pieces(code):
            text = self._piece(piece, at, deep)
            known = known or text is not None
            if text and out == "${x}" and not text.startswith(("/", "$")):
                out += "/"  # an unknown base: `BASE + 'owners'` means BASE/owners
            out += "${x}" if text is None else text
        return out if known else ""

    def _piece(self, code: str, at: int, deep: int) -> str | None:
        if code[:1] == "(" and _end(code, 1, "") == len(code) - 1:  # `get((this.url + '/' + id))`
            return self.read(code[1:-1], at, deep + 1) or None if deep <= 3 else None
        fallback = _FALLBACK.search(code)  # `import.meta.env.API ?? '/api'`
        code = fallback[1] if fallback else code
        if len(code) > 1 and code[0] in "'\"" and code[-1] == code[0]:
            return code[1:-1]
        if len(code) > 1 and code[0] == "`" and code[-1] == "`":
            return re.sub(r"\$\{([^}]*)\}", lambda m: self._name(m[1].strip(), at, deep) or "${x}", code[1:-1])
        return self._name(code, at, deep)

    def _name(self, code: str, at: int, deep: int) -> str | None:
        call = _CALL.match(code)
        if call and call[1] in self.helpers and deep <= 3 and _end(code, call.end(), "") == len(code) - 1:
            return self._help(call[1], code[call.end() : -1], at, deep)
        if code in self._given:
            return self._given[code]
        if deep > 3 or not _NAME.match(code) or re.split(r"\W", code)[0] in self._given:
            return None
        owner, _, name = code.replace("?", "").rpartition(".")
        if owner in ("", "this"):
            found = [k for k in self.kept[name] if (owner or self._reaches(k, at))] if name in self.kept else []
            before = [k for k in found if k.at < at]
            if found:
                best = before[-1] if before else found[0]
                return self.read(best.value, best.at, deep + 1) or None
        return self.settings.get(name) if owner != "this" else None

    def _help(self, name: str, arguments: str, at: int, deep: int) -> str | None:
        """What a helper returns for these arguments: `listPath(ORDERS, 20)` starts with whatever ORDERS stands for."""
        near = [found for found in self.helpers[name] if self._reaches(found[0], at)]
        if not near:
            return None
        helper, takes = next((found for found in reversed(near) if found[0].at < at), near[0])
        given: dict[str, str | None] = dict.fromkeys(re.findall(r"[\w$]+", takes))
        for wanted, code in zip(_pieces(takes.removeprefix("(").removesuffix(")"), ","), _pieces(arguments, ","), strict=False):
            given[re.split(r"[^\w$]", wanted)[0]] = self.read(code, at, deep + 1) or None
        before, self._given = self._given, given
        try:
            return self.read(helper.value, helper.at, deep + 1) or None
        finally:
            self._given = before

    def _reaches(self, kept: _Kept, at: int) -> bool:
        """A name inside a function is unknown after the bracket that closes it."""
        if not kept.indent:
            return True
        return kept.at < at and not re.search(rf"^[ \t]{{0,{kept.indent - 1}}}\}}", self.text[kept.at : at], re.M)
