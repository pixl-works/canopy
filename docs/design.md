# Canopy design and plan (draft 4, 21 Dec 2026)

Status: proposal, not approved, nothing built. The only evidence is the throwaway probes under "Proven so far".

## What it is
A free, self-hosted map of code across many repos. It has three jobs of equal weight:
1. **Explore.** How do our apps hang together, how does this one work inside, and where did we already solve something like this?
2. **Decide.** Which of these changes can run at the same time, and which need an order?
3. **Check.** What can this change break, who uses this, and which open pull requests need a careful look?

People use a small web page. Coding agents use a command, HTTP or MCP. All of them go through the same query code, so the same question gets the same answer.

## Explore
The map zooms through levels: apps, folders, files, functions.
- At the top, each app is one crown. A line between two apps is a real contract: which routes one calls on the other.
- Opening a line lists those routes with both ends.
- "How does A reach B" shows the shortest known path between two apps, files or functions.
- Search finds names and paths across every repo of a project.

## Decide: what can run in parallel
Input is two or more planned or running changes. Each one is a list of files, functions or routes, or a diff. Canopy returns one verdict per pair, with the reason and the path behind it:

| Verdict | Meaning | Advice |
|---|---|---|
| Clash | Same function, same file, or the same hotspot | Run one after the other |
| Linked | Different files, but one uses code or a route the other changes, directly or within a few steps. The answer names the number of steps | Agree on the interface first, or run in order |
| No link found | The map sees no connection | Fine to start together |
| Unknown | New files, unindexed language, or an index older than the change | Decide by hand |

- "Linked" is a caution, not a stop. Changing the inside of a function without changing how it is called is usually safe.
- "No link found" is never worded as "safe". A code map cannot see every shared thing.
- **Hotspots** cover part of that gap: lockfiles, database migrations, generated files, shared configuration. Sensible defaults, editable per repo.
- For a whole plan, Canopy also proposes waves: groups with no known clash or link inside them. Waves are a suggested order, not a promise.
- Every verdict shows the commit it used and how much of the change the index covers.
- The caller supplies the changes. Canopy does not track running work in version 1.

## Check
`impact` lists what a change can reach, step by step, across repos. `uses` lists direct users. "No callers" is a hint, not proof.

### High-risk pull requests
Risk is two questions, and Canopy shows them apart instead of blending them into one score:

| Question | Answered by |
|---|---|
| How likely is it to go wrong? | Size of the change, how often these files caused trouble before |
| How far would it spread? | The map: what it reaches, which contracts and which other repos |

- Fixed rules come on top: login and permission code, migrations, deleted tests, changed public routes. Editable per repo.
- Open pull requests are also compared with each other, using the parallel check. Two harmless ones can be risky together.
- Every flag lists its reasons in plain words. There is no bare number.
- Canopy can raise a risk level that another tool has set. It never lowers one, and "nothing found" is never shown as "safe".
- It can suggest reviewers from who last worked on the affected code. Off by default, because it shows names.
- The reader fetches open pull requests as diffs against the default branch. Writing a label or comment back is a separate setting with its own token.

## How data gets in
All ways produce the same bundle, and a repo can switch between them.

1. **Canopy reads the repo.** Give it a git address and a read-only token or key. It fetches the default branch, indexes it, throws the checkout away and keeps only the map. It works with any git host. New commits are found by checking on a schedule, or at once through a webhook.
2. **Canopy reads a whole group.** Point it at a GitHub organisation or a Bitbucket project, and it lists the repos to tick. New repos are suggested, never added silently.
3. **CI pushes.** For networks where Canopy may not reach the repos, and for compiler data, which needs a real build.
4. **A laptop folder.** `canopy index .` for local use, or `canopy push` to a server.

Reading repos is the default because it needs no change to any pipeline. Where a cluster blocks it, `canopy push` from CI does the same job with the same bundle.

### The reader
Reading happens in a separate process, `canopy reader`, from the same image. The web server never holds git credentials.
- It never runs code from a repo: no builds, installs, hooks, submodules or LFS.
- It has limits on size, time and memory per repo, and handles one repo at a time by default.
- Jobs live in Postgres, so a restart picks up where it stopped. It needs no permission to create pods or containers.
- Tokens are referenced by the name of a mounted secret. They are never typed into the page or stored in the database.
- Webhooks only say "look at this repo now". Their content is not trusted.

## Setups
| Setup | What runs |
|---|---|
| Laptop | `canopy` command with a local index |
| Server | Web server, reader, one Postgres database |
| Both | Command on the laptop, map on the server |

With a server, the laptop sends changed paths and line ranges, never code. The server maps them to the functions it knows at that commit. This mode is unproven.

## Links and honesty
- Every link carries its source: `parser`, `compiler` or `contract`.
- Repos are joined only by contracts, never by matching names.
- First contracts: OpenAPI with typed clients. Next: handwritten fetch calls, shared packages, message topics. Until an adapter exists, the map says which repos it cannot connect yet.
- Every answer shows the commit it is based on.

## Projects
- A project is a closed group of repos. A repo belongs to exactly one project.
- Roles per project: viewer, maintainer. One global admin role.
- Postgres row-level security enforces it below the application.
- Projects meet only at published routes. The owner sees that another project calls a route. The caller sees the route. Neither sees the other's files. An admin can switch this off per project.
- A parallel check across projects says only that a contract is shared.
- A CI token can push one repo and read nothing.

## Login
`token` for small setups, `oidc` for any standard identity provider, with a configurable role claim.

