"""Render the host integrations set up and working here into the launcher's opt-in
directory. ./aurora init records which are enabled, with their options, in
.local/integrations.json; environment variables (AURORA_GIT_REPOS, AURORA_IDEA_PORT,
AURORA_TWG_PATH) override it. Each is checked with its own tool first, and one that
cannot work is left out with the reason; a declined one is left out silently."""
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import socket
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def git_skill(repos):
    # Block helpers even if a checkout defines filters or other external commands.
    policy = ('(version 1)(allow default)(deny file-write* network* process-fork)'
              '(allow file-write* (literal "/dev/null"))')
    prefix = ["-p", policy, "/usr/bin/git", "--no-pager", "--no-optional-locks",
              "--literal-pathspecs", "--no-lazy-fetch", "-C", "{repo}",
              "--git-dir=.git", "--work-tree=.", "-c", "core.fsmonitor=false",
              "-c", "core.hooksPath=/dev/null", "-c", "submodule.recurse=false"]
    env = {"PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
           "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "none", "GIT_NO_REPLACE_OBJECTS": "1"}
    revision = r"[a-zA-Z0-9_][a-zA-Z0-9_./^~+-]{0,199}"
    file = {"pattern": r"[^/:\\\x00-\x1f][^:\\\x00-\x1f]{0,999}",
            "exclude": r"(?i)(.*/)?(\.\.|\.git|\.env(\..*)?|\.local|\.ssh|.*\.(pem|key|p12))(/.*)?"}
    params = {"repo": repos, "path": dict(file, default="."), "file": file,
              "rev": {"pattern": revision, "default": "HEAD"}, "base": revision,
              "count": {"pattern": "[1-9][0-9]?|100", "default": "25"},
              "skip": {"pattern": "[0-9]{1,6}", "default": "0"}, "text": ".{1,256}"}
    skill = json.loads((ROOT / "skills/git.json.in").read_text())
    for op in skill["drivers"][0]["syscalls"]:
        args = prefix + op["args"]
        op.update(path="/usr/bin/sandbox-exec", dir="/", env=env, args=args,
                  params={k: params[k] for k in re.findall(r"\{([a-z]+)\}", " ".join(args))},
                  timeout_ms=30000, max_output_bytes=131072, require_approval=True, labels=["local_data"])
    return skill


def atlassian_skill(binary):
    """Bind host settings once. Only the TWG executable runs on a read."""
    skill = json.loads((ROOT / "skills/atlassian.json.in").read_text())
    for op in skill["drivers"][0]["syscalls"]:
        op.update(path=str(binary), dir="/", env=twg_environment())
    return skill


def twg_environment():
    env = {"HOME": str(Path.home()), "PATH": "/usr/bin:/bin", "TWG_AGENT_DEFAULTS": "1",
           "TWG_PROFILE": os.environ.get("AURORA_TWG_PROFILE") or "default"}
    site = os.environ.get("AURORA_TWG_SITE") or recorded().get("atlassian", {}).get("site")
    if site:
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", site):
            raise Unavailable("AURORA_TWG_SITE must be a site hostname or cloud ID")
        env["TWG_SITE"] = site
    return env


class Unavailable(Exception):
    """An integration that cannot work here; start without it, saying why."""


# Where installers put the Atlassian TWG CLI, besides the launcher's PATH.
TWG_DIRS = ["/opt/homebrew/bin", "/usr/local/bin", str(Path.home() / ".local/bin")]


def find_twg(recorded=""):
    configured = os.environ.get("AURORA_TWG_PATH") or recorded
    if configured:
        binary = Path(configured)
        if not binary.is_absolute() or not binary.is_file() or not os.access(binary, os.X_OK):
            raise Unavailable("AURORA_TWG_PATH must be an absolute path to an executable")
        return binary
    found = shutil.which("twg", path=os.pathsep.join([os.environ.get("PATH", ""), *TWG_DIRS]))
    return Path(found) if found else None


def check_twg(binary):
    """TWG's own credential check: signed in, token valid, site reachable."""
    try:
        done = subprocess.run([str(binary), "doctor", "--basic"], env=twg_environment(),
                              capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Unavailable(f"twg doctor --basic did not finish ({error.__class__.__name__})")
    if done.returncode != 0:
        raise Unavailable("twg doctor --basic failed: sign in with twg login")


def check_port(port):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
    except OSError:
        raise Unavailable(f"nothing listens on 127.0.0.1:{port}: start IntelliJ IDEA with its MCP server")


STATE = ROOT / ".local/integrations.json"


def recorded():
    """What ./aurora init recorded: each integration enabled, with its options."""
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def configured(probe=True, state=None):
    """Yield (name, skill) for each integration set up and working here, and
    (name, Unavailable) for one set up that cannot work. Probes run each
    tool's own check unless probe is false (the self-test compiles disposable
    bindings without invoking anything)."""
    state = recorded() if state is None else state
    def chose(name):
        entry = state.get(name, {})
        return entry if entry.get("enabled") else None
    git_choice, twg_choice, idea_choice = chose("git"), chose("atlassian"), chose("intellij-idea")
    repos = os.environ.get("AURORA_GIT_REPOS") or os.pathsep.join((git_choice or {}).get("repos", []))
    roots = []
    if repos:
        try:
            paths = [Path(p) for p in repos.split(os.pathsep)]
            if any(not p.is_absolute() or not (p / ".git").exists() for p in paths):
                raise Unavailable("AURORA_GIT_REPOS requires absolute paths to Git checkouts")
            if not Path("/usr/bin/sandbox-exec").is_file():
                raise Unavailable("the Git skill requires macOS sandbox-exec")
            roots = sorted({str(p.resolve()) for p in paths})
            yield "git", git_skill(roots)
        except Unavailable as why:
            yield "git", why
    if roots or os.environ.get("AURORA_FZF_ROOTS"):
        try:
            finder = runpy.run_path(str(ROOT / "dev/fzf_skill.py"))["bind"](roots)
            if finder:
                yield "fzf", finder
        except ValueError as why:
            yield "fzf", Unavailable(str(why))
    try:
        binary = (find_twg(twg_choice.get("path", "")) if twg_choice else None) if not os.environ.get("AURORA_TWG_PATH") else find_twg()
        if binary:
            if probe:
                check_twg(binary)
            yield "atlassian", atlassian_skill(binary)
    except Unavailable as why:
        yield "atlassian", why
    port = os.environ.get("AURORA_IDEA_PORT") or (str(idea_choice["port"]) if idea_choice and idea_choice.get("port") else "")
    if port:
        try:
            if not re.fullmatch("[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
                raise Unavailable("AURORA_IDEA_PORT must be a port number from 1 to 65535")
            if probe:
                check_port(int(port))
            skill = json.loads((ROOT / "skills/intellij-idea.json.in").read_text())
            settings = skill["drivers"][0]["settings"]
            settings["url"] = settings["url"].format(port=int(port))
            yield "intellij-idea", skill
        except Unavailable as why:
            yield "intellij-idea", why


if __name__ == "__main__":
    args = sys.argv[1:]
    probe = "--no-probe" not in args
    out = Path([a for a in args if not a.startswith("--")][0])
    for name, skill in configured(probe):
        if isinstance(skill, Unavailable):
            print(f"› {name}: not offered: {skill}", file=sys.stderr)
            continue
        (out / (name + ".json")).write_text(json.dumps(skill))
