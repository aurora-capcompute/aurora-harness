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
./aurora up           # starts the server and opens the UI at http://127.0.0.1:8090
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
| `./aurora up [--no-gateway] [--no-admin]` | start aurora-dist, the [gateway](#other-instances-the-gateway) and the UI in the background, and open the UI. The UI edits `skills.local/` from this machine (the admin), never through the gateway, as the phone app does: whoever runs Aurora here is its admin. `--no-gateway` leaves the gateway out and `--no-admin` (or `AURORA_ADMIN=0` in `.env`) the admin; a restart keeps either choice |
| `./aurora down`, `restart`, `status` | stop, restart as it was (picks up `.env` changes), show what runs |
| `./aurora logs [dist\|ui\|gateway]` | follow a log |
| `./aurora ask [-c] [-p PROGRAM] [-s SKILL,…] [-H] "…"` | run once and print the answer: `-c` continues the last session, `-s` names the skills (default every one), `-H` reads no history |
| `./aurora steer "…"` | tell the last session's running agent something: it reads it before its next step (in the UI, Send becomes Steer while a run works) |
| `./aurora skills`, `tasks` | list the skills, or the calls waiting for approval |
| `./aurora archive SESSION…`, `archive --idle 30d`, `unarchive SESSION…` | archive sessions that run nothing (by id or name; `--idle`: every one idle that many days): compressed, out of memory and read-only until unarchived, as they were |
| `./aurora api METHOD PATH [JSON]` | a raw call to the `/v1` API |
| `./aurora check` | a self-test with a fake model: needs no key, touches no data |
| `./aurora rebuild [--src DIR] [--workspace]` | build the binaries from source, see [Building](#building) |
| `./aurora reset` | stop, and delete every local session |
| `./aurora mcp …` | optional MCP servers beside Aurora: see [MCP servers](#mcp-servers) |

`--env FILE` before the command (or `AURORA_ENV_FILE`) uses another settings
file: `./aurora --env ~/aurora.env up`.

## Aurora working on itself

`./aurora dev install` writes four skills into `skills.local/`, from
`dev/skills/` with this machine's paths, for Aurora to work on its own
sources (the checkouts beside this repository, or `--workspace DIR`):

| Skill | Gives the agent |
| --- | --- |
| `dev-git` | every checkout's state, history, diffs and commits; commit locally (stages everything); pull fast-forward; push and discard ask a person |
| `dev-build` | `go vet` and `go test` per module, `cargo test` per crate, the whole suite, the agent, and `rebuild --workspace` |
| `dev-harness` | its own status, logs and `/v1` API (GET), the self-test, and a restart a few seconds after the call answers: the run goes on after it |
| `dev-workflow` | how to work: read, change, test, rebuild, restart, look at the UI, commit |
| `dev-android` | aurora-android: the core's tests, the APK, the emulator, the app on it (launch, screen, tap, type, log), the phone's own API, all through `aurora-android/dev/android.sh` |

With Serena (`./aurora mcp serena add ..`) it reads and edits the code by
symbols. `./aurora restart` loads the skills; `./aurora dev remove` removes
them. Every command but push and discard runs without asking: give these
skills only to a run you would let change your checkouts.

## Other instances: the gateway

`./aurora up` starts aurora-gateway beside aurora-dist (`--no-gateway` leaves it
out): this instance gets a key (in `.local/gateway/`), and pairs with other
Aurora instances (another machine, a phone) by key, wherever they are, over
[iroh](https://iroh.computer) and n0's public relays. It admits nothing until
someone redeems an invite: a key it has not paired with is refused at the
handshake. A peer can be granted:

- **send**: its sessions are imported here;
- **fetch**: it fetches sessions from here;
- **control**: it uses this instance as you do, from its own UI or script:
  sessions, processes, approvals, skills. Give it only to your own devices.

| Command | Does |
| --- | --- |
| `./aurora invite [--send] [--fetch] [--control]` | a code, good once for 10 minutes, that pairs both sides; the flags are what the other side may do here |
| `./aurora peers add CODE\|TICKET [--send] [--fetch] [--control]` | redeem an invite, or add a peer by its ticket (then it must add yours) |
| `./aurora peers`, `peers grant NAME --no-control`, `peers rm NAME` | list, change what a peer may do, remove it |
| `./aurora send SESSION PEER`, `fetch PEER [SESSION]` | send a session, or fetch one (without a session: list the peer's) |
| `./aurora --peer NAME ask "…"` (and `tasks`, `skills`, `api`, `archive`) | run on a peer that granted this instance control |

The UI shows **Peers** when the gateway runs: Invite makes a code
together with the QR image of it, to scan with a phone or paste elsewhere. Its
header switches between this Aurora and a peer that granted it control.

## Settings

`.env` holds the model's key and a few settings; `.env.example` explains each.
A skill names a credential as `{"secret": "NAME"}`, and its value is
`AURORA_SECRET_NAME` in `.env`. The key never reaches the agent: the server
adds it to the model's requests.

## Skills

A process runs with skills: each makes some driver instances (`"drivers":
[{"name", "driver", "version", "settings", "syscalls"}]`: `web` is an instance
of `core.internet`) and tells the model how to use them; the model's tools are
named after the instances (`web`, `memory__get`). Every process gets every
skill unless it names some.

| Skill | Grants |
| --- | --- |
| `model` | DeepSeek, one connection: the model the agent runs on (`deepseek-flash`, strict tool calls, at its beta endpoint), the one it consults (`deepseek-v4-pro`, `model__ask`), speech (`stt`, `tts`) and pictures (`describe`) |
| `web` | `GET` on any public web page or API |
| `browser` | a real Firefox in a window: pages, snapshots, clicks, fields and keys; it hands the browser to you to sign in ([The browser](#the-browser)) |
| `speech` | voice and pictures: what you say (a recording, or a dropped audio file) becomes text with the model's `stt`, a dropped picture is described with its `describe`, and an answer can be read aloud; DeepSeek's, with the same key |
| `memory` | the session's scratch memory, where large results are saved |
| `advisor` | a stronger model the agent consults on a hard step: `model__ask` with DeepSeek's `deepseek-v4-pro`, which reads the conversation so far and the agent's question (instructions only: the `model` skill grants it) |
| `artifacts` | files the agent makes for you (an HTML page, a document, data, an SVG picture): shown small in the chat and full screen on a click, with every version in the session's Artifacts |
| `docs` | the Markdown documents in `docs/`, and saving a lesson there (a person approves each) |
| `gate` | asking a person to approve before going on |
| `skill-writer` | writing a skill when none fits, and asking you to allow it (`core.skills`) |
| `evidence`, `incident-investigation`, `technical-writing` | no capability: how to weigh evidence, investigate a failure, and write an answer |

**Skills are versions.** Aurora keeps every version of every skill by its
hash (in `.local/data/skills/`), and the default of each name is the version
new processes get: the release's, until you choose another. A running process
keeps the versions it started with. In the UI, **Skills** edits them: Save
stores a new version and makes it the default at once, and any version can be
made the default again. From the terminal: `./aurora skills` lists the
defaults, `./aurora skills add FILE` stores `FILE` (`NAME.json`) as NAME's
default, `./aurora skills pin NAME HASH` and `./aurora skills rm NAME`.

**Skill files by hand** go in `skills.local/` (or the directory
`AURORA_SKILLS_EXTRA` names): at each start a new or changed `<name>.json`
there is stored and made the default of its name, so `skills.local/model.json`
changes the model; removing it drops that default. `./aurora restart` after
such an edit.

**The agent writes skills too** (`skill-writer`): when no tool fits, it
proposes a skill, checked and stored, and asks you to allow it for the
process; the approval shows what the skill would let it do. It may write only
skills that make instances of `core.internet` and `core.httpTemplate`.

**Another model:** copy `skills/model.json` to `skills.local/model.json` and
change `base_url`, `default_model` and `provider` (`deepseek`, `qwen-cloud` or
`openai-compatible`) in its `settings`; the key stays `AURORA_SECRET_LLM_KEY`.
Leave out `strict_tools` unless the model's provider supports strict function
calling. Keep the instance's name `model`: it is the one the agent runs on.

**Documents:** Markdown files in `docs/` are what the `docs` skill searches.
Lessons the agent saves (with your approval) go to `docs/lessons/`.

**Restarts and worlds:** everything a run depends on (Aurora's binaries, the
programs, the skills, the secrets by fingerprint) is its *world*. A restart
that changes any of it is a new world: a run that had not finished goes on in
it, from its first unfinished call, with the skills as they are now. A call
that was sent but never answered may have run, so Aurora asks you before it
runs again; the model's grant sets `rerun_unfinished`, so a cut-off model
call simply runs again. The UI's **Worlds** page shows what each restart
changed.

**History and forks:** a session's page in the UI's Debug view draws all it
did as one graph, every call a row and every rerun a branch. **Fork here** on
any call runs it and everything after it again as a new branch; the earlier
ones stay as they were.

## MCP servers

Two optional servers give the agent more to work with. Each is set up once,
then started and stopped on its own; setting it up writes its skill to
`skills.local/`, which Aurora stores at its next start: restart it
(`./aurora restart`) to add it. A server is an instance of `core.mcp` named
after it; a skill written before 0.11.0 (with `syscalls` grants) is not read,
so write it again (`./aurora mcp NAME skill`).

| Server | What the agent gets | Needs |
| --- | --- | --- |
| `serena-<project>` | a project's code by its symbols, over language servers: find a symbol, its references and implementations, diagnostics; edit a symbol's body, insert, replace text, create files, rename and delete symbols ([Serena](https://github.com/oraios/serena) v2.1.0) | [uv](https://docs.astral.sh/uv/); per language: Go (gopls, installed for you), Rust (rust-analyzer, installed with rustup), TypeScript and JavaScript (Node.js) |

```sh
./aurora mcp serena add ~/code/myapp                 # serena-myapp; --name to call it something else
./aurora mcp serena add ~/code/api --languages go     # another project, another server: serena-api
./aurora mcp serena start                             # every project's server
./aurora restart                                      # adds their skills
./aurora mcp                                          # what is installed, what runs, where
```

- **Projects.** Each project you add is a server of its own, `serena-<name>`, on a
  port of its own, with a skill of its own: `skills.local/serena-<name>.json`, whose
  tools reach that project only. A process can name the projects it works on
  (`./aurora ask -s serena-myapp,model "…"`). Serena's settings for a project, its
  `project.yml` and its caches stay in `.local/mcp/serena-<name>/`: nothing is written
  into the project. `./aurora mcp serena remove NAME` forgets one and leaves its code
  as it is.
- **Languages.** `--languages go,rust,typescript` is the default; `typescript` covers
  JavaScript. Adding a project again keeps its `project.yml` and adds a language it
  lacks.
- **Approvals.** None: Serena reads and edits the project with no one asked. Keep
  the project in git and review what it changed. Its shell tool and memories are
  not granted at all.
- **State.** Each Serena server keeps its project's language servers warm for as long
  as it runs.
- **Other commands.** `./aurora mcp NAME stop | restart | status | logs`, where NAME is
  `serena-<name>`; `./aurora mcp start | stop` for every installed server;
  `./aurora mcp NAME skill` pins the running server's tools in its skill again
  (after an upgrade, with Aurora up); `serena add DIR --force` replaces a skill you
  edited with the shipped one, keeping yours in `.local/mcp/NAME/`.
- All listen on `127.0.0.1` only, on the first free ports from 9121 (`--port` at
  `add`).

## The browser

The `browser` skill gives the agent aurora-dist's `core.browser`
(aurora-dist's `docs/BROWSER.md`): a real Firefox, in a window you can watch,
which it drives over WebDriver BiDi. It opens pages, reads them, takes a
snapshot of what can be acted on, clicks, fills and types; each element is
outlined before it acts. When a page needs you (a sign-in, a captcha, a
payment), it hands the browser over: you do it, then answer its question in
the UI or Slack, with a note if you like, and it goes on. Filling a whole form
asks first. It needs Firefox (`brew install --cask firefox`), found where it
installs or at `$AURORA_FIREFOX`.

- **One profile, kept.** The browser's profile is `.local/data/browser/profile/`:
  a sign-in you make there lasts for later runs. Each Aurora session has its own
  tabs.
- **Public pages only**, like the `web` skill: it refuses this machine's and private
  networks' addresses, for every request a page makes. A skill of yours in
  `skills.local/browser.json` with `"allow_private_network": true` lets it open
  them, Aurora's own UI included; `"headless": true` hides the window, and
  `"isolate_sessions": true` gives each session cookies of its own (a sign-in
  then lasts only for that session).

## Safety

- Everything listens on this machine only: aurora-dist on a Unix socket
  (`.local/data/aurora.sock`), the UI on `127.0.0.1`. Whoever can reach
  them is the operator: there is no login.
- The agent has no ambient access: it can do only what the skills grant. The
  default `web` skill reads; nothing in the defaults writes outside Aurora
  except a lesson, which you approve.
- Every call is journaled, and the debug view shows each one.

## Building

`./aurora rebuild` builds `bin/<os>-<arch>/` and `programs/` for this machine
from the sources, cloned next to this repository (or in `--src DIR`):
capcompute, aurora-capcompute, aurora-dist, aurora-brains, aurora-ui and
aurora-gateway. It needs Go, Rust (rustup, with the `wasm32-wasip1` target) and
the Xcode Command Line Tools. Each Go module builds at its own `go.mod` pins,
as a release does; `--workspace` builds the sources' `go.work` instead.

The gateway is the one Rust binary: `cargo build --release` in `aurora-gateway/`
puts `aurora-gateway` beside aurora-dist and the UI. Rebuild writes
`BUILD.json` (what each binary was built from, the gateway's commit included)
and `SHA256SUMS`, which `./aurora up` checks.

## Releases

`VERSION` names this release, `BUILD.json` what it was built from. A release is
a `rebuild`, a check, a commit and a `vX.Y.Z` tag.

From 0.5.0, sessions are files (`.local/data/sessions/`) in place of a SQLite
database, and there is no migration: an `.local/data/aurora.db` an earlier
release left is not read, and its sessions do not load. It is never deleted;
keep 0.4.0 to read them.

From 0.6.0, the browser is aurora-dist's `core.browser` (the `browser` skill),
and `./aurora mcp firefox` is gone: a `skills.local/firefox.json` it wrote names
a server that no longer runs, so remove it (the old server's state in
`.local/mcp/firefox/` can go too).

From 0.7.0, a session's scratch memory lives in its event stream, and there is
no migration: a session's `scratch.jsonl` from an earlier release is not read
(it stays on disk). The agent speaks ABI 5, so a run that was unfinished
forks into the new world on the first `up`.

From 0.10.0, skills are versions: every version is kept by its hash in
`.local/data/skills/`, a pin makes one the default of its name, and a name with
no pin follows the release. `skills.local/` is read once per change: a new or
changed file is stored and pinned. The admin is on by default (`up --no-admin`
leaves it out), and an edit there applies at once, with no restart. Running
processes keep the skill versions they started with.

From 0.11.0, a skill makes driver instances (`drivers`: name, driver, the
driver's version, settings, syscalls) in place of `syscalls` grants, and the
model's tools are named after the instances. There is no migration: rewrite a
skill of your own in `skills.local/` in the new form, and start with a fresh
`.local/data` (sessions and stored skills of earlier releases are not read). A
driver's new MINOR moves its skills on; a new MAJOR stops the processes that
use them, which ask to go on without the skill. The model is one instance, `model`
(DeepSeek: `deepseek-flash` by default, `deepseek-v4-pro` to consult with
`model__ask`), which also serves speech and pictures (`stt`, `tts`,
`describe`): `core.speech` and `core.vision` are gone, and a skill of your own
that names them is invalid.

## License

Apache 2.0: see `LICENSE` and `NOTICE`.
