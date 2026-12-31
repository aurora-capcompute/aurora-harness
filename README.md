# Aurora harness

Aurora, ready to run on your machine: an agent that works only through the
capabilities you grant it, journals every call it makes, and asks a person
before anything you mark as needing approval. Clone this repository, add a
model key, and run it. No build step and no other repository.

This repository holds the released binaries (`bin/`), the agent program
(`programs/`), a default set of skills (`skills/`) and the `aurora` script that
runs them.

## Quick start

Needs macOS 14 or later on Apple silicon (other platforms: see [Building](#building)), and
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
| `./aurora ask [-c] [-p PROGRAM] [-s SKILL,…] [-H] "…"` | run once and print the answer: `-c` continues the last session, `-s` names the skills besides the model (defaults to the active profile or all non-opt-in skills), `-H` reads no history |
| `./aurora steer "…"` | tell the last session's running agent something: it reads it before its next step (in the UI, Send becomes Steer while a run works) |
| `./aurora skills`, `tasks` | list the skills, or the calls waiting for approval |
| `./aurora archive SESSION…`, `archive --idle 30d`, `unarchive SESSION…` | archive sessions that run nothing (by id or name; `--idle`: every one idle that many days): compressed, out of memory and read-only until unarchived, as they were |
| `./aurora api METHOD PATH [JSON]` | a raw call to the `/v1` API |
| `./aurora check` | a self-test with a fake model: needs no key, touches no data |
| `./aurora rebuild [--src DIR] [--workspace]` | build the binaries from source, see [Building](#building) |
| `./aurora reset` | stop, and delete every local session |
| `./aurora local [status\|download\|start\|stop\|unload\|log]` | the small model on this Mac: see [A model on this Mac](#a-model-on-this-mac) |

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

`./aurora restart` loads the skills; `./aurora dev remove` removes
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

`aurora.json` sets the UI address and the default profile.

Use the ignored `aurora.local.json` for machine settings. For example,
`{"addr":"127.0.0.1:8091","workspace":{"roots":["/absolute/project"]}}`
limits which folders can be projects and sets the default file search roots
alongside `library/`. An empty roots list disables project access. Omit roots to allow any project folder.
Every project mount requires approval. Environment overrides take precedence.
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
named after the instances (`web__GET`). Memory is not a skill: every process has it, as the system
call `sys.memory`, and the model reads and writes its files with `memory__get`,
`memory__set` and `memory__append`, and several at once with `memory__batch_get`
and `memory__batch_set`. Two more are always there. `sys.gate` asks you before an act that
cannot be undone and is done in your name, or when a choice is yours.
`sys.compute` is an offline shell for the session's files
([below](#work-with-session-files)). When to use them, and when to report
progress and what is left to check, is in the agent's own instructions.

**The base bundle.** A process that names no skills starts with the `base`
profile (`skills/profiles/base.json`): `model`, `consult`, `writing`,
`notes`, `web`, `skill-loader` and `skill-writer`. Everything else
is installed and the skill loader adds it when a task needs it, without asking
you: the investigation method (`investigation`)
when you ask for an investigation or a precise, verified answer; `browser`,
`library`, `code-collaboration`, the host integrations and the skills you
installed (`dev install`). To ship another selection, put a file
such as `{"skills":["model","library"]}` in `skills/profiles/reader.json`
and set `AURORA_DEFAULT_PROFILE=reader`; a choice saved in **Admin → Profiles**
takes precedence, and an explicit skill list always does.

**What asks first.** The skill loader adds installed skills, and the browser
clicks and types, without a prompt. Aurora asks before opening a project
folder, building an image or saving a shared lesson. The agent sees everything in its own session but
the log and the files that its own program keeps, which it cannot open. To make a
skill stricter, add `"require_approval": true` to a syscall in
**Admin → Skills**.

**Labels.** In **Admin → Skills**, set **Label results as** to `internal` on
an issue search and **Blocked by** to `internal` on a web request. Once a
search result is visible in the session revision, the web request asks for
approval even if the result was never opened. Allow once or remember the
decision for that label, grant, operation, arguments and file versions.
Another matching label or a different request asks again. **Admin → Labels**
lists what adds each label and what it blocks.

| Skill | Grants |
| --- | --- |
| `model` | DeepSeek, one connection: the model the agent runs on (`deepseek-flash`, strict tool calls, at its beta endpoint); what you say (a recording, or a dropped audio file) as text (`stt`), a dropped picture described (`describe`), and an answer read aloud (`tts`) |
| `consult` | a stronger model to ask on a hard step (`consult__chat`, `deepseek-v4-pro`). It is a second instance of the model driver, and sees only what the agent sends it. Give its syscall labels, or an approval, as you would any other |
| `web` | `GET` and `HEAD` on public pages and APIs |
| `browser` | a real Firefox in a window: pages, snapshots, clicks, fields and keys; it hands the browser to you to sign in ([The browser](#the-browser)) |
| `notes` | One file of the session, `notes.md`, for decisions, open questions and next checks (`notes__get`, `notes__append`, `notes__set`). It is the memory driver with the file's name fixed: copy it to keep another file of your own |
| `visualization` | On-demand guidance for diagrams and charts. Grants no tools. |
| `library` | Search and read your documents, and save a shared lesson with your approval. |
| `skill-loader` | list skills and add or remove them for the session, without asking |
| `skill-writer` | writing a skill when none fits, and asking you to allow it (`core.skills`) |
| `code-collaboration` | instructions only. Guides software design, implementation, debugging, refactoring and review |
| `investigation` | instructions only. Checks claims, tests explanations and compares solutions using evidence and repeatable checks |
| `writing` | instructions only. Applies ASD-STE100 principles to technical answers and rewrites. Preserves meaning, uncertainty and requirements |

Include `skill-loader` in a custom profile to let the agent ask for additional
skills. It can release approved additions on that branch. Base skills stay
active. Include the loader alongside `skill-writer` for proposal activation.

### Work with session files

Every session has its files: what you attached, and what the agent and its
commands wrote. The agent sees them as one directory:

| File | What it holds |
| --- | --- |
| `/memory/conversation.md` | the whole conversation with every call, also what the model's context no longer holds |
| `/memory/outline.json` | what you kept in the outline: chapters, bookmarks, notes, files and links |
| `/memory/report.md` | a file with a name of its own: yours, the agent's or a command's |

A name always means its newest version, and earlier versions stay. Every value
also has a pointer, such as `bq7x2mk4a:9400:137`, which always leads to the same
bytes. The model gets the pointers of what each call took and returned, and with
them a small result whole, or the start of a large one. What a call returned, and
a page or a download, has no name and is not in the list: its pointer opens it, as
`/memory/bq7x2mk4a:9400:137`, and `conversation.md` has the pointers of old ones. The
model reads the part that it needs with `memory__get`, or searches the file with a
command. A link in an answer, `[the report](artifact:report.md)`, shows the
version of that time.

The agent gives you a file, such as a report, a page, a table or a picture, by a
link in its answer. The **Outline** has what you put there, and nothing by itself:
choose **Keep in outline** on a message, a file or a web link, or select a part of
one. A file that you add on the Outline page itself is kept too.

In **History**, expand **Prompt cache by process and revision**. Each call
counts once on the branch where it ran. Read rates use only input tokens
from calls reporting cache reads. A missing counter means unknown.
Anthropic Messages separates the initial tools, later additions and static
instructions for caching. A grant change can still invalidate later blocks.
Each process starts its own context.

Every process has **`sys.compute`**. It runs in the same kind
of machine as **workspace**, a separate one without host projects or network access.

1. The session's files are under `/memory`, read-only, for `rg`, `jq`, `python3`
   and the rest. A pointer opens too: `/memory/bq7x2mk4a:9400:137`. A command
   has the labels of all of them, whether it opened them or not.
2. What a command writes to `$OUT` becomes a file of the session under the same
   name: `$OUT/report.md` is `/memory/report.md` for every command after it.
   Nothing asks. Files elsewhere, such as in `/work`, can disappear on rollback,
   expiry, restart or the end of the process.

The History screen also lets you copy the file name of a result, download it or
save it as a file with a name.

### Offline shell in local chat

Select **workspace** in the loopback UI or ask the agent to load it.
It runs in a small virtual machine that comes with Aurora, as **`sys.compute`**
does: a Linux of its own with Bash, Git, Python 3, ripgrep, jq, yq, fd and
fzf, and no more of your files and of the network than you approve. There is nothing
to install. It starts in under a second and is thrown away after the run. At
most four are open at once, each using up to 1 GB of memory.

**Session settings**, below the message box, hold what you choose for one
session: its projects, its images, its model and how much it thinks. A
workspace has them too, on its page, and every session in it inherits them
unless it says otherwise. Skills are templates that get these values when a run
starts. Change one while Aurora works, and **Bump** appears, saying what would
change: press it to go on with the new values, or leave it, and they hold from
the next message. In **Admin → Skills** you edit the template, and **Preview
for session** shows what it becomes.

**Projects** are the folders a session works on. In Session settings, add a
folder by its path, and set it to **Read** or **Read and write**. You can
attach several: Aurora opens them together, each at `/workspace/<name>`. A
session can turn off one it inherits, or change its access.

- Attaching opens nothing. Aurora asks each time it opens them, and shows the
  folders and the servers it could reach.
- Detach one, or take back **Read and write**, and an open workspace that has
  it closes before its next command, with no Bump.
- A folder of several repositories can be one project. Files that look like
  keys are pointed out in the list, not hidden from commands.
- Projects belong to this computer. An exported session does not carry them,
  and nobody else, such as a peer or Slack, can attach one.

These are all that Aurora can open. To clone a repository or start something
new, add an empty folder for it first. Commands
run in `/workspace` with loopback only and share `/tmp` until close or
expiry after one hour. Each run needs a fresh mount approval.

Aurora covers existing sockets, named pipes and device files with empty
read-only files in the workspace. The rest of each project stays available.
`open` and `status` list these paths and original types in `masked`. This is a
live mount: sockets, pipes and devices made later show as empty files too.

Only mount trusted trees free of credentials. Hidden files and
Git history are readable. Output is journaled and can reach the model.
Writable access requires an explicit writable mount approval. It can change
or delete host files, even when the agent rolls back. For a standalone checkout with
`git_writable: true`, commands can also change the host branch, index, refs
and history. Use one writer at a time. Linked worktrees and split indexes
are unsupported for writes. A folder that holds several repositories opens as
a whole, and those in it that are unsupported stay read-only. Aurora protects repository config,
hooks and Git info directories and disables hooks for normal Git commands.
Finish or abort a
rebase or multi-step operation before closing. Its temporary control directory
is private to this run. After interruption check host status and refs before
retrying.

**Environments.** The skill lists where commands can run, and Aurora names one
when it asks to open a workspace. You see its image, the servers it reaches and
the folders before you approve. Out of the box:

| Environment | Reaches |
| --- | --- |
| `offline` | nothing |
| `packages` | the registries of Alpine, npm, PyPI, Go and crates.io, only to read |
| `github` | github.com |

In `github` Aurora uses Git as you would: clone, fetch, pull, push.

- A public repository clones with no setup. For a private one, and to push, make
  a token on GitHub (a fine-grained one, for the repositories you choose, with
  **Contents: read and write**) and store it: `./aurora secrets set GITHUB_TOKEN`.
  It stays in the Keychain. Aurora adds it to requests as they leave the
  machine, so neither commands nor the model see it.
- Approving `github` is approving all that its commands do there: a push does
  not ask again, and can be forced. Give the token only the rights you mean to,
  protect your main branches on GitHub, or set **read_only** in the skill.
- SSH keys are not used: an SSH address of GitHub goes over https.

**Your own environments.** Under **environments** in **Admin → Skills** you can
name others: a server with its secret, its images, and its folders. **Chosen for
each session** takes images or folders from Session settings; without it they
are the same everywhere. For example:

```json
{"name": "shop", "images": ["node:0f271da03db7"],
 "network": [{"host": "registry.npmjs.org", "read_only": true}],
 "mounts": [{"source": "/Users/me/shop", "target": "/workspace/shop", "writable": true},
            {"source": "/Users/me/design", "target": "/workspace/design"}]}
```

Aurora can propose one too, as a skill that you approve. An environment with
folders of its own opens those and not the session's projects, which are
`"mounts": {"session": "projects"}`. One without `mounts` opens no folder, and
with `"mounts": "*"` Aurora can ask for any.

**Images.** The image `base` has the tools above. When a task needs others, such
as Node or Go, Aurora can build an image with them (the **images** skill), from
a standard container image (Docker Hub, GitHub, Microsoft, Quay), a script, or
both. You approve it, the build runs in a machine without your files, and the
result is kept in `.local/data/images` for any later workspace.

Each build is a version of its own, like `node:0f271da03db7`, and earlier ones
stay until they are removed. The session it was built in can use it at once.
For others, choose it under **Images** in Session settings, or on a workspace's
page. When you approve a new version, whatever names an earlier one moves to it.
A run that is going keeps what it has until you press **Bump** in the chat.

### Optional host integrations

Some skills need something of this machine's. `./aurora init` sets them up:
for each it says what it does and asks its options. Your answers, a decline
included, are kept in
`.local/integrations.json`; run `./aurora init` again, or `./aurora init NAME`
for one, to change them. The first `./aurora up` at a terminal offers it.

| Integration | Needs | Asks |
| --- | --- | --- |
| `fzf` | nothing: `fd` and `fzf` come with Aurora | repositories to search by filename |
| `atlassian` | Atlassian's [TWG CLI](https://developer.atlassian.com/cloud/twg-cli/) (`brew install --cask teamwork-graph-cli`), signed in with `twg login` | whether to add it, where `twg` is installed |

`atlassian` searches and reads Jira and Confluence, and has no command that
writes. It uses `twg`'s own login and site. Plain reads and queries run
unasked; the four that spend your organization's Rovo credits (`search`,
`owners`, `jira-context`, `page-context`) ask each time.

An enabled integration is offered as an opt-in skill, which the skill loader
adds when a task needs it. One that cannot work here is left out at start, and
`up` says why.
Environment variables still override for scripted setups:

| Skill | Setting | Access |
| --- | --- | --- |
| `fzf` | `AURORA_FZF_ROOTS` | Trusted local directories for live file search. Defaults to configured Git roots and `library/`. Set an empty value to disable. |
| `fzf` | `AURORA_GIT_REPOS` | Default search roots, as colon-separated absolute checkout paths. Use Git inside an approved workspace. |
| `atlassian` | `AURORA_TWG_PATH` | The `twg` to run, by its absolute path, without `./aurora init`. |

Type `~query` or `%find_file(query)` in the local admin UI to
search filenames. Use `~:` to pick a root or `~app:src` to search only the
`app` checkout. Results update during the scan.
Select a result to insert its root-relative path into the draft
without reading the file. For an approved preview, use `%read_file(src/main.go)`
or specify the checkout with `%read_file(app:src/main.go)`. File search
defaults to configured Git roots and the local `library/` directory. The finder does not follow symlinks. Search linked files under their registered source checkout. Set `AURORA_FZF_ROOTS` to a colon-separated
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

The `library` skill runs `library__run` in the offline base VM. It sees indexed
Markdown from `library/` at `/memory/library` read-only, without session files
or host project mounts. Use `lessons__remember` to propose a shared lesson.
Lessons the agent saves (with your approval) go to `library/lessons/`.

**Calls that take long:** a call to the web, an MCP server, a command, a
workspace or another model that takes more than 10 seconds goes on by itself.
The agent does other work or waits, and you can write to it or stop the call.
To make the agent wait for every call of a driver, set `"async": false` on it in
its skill, or clear **async** in Admin.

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
any message in the chat, yours or the agent's, and **Fork after this call** in
History go on from there as a new revision of the same session. It shares what
came before, so the provider reads that from its cache; the earlier revisions
stay as they were. **Copy session** in a session's menu is another thing: a
new session with everything the first one holds.

## A model on this Mac

Open **Admin → Services → Local model**. Select a preset and click **Download**.
Aurora keeps downloaded weights on disk and runs one model at a time. Switching
unloads the old model. Wait for any current answer to finish first.

| Composer profile | Local model | Agent |
| --- | --- | --- |
| `local-agent` | Follows the Services selection | Full agent with skills on demand |
| `local-qwen` | Qwen3.5-9B | Full agent with skills on demand |
| `local` | LFM3-1.7B | Short instructions, no tools |
| `local-tools` | LFM3-1.7B | Short instructions and the `tools-local` skill |

The presets include LFM3-1.7B (1.05 GB), [Qwen3.5-9B Q4_K_M](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/blob/main/Qwen3.5-9B-Q4_K_M.gguf)
and [Ornith-1.0-9B Q5_K_M](https://huggingface.co/ornith-ai/Ornith-1.0-9B-GGUF/blob/main/ornith-1.0-9b-Q5_K_M.gguf).
Check each model's license before use. **Configure** sets context length, maximum
output, temperature, top p and top k per model. Reduce context if memory runs low.
Use **Configure → Use native context** to select the publisher's native window.
The presets use these starting values for a Mac with 24 GB of unified memory.

| Model | Context | Output | Temperature | Top p | Top k |
| --- | ---: | ---: | ---: | ---: | ---: |
| [LFM3-1.7B](https://huggingface.co/LiquidAI/LFM3-1.7B) | 32,768 | 4,096 | 0.1 | 1 | 50 |
| [Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B) | 65,536 | 8,192 | 0.6 | 0.95 | 20 |
| [Ornith-1.0-9B](https://huggingface.co/ornith-ai/Ornith-1.0-9B) | 65,536 | 8,192 | 0.6 | 0.95 | 20 |

These are starting points for agent and coding tasks. All three models specify
262,144 positions. On the two 9B models, the full-attention cache at that
length alone takes about 8 GiB with 16-bit keys and values. At 65,536 it takes
about 2 GiB. Allow additional space for the model, other state and your apps.
For custom files set context according to the checkpoint and available memory.
Local inference uses Chat Completions. Aurora handles asynchronous driver
results through the regular chat protocol.

Installed models appear as opt-in skills in **Admin → Skills**. The full-agent
skill for Qwen is `model-local-qwen`. Custom names include a short suffix.
Removing the weights hides the automatic entry. Your copies and the template
skills `model-local` and `model-local-agent` stay available.

New processes pick up the selection and settings. An existing process needs its
original configuration to continue. Restart it to use the new configuration.

**Add model** accepts a direct public HTTPS link to a single GGUF, without
credentials or query parameters. Enter the publisher's SHA-256. Choose a model
and chat template supported by the bundled llama.cpp, including tool calling if
you want the agent to use tools. Aurora verifies the checksum and GGUF signature
before installing each file. This cannot establish model compatibility or quality.

### Using a post-trained model

Train and export outside Aurora. For a merged checkpoint, use **Add model**.
For a LoRA, select the exact base model, open **Configure → Optional LoRA
adapter** and supply the exported GGUF adapter and its own SHA-256. Use a URL
or copy the file to the imports directory. For example, from the harness root

```sh
mkdir -p .local/data/local-model/imports
cp /path/to/my-adapter.gguf .local/data/local-model/imports/
shasum -a 256 .local/data/local-model/imports/my-adapter.gguf
```

Enter only `my-adapter.gguf` as the filename, save and click **Install model and
LoRA**. The same import procedure works for merged weights. Use **Import GGUF**
for a local checkpoint without an adapter. The installer keeps the original.
It accepts files up to 64 GiB. Use a compatible tokenizer and prompt template.

To reproduce the small-model workflow, open **Admin → Skills → model-local →
Copy skill**, give it a unique name, choose your model under `default_model`
and save. Create a profile pairing the copy with `tools-local`. Use only one
skill providing `model` per profile. Keep `small_model` enabled for the short
rules, granted tools and 12-turn limit. Match the training prompt to those
rules and tool definitions. Aurora's bundled `local-model/tools-lora.gguf`
was trained for LFM3-1.7B and `tools-local` only. You can disable it in Services.
To customize the full agent instead, copy `model-local-agent`.

The first question loads the model. By default it unloads after ten idle
minutes. Use Services or `./aurora local [status | download | start | stop |
unload | log]` to manage it. The sandboxed engine in
`bin/darwin-arm64/local-model/` listens on loopback with a new key each time.
Inference runs locally. Granted tools such as web access can still use the network.

## The browser

The `browser` skill gives the agent aurora-dist's `core.browser`
(aurora-dist's `docs/BROWSER.md`): a real Firefox, in a window you can watch,
which it drives over WebDriver BiDi. It opens pages, reads them, takes a
snapshot of what can be acted on, clicks, fills and types; each element is
outlined before it acts. When a page needs you (a sign-in, a captcha, a
payment), it hands the browser over: you do it, then answer its question in
the UI or Slack, with a note if you like, and it goes on. It clicks, fills and
types without asking, and asks you (`sys.gate`) before buying, sending or deleting
anything in your name. It needs Firefox (`brew install --cask firefox`), found where it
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
(DeepSeek: `deepseek-flash` by default), which also serves speech and pictures (`stt`, `tts`,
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
read. Change a skill in the editor instead; `./aurora dev install`
writes to `.local/installed-skills/`, offered as opt-in skills (run
`./aurora dev install --force` again). A process
that names no skills gets the `base` profile; the skill loader adds `web`,
`browser` and the rest when needed. `core.internet`, `core.scratch` and
`core.browser` are 2.0: a skill of yours written for 1.0 is invalid until you
rewrite its syscall entries as `{name, domains: [...]}` (see `skills/web.json`).
The host integrations are offered only when each one's own check passes at
start, such as real checkouts in `AURORA_GIT_REPOS`; `up` says why one is
left out.

**Before upgrading to 0.20.0**, export what you need using the old release.
The journal format changed. Earlier sessions do not open in 0.20.0.
Keep the old checkout and its data if you need to revisit those sessions.
Start 0.20.0 in a fresh checkout. Move any Markdown you want to keep using
from `docs/` to `library/`.

Version 0.20.0 drops the skills `gate`, `compute`, `progress` and `artifacts`:
they are part of every process now, as `sys.gate` (the tool `sys_gate`),
`sys.compute` (`sys_compute__run`), the agent's instructions and the session's
files. A profile of yours that names them goes on without them. The model driver
is without `ask` and `responses`: the `consult` skill asks another model with
`chat`, so add `consult` to a profile that should consult.

Calls now pass files by name. The bundled skills use `core.internet` 3.2,
`core.workspace` 3.1 and `core.openaiApi` 2.3.
`core.artifacts` and `core.scratch` give way to `core.memory` 2.0. In a skill of
yours write the new version, take out `max_stream_bytes`, `stream_timeout_ms`,
`save_as` and the operation `publish`, and give `stt` and `describe` a `file`
instead of a `ref`. Remove the `artifact` mark and the `mark` operation.
Use the binaries and agent bundled with the same release.

## License

Apache 2.0: see `LICENSE` and `NOTICE`. The workspace machine in
`bin/*/machine/` holds programs of others, QEMU and Linux among them, under
their own licenses: its `SOURCES.md` says which, and where their sources are.
`local-model/tools-lora.gguf` is a modified work of LiquidAI's model, under the
LFM Open License (`local-model/LICENSE-LFM`), which limits commercial use.
