# The command supergateway starts for each MCP session: firefox-mcp, in a new
# Firefox profile of its own. Firefox runs one instance per profile, so
# sessions that shared one would fail (the second Firefox hands off to the
# first and exits), and Marionette serves one WebDriver session at a time, so
# they cannot share one Firefox either. A profile per session also keeps one
# Aurora session's cookies and logins from the next.
#
#   sh session.sh PROFILES_DIR COMMAND… (firefox-mcp, without --profile-path)
#
# The profile is PROFILES_DIR/<this pid>, removed when the session ends; one
# left behind by a session that was killed is removed by the next one.

dir="$1"; shift
mkdir -p "$dir" || exit 1
for old in "$dir"/*; do
  [ -d "$old" ] || continue
  kill -0 "${old##*/}" 2>/dev/null || rm -rf "$old"
done
profile="$dir/$$"
mkdir "$profile" || exit 1
trap 'rm -rf "$profile"' EXIT
trap 'exit 143' HUP INT TERM
"$@" --profile-path "$profile"
