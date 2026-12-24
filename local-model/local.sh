# A small model on this Mac in place of DeepSeek, sourced by ./aurora for its
# local command. MLX, Apple's engine, serves it on loopback behind a key kept
# in the Keychain (LOCAL_MODEL_KEY); the skill model-local points the agent at
# it, and the profiles local and local-tools run on it. local-tools
# adds tools-local: web, offline commands, folders, files and a gate under one
# short set of rules. An adapter (LoRA) in .local/local-model/tools-adapter/,
# trained on those rules, is loaded over the model when it is there: it picks
# the right tool more often. It takes 1 to 2 GB of
# memory while it runs, so it starts and stops on its own, and its profiles are
# offered only while it runs.
#
#   ./aurora local install         the skills (once), then restart Aurora
#   ./aurora local start | stop | status | logs

LOCAL_MODEL="LiquidAI/LFM3-1.7B-MLX-4bit"
LOCAL_MODEL_ADDR="127.0.0.1:8081"

# local_model_chat asks the server for one token: it fails until the model is
# loaded. The key goes to curl on its standard input.
local_model_chat() {
  local key; key="$(/usr/bin/security find-generic-password -s "$KEYCHAIN" -a LOCAL_MODEL_KEY -w 2>/dev/null)" || return 1
  printf 'header = "Authorization: Bearer %s"\n' "$key" | curl -sf -K - --max-time 20 -o /dev/null \
    -H 'Content-Type: application/json' "http://$LOCAL_MODEL_ADDR/v1/chat/completions" \
    --data '{"model":"'"$LOCAL_MODEL"'","messages":[{"role":"user","content":"hi"}],"max_tokens":1}'
}

# local_model_config prints the configuration aurora-dist starts with:
# aurora.json, and once the local model is installed, a copy that trusts its
# address too, so chat goes to it without asking. Installing it is the
# operator's decision; nothing else is added to the policy.
local_model_config() {
  [[ -f "$INSTALLED/model-local.json" ]] || { echo "$ROOT/aurora.json"; return; }
  python3 -I - "$ROOT/aurora.json" "$LOCAL/aurora.json" "http://$LOCAL_MODEL_ADDR/v1" <<'PY'
import json, sys
source, target, address = sys.argv[1:]
config = json.load(open(source))
trusted = config["flow"]["trusted_models"]
if address not in trusted:
    trusted.append(address)
json.dump(config, open(target, "w"), indent=2)
print(target)
PY
}

local_model_install() {
  keychain_has LOCAL_MODEL_KEY || openssl rand -hex 32 | keychain_put LOCAL_MODEL_KEY
  mkdir -p "$INSTALLED"
  local fresh=0 name
  for name in model-local tools-local; do
    cmp -s "$ROOT/local-model/$name.json" "$INSTALLED/$name.json" || fresh=1
    cp "$ROOT/local-model/$name.json" "$INSTALLED/"
  done
  if [[ $fresh == 1 ]]; then say "the skills model-local and tools-local are installed: ./aurora restart, then ./aurora local start"
  else say "the skills model-local and tools-local are installed already"; fi
}

# local_model_running looks at the process too: after a reboot the recorded pid
# may be another program's.
local_model_running() {
  pid_alive local-model && [[ "$(ps -o command= -p "$(cat "$RUN/local-model.pid")")" == *mlx_vlm* ]]
}

