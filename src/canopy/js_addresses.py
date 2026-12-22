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
    r"^[ \t]*(?:export[ \t]+)?(?:(?:const|let)[ \t]+([\w$]+)[ \t]*=[ \t]*(?:\([^()\n]*\)|[\w$]+)[ \t]*(?::[ \t]*string[ \t]*)?"
    r"=>\s*"
    r"|function[ \t]+([\w$]+)\([^()\n]*\)[^{\n]*\{\s*return[ \t]+)(?=[`'\"])",
    re.M,
)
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


def choices(code: str) -> list[str]:
    """Both sides of `one ? 'a' : 'b'`, or just the code itself."""
    ask = _end(code, 0, "?")
    while code[ask : ask + 2] in ("??", "?."):
        ask = _end(code, ask + 2, "?")
    if code[ask : ask + 1] != "?":
        return [code]
    other = _end(code, ask + 1, ":")
    return [code[ask + 1 : other].strip(), *choices(code[other + 1 :].strip())]


def _statement(text: str, at: int) -> str:
    """The value being assigned. It may go on over several lines as long as a plus joins them."""
    end = _end(text, at, ";,\n")
    while text[end : end + 1] == "\n" and (text[at:end].rstrip().endswith("+") or text[end:].lstrip().startswith("+")):
        end = _end(text, end + len(text[end:]) - len(text[end:].lstrip()), ";,\n")
    return text[at:end].strip()


def _pieces(code: str) -> list[str]:
    """Split at every plus that is not inside a string or a bracket."""
    out, at = list[str](), 0
    while at < len(code):
        end = _end(code, at, "+")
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
        self.helpers = {m[1] or m[2]: _Kept(m.start(), 0, _statement(text, m.end())) for m in _HELPER.finditer(text)}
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
            helper = self.helpers[call[1]]
            return self.read(helper.value, helper.at, deep + 1) or None
        if deep > 3 or not _NAME.match(code):
            return None
        owner, _, name = code.replace("?", "").rpartition(".")
        if owner in ("", "this"):
            found = [k for k in self.kept[name] if (owner or self._reaches(k, at))] if name in self.kept else []
            before = [k for k in found if k.at < at]
            if found:
                best = before[-1] if before else found[0]
                return self.read(best.value, best.at, deep + 1) or None
        return self.settings.get(name) if owner != "this" else None

    def _reaches(self, kept: _Kept, at: int) -> bool:
        """A name inside a function is unknown after the bracket that closes it."""
        if not kept.indent:
            return True
        return kept.at < at and not re.search(rf"^[ \t]{{0,{kept.indent - 1}}}\}}", self.text[kept.at : at], re.M)
