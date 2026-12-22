"""Does the map save a coding agent anything? Ask the same questions with and without it, and count.

    python bench/agent_race.py cases.json --claude claude --canopy canopy --model sonnet --runs 3 --out race.jsonl
    python bench/agent_race.py --report race.jsonl

A case is {"name", "folder", "ask", "want": [regex, ...]}. Write down what a right answer must contain before the race, and
find it without Canopy. Both sides keep the agent's own search tools, so the map is the only difference. Runs cost real money.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

LOOK = (
    "Read,Grep,Glob,Task,Agent,Bash(rg:*),Bash(grep:*),Bash(find:*),Bash(ls:*),Bash(cat:*),Bash(sed -n:*),Bash(head:*),Bash(wc:*)"
)
END = " Answer with the list and one short reason each. Do not change any file."


def run(case: dict[str, Any], side: str, n: int, args: argparse.Namespace) -> dict[str, Any]:
    server = {"canopy": {"command": args.canopy, "args": ["mcp"], "env": {"CANOPY_HOME": os.environ.get("CANOPY_HOME", "")}}}
    with tempfile.TemporaryDirectory() as clean:
        config = Path(clean) / "mcp.json"
        config.write_text(json.dumps({"mcpServers": server if side == "with" else {}}))
        command = [args.claude, "-p", case["ask"] + END, "--model", args.model, "--output-format", "stream-json", "--verbose"]
        command += ["--strict-mcp-config", "--mcp-config", str(config), "--max-budget-usd", "1.5", "--no-session-persistence"]
        command += [
            "--allowedTools",
            LOOK + (",mcp__canopy" if side == "with" else ""),
            "--disallowedTools",
            "Edit,Write,WebFetch,WebSearch",
        ]
        start = time.monotonic()
        done = subprocess.run(  # noqa: S603 - fixed argv, no shell
            command,
            cwd=Path(case["folder"]).expanduser(),
            env={**os.environ, "CLAUDE_CONFIG_DIR": clean},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=900,
            check=False,
        )
    tools: list[str] = []
    asked: list[str] = []
    end: dict[str, Any] = {}
    for line in done.stdout.splitlines():
        event = json.loads(line) if line.startswith("{") else {}
        if event.get("type") == "assistant":
            calls = [part for part in event["message"]["content"] if part["type"] == "tool_use"]
            tools += [part["name"] for part in calls]
            asked += [json.dumps(part["input"])[:300] for part in calls]
        if event.get("type") == "result":
            end = event
    text = str(end.get("result", ""))
    fine = end.get("subtype") == "success" and not end.get("is_error")
    models = end.get("modelUsage", {}).values()
    kinds = ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens")
    return {
        "case": case["name"],
        "side": side,
        "run": n,
        "right": sum(bool(re.search(w, text)) for w in case["want"]),
        "wanted": len(case["want"]),
        "tokens": sum(int(m.get(k, 0)) for m in models for k in kinds),
        "cost": float(end.get("total_cost_usd", 0)),
        "seconds": round(time.monotonic() - start, 1),
        "tools": tools,
        "asked": asked,
        "error": "" if fine else (text or done.stderr)[-400:] or "no result",
        "answer": text,
    }


def report(rows: list[dict[str, Any]]) -> None:
    bad = [r for r in rows if r["error"]]
    rows = [r for r in rows if not r["error"]]
    print(f"{'case':<18}{'side':<9}{'runs':>5}{'right':>8}{'tokens':>10}{'cost':>9}{'time':>7}{'tools':>7}{'canopy':>8}")
    total: dict[str, list[float]] = {"with": [0, 0, 0, 0], "without": [0, 0, 0, 0]}
    for case in dict.fromkeys(r["case"] for r in rows):
        for side in ("without", "with"):
            own = [r for r in rows if r["case"] == case and r["side"] == side]
            if not own:
                continue
            tokens, cost, seconds = (statistics.median(r[k] for r in own) for k in ("tokens", "cost", "seconds"))
            calls = statistics.median(len(r["tools"]) for r in own)
            asked = statistics.median(sum("canopy" in t for t in r["tools"]) for r in own)
            right = sum(r["right"] for r in own) / sum(r["wanted"] for r in own)
            print(
                f"{case:<18}{side:<9}{len(own):>5}{right:>8.0%}{tokens:>10,.0f}{cost:>9.3f}{seconds:>6.0f}s{calls:>7.0f}{asked:>8.0f}"
            )
            total[side] = [a + b for a, b in zip(total[side], (tokens, cost, seconds, calls), strict=True)]
    if all(total["without"]):
        change = [
            f"{w / o - 1:+.0%} {name}"
            for w, o, name in zip(total["with"], total["without"], ("tokens", "cost", "time", "tool calls"), strict=True)
        ]
        print("With Canopy, sum of the medians: " + ", ".join(change))
    print(f"Spent {sum(r['cost'] for r in [*rows, *bad]):.2f} USD in {len(rows) + len(bad)} runs, {len(bad)} failed")
    for r in bad:
        print("failed:", r["case"], r["side"], r["error"][:200])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cases", nargs="?")
    parser.add_argument("--claude", default="claude")
    parser.add_argument("--canopy", default="canopy")
    parser.add_argument("--model", default="sonnet")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--only", default="")
    parser.add_argument("--out", default="race.jsonl")
    parser.add_argument("--report", default="")
    args = parser.parse_args()
    if args.report:
        report([json.loads(line) for line in Path(args.report).read_text().splitlines()])
        return
    cases = [c for c in json.loads(Path(args.cases).read_text()) if args.only in c["name"]]
    jobs = [(c, side, n) for n in range(args.runs) for c in cases for side in ("without", "with")]
    rows = []
    with ThreadPoolExecutor(4) as pool, Path(args.out).open("a") as out:
        for row in pool.map(lambda job: run(job[0], job[1], job[2], args), jobs):
            rows.append(row)
            out.write(json.dumps(row) + "\n")
            out.flush()
            print(
                row["case"],
                row["side"],
                f"{row['right']}/{row['wanted']}",
                f"{row['tokens']:,}",
                row["error"][:80],
                file=sys.stderr,
            )
    report(rows)


if __name__ == "__main__":
    main()
