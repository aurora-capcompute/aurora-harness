# Optional MCP servers, run beside Aurora on this machine: sourced by ./aurora
# for its mcp command. Each server is installed once (its tools fetched, its
# skill written to skills.local/), then started and stopped on its own. Its
# settings, pid, log and data live in .local/mcp/<name>/.
#
#   ./aurora mcp                                   the servers: installed, running, where
#   ./aurora mcp serena install [--project DIR] [--languages go,rust,typescript] [--port N] [--force]
#   ./aurora mcp firefox install [--port N] [--window] [--force]
#   ./aurora mcp NAME start | stop | restart | status | logs
#   ./aurora mcp NAME skill                        pin the running server's tools in its skill again
#   ./aurora mcp start | stop                      every installed server
#
# serena: code by symbols (find, references, edits) over language servers, for
# one project: Serena serves the directory --project names, and makes its
# .serena/project.yml if there is none. typescript covers JavaScript too.
# firefox: a Firefox the agent drives, through supergateway (firefox-mcp
# speaks only stdio, and a stateful gateway keeps the browser between calls).

MCP_SERVERS=(serena firefox)

SERENA_VERSION="v2.1.0"
SERENA_LANGUAGES="go,rust,typescript"
SUPERGATEWAY_VERSION="4.4.0"
FIREFOX_MCP_VERSION="0.11.2"

mcp_dir() { echo "$LOCAL/mcp/$1"; }
mcp_known() { local n; for n in "${MCP_SERVERS[@]}"; do [[ $n == "$1" ]] && return 0; done; return 1; }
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

# mcp_write_skill writes the server's skill to skills.local/NAME.json, from the
# template shipped in mcp/NAME/skill.json, at this install's port. An
# existing skill is kept unless force is set; a replaced one is kept beside
# the server's settings.
mcp_write_skill() { # NAME PORT FORCE
  local name="$1" port="$2" force="$3" target="$ROOT/skills.local/$1.json"
  mkdir -p "$ROOT/skills.local"
  if [[ -f $target && $force != 1 ]]; then
    say "skills.local/$name.json: kept (yours); --force replaces it with the shipped one"
    return
  fi
  [[ -f $target ]] && cp "$target" "$(mcp_dir "$name")/skill.replaced.json" && say "your old skills.local/$name.json is kept in .local/mcp/$name/skill.replaced.json"
  sed "s|__URL__|$(mcp_url "$port")|g" "$ROOT/mcp/$name/skill.json" > "$target"
  say "skills.local/$name.json: written (restart Aurora to add a new skill: ./aurora restart)"
}

# ---- serena ----------------------------------------------------------------

serena_path() { # the PATH Serena and its language servers run with
  local p="/usr/bin:/bin:/usr/sbin:/sbin" d
  for d in "$(dirname "$UVX")" "$NODE_BIN" "$HOME/go/bin" /opt/homebrew/opt/rustup/bin "$HOME/.cargo/bin" /opt/homebrew/bin /usr/local/bin "$(dirname "$(command -v go 2>/dev/null || echo /nonexistent/go)")"; do
    [[ -d $d ]] && p="$d:$p"
  done
  echo "$p"
}

serena() { "$UVX" --from "git+https://github.com/oraios/serena@$SERENA_VERSION" serena "$@"; }

