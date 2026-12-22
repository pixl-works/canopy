"""Everything Canopy asks git for.

It works on its own copy and never runs anything that comes with a repo: no hooks, submodules, LFS or diff tools.
Logins come from the saved hosts, and otherwise from whatever git on this machine already uses.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import TYPE_CHECKING

from canopy import hosts
from canopy.bundle import Change, Touched, is_test
from canopy.store import without_secrets

if TYPE_CHECKING:
    from collections.abc import Mapping

GIT = shutil.which("git") or "git"
_SAFE = [
    f"-c core.hooksPath={os.devnull}",
    "-c core.autocrlf=false",
    "-c core.longpaths=true",
    "-c core.symlinks=false",
    "-c core.fsmonitor=false",
    "-c core.quotePath=false",
    "-c advice.detachedHead=false",
]
_DIFF = ["diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "--unified=0"]
_FIX = re.compile(r"\b(bug ?fix|hot ?fix|fix(e[sd])?|bugs?|revert(s|ed)?|regressions?|defects?|incidents?)\b", re.I)
_NOT_CODE = re.compile(r"(^|/)(package-lock\.json|pnpm-lock\.yaml|yarn\.lock|uv\.lock|poetry\.lock)$|\.(md|svg|lock|snap)$")
_ADDRESS = re.compile(r"^(https?://[^\s@]+|ssh://\S+|[\w.-]+@[\w.-]+:\S+)$")
BRANCH_DAYS = 120
BRANCH_LIMIT = 40

Hunk = tuple[int, int, int, int]


class GitError(Exception):
    """Carries git's own words."""


