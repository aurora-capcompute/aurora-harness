# Optional MCP servers, run beside Aurora on this machine: sourced by ./aurora
# for its mcp command. Each server is installed once (its tools fetched, its
# skill written to skills.overrides/), then started and stopped on its own. Its
# settings, pid, log and data live in .local/mcp/<name>/.
#
#   ./aurora mcp                                   the servers: installed, running, where
#   ./aurora mcp serena add DIR [--name NAME] [--languages go,rust,typescript] [--port N] [--force]
#   ./aurora mcp serena remove NAME                forget a project (its code stays as it is)
#   ./aurora mcp serena start | stop | restart     every project's server
#   ./aurora mcp NAME start | stop | restart | status | logs    NAME: serena-<project>
#   ./aurora mcp NAME skill                        pin the running server's tools in its skill again
#   ./aurora mcp start | stop                      every installed server
#
# serena: code by symbols (find, references, edits) over language servers. Each
# project added is a server of its own, serena-<name>, with a skill of its own
# (skills.overrides/serena-<name>.json); Serena's settings and project.yml for it stay
# in .local/mcp/serena-<name>/. typescript covers JavaScript too.
# The browser is no MCP server: it is aurora-dist's core.browser (the browser
# skill).


SERENA_VERSION="v2.1.0"
SERENA_LANGUAGES="go,rust,typescript"

mcp_dir() { echo "$LOCAL/mcp/$1"; }
# mcp_servers lists the servers: each Serena project's.
mcp_servers() {
  local d; for d in "$LOCAL"/mcp/serena-*; do [[ -f $d/config ]] && basename "$d"; done; return 0
}
mcp_known() { [[ $1 == serena-* ]] && mcp_installed "$1"; }
mcp_installed() { [[ -f "$(mcp_dir "$1")/config" ]]; }
mcp_load() { mcp_installed "$1" || die "$1 is not installed: ./aurora mcp $1 install"; . "$(mcp_dir "$1")/config"; }
mcp_running() { local pid; pid="$(cat "$(mcp_dir "$1")/pid" 2>/dev/null)" && [[ -n $pid ]] && kill -0 "$pid" 2>/dev/null; }
mcp_url() { echo "http://127.0.0.1:$1/mcp"; }

