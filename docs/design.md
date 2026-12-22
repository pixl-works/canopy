# Canopy design

Version 0.3.0 runs on one person's machine or, with a login, for a team. This page says what is built, why it is built this way, and what comes next. The [guide](guide.md) covers how to use it.

## What it is
A free, self-hosted map of code across many repos, with three jobs of equal weight:
1. **Explore.** How do these apps hang together, how does one work inside, and where was something already solved?
2. **Decide.** Which pieces of work can run at the same time, and which need an order?
3. **Check.** What can a change reach, who uses this, and which open changes need a careful look?

The page, the command and the HTTP interface go through the same code (`service.py`), so the same question gets the same answer everywhere.

## How it works
1. **Read.** `reader.py` makes a temporary copy with git, lets CodeGraph parse it, adds routes, calls and packages (`contracts.py`, `python_routes.py`, `js_addresses.py`), history and open branches, writes one bundle and deletes the copy.
2. **Join.** `graph.py` loads the bundles of one project and joins them where a call lands on a route or a package is used.
3. **Answer.** `ask.py` turns plain questions into lookups. `decide.py` compares pieces of work. `review.py` collects facts about open changes.

A bundle is one compressed file with names, paths, line numbers and links. There is no database: a project is a folder.

## Rules that must hold
- Repos are joined only through something they declare, never because two names look alike.
- Code is read as text. Nothing from a repo is built, imported or run, and its git hooks never fire.
- Bundles hold no source code.
- A link Canopy is not certain about is marked as unsure.
- "No link found" is never worded as "safe".
- Work the map cannot place is left out of the suggested order and shown as "Decide by hand".
- Projects never mix.
- The server only answers requests addressed to it by its own name, and refuses writes that come from another website.
- A model never gets source code, and never decides what Canopy itself says.
- On a shared server, a project does not exist for people without a role in it.

## Side by side
Each piece of work is a list of routes, functions, files or lines, or an open change. Every pair gets one verdict with its reason:

| Verdict | Meaning |
|---|---|
| Clash | Same function, same file, or the same place where order matters, such as migrations |
| Linked | One uses what the other changes, within three steps. The answer shows the way and who builds on whom |
| No link found | The map sees no connection |
| Unknown | The map does not know what the work touches |

Three steps, because further out nearly everything connects to everything.

## Open changes, and why there is no risk level
The list shows size, plain facts (login code, migrations, deleted tests, changed public routes, bigger than usual, files that needed fixes before) and how far the change spreads. It is sorted by size.

The first plan was a risk level. It had to find more of the later regressions than sorting by size alone. It did not. On 3,849 commits of Django's public history, 254 of them later named as the cause of a regression:

| Order | Regressions in the top 10% | in the top 20% |
|---|---|---|
| Size alone | 26% | 44% |
| Size, history and rules | 27% | 43% |

So the facts are there to help a reader decide, and Canopy makes no prediction. `bench/risk_replay.py` repeats the test.

## CodeGraph
CodeGraph (MIT) does the parsing, with telemetry off. Its index is an internal format and not a promised interface, so Canopy pins one exact version, checks the schema number, and keeps all knowledge of it in `codegraph.py`.

## Measured
| Repo | Files | Symbols | Reading | Bundle |
|---|---|---|---|---|
| spring-petclinic-rest (Java) | 130 | 753 | 2 s | 15 KB |
| spring-petclinic-angular (TypeScript) | 137 | 3,356 | 6 s | 39 KB |
| Apache Kafka (Java, Scala) | 6,965 | 125,021 | 113 s | 3.1 MB |

- Kafka needed 5.5 GB of memory at its peak while reading. Afterwards the server held a project of 7,397 files in 330 MB, and questions took 2 to 35 ms.
- The Angular and the Java app above meet at 25 routes, all certain. The Java side declares its routes only in an OpenAPI file.
- Every change to the code installs the finished package on Linux, Windows and macOS and reads a repo with it.

## Agents
`canopy mcp` puts three reading tools on top of the same answers. What we learned by measuring real agent runs:

- **Small answers.** An agent pays for everything it received again on every later turn. So it gets places and line ranges, never whole functions.
- **Proof in the answer.** A bare list makes an agent search again to be sure. The calling line and a text search beyond the map stop that. Both are read live from the folder and not stored.
- **Never hide a miss.** When the map has a gap, the answer says so and names what the text search found. A probable link is called probable.
- **Agents ask in their own words.** Their real questions are now test cases.
- **It only advises.** When the map is older than the files it lists, the answer says which ones.

The numbers are in the [guide](guide.md#does-it-save-tokens), with the cases where it does not help.

## A model
`model.py` lets a model use the same lookups as everybody else, for at most six rounds. It answers in sentences and points at places by number. Canopy fills in the places and drops every sentence that names something the lookups did not return. That stops invented names. It does not stop a wrong conclusion about real ones, so the page marks these answers as written by a model and keeps Canopy's own answer next to them.

## A shared server
`access.py` holds roles, people and keys, `signin.py` the OpenID Connect part through Authlib. The provider only says who somebody is. Roles are given inside Canopy, so nobody needs a new group for every project. All settings that reach outside, such as git hosts, the model and the login itself, come from the environment. An admin of the page cannot point the server at other places in the network.

## Not proven
- That whole tasks get cheaper for agents. On 18 Django bugs they did not, see the [guide](guide.md#whole-coding-tasks). Finding code did get cheaper, with one agent and one model.
- That the verdicts predict real conflicts. They show links.
- That reach says how bad a mistake is.
- Reading private repos from a real Bitbucket Data Center or through a company proxy, and signing in with a real Entra tenant. The tests use stand-ins for both.
- That answers of a model are right. We read a dozen by hand, with one model.
- How complete Scala is. Its functions and links are read, its routes are not.

## Next
1. **Pull requests from the host.** Today open changes are unmerged branches. Reading real pull requests adds title, author and state. Writing back would be a separate setting with its own token.
2. **`canopy push` from CI**, for networks where the server cannot reach the repos.
3. **More links.** Message topics, shared database tables, gRPC, and compiler data for TypeScript and Java.