# serena_project makes the project's .serena/project.yml if it has none, with
# the languages asked for, and adds a language an existing one lacks. Build
# output is ignored, and the shell tool is refused: Aurora grants commands
# through core.command instead.
serena_project() { # DIR LANGUAGES
  local dir="$1" languages="$2" lang args=()
  if [[ ! -f "$dir/.serena/project.yml" ]]; then
    IFS=, read -r -a langs <<<"$languages"
    for lang in "${langs[@]}"; do args+=(--language "$lang"); done
    say "making $dir/.serena/project.yml ($languages)"
    (cd /tmp && serena project create --name "$(basename "$dir")" "${args[@]}" "$dir" >/dev/null)
  fi
  python3 - "$dir/.serena/project.yml" "$languages" <<'PY'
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

serena_install() {
  local project="" languages="$SERENA_LANGUAGES" port=9121 force=0
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --project) project="${2:?--project needs a directory}"; shift 2 ;;
      --languages) languages="${2:?--languages needs a list, e.g. go,rust,typescript}"; shift 2 ;;
      --port) port="${2:?--port needs a number}"; shift 2 ;;
      --force) force=1; shift ;;
      *) die "serena install takes --project DIR, --languages LIST, --port N and --force" ;;
    esac
  done
  if [[ -z $project ]]; then
    mcp_installed serena && project="$(. "$(mcp_dir serena)/config"; echo "$PROJECT")"
    [[ -n $project ]] || die "name the code Serena serves: ./aurora mcp serena install --project DIR"
  fi
  project="$(cd "$project" 2>/dev/null && pwd)" || die "no directory $project"

  UVX="$(command -v uvx 2>/dev/null || find_tool "$HOME/.local/bin/uvx" "$HOME/.cargo/bin/uvx" /opt/homebrew/bin/uvx || true)"
  [[ -n $UVX ]] || die "Serena runs with uv: install it (brew install uv, or see https://docs.astral.sh/uv/), then run this again"
  NODE_BIN="$(node_bin || true)"

  # Each language needs its language server, or a toolchain Serena installs one with.
  local lang missing=()
  IFS=, read -r -a langs <<<"$languages"
  for lang in "${langs[@]}"; do
    case "$lang" in
      go)
        if ! find_tool "$(command -v gopls 2>/dev/null)" "$HOME/go/bin/gopls" /opt/homebrew/bin/gopls >/dev/null; then
          if command -v go >/dev/null; then say "installing gopls (go install golang.org/x/tools/gopls@latest)"; go install golang.org/x/tools/gopls@latest
          else missing+=("go: install Go, then gopls (go install golang.org/x/tools/gopls@latest)"); fi
        fi ;;
      rust)
        local rustup; rustup="$(command -v rustup 2>/dev/null || find_tool /opt/homebrew/opt/rustup/bin/rustup "$HOME/.cargo/bin/rustup" || true)"
        if [[ -n $rustup ]]; then
          "$rustup" which rust-analyzer >/dev/null 2>&1 || { say "installing rust-analyzer (rustup component add rust-analyzer)"; "$rustup" component add rust-analyzer; }
        else missing+=("rust: install rustup, then rust-analyzer (rustup component add rust-analyzer)"); fi ;;
      typescript|javascript)
        [[ -n $NODE_BIN ]] || missing+=("typescript: install Node.js (brew install node); Serena installs the language server with npm") ;;
    esac
  done
  [[ ${#missing[@]} == 0 ]] || { printf '  %s\n' "${missing[@]}" >&2; die "missing language tools, above; or leave those languages out with --languages"; }
  # JavaScript is the typescript language server's too: list each server once.
  languages="$(echo "${languages//javascript/typescript}" | tr ',' '\n' | awk 'NF && !seen[$0]++' | paste -sd, -)"

  mkdir -p "$(mcp_dir serena)"
  say "fetching Serena $SERENA_VERSION (uvx)"
  (cd /tmp && serena --help >/dev/null)
  serena_project "$project" "$languages"
  cat > "$(mcp_dir serena)/config" <<EOF
PORT=$port
PROJECT="$project"
UVX="$UVX"
NODE_BIN="$NODE_BIN"
EOF
  mcp_write_skill serena "$port" "$force"
  say "serena installed for $project; start it: ./aurora mcp serena start"
}

serena_start() {
  local project=""
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --project) project="${2:?--project needs a directory}"; shift 2 ;;
      *) die "serena start takes --project DIR" ;;
    esac
  done
  mcp_load serena
  if [[ -n $project ]]; then
    PROJECT="$(cd "$project" 2>/dev/null && pwd)" || die "no directory $project"
    serena_project "$PROJECT" "$SERENA_LANGUAGES"
    sed -i '' "s|^PROJECT=.*|PROJECT=\"$PROJECT\"|" "$(mcp_dir serena)/config"
  fi
  [[ -f "$PROJECT/.serena/project.yml" ]] || serena_project "$PROJECT" "$SERENA_LANGUAGES"
  mcp_launch serena "$PORT" "$(serena_path)" \
    "$UVX" --from "git+https://github.com/oraios/serena@$SERENA_VERSION" serena start-mcp-server \
    --project "$PROJECT" --context agent --agent-interface tools \
    --add-mode no-onboarding --add-mode no-memories \
    --transport streamable-http --host 127.0.0.1 --port "$PORT" --open-web-dashboard False
  say "serena serves $PROJECT"
}

# ---- firefox ---------------------------------------------------------------

firefox_install() {
  local port=9122 headless=1 force=0
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --port) port="${2:?--port needs a number}"; shift 2 ;;
      --window) headless=0; shift ;;
      --force) force=1; shift ;;
      *) die "firefox install takes --port N, --window and --force" ;;
    esac
  done
  local node firefox
  node="$(node_bin)" || die "the Firefox server runs with Node.js 20.19 or later: brew install node"
  firefox="$(find_tool "/Applications/Firefox.app/Contents/MacOS/firefox" "$HOME/Applications/Firefox.app/Contents/MacOS/firefox" "$(command -v firefox 2>/dev/null)")" ||
    die "no Firefox found: install it (brew install --cask firefox), then run this again"
  mkdir -p "$(mcp_dir firefox)/profile"
  say "fetching supergateway $SUPERGATEWAY_VERSION and firefox-mcp $FIREFOX_MCP_VERSION (npm)"
  PATH="$node:/usr/bin:/bin" "$node/npm" exec --yes --package "supergateway@$SUPERGATEWAY_VERSION" --package "@mozilla/firefox-mcp@$FIREFOX_MCP_VERSION" -- true >/dev/null
  cat > "$(mcp_dir firefox)/config" <<EOF