# answers says whether something answers HTTP on the port.
answers() { [[ "$(curl -s -o /dev/null -w '%{http_code}' --max-time 2 "http://127.0.0.1:$1/mcp" 2>/dev/null)" != 000 ]]; }

# find_tool prints the first of the candidates that is an executable.
find_tool() { local c; for c in "$@"; do [[ -n $c && -x $c ]] && { echo "$c"; return 0; }; done; return 1; }

# node_bin finds Node's bin directory: on PATH, or the newest nvm or
# Homebrew install, which a login shell would have found.
node_bin() {
  local npx
  npx="$(command -v npx 2>/dev/null || true)"
  [[ -z $npx ]] && npx="$(ls -d "$HOME"/.nvm/versions/node/*/bin/npx 2>/dev/null | sort -V | tail -1)"
  [[ -z $npx ]] && npx="$(find_tool /opt/homebrew/bin/npx /usr/local/bin/npx || true)"
  [[ -n $npx ]] || return 1
  dirname "$npx"
}

# kill_tree stops a process and everything it started: a server's children
# (language servers, a browser) outlive it otherwise.
kill_tree() {
  local child
  for child in $(pgrep -P "$1" 2>/dev/null); do kill_tree "$child"; done
  kill "$1" 2>/dev/null || true
}

# mcp_launch starts a server's command in the background, with the PATH it
# needs, and waits until it answers on its port.
mcp_launch() { # NAME PORT PATH COMMAND…
  local name="$1" port="$2" path="$3" dir; shift 3
  dir="$(mcp_dir "$name")"
  mcp_running "$name" && die "$name is already running: ./aurora mcp $name restart"
  answers "$port" && die "something already answers on port $port: stop it, or install $name with --port"
  say "starting $name on $(mcp_url "$port")"
  (cd "$dir" || exit 1
   PATH="$path" nohup "$@" >>"$dir/server.log" 2>&1 </dev/null &
   echo $! > "$dir/pid")
  local i
  for i in $(seq 1 150); do
    answers "$port" && { say "$name: up (log: ./aurora mcp $name logs)"; return 0; }
    mcp_running "$name" || { tail -20 "$dir/server.log" >&2; die "$name exited; log above"; }
    sleep 1
  done
  die "$name did not answer on port $port within 150 s; see $dir/server.log"
}

mcp_stop() {
  local name="$1" dir
  dir="$(mcp_dir "$name")"
  if mcp_running "$name"; then
    kill_tree "$(cat "$dir/pid")"
    local i; for i in $(seq 1 50); do mcp_running "$name" || break; sleep 0.2; done
    say "stopped $name"
  fi
  rm -f "$dir/pid"
}

# mcp_template prints the skill shipped in mcp/<kind>/skill.json for a server:
# its url, its name (__SERVER__, and __NAME__ without serena-) and a Serena
# project's directory (__PROJECT__) filled in.
mcp_template() { # SERVER PORT
  local kind="${1%%-*}" project=""
  [[ $kind == serena ]] && project="$(. "$(mcp_dir "$1")/config"; echo "$PROJECT")"
  python3 - "$ROOT/mcp/$kind/skill.json" "$1" "$(mcp_url "$2")" "$project" <<'PY'
import json, sys
template, server, url, project = sys.argv[1:]
fill = {"__URL__": url, "__SERVER__": server, "__NAME__": server.removeprefix("serena-"), "__PROJECT__": project}
def walk(v):
    if isinstance(v, str):
        for k, r in fill.items():
            v = v.replace(k, r)
        return v
    if isinstance(v, list):
        return [walk(x) for x in v]
    if isinstance(v, dict):
        return {k: walk(x) for k, x in v.items()}
    return v
json.dump(walk(json.load(open(template))), sys.stdout, indent=2)
print()
PY
}

# mcp_write_skill writes the server's skill to skills.overrides/NAME.json, from the
# template shipped in mcp/NAME/skill.json, at this install's port. An
# existing skill is kept unless force is set; a replaced one is kept beside
# the server's settings.
mcp_write_skill() { # NAME PORT FORCE
  local name="$1" port="$2" force="$3" target="$ROOT/skills.overrides/$1.json"
  mkdir -p "$ROOT/skills.overrides"
  if [[ -f $target && $force != 1 ]]; then
    say "skills.overrides/$name.json: kept (yours); --force replaces it with the shipped one"
    return
  fi
  [[ -f $target ]] && cp "$target" "$(mcp_dir "$name")/skill.replaced.json" && say "your old skills.overrides/$name.json is kept in .local/mcp/$name/skill.replaced.json"
  mcp_template "$name" "$port" > "$target"
  say "skills.overrides/$name.json: written (restart Aurora to add a new skill: ./aurora restart)"
}

# ---- serena ----------------------------------------------------------------
# One server per project: serena-NAME, on a port of its own, with a skill of
# its own (serena-NAME, an instance of core.mcp). Serena's active project is the server's, not a
# session's, so two sessions sharing a server could edit each other's project.
# Serena itself is installed once, in .local/mcp/serena/; each project's
# settings, Serena home and project.yml live in .local/mcp/serena-NAME/, never
# in the project.

serena_path() { # the PATH Serena and its language servers run with
  local p="/usr/bin:/bin:/usr/sbin:/sbin" d
  for d in "$(dirname "$UVX")" "$NODE_BIN" "$HOME/go/bin" /opt/homebrew/opt/rustup/bin "$HOME/.cargo/bin" /opt/homebrew/bin /usr/local/bin "$(dirname "$(command -v go 2>/dev/null || echo /nonexistent/go)")"; do
    [[ -d $d ]] && p="$d:$p"
  done
  echo "$p"
}

# serena runs Serena with a project's home (SERENA_HOME), from /tmp so that no
# file of the caller's directory is read as Serena's.
serena() { # HOME ARGS…
  local home="$1"; shift
  (cd /tmp && SERENA_HOME="$home" "$UVX" --from "git+https://github.com/oraios/serena@$SERENA_VERSION" serena "$@")
}

# serena_install finds uv and Node, and fetches Serena once.
serena_install() {
  [[ $# == 0 ]] || die "serena install takes no options; add a project: ./aurora mcp serena add DIR"
  UVX="$(command -v uvx 2>/dev/null || find_tool "$HOME/.local/bin/uvx" "$HOME/.cargo/bin/uvx" /opt/homebrew/bin/uvx || true)"
  [[ -n $UVX ]] || die "Serena runs with uv: install it (brew install uv, or see https://docs.astral.sh/uv/), then run this again"
  NODE_BIN="$(node_bin || true)"
  mkdir -p "$(mcp_dir serena)"
  say "fetching Serena $SERENA_VERSION (uvx)"
  (cd /tmp && "$UVX" --from "git+https://github.com/oraios/serena@$SERENA_VERSION" serena --help >/dev/null)
  cat > "$(mcp_dir serena)/config" <<CFG
UVX="$UVX"
NODE_BIN="$NODE_BIN"
CFG
}

serena_tools() { mcp_installed serena || serena_install; . "$(mcp_dir serena)/config"; }

# serena_languages checks each language's server, installing gopls and
# rust-analyzer when it can, and prints the list with each server once
# (JavaScript is the typescript server's too).
serena_languages() { # LIST
  local lang missing=() rustup
  IFS=, read -r -a langs <<<"$1"
  for lang in "${langs[@]}"; do
    case "$lang" in
      go)
        if ! find_tool "$(command -v gopls 2>/dev/null)" "$HOME/go/bin/gopls" /opt/homebrew/bin/gopls >/dev/null; then
          if command -v go >/dev/null; then say "installing gopls (go install golang.org/x/tools/gopls@latest)" >&2; go install golang.org/x/tools/gopls@latest >&2
          else missing+=("go: install Go, then gopls (go install golang.org/x/tools/gopls@latest)"); fi
        fi ;;
      rust)
        rustup="$(command -v rustup 2>/dev/null || find_tool /opt/homebrew/opt/rustup/bin/rustup "$HOME/.cargo/bin/rustup" || true)"
        if [[ -n $rustup ]]; then
          "$rustup" which rust-analyzer >/dev/null 2>&1 || { say "installing rust-analyzer (rustup component add rust-analyzer)" >&2; "$rustup" component add rust-analyzer >&2; }
        else missing+=("rust: install rustup, then rust-analyzer (rustup component add rust-analyzer)"); fi ;;
      typescript|javascript)
        [[ -n $NODE_BIN ]] || missing+=("typescript: install Node.js (brew install node); Serena installs the language server with npm") ;;
    esac
  done
  [[ ${#missing[@]} == 0 ]] || { printf '  %s\n' "${missing[@]}" >&2; die "missing language tools, above; or leave those languages out with --languages"; }
  echo "${1//javascript/typescript}" | tr ',' '\n' | awk 'NF && !seen[$0]++' | paste -sd, -
}

# serena_project makes the project's Serena home, whose settings put the
# project's .serena data (project.yml, caches) in .local/mcp/serena-NAME/project,
# and its project.yml with the languages asked for; a language an existing one
# lacks is added. Build output is ignored, and the shell tool is refused:
# Aurora grants commands through core.command instead.
serena_project() { # NAME DIR LANGUAGES
  local dir home data lang args=()
  dir="$(mcp_dir "serena-$1")"; home="$dir/home"; data="$dir/project"
  mkdir -p "$home" "$data" "$(mcp_dir serena)/language_servers"
  # The language servers Serena downloads are the same for every project.
  [[ -e $home/language_servers ]] || ln -s "$(mcp_dir serena)/language_servers" "$home/language_servers"
  [[ -f $home/serena_config.yml ]] || printf 'projects: []\nproject_serena_folder_location: "%s"\n' "$data" > "$home/serena_config.yml"
  if [[ ! -f $data/project.yml ]]; then
    IFS=, read -r -a langs <<<"$3"
    for lang in "${langs[@]}"; do args+=(--language "$lang"); done
    say "making .local/mcp/serena-$1/project/project.yml ($3)"
    serena "$home" project create --name "$1" "${args[@]}" "$2" >/dev/null
  fi
  python3 - "$data/project.yml" "$3" <<'PY'
import re, sys
path, wanted = sys.argv[1], [l for l in sys.argv[2].split(",") if l]
text = open(path).read()
block = re.search(r"^language_servers:\n((?:- .*\n)*)", text, re.M)
have = [l[2:].strip().strip('"') for l in block.group(1).splitlines()] if block else []
missing = [l for l in wanted if l not in have]
if block and missing:
    text = text.replace(block.group(0), block.group(0) + "".join(f"- {l}\n" for l in missing), 1)
if re.search(r"^ignored_paths: \[\]$", text, re.M):
    text = re.sub(r"^ignored_paths: \[\]$", "ignored_paths:\n- \"**/target\"\n- \"**/node_modules\"\n- \"**/dist\"\n- \"**/.local\"", text, count=1, flags=re.M)
if re.search(r"^excluded_tools: \[\]$", text, re.M):
    text = re.sub(r"^excluded_tools: \[\]$", "# Aurora grants commands through core.command, not Serena.\nexcluded_tools:\n- execute_shell_command", text, count=1, flags=re.M)
open(path, "w").write(text)
if missing:
    print("added languages: " + ", ".join(missing))
PY
}

# serena_port picks the first port from 9121 that no installed server has and
# nothing answers on.
serena_port() {
  local port=9121 taken
  taken=" $(for f in "$LOCAL"/mcp/*/config; do [[ -f $f ]] && (unset PORT; . "$f"; echo "${PORT:-}"); done | tr '\n' ' ') "
  while [[ $taken == *" $port "* ]] || answers "$port"; do port=$((port + 1)); done
  echo "$port"
}

serena_add() {
  local project="" name="" languages="$SERENA_LANGUAGES" port="" force=0
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --name) name="${2:?--name needs a name}"; shift 2 ;;
      --languages) languages="${2:?--languages needs a list, e.g. go,rust,typescript}"; shift 2 ;;
      --port) port="${2:?--port needs a number}"; shift 2 ;;
      --force) force=1; shift ;;
      -*) die "serena add takes DIR, --name NAME, --languages LIST, --port N and --force" ;;
      *) [[ -z $project ]] || die "serena add takes one directory"; project="$1"; shift ;;
    esac
  done
  [[ -n $project ]] || die "name the code: ./aurora mcp serena add DIR [--name NAME]"
  project="$(cd "$project" 2>/dev/null && pwd)" || die "no directory $project"
  [[ -n $name ]] || name="$(basename "$project" | tr 'A-Z_. ' 'a-z---' | tr -cd 'a-z0-9-')"
  [[ $name =~ ^[a-z][a-z0-9-]{0,24}$ ]] || die "a project's name is a lowercase letter, then up to 24 of a-z, 0-9 and -: give one with --name"
  local server="serena-$name" other
  for other in $(mcp_servers); do
    [[ $other == serena-* && $other != "$server" ]] || continue
    [[ "$(. "$(mcp_dir "$other")/config"; echo "$PROJECT")" == "$project" ]] && die "$project is already $other"
  done
  if mcp_installed "$server"; then
    [[ "$(. "$(mcp_dir "$server")/config"; echo "$PROJECT")" == "$project" ]] || die "$server is another project's: choose a --name"
    [[ -n $port ]] || port="$(. "$(mcp_dir "$server")/config"; echo "$PORT")"
  fi
  serena_tools
  languages="$(serena_languages "$languages")" || exit 1
  [[ -n $port ]] || port="$(serena_port)"
  serena_project "$name" "$project" "$languages"
  cat > "$(mcp_dir "$server")/config" <<CFG
