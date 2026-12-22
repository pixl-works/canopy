# Canopy guide

The [README](https://github.com/pixl-works/canopy#readme) shows what Canopy is for. This page has the details. Why it is built this way is in [design.md](design.md).

## Read your repos

```sh
canopy add ~/code/shop-api ~/code/shop-web
canopy read                    # read them again after larger changes
canopy read --all --changed    # every project, but only repos whose main line has moved: made for a timer
```

`canopy add` takes a git address, a page copied from Bitbucket or GitHub, a whole Bitbucket project, a repo folder, or a folder full of repos. With `--project NAME` you keep separate sets of repos apart. They never mix.

### Private repos

```sh
canopy login https://bitbucket.example.com
canopy add https://bitbucket.example.com/projects/SHOP/repos/api/browse
canopy add https://bitbucket.example.com/projects/SHOP      # every repo of the project
```

`canopy login` asks for an access token, tries it once and saves it. You can do the same on the page, under Settings. Create a token that may only read. On Bitbucket Data Center, tokens of a person, a project or a repo all work.

- The tokens are in `~/.canopy/hosts.json`. Only your user may read that file, but it is not encrypted. `canopy logout` removes a token.
- Canopy hands the token to git for that one host only. It is never part of an address or an error text, and it does not follow redirects.
- Without a saved token, Canopy uses the login git already has.
- SSH addresses work with the key and agent of your machine. Canopy never asks for a passphrase, so add the key to your agent first.
- If your host uses a company certificate, name the file: `canopy login ADDRESS --ca company-ca.pem`.
- Saved tokens need git 2.31 or newer. `canopy doctor` tells you.

This was tested against a stand-in that answers like a private Bitbucket, and not yet against a real one.

### Size

Most repos take a few seconds. A very large one needs patience and memory: Apache Kafka took two minutes and 5.5 GB while reading, and answers in milliseconds afterwards.

## Ask

In the page or in the terminal:

```sh
canopy ask "what breaks if I change GET /api/users/{id}?"
canopy ask "how does shop-web connect to shop-api?"
canopy ask "how does LoginPage reach find_user?"
canopy impact src/store.py:40
canopy parallel "login=src/login.py" "profile=ProfilePage" "export=GET /api/export"
canopy changes
```

Add `--json` to any of them for scripts.

`canopy parallel` compares pieces of work and puts them into waves. `canopy changes` lists open branches, biggest first, with what to know before reviewing them.

## Connect a model

Canopy answers a fixed set of questions by itself, without any model. For everything else you can connect one:

```sh
canopy model https://api.openai.com/v1 --name MODEL      # asks for the key
canopy ask --explain "What happens when somebody saves a visit for a pet?"
```

On the page it is under Settings. A question Canopy does not understand then goes to the model at once. For all others there is a button below the answer.

| Service | Address | Name |
|---|---|---|
| OpenAI | `https://api.openai.com/v1` | the model |
| Databricks | `https://WORKSPACE/serving-endpoints` | the serving endpoint |
| Your own server or a company gateway | its address up to `/chat/completions` | as the server calls it |

It has to speak OpenAI's chat completions, take the key as `Authorization: Bearer`, and be able to call tools. `canopy model` and the page try that once before they save anything.

- **What the model gets:** your question, and the names, paths, links and titles of open changes it looks up. Never source code.
- **What it can do:** search, ask the same questions as you, open folders and compare work. All of that only reads.
- **What Canopy checks:** the model points at places by number, and Canopy fills in what the map says there. A sentence with a path, route, line, address or code name that no lookup returned is left out, and the answer says how many were. A single plain word such as `Payment` cannot be told from ordinary language, so it goes through.
- **What nobody checks:** whether a sentence is right. A model can connect real places in a wrong way, so open the places before you rely on it.
- The key is in `~/.canopy/model.json`, which only your user may read. `canopy model --remove` deletes it.

We tried it with one small model (Claude Haiku 4.5) through a gateway. OpenAI and Databricks follow their documentation and are untested.

## Use it from a coding agent

`canopy mcp` answers agents over [MCP](https://modelcontextprotocol.io). The agent starts it by itself, and the page does not have to run. Read your repos with `canopy add` first, from the folders the agent works in.

```sh
claude mcp add canopy -- canopy mcp      # Claude Code
codex mcp add canopy -- canopy mcp       # Codex
```

For VS Code with Copilot, put this in `.vscode/mcp.json`:

```json
{"servers": {"canopy": {"command": "canopy", "args": ["mcp"]}}}
```

We tested it with Claude Code. The other two follow their documentation and are untested.

There are three tools, and all of them only read: `ask`, `parallel` and `changes`. An answer lists files, line ranges and the calling lines, usually in less than 2,000 characters. It also says what a text search finds beyond the map, and which files were edited since the map was read.

Canopy itself sends nothing anywhere. But an agent passes what it reads to its model, and that now includes these answers: names, paths and single lines of code.

## Does it save tokens?

For questions about the code: in 9 of 14. For whole coding tasks: no, not in our test. The questions ran on version 0.2.0, the coding tasks on 0.2.0 and 0.2.1.

### Questions

We gave Claude Code the same 14 questions with and without Canopy, five times each (140 runs, Claude Sonnet 5.5, December 2026). Both sides kept their normal search tools, and the right answers were written down beforehand without Canopy. Sums of the medians, compared with no Canopy:

| Questions | Tokens | Cost | Time | Tool calls |
|---|---|---|---|---|
| 9 used while building this | −22% | −29% | −21% | −29% |
| 5 fresh ones, never tried before | −11% | −14% | +1% | −14% |
| All 14 | −19% | −24% | −15% | −25% |

- It helps most with callers of a common name and with questions across repos: up to 64% fewer tokens.
- It does not help when one text search is enough, such as a unique name or a message. There it costs about 4% more, because the agent carries the tool descriptions.
- The worst two took 24% and 40% more. In the second one the map had missed a call and the answer hid it. That is fixed since; the table shows the runs from before the fix.
- We looked for the names each answer had to contain, and both sides had almost all (255 of 255 with Canopy, 252 without). Extra or wrong claims were not counted, so this is about effort and says nothing about better answers.

### Whole coding tasks

We took 18 real Django bugs by a fixed rule: the newest fixes, and the newest ones that touch at least three files. The agent got the public ticket and the code from before the fix. The tests that came with the real fix decided, and the agent never saw them. At least three runs for each way, 171 in total. Sums of the medians, compared with no Canopy:

| | Solved | Asked Canopy | Tokens | Cost | Time |
|---|---|---|---|---|---|
| Without Canopy | 29 of 57 | | | | |
| Canopy connected | 28 of 57 | in 0 of 57 runs | +15% | +15% | +5% |
| Connected, and the project instructions say to ask it first | 28 of 57 | in 18 of 57 runs | +20% | +9% | +5% |

- Runs of the same task differ a lot, so read this as "no gain" and not as an exact loss.
- A ticket often names the place already, Django is a single repo, and the model knows it well. Tasks across several private repos may turn out differently. We have not measured that.

### Repeat it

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
- Calls whose address is put together in a way the reader does not follow. Links it is unsure about are marked. This also means that a route listed as "nobody calls it" can have a caller, so check before you delete one.
- "No link found" means exactly that. It does not mean safe.
- Lists of what a function calls can miss some. Before 0.2.3 went out, a reviewer from another model family asked 20 questions about Canopy's own code and checked each answer against the source. 14 were fully right. The others left out a call, misread the wording, or called a used route unused.
- The open changes list is sorted by size and shows facts. It does not predict bugs. We tested that on 3,849 commits of a large public project, and the map did not beat sorting by size, so Canopy does not claim it. `bench/risk_replay.py` repeats the test.

## What it keeps

One folder, `~/.canopy` (or `CANOPY_HOME`), with one compressed file per repo: names, paths, line numbers, links and branch titles. No source code. The only secrets in there are the tokens you save with `canopy login` and the key of a model. Canopy works on its own temporary copy and deletes it after reading. It never writes to your repos and never runs their code or git hooks.

The page only answers requests from the same machine. For a server that a whole team uses, see [One Canopy for a team](shared.md).

## Settings

| Variable | Meaning |
|---|---|
| `CANOPY_HOME` | Where the data lives. Default: `~/.canopy` |
| `CANOPY_CODEGRAPH` | Path of a CodeGraph 1.6.7 command, if npm cannot fetch it |
| `CANOPY_MODEL_URL`, `CANOPY_MODEL_NAME`, `CANOPY_MODEL_KEY` | A model, instead of `canopy model` |

npm uses its own settings, so a company registry or proxy in `.npmrc` works here too.

## Work on it

```sh
git clone https://github.com/pixl-works/canopy.git && cd canopy
uv sync
uv run pytest
./scripts/build.sh             # checks and builds the page, then the package
```

A fresh clone has no built page, so run `build.sh` once before `uv run canopy serve`. For work on the page, run `uv run canopy serve --no-open` and `pnpm dev` in `web/`.
