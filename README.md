<p align="center">
  <img src="https://raw.githubusercontent.com/pixl-works/canopy/main/docs/assets/banner.svg" alt="canopy: two pixel-art trees with joined crowns, the wordmark, and a small card with the question what breaks if I change GET /articles/{slug}, answered with 4 places in 2 repos." width="100%">
</p>

# Canopy

**Your repos call each other. Canopy draws the map.**

You change a route in one repo, and the code that breaks lives in another one. Canopy reads your repos on your own
machine and joins them where one calls a route or uses a package of another. Then you can ask who uses something, how
two apps hang together, or which pieces of work can run side by side.

```text
$ canopy ask "what breaks if I change GET /articles/{slug}?"
Changing GET /articles/{} can reach 4 places
3 in angular-realworld-example-app, 1 in react-redux-realworld-example-app. 1 test file covers it.
  direct   get  angular-realworld-example-app/src/app/features/article/services/articles.service.ts:27  through GET /articles/{}
  direct   get  react-redux-realworld-example-app/src/agent.js:61  through GET /articles/{}
  2 steps  ngOnInit  angular-realworld-example-app/src/app/features/article/pages/editor/editor.component.ts:43
  2 steps  ngOnInit  angular-realworld-example-app/src/app/features/article/pages/article/article.component.ts:68
```

[![ci](https://github.com/pixl-works/canopy/actions/workflows/ci.yml/badge.svg)](https://github.com/pixl-works/canopy/actions/workflows/ci.yml)

> v0.3.1, early · [Apache-2.0](https://github.com/pixl-works/canopy/blob/main/LICENSE) · Linux, macOS and Windows

The same question on the page, which `canopy serve` opens in your browser:

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/pixl-works/canopy/main/docs/assets/page-dark.png">
    <img src="https://raw.githubusercontent.com/pixl-works/canopy/main/docs/assets/page-light.png" alt="The Canopy page: three repos as circles of dots, and red lines from one Java file to the Angular and React files that call its route." width="100%">
  </picture>
</p>

## Quickstart

You need git, [uv](https://docs.astral.sh/uv/) and Node.js 22 or newer.

```bash
uv tool install https://github.com/pixl-works/canopy/releases/download/v0.3.1/canopy_codegraph-0.3.1-py3-none-any.whl
canopy doctor     # checks the machine and fetches the code parser once (about 300 MB)
canopy demo       # reads three small public repos that share one API
canopy serve      # opens http://localhost:7117
```

Your own repos go in with `canopy add ~/code/shop-api ~/code/shop-web`. It takes folders, git addresses and pages
copied from Bitbucket. For private repos, save an access token first:

```bash
canopy login https://bitbucket.example.com     # asks for the token, or use Settings on the page
canopy add https://bitbucket.example.com/projects/SHOP     # every repo of that project
```

Coding agents can ask too, over MCP. For Claude Code:

```bash
claude mcp add canopy -- canopy mcp
```

Canopy answers from your machine, but an agent passes those answers on to its model: names, paths and single lines of code.

Two things are off until you want them:

- **A model for free questions.** Canopy understands a fixed set of questions by itself. Connect OpenAI, Databricks or your own
  server, and it also answers "What happens when somebody saves a visit?", with links to the places.
  [How it works](https://github.com/pixl-works/canopy/blob/main/docs/guide.md#connect-a-model)
- **One Canopy for a team.** Sign-in with Microsoft Entra or another OpenID Connect provider, three roles per project, and an
  image for OpenShift. [How to run it](https://github.com/pixl-works/canopy/blob/main/docs/shared.md)

## How it works

```mermaid
flowchart LR
    A["your repos"] --> B[("one file per repo:<br/>names and links,<br/>no code")]
    B --> C["join repos<br/>where a call<br/>lands"]
    C --> D["ask on the page,<br/>in the terminal<br/>or as an agent"]

    classDef repo fill:#312e81,stroke:#a5b4fc,color:#f5f3ff
    classDef ours fill:#134e4a,stroke:#6fb0a6,color:#f0fdf9
    classDef file fill:#831843,stroke:#f472b6,color:#ffffff
    class A,D repo
    class C ours
    class B file
    linkStyle default stroke:#a78bfa,stroke-width:2px
```

- CodeGraph parses a temporary copy of each repo. Canopy adds the routes it serves and calls, its packages and its open branches.
- Repos are joined only through something they declare. Two functions with the same name are never enough.
- On your machine there is no account and no database. Your source code goes nowhere, not even to a model you connect:
  that gets names, paths and links. Canopy never runs code from your repos.
- It shows links and leaves the verdict to you. A missing link does not mean a change is safe, and a route that
  "nobody calls" can still have a caller the map missed.

Routes are read from FastAPI, Flask, Starlette, Express, Fastify, NestJS, Spring, JAX-RS and OpenAPI files.
The [guide](https://github.com/pixl-works/canopy/blob/main/docs/guide.md#what-it-reads) lists every language and what Canopy cannot see.

## Does it save tokens?

It does when an agent has a question about the code. For whole bug fixes it did not. We measured both with Claude Code,
compared with the same agent without Canopy:

| | Runs | Tokens | Cost | Time |
|---|---|---|---|---|
| 14 questions about code | 140 | **−19%** | **−24%** | −15% |
| of these, 5 we had never tuned on | 50 | −11% | −14% | +1% |
| 18 real Django bugs, Canopy connected | 114 | +15% | +15% | +5% |

On the bugs the agent never asked Canopy by itself, and it solved as many without it (29 of 57 against 28 of 57). So
connect it for questions like "who uses this, in all our repos?". The
[guide](https://github.com/pixl-works/canopy/blob/main/docs/guide.md#does-it-save-tokens) has the method, the cases where it costs more, and the scripts to repeat it.

## Why not text search, or CodeGraph alone?

For a name that exists once, text search is enough. [CodeGraph](https://github.com/colbymchenry/codegraph) does the
parsing inside Canopy. Canopy adds the joined routes between repos, the check for which work can run side by side, and
the page. If you have a single repo and only want to feed an agent, try CodeGraph by itself first.

## More

- [Guide](https://github.com/pixl-works/canopy/blob/main/docs/guide.md): all commands, agent setup, measurements, limits, settings and development.
- [One Canopy for a team](https://github.com/pixl-works/canopy/blob/main/docs/shared.md): image, sign-in, roles, OpenShift.
- [Design](https://github.com/pixl-works/canopy/blob/main/docs/design.md): how it is built, what is not proven, and what comes next.
- Bugs and questions: [GitHub issues](https://github.com/pixl-works/canopy/issues).
