"""Render explicitly configured host integrations into the launcher's opt-in directory."""
import json
import os
from pathlib import Path
import re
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
    if not binary.is_absolute() or not binary.is_file() or not os.access(binary, os.X_OK):
        raise ValueError("AURORA_TWG_PATH must be an absolute path to an executable")
    env = {"HOME": str(Path.home()), "PATH": "/usr/bin:/bin", "TWG_AGENT_DEFAULTS": "1",
           "TWG_PROFILE": os.environ.get("AURORA_TWG_PROFILE") or "default"}
    site = os.environ.get("AURORA_TWG_SITE")
    if site:
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", site):
            raise ValueError("AURORA_TWG_SITE must be a site hostname or cloud ID")
        env["TWG_SITE"] = site
    skill = json.loads((ROOT / "skills/atlassian.json.in").read_text())
    for op in skill["drivers"][0]["syscalls"]:
        op.update(path=str(binary), dir="/", env=env)
    return skill


def configured():
    repos = os.environ.get("AURORA_GIT_REPOS")
    if repos:
        paths = [Path(p) for p in repos.split(os.pathsep)]
        if any(not p.is_absolute() or not (p / ".git").exists() for p in paths):
            raise ValueError("AURORA_GIT_REPOS requires absolute paths to Git checkouts")
        if not Path("/usr/bin/sandbox-exec").is_file():
            raise ValueError("The Git skill requires macOS sandbox-exec")
        yield "git", git_skill(sorted({str(p.resolve()) for p in paths}))
    binary = os.environ.get("AURORA_TWG_PATH")
    if binary:
        yield "atlassian", atlassian_skill(Path(binary))
    port = os.environ.get("AURORA_IDEA_PORT")
    if port:
        if not re.fullmatch("[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
            raise ValueError("AURORA_IDEA_PORT must be a port number from 1 to 65535")
        skill = json.loads((ROOT / "skills/intellij-idea.json.in").read_text())
        settings = skill["drivers"][0]["settings"]
        settings["url"] = settings["url"].format(port=int(port))
        yield "intellij-idea", skill


if __name__ == "__main__":
    try:
        for name, skill in configured():
            (Path(sys.argv[1]) / (name + ".json")).write_text(json.dumps(skill))
    except ValueError as error:
        raise SystemExit(str(error))
