"""Turn fixed Django bugs into coding tasks with hidden tests.

    python bench/coding_setup.py DJANGO_CLONE OUT --count 10 --python VENV_PYTHON

The rule is fixed before anybody looks at results: the newest "Fixed #" commits that change Python code in django/ and tests,
at least five lines of code in at least --spread files,
and whose tests fail before the fix and pass after it on SQLite. The task text is the public ticket.
Each task is a folder with the state before the fix, without history, so the answer cannot be looked up.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import shutil
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

SKIP = re.compile(r"gis|oracle|postgres|mysql|selenium|\.js$|jsi18n|makemessages|i18n/", re.I)


def git(folder: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True, text=True).stdout


def ticket(number: str) -> str:
    ask = urllib.request.Request(f"https://code.djangoproject.com/ticket/{number}?format=csv", headers={"User-Agent": "bench"})
    with urllib.request.urlopen(ask, timeout=30) as got:  # noqa: S310
        row = next(csv.DictReader(io.StringIO(got.read().decode("utf-8-sig"))))
    return f"{row['summary']}\n\n{row['description']}"


def labels(files: list[str]) -> list[str]:
    return sorted({Path(f).parts[1] for f in files if f.endswith(".py")})


def passes(work: Path, python: str, modules: list[str]) -> bool:
    env = {"PYTHONPATH": str(work), "PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "LANG": "C.UTF-8"}
    command = [python, "runtests.py", "--parallel", "2", *modules]
    try:
        done = subprocess.run(command, cwd=work / "tests", env=env, capture_output=True, text=True, timeout=400, check=False)
    except subprocess.TimeoutExpired:
        return False
    return done.returncode == 0


def build(clone: Path, out: Path, python: str, spread: int, commit: str) -> dict[str, Any] | None:
    subject = git(clone, "log", "-1", "--format=%s", commit).strip()
    number = re.search(r"#(\d+)", subject)
    if len(git(clone, "log", "-1", "--format=%p", commit).split()) != 1:  # the end of a shallow clone
        return None
    changed = git(clone, "diff", "--name-only", f"{commit}^", commit).split()
    code = [f for f in changed if f.startswith("django/")]
    tests = [f for f in changed if f.startswith("tests/")]
    counts = [row.split("\t") for row in git(clone, "diff", "--numstat", f"{commit}^", commit, "--", "django").splitlines()]
    size = sum(int(a) + int(b) for a, b, _ in counts if a.isdigit())
    if (
        not number
        or not tests
        or len(code) < spread
        or size < 5
        or any(SKIP.search(f) or not f.endswith(".py") for f in [*code, *tests])
    ):
        return None
    home = out / commit
    shutil.rmtree(home, ignore_errors=True)
    for name, state in (("base", f"{commit}^"), ("check", f"{commit}^")):
        (home / name).mkdir(parents=True)
        tree = subprocess.run(["git", "-C", str(clone), "archive", state], check=True, capture_output=True).stdout
        subprocess.run(["tar", "-x", "-C", str(home / name)], input=tree, check=True)
    hidden = home / "hidden"
    for file in tests:
        there = hidden / file
        there.parent.mkdir(parents=True, exist_ok=True)
        try:
            there.write_text(git(clone, "show", f"{commit}:{file}"))
        except subprocess.CalledProcessError:
            return None
    check, modules = home / "check", labels(tests)
    shutil.copytree(hidden, check, dirs_exist_ok=True)
    fails_before = not passes(check, python, modules)
    for file in code:
        (check / file).parent.mkdir(parents=True, exist_ok=True)
        (check / file).write_text(git(clone, "show", f"{commit}:{file}"))
    good = fails_before and passes(check, python, modules)
    shutil.rmtree(check)
    if not good:
        shutil.rmtree(home)
        return None
    base = home / "base"
    git(base, "init", "-q")
    git(base, "add", "-A")
    git(base, "-c", "user.name=b", "-c", "user.email=b@example.com", "commit", "-qm", "start")
    return {"name": commit, "subject": subject, "text": ticket(number[1]), "code": code, "lines": size, "modules": modules}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("clone", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--python", default="python3")
    parser.add_argument("--spread", type=int, default=1, help="At least this many library files changed in the real fix")
    parser.add_argument("--look-at", type=int, default=60, help="How many commits to go back")
    args = parser.parse_args()
    out = args.out.resolve()
    log = git(args.clone, "log", "--no-merges", "--format=%h", "--grep=^Fixed #", "-n", str(args.look_at), "--", "django")
    commits = log.split()
    tasks: list[dict[str, Any]] = []
    with ThreadPoolExecutor(8) as pool:
        for commit, task in zip(
            commits, pool.map(lambda c: build(args.clone, out, args.python, args.spread, c), commits), strict=True
        ):
            if task and len(tasks) < args.count:
                tasks.append(task)
                print(commit, task["lines"], task["modules"], task["subject"][:90], flush=True)
    (out / "tasks.json").write_text(json.dumps(tasks, indent=1))


if __name__ == "__main__":
    main()
