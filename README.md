# Aurora harness

Aurora, ready to run on your machine: an agent that works only through the
capabilities you grant it, journals every call it makes, and asks a person
before anything you mark as needing approval. Clone this repository, add a
model key, and run it. No build step and no other repository.

This repository holds the released binaries (`bin/`), the agent program
(`programs/`), a default set of skills (`skills/`) and the `aurora` script that
runs them.

## Quick start

Needs macOS on Apple silicon (other platforms: see [Building](#building)), and
`curl`, `openssl` and `python3`, which macOS has once the Xcode Command Line
Tools are installed (`xcode-select --install`).

```sh
git clone https://github.com/aurora-capcompute/aurora-harness.git
cd aurora-harness
./aurora check        # a self-test with a fake model: no key needed
./aurora up           # the first run creates .env: put your DeepSeek key in it
./aurora up           # starts the server and opens the debug UI at http://127.0.0.1:8090
```

Then chat with the agent in the UI, or from the terminal:

```sh
./aurora ask "What changed in the latest Go release? Cite the release notes."
./aurora ask -c "And the one before?"     # -c continues the last session
```

`./aurora down` stops it. Your sessions are kept in `.local/data` across restarts.

## The script

| Command | Does |
| --- | --- |
| `./aurora up` | start aurora-dist and the debug UI in the background, and open the UI |
| `./aurora down`, `restart`, `status` | stop, restart (picks up `.env` changes), show what runs |
| `./aurora logs [dist\|ui]` | follow a log |
| `./aurora ask [-c] [-p PROGRAM] [-s SKILL,…] [-H] "…"` | run once and print the answer: `-c` continues the last session, `-s` names the skills (default every one), `-H` reads no history |
| `./aurora skills`, `tasks` | list the skills, or the calls waiting for approval |
| `./aurora api METHOD PATH [JSON]` | a raw call to the `/v1` API |
| `./aurora check` | a self-test with a fake model: needs no key, touches no data |
| `./aurora rebuild [--src DIR] [--workspace]` | build the binaries from source, see [Building](#building) |
| `./aurora reset` | stop, and delete every local session |
| `./aurora mcp …` | optional MCP servers beside Aurora: see [MCP servers](#mcp-servers) |

`--env FILE` before the command (or `AURORA_ENV_FILE`) uses another settings
file: `./aurora --env ~/aurora.env up`.

## Settings

`.env` holds the model's key and a few settings; `.env.example` explains each.
A skill names a credential as `{"secret": "NAME"}`, and its value is
`AURORA_SECRET_NAME` in `.env`. The key never reaches the agent: the server
adds it to the model's requests.

## Skills

A process runs with skills: each grants some capabilities and tells the model
how to use them. Every process gets every skill unless it names some.

| Skill | Grants |
| --- | --- |
| `model` | the model: DeepSeek's `deepseek-flash` (hidden from the agent's tools) |
| `web` | `GET` on any public web page or API |
| `memory` | the session's scratch memory, where large results are saved |
| `docs` | the Markdown documents in `docs/`, and saving a lesson there (a person approves each) |
| `gate` | asking a person to approve before going on |
| `evidence`, `incident-investigation`, `technical-writing` | no capability: how to weigh evidence, investigate a failure, and write an answer |

**Your own skills** go in `skills.local/` (or the directory `AURORA_SKILLS_EXTRA`
names): each `<name>.json` there is added, and replaces a default of the same
name, so `skills.local/model.json` changes the model. Skill edits reach the next
process with no restart. The debug UI's **Skill builder** draws a skill from what
the server's drivers serve, and checks it as you write.

**Another model:** copy `skills/model.json` to `skills.local/model.json` and
change `base_url`, `default_model` and `provider` (`deepseek`, `qwen-cloud` or
`openai-compatible`); the key stays `AURORA_SECRET_LLM_KEY`.

**Documents:** Markdown files in `docs/` are what the `docs` skill searches.
Lessons the agent saves (with your approval) go to `docs/lessons/`.

## MCP servers

Two optional servers give the agent more to work with. Each is installed once,
then started and stopped on its own; installing writes its skill to
`skills.local/`, so restart Aurora (`./aurora restart`) to add it.

| Server | What the agent gets | Needs |
| --- | --- | --- |
| `serena` | code by its symbols, over language servers: find a symbol, its references and implementations, diagnostics; edit a symbol's body, insert, replace text, create files, rename and delete symbols ([Serena](https://github.com/oraios/serena) v2.1.0) | [uv](https://docs.astral.sh/uv/); per language: Go (gopls, installed for you), Rust (rust-analyzer, installed with rustup), TypeScript and JavaScript (Node.js) |
| `firefox` | a Firefox it drives: open pages, read them, click, fill and type ([firefox-mcp](https://github.com/mozilla/firefox-mcp) 0.11.2, through [supergateway](https://github.com/supercorp-ai/supergateway)) | Firefox, Node.js 20.19 or later |

```sh
./aurora mcp serena install --project ~/code/myapp   # makes ~/code/myapp/.serena/project.yml if it has none
./aurora mcp serena start
./aurora mcp firefox install                          # --window to see the browser
./aurora mcp firefox start
./aurora restart                                      # adds their skills
./aurora mcp                                          # what is installed, what runs, where
```

- **Languages.** `--languages go,rust,typescript` is the default; `typescript` covers
  JavaScript. An existing `.serena/project.yml` keeps its settings and gains a
  language it lacks. `./aurora mcp serena start --project DIR` serves another
  project.
- **Approvals.** None: Serena reads and edits the project, and the browser opens
  pages, clicks and types, with no one asked. Keep the project in git and review
  what Serena changed; the browser has a profile of its own, with none of your
  logins. Serena's shell tool and memories, and the browser's uploads and screenshots, are
  not granted at all.
- **State.** Serena keeps its language servers warm, and the browser keeps its tabs,
  for as long as each runs. The browser has its own profile in `.local/mcp/firefox/`,
  never yours.
- **Other commands.** `./aurora mcp NAME stop | restart | status | logs`;
  `./aurora mcp start | stop` for every installed server; `./aurora mcp NAME skill`
  pins the running server's tools in its skill again (after an upgrade, with Aurora
  up); `install --force` replaces a skill you edited with the shipped one, keeping
  yours in `.local/mcp/NAME/`.
- Both listen on `127.0.0.1` only (Serena on 9121, Firefox on 9122; `--port` at install).

## Safety

- Everything listens on this machine only: aurora-dist on a Unix socket
  (`.local/data/aurora.sock`), the debug UI on `127.0.0.1`. Whoever can reach
  them is the operator: there is no login.
- The agent has no ambient access: it can do only what the skills grant. The
  default `web` skill reads; nothing in the defaults writes outside Aurora
  except a lesson, which you approve.
- Every call is journaled, and the debug view shows each one.

## Building

`./aurora rebuild` builds `bin/<os>-<arch>/` and `programs/` for this machine
from the sources, cloned next to this repository (or in `--src DIR`):
capcompute, aurora-capcompute, aurora-dist, aurora-brains and aurora-debug-ui.
It needs Go, Rust (rustup, with the `wasm32-wasip1` target) and the Xcode
Command Line Tools. Each Go module builds at its own `go.mod` pins, as a
release does; `--workspace` builds the sources' `go.work` instead. It then
writes `BUILD.json` (what each binary was built from) and `SHA256SUMS`, which
`./aurora up` checks.

## Releases

`VERSION` names this release, `BUILD.json` what it was built from. A release is
a `rebuild`, a check, a commit and a `vX.Y.Z` tag.

## License

Apache 2.0: see `LICENSE` and `NOTICE`.