PORT=$port
HEADLESS=$headless
NODE_BIN="$node"
FIREFOX="$firefox"
EOF
  mcp_write_skill firefox "$port" "$force"
  say "firefox installed ($([[ $headless == 1 ]] && echo headless || echo in a window)); start it: ./aurora mcp firefox start"
}

firefox_start() {
  [[ $# == 0 ]] || die "firefox start takes no options: install again to change them"
  mcp_load firefox
  local profile server
  profile="$(mcp_dir firefox)/profile"
  # A dedicated profile: the agent never sees your own cookies or sessions.
  server="'$NODE_BIN/npx' -y @mozilla/firefox-mcp@$FIREFOX_MCP_VERSION --tool-preset slim --firefox-path '$FIREFOX' --profile-path '$profile'"
  [[ $HEADLESS == 1 ]] && server+=" --headless"
  mcp_launch firefox "$PORT" "$NODE_BIN:/usr/bin:/bin:/usr/sbin" \
    "$NODE_BIN/npx" -y "supergateway@$SUPERGATEWAY_VERSION" --stdio "$server" \
    --outputTransport streamableHttp --stateful --sessionTimeout 3600000 \
    --host 127.0.0.1 --port "$PORT" --logLevel info
}

# ---- skill: pin a running server's tools again -------------------------------

# mcp_skill discovers the running server's tools through aurora-dist and
# writes skills.local/NAME.json: the shipped skill's description, instructions
# and settings, with every tool the server lists now but those it leaves out.
# A tool the server calls read-only runs at once, and so does one that touches
# only the server's own state (firefox's select_page, close_page); every other
# asks a person.
mcp_skill() {
  local name="$1"
  mcp_load "$name"
  mcp_running "$name" || die "$name is not running: ./aurora mcp $name start"
  healthy "$SOCK" || die "Aurora is not running: ./aurora up"
  local found="$(mcp_dir "$name")/discovered.json"
  api POST "/v1/syscalls/mcp.$name/discover" "{\"settings\":{\"url\":\"$(mcp_url "$PORT")\",\"timeout_ms\":300000}}" > "$found"
  mkdir -p "$ROOT/skills.local"
  python3 - "$ROOT/mcp/$name/skill.json" "$ROOT/skills.local/$name.json" "$(mcp_url "$PORT")" "$name" "$found" <<'PY'
import json, sys
template, out, url, name, discovered = sys.argv[1:]
skip = {
    "serena": {"execute_shell_command", "open_dashboard", "activate_project", "get_current_config", "onboarding",
               "write_memory", "read_memory", "list_memories", "delete_memory", "rename_memory", "edit_memory",
               "initial_instructions", "serena_repl"},
    "firefox": {"upload_file_by_uid", "drag_by_uid_to_uid", "screenshot_page", "screenshot_by_uid", "clear_snapshot"},
}[name]
# Tools a server does not call read-only that touch only its own state.
free = {"serena": set(), "firefox": {"select_page", "close_page"}}[name]
found = json.load(open(discovered))
skill = json.load(open(template))
grant = skill["syscalls"][0]
grant["url"] = url
grant["capabilities"] = []
for op in found["operations"]:
    if op["name"] in skip:
        continue
    item = dict(op["capability"])
    item["require_approval"] = op["name"] not in free and not (op.get("hints") or {}).get("read_only", False)
    grant["capabilities"].append(item)
json.dump(skill, open(out, "w"), indent=2)
open(out, "a").write("\n")
asks = sum(1 for c in grant["capabilities"] if c["require_approval"])
print(f"{len(grant['capabilities'])} tools pinned, {asks} of them ask a person first")
PY
  say "skills.local/$name.json: written from what $name serves now"
}

# ---- the command -------------------------------------------------------------

mcp_list() {
  local name port state
  for name in "${MCP_SERVERS[@]}"; do
    if ! mcp_installed "$name"; then printf '%-8s not installed  (./aurora mcp %s install)\n' "$name" "$name"; continue; fi
    port="$(. "$(mcp_dir "$name")/config"; echo "$PORT")"
    if mcp_running "$name"; then state="running"; else state="stopped"; fi
    printf '%-8s %-8s %s' "$name" "$state" "$(mcp_url "$port")"
    [[ $name == serena ]] && printf '  project %s' "$(. "$(mcp_dir serena)/config"; echo "$PROJECT")"
    [[ -f "$ROOT/skills.local/$name.json" ]] || printf '  (no skill: ./aurora mcp %s install --force)' "$name"
    echo
  done
}

cmd_mcp() {
  [[ $# -gt 0 ]] || { mcp_list; return; }
  case "$1" in
    start|stop)
      local action="$1" name any=0
      for name in "${MCP_SERVERS[@]}"; do
        mcp_installed "$name" || continue
        any=1
        if [[ $action == start ]]; then mcp_running "$name" || cmd_mcp "$name" start
        else mcp_stop "$name"; fi
      done
      [[ $any == 1 ]] || say "no MCP server is installed: ./aurora mcp serena install, ./aurora mcp firefox install"
      return ;;
    list) mcp_list; return ;;
    help|-h|--help) sed -n '1,17p' "$ROOT/mcp/mcp.sh" | sed 's/^# \{0,1\}//'; return ;;
  esac
  local name="$1"; shift
  mcp_known "$name" || die "no MCP server $name; there are: ${MCP_SERVERS[*]}"
  local action="${1:-status}"; [[ $# -gt 0 ]] && shift
  case "$action" in
    install) "${name}_install" "$@" ;;
    start)   "${name}_start" "$@" ;;
    stop)    mcp_stop "$name" ;;
    restart) mcp_stop "$name"; "${name}_start" ;;
    status)  mcp_list | grep "^$name " || true ;;
    logs)    tail -n 50 -f "$(mcp_dir "$name")/server.log" ;;
    skill)   mcp_skill "$name" ;;
    *) die "mcp $name takes install, start, stop, restart, status, logs or skill" ;;
  esac
}
