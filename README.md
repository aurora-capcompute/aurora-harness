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
| `./aurora up [--no-gateway] [--no-admin]` | start aurora-dist, the [gateway](#other-instances-the-gateway) and the UI in the background, and open the UI. The UI edits the skills from this machine (the admin), never through the gateway, as the phone app does: whoever runs Aurora here is its admin. `--no-gateway` leaves the gateway out and `--no-admin` (or `AURORA_ADMIN=0` in `.env`) the admin; a restart keeps either choice |
| `./aurora down`, `restart`, `status` | stop, restart as it was (picks up `.env` changes), show what runs |
| `./aurora logs [dist\|ui\|gateway]` | follow a log |
| `./aurora ask [-c] [-p PROGRAM] [-s SKILL,…] [-H] "…"` | run once and print the answer: `-c` continues the last session, `-s` names the skills (defaults to the active profile or all non-opt-in skills), `-H` reads no history |
| `./aurora steer "…"` | tell the last session's running agent something: it reads it before its next step (in the UI, Send becomes Steer while a run works) |
| `./aurora skills`, `tasks` | list the skills, or the calls waiting for approval |
| `./aurora guard [on\|off]` | the guarded skills, or the everyday defaults again; no argument: which |
| `./aurora archive SESSION…`, `archive --idle 30d`, `unarchive SESSION…` | archive sessions that run nothing (by id or name; `--idle`: every one idle that many days): compressed, out of memory and read-only until unarchived, as they were |
| `./aurora api METHOD PATH [JSON]` | a raw call to the `/v1` API |
| `./aurora check` | a self-test with a fake model: needs no key, touches no data |
| `./aurora rebuild [--src DIR] [--workspace]` | build the binaries from source, see [Building](#building) |
| `./aurora reset` | stop, and delete every local session |
| `./aurora local [install\|start\|stop\|status\|logs]` | a small model on this Mac: see [A model on this Mac](#a-model-on-this-mac) |
| `./aurora mcp …` | optional MCP servers beside Aurora: see [MCP servers](#mcp-servers) |

`--env FILE` before the command (or `AURORA_ENV_FILE`) uses another settings
file: `./aurora --env ~/aurora.env up`.

## Aurora working on itself

`./aurora dev install` writes four skills into `.local/installed-skills/`, from
`dev/skills/` with this machine's paths, for Aurora to work on its own
sources (the checkouts beside this repository, or `--workspace DIR`):

| Skill | Gives the agent |
| --- | --- |
| `dev-build` | `go vet` and `go test` per module, `cargo test` per crate, the whole suite, the agent, and `rebuild --workspace` |
| `dev-harness` | its own status, logs and `/v1` API (GET), the self-test, and a restart a few seconds after the call answers: the run goes on after it |
| `dev-workflow` | how to work: read, change, test, rebuild, restart, look at the UI, report results |
| `dev-android` | aurora-android: the core's tests, the APK, the emulator, the app on it (launch, screen, tap, type, log), the phone's own API, all through `aurora-android/dev/android.sh` |

With Serena (`./aurora mcp serena add ..`) it reads and edits the code by
symbols. `./aurora restart` loads the skills; `./aurora dev remove` removes
them. These commands run without approval. Enable them only for runs
you trust to change your checkouts.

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

`aurora.json` sets the UI address, default profile and flow policy. The
`confidential_sources` labels also count as confidential. Only the exact
model endpoints in `trusted_models` can receive chat without an extra host
approval. Other external destinations require approval for confidential
data. Review `trusted_mcp` before adding a server. Skill restrictions still
apply. The runtime always protects `secret`.

Use the ignored `aurora.local.json` for machine settings. For example,
`{"addr":"127.0.0.1:8091","workspace":{"roots":["/absolute/project"]}}`
limits project mounts and sets the default file search roots alongside
`docs/`. An empty roots list disables project access. Omit roots to allow an operator to approve an arbitrary project directory.
Every project mount requires approval. The optional `tools` object accepts absolute
executable paths for `fd` and `fzf`. Environment overrides take precedence.
Restart after edits.

`.env` holds a few settings; `.env.example` explains each. A skill names a
credential as `{"secret": "NAME"}`. On macOS its value lives in the login
Keychain (service `aurora`, account `NAME`):

- `./aurora secrets set LLM_KEY` stores the model's key (typed hidden, or piped);
- `./aurora secrets` lists the names (never a value), `rm NAME` removes one;
- `./aurora secrets import` moves every `AURORA_SECRET_*` line of `.env` there;
- the skill editor's secret fields set a value too (**Set value…**).

A secret set or changed takes effect at once, with no restart: a run that
used the old value forks onto the new one. A skill may name a secret that has
no value yet; a run that needs it is refused, naming it. Elsewhere, or with
`AURORA_KEYCHAIN=off`, the value is `AURORA_SECRET_NAME` in `.env`, read at
start. The key never reaches the agent: the server adds it to the model's
requests.

## Skills

Use the composer's Model and Thinking controls for the current chat.
The supplied model skill allows two model IDs. Retry reuses the original
skill version. Restart picks up changes. To edit the defaults or expose
other options, open **Admin → Skills → model**. Discover lists models
from the configured provider. Select compatible IDs and save the skill.

A process runs with skills: each makes some driver instances (`"drivers":
[{"name", "driver", "version", "settings", "syscalls"}]`: `web` is an instance
of `core.internet`) and tells the model how to use them; the model's tools are
named after the instances (`web__GET`, `memory__read`).

**The base bundle.** A process that names no skills starts with the `base`
profile (`skills/profiles/base.json`): `model`, `memory`, `writing`,
`artifacts`, `compute`, `web`, `gate`, `skill-loader` and `skill-writer`. Everything else
is installed and the skill loader adds it when a task needs it, without asking
you: the investigation method (`investigation`, `progress`)
when you ask for an investigation or a precise, verified answer; `browser`,
`docs`, `code-collaboration`, the host integrations and the skills you
installed (`dev install`, MCP servers). To ship another selection, put a file
such as `{"skills":["model","memory","docs"]}` in `skills/profiles/reader.json`
and set `AURORA_DEFAULT_PROFILE=reader`; a choice saved in **Admin → Profiles**
takes precedence, and an explicit skill list always does.

**Everyday defaults, guarded when you want.** The default loader can add
installed skills without prompting. Browser clicks and typing can also proceed
without a prompt. Aurora asks before reading classified memory pages, mounting
protected data, publishing workbench files, streaming downloads or saving a
shared lesson. Individual tools can require further approvals, including for
sending confidential data to the web. Review the grants before use.

`./aurora guard on` stores the guarded versions of those skills
(`skills/guarded/`) as their newest, in effect at once: adding a skill and the
browser's clicks, fields and keys ask first, and once a run has read your
files or documents, its web and browser calls wait for you, so private text
cannot leave through a URL. It stays on across restarts and releases;
`./aurora guard off` brings the everyday defaults back, and `./aurora guard`
says which each skill has.

| Skill | Grants |
| --- | --- |
| `model` | DeepSeek, one connection: the model the agent runs on (`deepseek-flash`, strict tool calls, at its beta endpoint); the one it consults on a hard step (`deepseek-v4-pro`, `model__ask`, which reads the conversation so far); what you say (a recording, or a dropped audio file) as text (`stt`), a dropped picture described (`describe`), and an answer read aloud (`tts`) |
| `web` | `GET` and `HEAD` on public pages and APIs. Confidential data requires approval. A secret label blocks the request. |
| `browser` | a real Firefox in a window: pages, snapshots, clicks, fields and keys; it hands the browser to you to sign in ([The browser](#the-browser)) |
| `compute` | Offline shell for searching session files, transforming data and publishing results. Requires the local workspace image for execution. |
| `memory` | a read-only ledger of visible tool calls and versioned notes for findings and follow-ups |
| `artifacts` | Save a file for the user. Use compute to inspect or transform existing files. |
| `visualization` | On-demand guidance for diagrams and charts. Grants no tools. |
| `docs` | Save a shared lesson with approval. Read documents through memory or search the library with compute. |
| `gate` | asking you before an act that cannot be undone and is done in your name, or a choice that is yours |
| `skill-loader` | list skills and add or remove them for the session, without asking (guarded: one approval per batch) |
| `progress` | report material findings during a run |
| `skill-writer` | writing a skill when none fits, and asking you to allow it (`core.skills`) |
| `code-collaboration` | instructions only. Guides software design, implementation, debugging, refactoring and review |
| `investigation` | instructions only. Checks claims, tests explanations and compares solutions using evidence and repeatable checks |
| `writing` | instructions only. Applies ASD-STE100 principles to technical answers and rewrites. Preserves meaning, uncertainty and requirements |

Include `skill-loader` in a custom profile to let the agent ask for additional
skills. It can release approved additions on that branch. Base skills stay
active. Include the loader alongside `skill-writer` for proposal activation.

### Work with session files

Use `memory__read` for a single revision-visible file. Protected pages require
approval for that page only, independent of compute mounts. Index pages
inherit the labels of their source records. Direct reads need no container.

For broad documentation searches, approve `compute__mount` with
`documentation=true` and `labels=[]`. This copies the full indexed library,
including shared lessons, into a read-only snapshot under `/memory/docs`.
It grants no host directory access. Outputs inherit `docs_data` until the
workbench is discarded. Read individual files with `memory__read`. The docs skill exposes only
`remember` to the model. Use `~docs:` in the file finder to search local documentation by filename.

Use `memory__read` on `/memory/ledger/index.jsonl`,
`/memory/conversation/index.jsonl`, or `/memory/findings/current.jsonl`.
Open the original `/memory/ledger/<id>/result.json` to verify evidence.
A JSON pointer selects a field. Follow `coverage.next` for partial reads.
Use JSON pointers only on ledger results. For an attachment, look up its
exact ref in `/memory/versions/artifacts.jsonl`. The latest version under
`/memory/artifacts/` may have changed since the message was sent.
The model can call `memory__read` and `memory__put`. A separate hidden
journal grant lets the agent restore state and check evidence across runs.

In **History**, expand **Prompt cache by process and revision**. Each call
counts once on the branch where it ran. Read rates use only input tokens
from calls reporting cache reads. A missing counter means unknown.
Anthropic Messages separates the initial tools, later additions and static
instructions for caching. A grant change can still invalidate later blocks.
Each process starts its own context.

The base profile includes **compute**. It uses the same local image as
**workspace** in a separate container without host projects or network access.

1. Read `/memory/catalog.json` with `memory__read`. Each group in `available`
   lists the missing classifications and the count of entries behind them.
   Approve `compute__mount` only for classifications the task needs.
   Outputs inherit mounted classifications and the provenance of all visible
   data. The runtime tracks `driver:` and `instance:` labels automatically.
2. Search the read-only view with `rg` or `jq`. The view includes conversation
   turns, visible ledger entries, notes and their versions, findings, abort
   messages and artifacts. A `confidential` mount also admits session uploads
   and annotations visible at the fork point, subject to other labels.
   The latest files live under `/memory/artifacts`. Browse all authorized
   versions at `/memory/versions/artifacts/io/<id>/<name>`. Use `memory__put` to save a concise note.
3. Write temporary output to `/work`. Ask for `compute__publish` with
   `source=/work/report.md` and `destination=/memory/artifacts/report.md`.
   Approve the copy to keep it. Use `/memory/notes/summary.md` for a text note.
   Temporary files can disappear on rollback, expiry, restart or process exit.

For a direct copy use `/memory/ledger/<id>/result.json` as the source.
The History screen also lets you copy the ledger key, download JSON or save
a result as an artifact. Results over 16 MiB are downloadable files. A web GET with `save_as` downloads a complete
HTTP 200 body to an artifact after approval. The bundled web skill cannot upload.

### Offline shell in local chat

Select **workspace** in the loopback UI or ask the agent to load it.
It runs in a small virtual machine that comes with Aurora, as **compute**
does: a Linux of its own with Bash, Git, Python 3, ripgrep, jq, yq, fd and
fzf, no network, and no more of your files than you approve. There is nothing
to install. It starts in under a second and is thrown away after the run. At
most four are open at once, each using up to 1 GB of memory.

**To use Docker instead**, for both skills, put `AURORA_WORKSPACE_ENGINE=docker`
in `.env` and restart. For one skill, set **engine** to `docker` in **Admin →
Skills** (`qemu` is the default). Then run `./aurora init --workspace-only`
once to prepare the image.
Setup uses Docker with Buildx and the engine on `/var/run/docker.sock`.
The first build downloads Alpine from Docker Hub and installs the same tools
from the Alpine repositories.
The builder receives only the Dockerfile and uses an empty Docker config.
The Dockerfile pins the Alpine base by digest. Package versions are resolved
at build time. Setup records the recipe hash and verified build ID in
`.local/workspace-image.json`. It never adopts a pre-existing tag. After an
upgrade or recipe change, run `./aurora init --workspace-only` and restart
Aurora. Subsequent runs reuse the recorded ID.
The agent cannot build or pull images. To change the image, choose a trusted
local Linux image with `/bin/sh` and `sleep` and enter its full `sha256:` image
ID as the skill's **image**.

Docker is faster with many small files, such as adding hundreds of files to
Git. The machine keeps commands further from your files: see
[how the two compare](bin/darwin-arm64/machine/source/README.md).

Ask Aurora to open an absolute project path read-only and run `pwd` and
`ls -la` there. Review the path and mode before you approve. Commands
run in `/workspace` with loopback only and share `/tmp` until close or
expiry after one hour. Each run needs a fresh mount approval.

Aurora covers existing sockets, named pipes and device files with empty
read-only files in the workspace. The rest of each project stays available.
`open` and `status` list these paths and original types in `masked`. If Aurora
cannot verify a mask, it denies access. This is a live mount. With Docker, keep
new sockets, pipes and devices out of the tree until the workspace closes. The
machine shows those as empty files too.

Only mount trusted trees free of credentials. Hidden files and
Git history are readable. Output is journaled and can reach the model.
Writable access requires an explicit writable mount approval. It can change
or delete host files, even when the agent rolls back. For a standalone checkout with
`git_writable: true`, commands can also change the host branch, index, refs
and history. Use one writer at a time. Linked worktrees and split indexes
are unsupported for writes. Aurora protects repository config,
hooks and Git info directories and disables hooks for normal Git commands.
Host Git must be installed for configuration validation. Finish or abort a
rebase or multi-step operation before closing. Its temporary control directory
is private to this run. After interruption check host status and refs before
retrying. Use a separate approved skill for network operations.

### Optional host integrations

Some skills need something on this machine. `./aurora init` sets them up:
for each it says what it does, checks its system requirements, offers to
install what is missing with Homebrew (asking for each package), asks its
options. Your answers, a decline included, are kept in
`.local/integrations.json`; run `./aurora init` again, or `./aurora init NAME`
for one, to change them. The first `./aurora up` at a terminal offers it.

| Integration | Installs (Homebrew) | Asks |
| --- | --- | --- |
| `fzf` | requires fd and fzf | repositories to search by filename |
| `serena` | `uv`; per language: `node` (TypeScript and JavaScript), `gopls` (Go), `rust-analyzer` (Rust); Python needs nothing | the languages, and the projects to add |

An enabled integration is offered as an opt-in skill, which the skill loader
adds when a task needs it, and only while its own check passes at start; `up`
says why one is left out. Serena's project servers start with `up`.
Environment variables still override for scripted setups:

| Skill | Setting | Access |
| --- | --- | --- |
| `fzf` | `AURORA_FZF_ROOTS` | Trusted local directories for live file search. Defaults to configured Git roots and `docs/`. Set an empty value to disable. |
| `fzf` | `AURORA_GIT_REPOS` | Default search roots, as colon-separated absolute checkout paths. Use Git inside an approved workspace. |

With `fd` and `fzf` installed in `/opt/homebrew/bin`, `/usr/local/bin` or
`/usr/bin`, type `~query` or `%find_file(query)` in the local admin UI to
search filenames. Use `~:` to pick a root or `~app:src` to search only the
`app` checkout. Results update during the scan. Live search requires
`fzf` with Unix socket support for `--listen` (tested with 0.74.3).
Select a result to insert its root-relative path into the draft
without reading the file. For an approved preview, use `%read_file(src/main.go)`
or specify the checkout with `%read_file(app:src/main.go)`. File search
defaults to configured Git roots and the local `docs/` directory. The finder does not follow symlinks. Search linked files under their registered source checkout. Set `AURORA_FZF_ROOTS` to a colon-separated
list of absolute local directories to replace them, or an empty value to
disable the finder. Restart after changes. Use trusted directories only.
Names are searchable without approval and filename filters cannot identify
all sensitive files.

Review each target before approval. Git history, file contents and issue
text can contain secrets. Tool results enter the journal and may reach the
model. Use trusted repositories and an account scoped to the data you need.
Opt-in controls the initial selection. A peer with control access may still
request tools. Use `--no-gateway` for local-only operation.

**Skills are logs.** Each skill name keeps every version it had, in order
(`.local/data/skills/<name>/`), and new processes get the newest. A running
process keeps the versions it started with. Every change appends: the
release's files and your own at start, the UI's **Skills** editor (Save, Make
newest for an older version, Remove), the agent, and a driver update that
writes a skill again for the driver's new version. From the terminal:
`./aurora skills` lists them, `./aurora skills add FILE` appends `FILE`
(`NAME.json`) as NAME's newest, `./aurora skills use NAME HASH` makes an older
version the newest again, and `./aurora skills rm NAME` removes NAME.

**Changing a skill** is the editor's job (**Admin → Skills**, or `./aurora
skills add FILE`): each save is the skill's newest version, in effect at once.
A release that changes a skill's file appends its version as the newest, over
your edit; save yours again if you want to keep it.

**The agent writes skills too** (`skill-writer`): when no tool fits, it
proposes a skill; allowed, it is that session's, which its next processes
get. It asks separately to use the skill in the running process or to restore
an earlier revision for this session. To share a revision, open **Admin → Skills**
and select **Make default for all sessions**. The agent may write
only skills that make instances of `core.internet` and `core.httpTemplate`.

**Another model:** open **Admin → Skills → model** (or edit a copy of
`skills/model.json` and `./aurora skills add` it) and change `base_url`, `default_model` and `provider` (`deepseek`, `qwen-cloud` or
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

## A model on this Mac

On a Mac with Apple silicon, a session can run on a small model of your own
instead of DeepSeek: LFM3-1.7B, served by MLX. It is private and works
offline, good for chat, small functions and scripts, and simple questions;
it is no match for DeepSeek on long tasks, and it states wrong things with
confidence.

```sh
uv tool install --python 3.13 'mlx-vlm>=0.8.6'                              # Apple's engine
$(uv tool dir)/mlx-vlm/bin/hf download LiquidAI/LFM3-1.7B-MLX-4bit          # the model, 1 GB
./aurora local install && ./aurora restart && ./aurora local install        # the skills, then the profiles
./aurora local start                                                        # 1 to 2 GB of memory while it runs
```

Then choose a profile in the composer: `local` (chat and code, no tools),
`local-web` (public web pages too) or `local-tools` (web, offline commands,
your folders, files and a confirmation gate, under one short set of rules, the
skill `tools-local`; commands and folders need Docker and the image
`aurora-workspace:1`). `./aurora local stop` frees the memory.

The model picks the wrong tool now and then. An adapter (LoRA) trained on the
rules of `tools-local` helps: `./aurora local start` loads one from
`.local/local-model/tools-adapter/` (`adapters.safetensors` and
`adapter_config.json`, as `mlx_vlm.train` writes them) when it is there, for
every local profile. None ships with the harness. It is trained on that exact
prompt, so train it again after changing the skill. Move the folder away and
restart the model to go without it.

The server listens on 127.0.0.1:8081 behind a key in the Keychain
(`LOCAL_MODEL_KEY`), and fetches nothing. Once installed, Aurora trusts
that address as a model (`trusted_models`), so chat goes to it without
asking. The skill is `model-local`
(`local-model/`): its `small_model` gives the agent short rules, the granted
tools alone and at most 12 turns. The model has its own license, free below
10 million US dollars of yearly revenue.

## MCP servers

Two optional servers give the agent more to work with. Each is set up once,
then started and stopped on its own; setting it up writes its skill to
`.local/installed-skills/`, which each start offers as an opt-in skill:
restart Aurora (`./aurora restart`) to add it. A server is an instance of `core.mcp` named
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
  port of its own, with a skill of its own: `.local/installed-skills/serena-<name>.json`, whose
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
the UI or Slack, with a note if you like, and it goes on. It clicks, fills and
types without asking, and asks you (`gate`) before buying, sending or deleting
anything in your name; with `./aurora guard on`, clicking, filling a field or
form, typing and pressing a key each require approval. It needs Firefox (`brew install --cask firefox`), found where it
installs or at `$AURORA_FIREFOX`.

- **Separate sessions.** Each session has its own tabs and cookies. A sign-in
  stays in that session.
- **Public pages only**, like the `web` skill: it refuses this machine's and private
  networks' addresses, for every request a page makes. Setting
  `"allow_private_network": true` on the `browser` skill in the editor lets it open
  them, Aurora's own UI included; `"headless": true` hides the window.

## Safety

- Everything listens on this machine only: aurora-dist on a Unix socket
  (`.local/data/aurora.sock`), the UI on `127.0.0.1`. Whoever can reach
  them is the operator: there is no login.
- The agent has no ambient access: it can do only what the skills grant. The
  default `web` skill reads public pages. Browser interactions can change
  remote state. Review each approval before deciding.
- Every call is journaled, and the debug view shows each one.

## Building

Run `./aurora rebuild` from this checkout alone. Install Git, Python 3,
Go, Rust with the `wasm32-wasip1` target and the platform build tools
(Xcode Command Line Tools on macOS) first.

A pinned build uses the exact GitHub commits in `dev/upstream.json`
for the server (including the UI), agent and gateway. Go resolves the two compute modules
and other dependencies from the modules' `go.mod` and `go.sum` files.
Cargo uses the committed lockfiles. Git, Go and Cargo cache downloads under
`.cache/`. Use `AURORA_OFFLINE=1 ./aurora rebuild` to require a populated
cache. A missing pin fails the build without falling back to a branch.

For development, `./aurora rebuild --workspace` uses the parent directory's
`go.work` and current checkouts, including uncommitted edits. Supply
`--src DIR` to select a different directory. With `--src DIR` alone the
build uses those checkouts with Go workspace mode off. Both local modes
expect capcompute, aurora-capcompute, aurora-dist, aurora-brains
and aurora-gateway in the source directory. With `--workspace` only, a missing
gateway checkout can use the exact release commit and Rust dependencies
already in this harness’s build cache. This fallback always runs offline.

Rebuild writes `bin/<os>-<arch>/`, `programs/`, `BUILD.json` and `SHA256SUMS`.
These outputs never change the source pins.

## Releases

Update `VERSION` and the full commit IDs in `dev/upstream.json` for a new
release. Run `./aurora rebuild` and `./aurora check`, review `BUILD.json`
and the checksums, then commit and tag `vX.Y.Z`.

From 0.11.0, a skill makes driver instances (`drivers`: name, driver, the
driver's version, settings, syscalls) in place of `syscalls` grants, and the
model's tools are named after the instances. There is no migration: rewrite a
skill of your own in the new form, and start with a fresh
`.local/data` (sessions and stored skills of earlier releases are not read). A
driver's new MINOR moves its skills on; a new MAJOR stops the processes that
use them, which ask to go on without the skill. The model is one instance, `model`
(DeepSeek: `deepseek-flash` by default, `deepseek-v4-pro` to consult with
`model__ask`), which also serves speech and pictures (`stt`, `tts`,
`describe`): `core.speech` and `core.vision` are gone, and a skill of your own
that names them is invalid.

From 0.12.0, each skill is a log of versions and the newest is the default:
pins are gone. The skill store of 0.11.0 is not read: remove
`.local/data/skills/` before the first start. The agent's `core.skills` is
now 2.1. `propose` saves a skill in the calling session, `request_skill` adds it
to the process and `store_skill` selects a revision for this session only.
All three require approval in the bundled skill. Skills that grant
`core.skills` 1.0 are invalid. `advisor` and `speech` are
gone: their instructions are the `model` skill's.

From 0.14.0, there are no skill override files: `skills.overrides/` is not
read. Change a skill in the editor instead; `./aurora dev install` and the MCP
servers write to `.local/installed-skills/`, offered as opt-in skills (run
`./aurora dev install --force` and `./aurora mcp NAME skill` again). A process
that names no skills gets the `base` profile; the skill loader adds `web`,
`browser` and the rest when needed. `core.internet`, `core.scratch` and
`core.browser` are 2.0: a skill of yours written for 1.0 is invalid until you
rewrite its syscall entries as `{name, domains: [...]}` (see `skills/web.json`).
The host integrations are offered only when each one's own check passes at
start, such as real checkouts in `AURORA_GIT_REPOS`; `up` says why one is
left out.

## License

Apache 2.0: see `LICENSE` and `NOTICE`. The workspace machine in
`bin/*/machine/` holds programs of others, QEMU and Linux among them, under
their own licenses: its `SOURCES.md` says which, and where their sources are.