# local_model_profiles offers the profiles local and local-tools while the model
# runs, and takes them away while it does not, so no one picks a profile that
# cannot answer. Aurora picks them up at once; while it is down, its next start
# does this.
local_model_profiles() {
  healthy "$SOCK" || return 0
  local file name out
  for file in "$ROOT"/local-model/profiles/*.json; do
    name="$(basename "$file" .json)"
    if local_model_running; then
      out="$(request "$SOCK" PUT "/v1/admin/profiles/$name" "$(cat "$file")")" ||
        say "the profile $name could not be added (./aurora local install, then ./aurora restart): $out"
    elif out="$(request "$SOCK" GET /v1/profiles)" && [[ $out == *"\"$name\":"* ]]; then
      out="$(request "$SOCK" DELETE "/v1/admin/profiles/$name")" || say "the profile $name stays but cannot answer now (if it is the default, choose another in Admin → Profiles): $out"
    fi
  done
}

local_model_start() {
  local_model_running && { local_model_profiles; say "the local model runs already"; return; }
  local server; server="$(command -v mlx_vlm.server || true)"
  [[ -n $server ]] || server="$HOME/.local/bin/mlx_vlm.server"
  [[ -x $server ]] || die "MLX is not installed: uv tool install --python 3.13 'mlx-vlm>=0.8.6'"
  ls "${HF_HOME:-$HOME/.cache/huggingface}/hub/models--${LOCAL_MODEL//\//--}/snapshots"/*/model.safetensors >/dev/null 2>&1 ||
    die "the model is not downloaded (1 GB): \$(uv tool dir)/mlx-vlm/bin/hf download $LOCAL_MODEL"
  keychain_has LOCAL_MODEL_KEY || die "not installed yet: ./aurora local install"
  mkdir -p "$RUN" "$LOCAL/logs"
  local adapter=()
  [[ ! -f "$LOCAL/local-model/tools-adapter/adapters.safetensors" ]] || adapter=(--adapter-path "$LOCAL/local-model/tools-adapter")
  # Offline: it serves this model alone, and fetches nothing. The prompt
  # cache stays in memory (at most half a gigabyte), never on disk. MLX refuses
  # a request unless this much memory is free beyond what it needs; its default,
  # 1 GB, refused ordinary requests on a Mac with 8 GB. Reading the prompt in
  # smaller steps keeps the peak low.
  (cd "$LOCAL" || exit 1
   MLX_VLM_SERVER_API_KEY="$(/usr/bin/security find-generic-password -s "$KEYCHAIN" -a LOCAL_MODEL_KEY -w)" \
   HF_HUB_OFFLINE=1 APC_ENABLED=1 APC_DISK_ENABLED=0 APC_MEMORY_MAX_GB=0.5 APC_MEMORY_RESERVE_GB=0.25 \
     nohup "$server" --model "$LOCAL_MODEL" ${adapter[@]+"${adapter[@]}"} --host "${LOCAL_MODEL_ADDR%:*}" --port "${LOCAL_MODEL_ADDR#*:}" \
     --prefill-step-size 512 --log-level WARNING >"$LOCAL/logs/local-model.log" 2>&1 &
   echo $! > "$RUN/local-model.pid")
  for _ in $(seq 1 120); do
    local_model_chat && { local_model_profiles; say "the local model is ready: choose the profile local or local-tools; ./aurora local stop frees its memory"; return; }
    pid_alive local-model || { tail -5 "$LOCAL/logs/local-model.log" >&2; die "the local model exited; log above"; }
    sleep 0.5
  done
  die "the local model did not become ready: ./aurora local logs"
}

local_model_stop() {
  if local_model_running; then
    kill "$(cat "$RUN/local-model.pid")"
    for _ in $(seq 1 50); do pid_alive local-model || break; sleep 0.2; done
    say "stopped the local model"
  fi
  rm -f "$RUN/local-model.pid"
  local_model_profiles
}

cmd_local() {
  [[ $(platform) == darwin-arm64 ]] && keychain_on || die "the local model needs a Mac with Apple silicon and the Keychain"
  case "${1:-status}" in
    install) local_model_install ;;
    start)   local_model_start ;;
    stop)    local_model_stop ;;
    status)  if local_model_running; then echo "local model: running (pid $(cat "$RUN/local-model.pid")), $LOCAL_MODEL"; else echo "local model: stopped"; fi ;;
    logs)    tail -n 50 -f "$LOCAL/logs/local-model.log" ;;
    *) die "usage: ./aurora local [install | start | stop | status | logs]" ;;
  esac
}