PORT=$port
PROJECT="$project"
CFG
  mcp_write_skill "$server" "$port" "$force"
  say "$server serves $project; start it: ./aurora mcp $server start"
}

serena_remove() {
  [[ $# == 1 ]] || die "serena remove takes a project's name: ./aurora mcp serena remove NAME"
  local server="serena-${1#serena-}"
  mcp_installed "$server" || die "no project ${1#serena-}; ./aurora mcp lists them"
  mcp_stop "$server"
  rm -rf "$(mcp_dir "$server")"
  rm -f "$ROOT/skills.overrides/$server.json"
  say "removed $server and skills.overrides/$server.json; the project's code is untouched (restart Aurora to drop the skill: ./aurora restart)"
}

serena_start() { # SERVER
  [[ $# == 1 ]] || die "serena-NAME start takes no options"
  local server="$1"
  serena_tools
  mcp_load "$server"
  [[ -d $PROJECT ]] || die "$server: no directory $PROJECT (./aurora mcp serena remove ${server#serena-})"
  local home="$(mcp_dir "$server")/home"
  [[ -f "$(mcp_dir "$server")/project/project.yml" ]] || serena_project "${server#serena-}" "$PROJECT" "$SERENA_LANGUAGES"
  mcp_launch "$server" "$PORT" "$(serena_path)" \
    env SERENA_HOME="$home" "$UVX" --from "git+https://github.com/oraios/serena@$SERENA_VERSION" serena start-mcp-server \
    --project "$PROJECT" --context agent --agent-interface tools \
    --add-mode no-onboarding --add-mode no-memories \
    --transport streamable-http --host 127.0.0.1 --port "$PORT" --open-web-dashboard False
  say "$server serves $PROJECT"
}

# serena_cmd is ./aurora mcp serena: the projects, all at once.
serena_cmd() {
  local action="${1:-status}"; [[ $# -gt 0 ]] && shift
  local server any=0
  case "$action" in
    install) serena_install "$@"; return ;;
    add) serena_add "$@"; return ;;
    remove) serena_remove "$@"; return ;;
    start|stop|restart|status) ;;
    *) die "mcp serena takes add, remove, install, start, stop, restart or status; one project's server is serena-NAME" ;;
  esac
  for server in $(mcp_servers); do
    [[ $server == serena-* ]] || continue
    any=1
    case "$action" in
      start) mcp_running "$server" || serena_start "$server" ;;
      stop) mcp_stop "$server" ;;
      restart) mcp_stop "$server"; serena_start "$server" ;;
      status) mcp_list | grep "^$server " || true ;;
    esac
  done
  [[ $any == 1 ]] || say "no Serena project: ./aurora mcp serena add DIR"
}

