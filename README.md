# Canopy

A map of your code across many repos, on your own machine.

Canopy reads your repos, joins them where one calls a route or uses a package of another, and answers three kinds of questions:

- **Explore.** How do these apps hang together? What does everything lean on? Has somebody already solved this?
- **Decide.** Which pieces of work can run side by side, and which need an order?
- **Check.** What can this change reach, in this repo and in the others? Which open changes touch the same thing?

Everything runs locally. There is no account, no database and no model, and nothing is sent anywhere.

## Start

You need git, [uv](https://docs.astral.sh/uv/) (or pipx) and Node.js 22 or newer. The code parser runs on Node.js. Canopy fetches it once (about 300 MB).

```sh
uv tool install ./canopy_codegraph-0.2.3-py3-none-any.whl
canopy doctor                  # checks the machine and fetches the parser
canopy add ~/code/shop-api ~/code/shop-web
canopy serve                   # opens http://localhost:7117
```

`canopy add` takes a git address, a repo folder, or a folder full of repos. Git addresses use the login git already has on your machine.

No repos at hand? `canopy demo` reads three small public ones.

Most repos take a few seconds. A very large one needs patience and memory: Apache Kafka took two minutes and 5.5 GB while reading, and answers in milliseconds afterwards.

## Ask

In the page or in the terminal:

```sh
canopy ask "what breaks if I change GET /api/users/{id}?"
canopy ask "how does shop-web connect to shop-api?"
canopy ask "which routes does nobody call?"
canopy impact src/store.py:40
canopy parallel "login=src/login.py" "profile=ProfilePage" "export=GET /api/export"
canopy changes
```

Add `--json` to any of them for scripts.

## Use it from a coding agent

`canopy mcp` answers agents over [MCP](https://modelcontextprotocol.io). The agent starts it by itself; the page does not have to run. Read your repos with `canopy add` first, from the folders the agent works in.

```sh
claude mcp add canopy -- canopy mcp      # Claude Code
codex mcp add canopy -- canopy mcp       # Codex
```

For VS Code with Copilot, put this in `.vscode/mcp.json`:

```json
{"servers": {"canopy": {"command": "canopy", "args": ["mcp"]}}}
```

There are three tools, and all of them only read: `ask`, `parallel` and `changes`. An answer lists files, line ranges and the calling lines, usually in less than 2,000 characters. It also says what a text search finds beyond the map, and which files were edited since the map was read. Run `canopy read` after larger changes.

Canopy itself sends nothing anywhere. But an agent passes what it reads to its model, and that now includes these answers: names, paths and single lines of code.

### Does it save tokens?

For questions about the code: in 9 of 14. For whole coding tasks: no, not in our test.

**Questions.** We gave Claude Code the same 14 questions with and without Canopy, five times each (140 runs, Claude Sonnet 5.5, December 2026). Both sides kept their normal search tools, and the right answers were written down beforehand without Canopy. Sums of the medians:

| Questions | Tokens | Cost | Time | Tool calls |
|---|---|---|---|---|
| 9 used while building this | −22% | −29% | −21% | −29% |
| 5 fresh ones, never tried before | −11% | −14% | +1% | −14% |
| All 14 | −19% | −24% | −15% | −25% |

- It helps most with callers of a common name and with questions across repos: up to 64% fewer tokens.
- It does not help when one text search is enough, such as a unique name or a message. There it costs about 4% more, because the agent carries the tool descriptions.
- The worst two took 24% and 40% more. In the second one the map had missed a call and the answer hid it. That is fixed since; the table shows the runs from before the fix.
- We looked for the names each answer had to contain, and both sides had almost all (255 of 255 with Canopy, 252 without). Extra or wrong claims were not counted, so this is about effort and says nothing about better answers.

**Whole coding tasks.** We took 18 real Django bugs by a fixed rule: the newest fixes, and the newest ones that touch at least three files. The agent got the public ticket and the code from before the fix. The tests that came with the real fix decided, and the agent never saw them. At least three runs for each way, 171 in total. Sums of the medians, compared with no Canopy:

| | Solved | Asked Canopy | Tokens | Cost | Time |
|---|---|---|---|---|---|
| Without Canopy | 29 of 57 | | | | |
| Canopy connected | 28 of 57 | in 0 of 57 runs | +15% | +15% | +5% |
| Connected, and the project instructions say to ask it first | 28 of 57 | in 18 of 57 runs | +20% | +9% | +5% |

- Runs of the same task differ a lot, so read this as "no gain" and not as an exact loss.
- A ticket often names the place already, Django is a single repo, and the model knows it well. Tasks across several private repos may turn out differently. We have not measured that.
- So connect it for questions such as "who uses this, in all our repos?", and do not expect cheaper bug fixes.

Three of the questions were about private repos and are not published. `bench/agent_race.py` repeats the first test with your own repos and questions, `bench/coding_setup.py` and `bench/coding_race.py` the second one. They cost real money, about 5 cents per run here.

## What it reads

| | Functions, types and their links | Routes it serves | Routes it calls |
|---|---|---|---|
| Python | yes | FastAPI, Flask, Starlette | requests, httpx and similar clients |
| TypeScript, JavaScript | yes | Express, Fastify, NestJS | fetch, axios and similar clients |
| Java, Kotlin | yes | Spring, JAX-RS | RestTemplate, WebClient, Feign |
| Others, such as Scala, Go or C# | what [CodeGraph](https://github.com/colbymchenry/codegraph) supports | from an OpenAPI file | |

Two repos are only joined through something they both declare: a route or a package. Similar names are never enough.

## What it cannot see

- Shared databases, queues, settings and anything decided at run time.
- Calls whose address is put together in a way the reader does not follow. Links it is unsure about are marked.
- "No link found" means exactly that. It does not mean safe.
- The open changes list is sorted by size and shows facts. It does not predict bugs. We tested that on 3,849 commits of a large public project, and the map did not beat sorting by size, so Canopy does not claim it. `bench/risk_replay.py` repeats the test.

## What it keeps

One folder, `~/.canopy` (or `CANOPY_HOME`), with one compressed file per repo: names, paths, line numbers, links and branch titles. No source code. Canopy works on its own temporary copy and deletes it after reading. It never writes to your repos and never runs their code or git hooks.

The page only answers requests from the same machine. There is no login yet, so do not put it on a shared server.

## Settings

| Variable | Meaning |
|---|---|
| `CANOPY_HOME` | Where the data lives. Default: `~/.canopy` |
| `CANOPY_CODEGRAPH` | Path of a CodeGraph 1.6.7 command, if npm cannot fetch it |

npm uses its own settings, so a company registry or proxy in `.npmrc` works here too.

## Work on it

```sh
uv sync
uv run pytest
./scripts/build.sh             # checks and builds the page, then the package
```

For the page, run `canopy serve --no-open` and `pnpm dev` in `web/`.

Apache-2.0. Canopy uses CodeGraph (MIT) as its parser and the Atkinson Hyperlegible font (OFL).