## Web page
Chosen direction: the map is home, and opening a change shows it as a ripple.
- **Map:** explore from apps down to functions, with the ask box on top.
- **Ripple:** one change on the left, what it reaches spreading right, step by step.
- **Side by side:** pick several changes. Each gets a colour on the map, links between them stand out, and the verdict per pair is listed with proposed waves.
- **Pull requests:** the open ones, riskiest first, with reasons. Opening one shows its ripple. Pairs that touch linked code are marked.
- **Ask:** lookups need no model. Free-form questions are off by default and use any OpenAI-compatible address. Every name in such an answer must exist in the index.
- **Settings:** projects, sources and their last read, roles, published routes, hotspots, model, theme. Values set from outside are shown as locked.

## Source code
The server stores names, paths, line numbers and links. Showing code snippets is an explicit setting per project.

## Agents
Canopy only advises. If it is down or its index is too old, the agent is told and carries on.
- Planner: verdict per pair and proposed waves before work is handed out.
- Builder: callers and contracts it could break.
- Reviewer: affected code the diff did not touch.
- Tests: affected tests first. The full suite still runs before merge.

## Stack
Python 3.12, FastAPI, Postgres, SQLAlchemy, DBOS for the reader's jobs, React for the page. CodeGraph (MIT) as the parser, with telemetry off. It runs as its own process next to the Python code, so the image also ships its runtime. Its index is an internal format, not a promised interface: Canopy pins one exact version, checks the schema number, and keeps all knowledge of it in one adapter. No Spanner, no Neo4j, no required model.

## Release
Public repo, Apache-2.0. One container image that runs under a random non-root user, a plain Kubernetes example and a compose file. The command is `canopy`, the package `canopy-codegraph` (free on npm and PyPI on 21 Dec 2026). No telemetry.

## Plan
Each step ends with something usable and its own check. Nothing starts before the owner approves it.

1. **One repo, one command.** CodeGraph adapter, bundle format, `impact`, `uses` and `parallel` on a local index. Every record carries a project key from the first day, so separation is not bolted on later.
   *Check:* replay past changes and compare the parallel verdicts with real merge conflicts and follow-up fixes. If they do not beat a plain file comparison, stop and rethink.
2. **Many repos.** First run the two closest existing projects (infigraph, sourcegull) on the same two repos. If one already does this well on plain Postgres, build on it. Otherwise: reader for a git address, `canopy push`, Postgres, OpenAPI links, HTTP. Private network and one token only.
   *Check:* add two repos by address, change a server route, get the exact web code in the other repo.
3. **Page.** Map with zoom levels, ripple, side by side, sources and settings.
   *Check:* someone who does not know the code finds how two apps connect without help.
4. **Pull requests.** Read open ones, reasons for risk, pairs that affect each other.
   *Check:* on past changes, the list must find more of the later regressions than sorting by size alone, for the same number of flags. If it does not, ship only the reach and the pairs, without a risk level.
5. **Agents.** Planner and reviewer first, then MCP and the builder.
   *Check:* the same question gives the same answer in the page, the command and MCP.
6. **Projects and login.** Roles, row-level security, OIDC. Required before a second person or a workplace uses a server.
   *Check:* a user without a role gets nothing, even from an unfiltered query. The reader reaches the real git host from the target cluster, or `canopy push` replaces it.
7. **Wider.** Whole groups of repos, webhooks, compiler data, more contract adapters, free-form questions.

## Proven so far (throwaway probes)
- 138,729 symbols and 269,405 links fit in 103 MB of plain Postgres. A four-step lookup took 9 ms for one method and 219 ms for the twenty busiest.
- Contract matching linked 39 of 46 routes of one server to its web app.
- Reading directly: a shallow clone and full index of a repo with 11,446 symbols took about 7 seconds and 551 MB of memory at peak. A second repo took under 4 seconds and 290 MB. The clones came from local disk.
- Reader in a locked-down container (random non-root user, read-only filesystem, no capabilities, 2 GB limit) against public GitHub: a small Java repo took about 3 seconds, FastAPI 15 seconds, Django with 63,061 symbols 53 seconds. The container peaked at 1.4 GB, which includes the checkouts, because they were kept in memory.
- Parallel check on 368 pairs of nearby past commits in one repo: 16 pairs shared a file. Another 43 shared no file, but one directly used code the other changed. A further 19 were linked in two steps. A check that compares only files misses all of them. This shows links, not real conflicts: the commits were mapped onto today's index, and many had been ordered on purpose.

- Risk on Django's public history: 3,854 commits, 254 of them later named as the cause of a regression. Rules were learned on 2019 to 2022 and tested on 1,215 later commits with 81 regressions. The riskiest 20 percent held 47 percent of the regressions using size and history, and 44 percent using size alone. **Adding the map changed nothing** (AUC 0.742 without, 0.741 with). So the map must not be sold as a bug predictor. It answers how far a mistake would spread.

## Not proven
- That size and history beat size alone: the gain in the Django test was too small to be certain. One project, and only regressions someone found and named.
- That reach predicts how bad a mistake is. It is plausible, not measured.
- Whether verdicts predict real conflicts. Step 1 measures it.
- The reader with private repos, on Bitbucket Data Center, or in a real cluster with its own network rules.
- Contract matching beyond one server and its own web app.
- Infigraph and sourcegull: read, not run.
- The laptop mode that sends only paths and line ranges.
- Link accuracy for Java and Scala. Java routes need OpenAPI files.
- Row-level security speed on recursive lookups.
- Compiler data for TypeScript and Java.
