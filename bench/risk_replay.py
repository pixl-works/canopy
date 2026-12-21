"""Would a risk ranking find more commits that later caused a regression than sorting by size alone?

Replays the public history of Django with the same functions the page uses. Every commit only sees what came before it.
The answer was no, which is why the page has no risk level.
Usage: python bench/risk_replay.py <folder for the clone>
"""

from __future__ import annotations

import random
import re
import subprocess
import sys
from bisect import bisect_left, insort
from collections import deque
from pathlib import Path

from canopy import git, review
from canopy.bundle import Touched
from canopy.decide import HOTSPOTS

URL, WINDOW = "https://github.com/django/django", 730 * 86400
FIRST, LAST = 1546300800, 1751328000  # 2019-01-01 to 2025-07-01, so late commits had time to be blamed


def blamed(repo: Path) -> set[str]:
    """Commits that a later commit message names as the cause: "Regression in <hash>"."""
    known: dict[str, list[str]] = {}
    for commit in git.git("rev-list", "HEAD", cwd=repo).split():
        known.setdefault(commit[:7], []).append(commit)
    out = set()
    for text in re.findall(
        r"[Rr]egressions?\s+in\s+((?:[0-9a-f]{7,40}(?:\s*,\s*|\s+and\s+)?)+)", git.git("log", "--format=%B", cwd=repo)
    ):
        for short in re.findall(r"[0-9a-f]{7,40}", text):
            hits = [c for c in known.get(short[:7], []) if c.startswith(short)]
            out |= set(hits) if len(hits) == 1 else set()
    return out


def commits(repo: Path) -> list[tuple[str, int, str, list[Touched]]]:
    log = git.git(
        "log", "--no-merges", "--reverse", "--since=2017-01-01", "--no-renames", "--numstat", "--summary",
        "--format=%x1e%H%x1f%ct%x1f%s", cwd=repo,
    )  # fmt: skip
    out = []
    for record in log.split("\x1e")[1:]:
        head, _, body = record.partition("\n")
        commit, when, subject = head.split("\x1f", 2)
        gone = set(re.findall(r"^ delete mode \d+ (.+)$", body, re.M))
        rows = re.findall(r"^(\d+)\t(\d+)\t(.+)$", body, re.M)
        files = [Touched(p, int(a), int(r), "gone" if p in gone else "changed", []) for a, r, p in rows]
        out.append((commit, int(when), subject, files))
    return out


def replay(repo: Path) -> list[tuple[bool, int, int, int, int, int]]:
    bad, rows = blamed(repo), []
    sizes: list[int] = []
    history: dict[str, tuple[int, int]] = {}
    recent: deque[tuple[int, int, bool, list[Touched]]] = deque()
    for commit, when, subject, files in commits(repo):
        while recent and recent[0][0] < when - WINDOW:
            _, old, was_fix, old_files = recent.popleft()
            if old:
                sizes.pop(bisect_left(sizes, old))
            for f in old_files:
                n, k = history[f.path]
                history[f.path] = (n - 1, k - was_fix)
        lines = sum(f.added + f.removed for f in files if git.counts_as_code(f.path))
        if (
            FIRST <= when < LAST
            and any(f.path.startswith("django/") and f.path.endswith(".py") for f in files)
            and len(files) <= 60
        ):
            parts = [review.size_fact(lines, sizes), review.trouble_fact(files, history), review.rule_facts(files, HOTSPOTS)]
            rows.append((commit in bad, lines, *(len(p) for p in parts), len(files)))
        fix = bool(git._FIX.search(subject))
        for f in files:
            n, k = history.get(f.path, (0, 0))
            history[f.path] = (n + 1, k + fix)
        if lines:
            insort(sizes, lines)
        recent.append((when, lines, fix, files))
    return rows


def found(rows: list[tuple[bool, int, int, int, int, int]], key, share: float) -> float:  # noqa: ANN001
    top = sorted(rows, key=key, reverse=True)[: int(len(rows) * share)]
    return sum(r[0] for r in top) / max(1, sum(r[0] for r in rows))


def main() -> None:
    repo = Path(sys.argv[1]) / "django"
    if not repo.is_dir():
        subprocess.run([git.GIT, "clone", "-q", "--no-checkout", URL, str(repo)], check=True)  # noqa: S603
    rows = replay(repo)
    print(f"{len(rows)} commits, {sum(r[0] for r in rows)} later blamed for a regression")
    ways = {
        "size alone": lambda r: r[1],
        "all facts, then size": lambda r: (r[2] + r[3] + r[4], r[1]),
        "size and past trouble": lambda r: (r[2] + r[3], r[1]),
        "size and rules": lambda r: (r[2] + r[4], r[1]),
    }
    for name, key in ways.items():
        print(f"{name:24} top 10% finds {found(rows, key, 0.1):.0%}, top 20% finds {found(rows, key, 0.2):.0%}")
    for label, test in {"needed fixes before": 3, "rules": 4}.items():
        on = [r for r in rows if r[test]]
        rest = [r for r in rows if not r[test]]
        rate = [sum(r[0] for r in part) / max(1, len(part)) for part in (on, rest)]
        print(f"flag '{label}': {len(on)} commits, {rate[0]:.1%} blamed, others {rate[1]:.1%}")
    random.seed(1)
    gaps = []
    for _ in range(1000):
        some = random.choices(rows, k=len(rows))
        gaps.append(found(some, ways["all facts, then size"], 0.2) - found(some, ways["size alone"], 0.2))
    gaps.sort()
    print(f"facts minus size, top 20%: {gaps[500]:+.1%} (95% {gaps[25]:+.1%} to {gaps[975]:+.1%})")


if __name__ == "__main__":
    main()