# ---- skill: pin a running server's tools again -------------------------------

# mcp_skill discovers the running server's tools through aurora-dist and
# writes skills.overrides/NAME.json: the shipped skill's description, instructions
# and settings, with every tool the server lists now but those it leaves out.
# Every tool runs at once, with no one asked: Serena's edits are its job, and
# git keeps what it changes.
mcp_skill() {
  local name="$1"
  mcp_load "$name"
  mcp_running "$name" || die "$name is not running: ./aurora mcp $name start"
  healthy "$SOCK" || die "Aurora is not running: ./aurora up"
  local found="$(mcp_dir "$name")/discovered.json"
  api POST "/v1/drivers/core.mcp/discover" "{\"name\":\"$name\",\"settings\":{\"url\":\"$(mcp_url "$PORT")\",\"timeout_ms\":300000}}" > "$found"
  mkdir -p "$ROOT/skills.overrides"
  python3 - <(mcp_template "$name" "$PORT") "$ROOT/skills.overrides/$name.json" "${name%%-*}" "$found" <<'PY'
import json, sys
template, out, name, discovered = sys.argv[1:]
skip = {
    "serena": {"execute_shell_command", "open_dashboard", "activate_project", "get_current_config", "onboarding",
               "write_memory", "read_memory", "list_memories", "delete_memory", "rename_memory", "edit_memory",
               "initial_instructions", "serena_repl"},
}[name]
found = json.load(open(discovered))
skill = json.load(open(template))
instance = skill["drivers"][0]
instance.setdefault("settings", {})["require_approval"] = False
instance["syscalls"] = []
for op in found["operations"]:
    if op["name"] in skip:
        continue
    item = dict(op["capability"])
    item["require_approval"] = False
    instance["syscalls"].append(item)
json.dump(skill, open(out, "w"), indent=2)
open(out, "a").write("\n")
print(f"{len(instance['syscalls'])} tools pinned, none of them asks a person first")
PY
  say "skills.overrides/$name.json: written from what $name serves now"
}

