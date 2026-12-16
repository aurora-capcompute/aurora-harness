# Shared by the pinned build steps. The launcher supplies ROOT and pipefail.
pinned_environment() {
  export GOWORK=off GOTOOLCHAIN=local
  export GOCACHE="$ROOT/.cache/go-build" GOMODCACHE="$ROOT/.cache/go-mod"
  export CARGO_HOME="$ROOT/.cache/cargo" CARGO_TARGET_DIR="$ROOT/.cache/target"
  export GOTMPDIR="$ROOT/.cache/tmp" TMPDIR="$ROOT/.cache/tmp"
  mkdir -p "$GOTMPDIR" "$ROOT/.cache/git"
  if [[ ${AURORA_OFFLINE:-0} == 1 ]]; then
    export GOPROXY=off CARGO_NET_OFFLINE=true
  fi
}

# Export a commit into a fresh directory. Keep Git objects, never a mutable
# checkout. Only the caller supplies repository names, never the pin file.
export_pin() {
  local repo="$1" revision="$2" dest="$3" upstream="${4:-$1}"
  local cache="$ROOT/.cache/git/$upstream.git"
  if [[ ! $revision =~ ^[0-9a-f]{40}$ ]]; then
    echo "Expected a full commit ID for $repo" >&2
    return 1
  fi
  if [[ ! -d "$cache" ]]; then git init -q --bare "$cache"; fi
  if ! git --git-dir="$cache" cat-file -e "$revision^{commit}" 2>/dev/null; then
    if [[ ${AURORA_OFFLINE:-0} == 1 ]]; then
      echo "Missing cached commit $revision for $repo in offline mode" >&2
      return 1
    fi
    echo "Fetching $upstream at $revision" >&2
    git --git-dir="$cache" fetch --quiet --no-tags --depth=1 \
      "https://github.com/aurora-capcompute/$upstream.git" "$revision:refs/pins/$revision"
  fi
  mkdir -p "$dest"
  git --git-dir="$cache" archive "$revision" | tar -xf - -C "$dest"
}
