# Canopy design (draft 1, 21 Dec 2026)

Status: proposal. Nothing here is built except the throwaway probes named under "Proven".

## What it is
A free, self-hosted map of code across many repos. It answers three questions:
1. What breaks if I change this?
2. Who uses this?
3. Where did we already solve something like this?

People ask in a small web page. Coding agents ask through a command, HTTP or MCP. All of them get the same answer from the same query code.

## One product, three setups
| Setup | What runs | When |
|---|---|---|
| Laptop | `canopy` command, reads a local CodeGraph index | One repo, no server |
| Server | One pod and one Postgres database | Teams, many repos, the web page |
| Both | Command on the laptop, index on the server | Your unmerged work against everyone's merged code |

With a server, the laptop does not need CodeGraph. `canopy impact --diff` sends the changed file paths and line ranges, never the code. The server maps them to the functions it knows at that commit. Code that is not merged yet has no callers in other repos, so little is lost. Installing CodeGraph as well makes local answers exact.

## Parts
- **Indexer.** Runs CodeGraph, reads OpenAPI files, optionally reads SCIP compiler data, and writes one bundle per repo and commit. It runs in CI or on a laptop, never in the pod.
- **Bundle.** Canopy's own versioned format: files, symbols, links, published routes, called routes. The parser stays replaceable.
- **Server.** FastAPI and Postgres. Imports bundles, joins repos through contracts, answers queries, serves the web page and MCP.
- **Command.** `canopy index`, `push`, `impact`, `uses`, `login`. Output is short text by default and JSON with `--json`.
- **Web page.** Map, ask and settings.

No Spanner, no Neo4j, no required model.

## Links and honesty
Every link carries its source: `parser`, `compiler` or `contract`. Repos are joined only by contracts, never by matching names, because name matching produced only false links in our trial. Parser and compiler data complement each other, so neither replaces the other. "No callers" is always worded as a hint, not proof.

First contract adapters: OpenAPI with typed clients. Next: handwritten fetch calls, shared packages, message topics.

## Projects
- A project is a closed group of repos. A repo belongs to exactly one project.
- Roles per project: viewer, maintainer. One global admin role.
- Postgres row-level security enforces it below the application, so a forgotten filter returns nothing.
- Projects meet only at published routes. The owner sees that another project calls a route. The caller sees the route. Neither sees the other's files. An admin can switch this off per project.
- CI tokens can push one repo and read nothing.

## Login
`token` for laptops and small setups, `oidc` for any standard identity provider, with the role claim configurable. No provider is hardcoded.

## Ask
Lookups come from the index and work with no model. Free-form questions are off by default. When on, they use any OpenAI-compatible address. The model picks from Canopy's own queries and phrases the result, and every name in the answer must exist in the index. By default the model sees names, paths and links only.

## Settings
Projects and repos, roles, published routes, free-form questions and model, compiler data per repo, how many old commits to keep, theme. Everything can also come from environment variables or a mounted file. A value set there is shown as locked in the page.

## Source code
Off by default: the server stores names, paths, line numbers and links. Showing code snippets is an explicit setting per project.

## Agents
Canopy only advises. It never blocks a merge until its answers have been measured against real changes.
- Planner: overlaps between planned changes, including through callers.
- Builder: callers and contracts it could break.
- Reviewer: affected code the diff did not touch.
- Tests: affected tests first. The full suite still runs before merge.

If Canopy is down or its index is older than the change, the agent is told so and carries on.

## Release
Public repo, Apache-2.0. Container image, a plain Kubernetes example that also runs under a random non-root user, and a compose file. The command is `canopy`. That package name is taken on npm and PyPI, so the package would be `canopy-codegraph`, which was free on both on 21 Dec 2026. No telemetry. CodeGraph (MIT) is started with its telemetry off.

## Order
1. Bundle, server, contract links, `impact` and `uses`, projects with row-level security.
2. Web page with map, ask and settings.
3. Agent integrations: planner and reviewer first.
4. Login through OIDC, compiler data, free-form questions.

## Acceptance
- Change a server route and Canopy names the exact web code that breaks, in another repo.
- A user without a role gets nothing from a project through page, HTTP, MCP or a deliberately unfiltered query.
- The same question gives the same answer in the page, the command and MCP.
- Replay merged changes and report how often Canopy named the files that later needed a fix. That number decides whether it may ever block anything.

## Proven so far (throwaway probes)
- 138,729 symbols and 269,405 links fit in 103 MB of plain Postgres. A four-step lookup took 9 ms for one method and 219 ms for the twenty busiest.
- Contract matching linked 39 of 46 routes of one server to its web app.

## Not proven
- Java and Scala index, but link accuracy is unchecked, and Java routes need OpenAPI files.
- The diff-only laptop mode.
- Row-level security speed on recursive lookups.
- Compiler data for TypeScript and Java.