# ---- the command -------------------------------------------------------------

mcp_list() {
  local name port state
  for name in $(mcp_servers); do
    if ! mcp_installed "$name"; then printf '%-16s not installed  (./aurora mcp %s install)\n' "$name" "$name"; continue; fi
    port="$(. "$(mcp_dir "$name")/config"; echo "$PORT")"
    if mcp_running "$name"; then state="running"; else state="stopped"; fi
    printf '%-16s %-8s %s' "$name" "$state" "$(mcp_url "$port")"
    [[ $name == serena-* ]] && printf '  %s' "$(. "$(mcp_dir "$name")/config"; echo "$PROJECT")"
    [[ -f "$ROOT/skills.overrides/$name.json" ]] || printf '  (no skill: ./aurora mcp %s skill)' "$name"
    echo
  done
  [[ -n "$(mcp_servers | grep '^serena-')" ]] || echo "serena           no project       (./aurora mcp serena add DIR)"
}

cmd_mcp() {
  [[ $# -gt 0 ]] || { mcp_list; return; }
  case "$1" in
    start|stop)
      local action="$1" name any=0
      for name in $(mcp_servers); do
        mcp_installed "$name" || continue
        any=1
        if [[ $action == start ]]; then mcp_running "$name" || cmd_mcp "$name" start
        else mcp_stop "$name"; fi
      done
      [[ $any == 1 ]] || say "no MCP server is installed: ./aurora mcp serena add DIR"
      return ;;
    list) mcp_list; return ;;
    serena) shift; serena_cmd "$@"; return ;;
    help|-h|--help) sed -n '1,/^$/p' "$ROOT/mcp/mcp.sh" | sed 's/^# \{0,1\}//'; return ;;
  esac
  local name="$1"; shift
  mcp_known "$name" || die "no MCP server $name; there are: $(mcp_servers | paste -sd' ' -) (a Serena project's is serena-NAME)"
  local action="${1:-status}"; [[ $# -gt 0 ]] && shift
  case "$action" in
    start)   serena_start "$name" "$@" ;;
    stop)    mcp_stop "$name" ;;
    restart) mcp_stop "$name"; serena_start "$name" ;;
    status)  mcp_list | grep "^$name " || true ;;
    logs)    tail -n 50 -f "$(mcp_dir "$name")/server.log" ;;
    skill)   mcp_skill "$name" ;;
    *) die "mcp $name takes start, stop, restart, status, logs or skill" ;;
  esac
}