def git(
    *args: str, cwd: Path | None = None, timeout: int = 600, ok: tuple[int, ...] = (0,), extra: Mapping[str, str] | None = None
) -> str:
    env = {
        **{
            k: v for k, v in without_secrets().items() if not k.startswith(("GIT_TRACE", "GIT_CURL_VERBOSE"))
        },  # these print logins
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_LFS_SKIP_SMUDGE": "1",
        "GIT_ALLOW_PROTOCOL": "https:http:ssh:file",
        "GIT_OPTIONAL_LOCKS": "0",
        "LC_ALL": "C",
        **(extra or {}),
    }
    flags = [part for flag in _SAFE for part in flag.split(" ", 1)]
    try:
        done = subprocess.run(  # noqa: S603 - fixed argv, no shell
            [GIT, *flags, *args],
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as err:
        raise GitError("git is not installed, or not on the PATH.") from err
    except subprocess.TimeoutExpired as err:
        raise GitError(f"git {args[0]} did not finish within {timeout} seconds.") from err
    if done.returncode not in ok:
        raise GitError(done.stderr.decode("utf-8", "replace").strip()[-1200:] or f"git {args[0]} failed")
    return done.stdout.decode("utf-8", "replace")


def check_address(address: str, folders: bool = True) -> str:
    """Return a clean address or folder. Refuses anything git could read as an option or a helper program."""
    text = address.strip().strip("\"'")
    folder = Path(text).expanduser()
    if folders and text and not text.startswith("-") and folder.is_dir():
        return str(folder.resolve())
    if re.match(r"^https?://[^/\s]*:[^/\s]*@", text):
        raise ValueError("Leave the password or token out of the address. Save it with: canopy login, or under Settings.")
    text = re.sub(r"^(https?://)[^/@\s]+@", r"\1", text)  # https://user@host/... is common on Bitbucket
    if not _ADDRESS.match(text) or text.startswith("-"):
        what = "Not a git address or an existing folder" if folders else "Not a git address"
        raise ValueError(f"{what}: {address.strip() or '(empty)'}")
    return hosts.clone_address(text)


def name_of(address: str) -> str:
    return re.sub(r"\.git$", "", re.split(r"[/\\:]", address.rstrip("/\\"))[-1]) or "repo"


def find_repos(folder: Path, depth: int = 3, limit: int = 300) -> list[Path]:
    """Git repos below a folder. Does not look inside a repo once it found one."""
    found: list[Path] = []
    ring = [folder]
    for _ in range(depth + 1):
        following: list[Path] = []
        for place in ring:
            if (place / ".git").exists():
                found.append(place)
                continue
            try:
                inside = sorted(p for p in place.iterdir() if p.is_dir() and not p.is_symlink())
            except OSError:
                continue
            following += [p for p in inside if not p.name.startswith(".") and p.name != "node_modules"]
        ring = following
        if len(found) >= limit:
            break
    return found[:limit]


def _login(host: hosts.Host | None) -> dict[str, str]:
    """The saved login, and an SSH that fails instead of waiting for an answer nobody can give. Own SSH settings stay."""
    out = host.env() if host else {}
    own = os.environ.get("GIT_SSH_COMMAND") or os.environ.get("GIT_SSH")
    if not own and not git("config", "--get", "core.sshCommand", ok=(0, 1)).strip():
        out["GIT_SSH_COMMAND"] = "ssh -oBatchMode=yes -oConnectTimeout=20"
    return out


def clone(address: str, dest: Path, host: hosts.Host | None = None) -> str:
    """Copy a repo into `dest`, check out its main line and return that ref."""
    local = Path(address).is_dir()
    shared, extra = (["--shared"], None) if local else ([], _login(host))
    try:
        git("clone", "--quiet", "--no-checkout", *shared, "--", address, str(dest), timeout=1800, extra=extra)
    except GitError as err:
        raise GitError(hosts.explain(str(err), address, host)) from None
    if local:
        git("fetch", "--quiet", "origin", "+refs/remotes/origin/*:refs/remotes/up/*", cwd=dest, ok=(0, 1, 128))
    ref = _main_line(dest, Path(address) if local else None)
    git("checkout", "--quiet", "--detach", "--force", ref, cwd=dest)
    return ref


def _exists(dest: Path, ref: str) -> bool:
    return bool(git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", cwd=dest, ok=(0, 1, 128)).strip())


def _main_line(dest: Path, source: Path | None) -> str:
    where = source or dest
    head = git("symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD", cwd=where, ok=(0, 1, 128)).strip()
    names = [head.split("/", 1)[1]] if "/" in head else []
    for name in [*names, "main", "master", "develop"]:
        mine, theirs = f"refs/remotes/origin/{name}", f"refs/remotes/up/{name}"
        if _exists(dest, theirs):
            ahead = _exists(dest, mine) and _contains(dest, mine, theirs)
            return mine if ahead else theirs
        if _exists(dest, mine):
            return mine
    if _exists(dest, "HEAD"):
        return "HEAD"
    raise GitError("This repo has no commits yet.")


def _contains(dest: Path, newer: str, older: str) -> bool:
    return git("rev-list", "--count", f"{newer}..{older}", cwd=dest).strip() == "0"


def short(ref: str) -> str:
    return re.sub(r"^refs/remotes/(origin|up)/", "", ref)


def commit_of(dest: Path, ref: str) -> str:
    return git("rev-parse", f"{ref}^{{commit}}", cwd=dest).strip()


def parse_diff(text: str) -> dict[str, tuple[str, int, int, list[Hunk]]]:
    """path -> (status, added, removed, hunks) for a diff made with --unified=0."""
    out: dict[str, tuple[str, int, int, list[Hunk]]] = {}
    path, status, old_left, new_left = "", "changed", 0, 0
    for line in text.splitlines():
        if old_left > 0 or new_left > 0:  # inside a hunk, so "--- x" is a removed line and not a header
            old_left -= line.startswith("-")
            new_left -= line.startswith("+")
            continue
        if line.startswith("diff --git "):
            path, status = line.rsplit(" b/", 1)[-1], "changed"
        elif line.startswith("new file"):
            status = "new"
        elif line.startswith("deleted file"):
            status = "gone"
        elif line.startswith(("--- a/", "+++ b/")):
            path = line[6:].rstrip("\t")
        elif match := re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line):
            a, b, c, d = (int(x) if x else 1 for x in match.groups())
            old_left, new_left = b, d
            _, added, removed, hunks = out.get(path, (status, 0, 0, []))
            out[path] = (status, added + d, removed + b, [*hunks, (a, b, c, d)])
        if path and path not in out and line.startswith(("new file", "deleted file", "Binary files")):
            out[path] = (status, 0, 0, [])
    return out


def shift(line: float, hunks: list[Hunk]) -> float:
    """Where a line of the old side ended up on the new side."""
    offset = 0
    for old, old_n, new, new_n in hunks:
        if line < old or (old_n == 0 and line <= old):
            break
        if old_n and line < old + old_n:
            return max(new, 1)
        offset = (new + new_n if new_n else new + 1) - (old + old_n if old_n else old + 1)
    return line + offset


def change_between(dest: Path, start: str, end: str, indexed: str) -> list[Touched]:
    """What start..end touches, with line numbers moved to where that code sits in the indexed commit."""
    return touched(git(*_DIFF, start, end, cwd=dest), dest, start, indexed)


def touched(diff: str, dest: Path, start: str, indexed: str) -> list[Touched]:
    parsed = parse_diff(diff)
    moved = parse_diff(git(*_DIFF, start, indexed, "--", *parsed, cwd=dest)) if 0 < len(parsed) <= 400 else {}
    out = []
    for path, (status, added, removed, hunks) in parsed.items():
        since = moved[path][3] if path in moved else []
        spans = [(a, a + n - 1) if n else (a + 0.5, a + 0.5) for a, n, _, _ in hunks]
        ranges = [(shift(a, since), shift(b, since)) for a, b in spans] if status != "new" else []
        out.append(Touched(path, added, removed, status, ranges))
    return out


def open_branches(dest: Path, base: str) -> list[Change]:
    """Branches with work the main line does not have yet, newest first."""
    form = "%(refname)%09%(objectname)%09%(committerdate:unix)%09%(subject)"
    listed = git("for-each-ref", f"--no-merged={base}", "--sort=-committerdate", f"--format={form}", "refs/remotes", cwd=dest)
    indexed, seen, out = commit_of(dest, base), set[str](), list[Change]()
    for row in listed.splitlines():
        ref, tip, when, title = ([*row.split("\t", 3), ""])[:4]
        name = short(ref)
        if name in seen or name == "HEAD" or name == short(base) or int(when) < time.time() - BRANCH_DAYS * 86400:
            continue
        seen.add(name)
        start = git("merge-base", base, tip, cwd=dest, ok=(0, 1)).strip()
        files = change_between(dest, start, tip, indexed) if start else []
        if files and not _already_in(dest, base, tip, files):
            out.append(Change(name, title, "branch", int(when), files))
        if len(out) >= BRANCH_LIMIT:
            break
    return out


def _already_in(dest: Path, base: str, tip: str, files: list[Touched]) -> bool:
    """A squash merge leaves the branch "unmerged" although every file already looks the same on the main line."""
    paths = [f.path for f in files]
    if len(paths) > 400:
        return False
    return not git("diff", "--no-ext-diff", "--name-only", base, tip, "--", *paths, cwd=dest).strip()


def uncommitted(source: Path, dest: Path, indexed: str) -> list[Change]:
    """Edits in a local folder that are not committed. New files that git does not know yet count too."""
    head = git("rev-parse", "--verify", "--quiet", "HEAD", cwd=source, ok=(0, 1, 128)).strip()
    if not head:
        return []
    files = touched(git(*_DIFF, "HEAD", cwd=source), dest, head, indexed)
    fresh = git("ls-files", "--others", "--exclude-standard", cwd=source).splitlines()
    files += [Touched(path, _lines(source / path), 0, "new", []) for path in fresh[:200]]
    if not files:
        return []
    return [Change("(uncommitted)", "Uncommitted work in this folder", "uncommitted", int(time.time()), files)]


def _lines(path: Path) -> int:
    try:
        return path.read_bytes().count(b"\n") if path.stat().st_size < 2_000_000 else 0
    except OSError:
        return 0


def counts_as_code(path: str) -> bool:
    return not is_test(path) and not _NOT_CODE.search(path)


def history(dest: Path, ref: str) -> tuple[dict[str, tuple[int, int]], list[int]]:
    """Two years of history: how often each file changed and was fixed, and how big past changes were."""
    log = git(
        "log", "--no-merges", "--since=730.days", "--max-count=5000", "--no-renames", "--no-ext-diff",
        "--numstat", "--format=%x1e%s", ref, cwd=dest,
    )  # fmt: skip
    files: dict[str, tuple[int, int]] = {}
    sizes: list[int] = []
    for record in log.split("\x1e")[1:]:
        subject, _, body = record.partition("\n")
        fix, size = bool(_FIX.search(subject)), 0
        for row in body.splitlines():
            added, removed, path = ([*row.split("\t", 2), "", "", ""])[:3]
            if not path:
                continue
            changes, fixes = files.get(path, (0, 0))
            files[path] = (changes + 1, fixes + fix)
            if added.isdigit() and removed.isdigit() and counts_as_code(path):
                size += int(added) + int(removed)
        if size:
            sizes.append(size)
    return files, sorted(sizes)
