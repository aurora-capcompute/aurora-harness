"""Render the host integrations set up and working here into the launcher's opt-in
directory. ./aurora init records which are enabled, with their options, in
.local/integrations.json; environment variables (AURORA_GIT_REPOS, AURORA_FZF_ROOTS,
AURORA_TWG_PATH) override it. One that cannot work is left out with the reason; a declined one is left
out silently."""
import json
import os
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]


class Unavailable(Exception):
    """An integration that cannot work here; start without it, saying why."""


STATE = ROOT / ".local/integrations.json"


def recorded():
    """What ./aurora init recorded: each integration enabled, with its options."""
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def finder_defaults(state):
    # An explicit override (including an empty value) replaces all defaults.
    if "AURORA_FZF_ROOTS" in os.environ:
        return []
    # Earlier installations kept the finder roots under git.
    choice = state.get("fzf", state.get("git"))
    repos = os.environ.get("AURORA_GIT_REPOS")
    if not repos and choice is not None and not choice.get("enabled"):
        return []
    paths = [Path(p) for p in (repos.split(os.pathsep) if repos else (choice or {}).get("repos", []))]
    if "AURORA_PROJECT_ROOTS" in os.environ:
        paths = [Path(p) for p in os.environ["AURORA_PROJECT_ROOTS"].split(os.pathsep) if p]
    elif any(not p.is_absolute() or not (p / ".git").exists() for p in paths):
        raise ValueError("AURORA_GIT_REPOS requires absolute paths to Git checkouts")
    roots = sorted({str(p.resolve()) for p in paths})
    docs = ROOT / "docs"
    if docs.is_dir() and not docs.is_symlink():
        roots.append(str(docs))
    return roots


def atlassian_skill(state):
    """The atlassian skill, running the twg that ./aurora init found or
    AURORA_TWG_PATH names, with its own login; None when not set up."""
    choice = state.get("atlassian", {})
    path = os.environ.get("AURORA_TWG_PATH") or (choice.get("path") if choice.get("enabled") else None)
    if not path:
        return None
    if not os.path.isabs(path) or not os.path.isfile(path) or not os.access(path, os.X_OK):
        raise Unavailable(f"twg is not at {path}: run ./aurora init atlassian")
    skill = json.loads((ROOT / "skills/atlassian.json.in").read_text())
    for op in skill["drivers"][0]["syscalls"]:
        op.update(path=os.path.normpath(path), dir="/", env={
            "HOME": str(Path.home()), "PATH": "/usr/bin:/bin", "TWG_AGENT_DEFAULTS": "1"})
    return skill


def configured(state=None):
    """Yield (name, skill) for each integration set up and working here, and
    (name, Unavailable) for one set up that cannot work."""
    state = recorded() if state is None else state
    try:
        roots = finder_defaults(state)
        if roots or os.environ.get("AURORA_FZF_ROOTS"):
            finder = runpy.run_path(str(ROOT / "dev/fzf_skill.py"))["bind"](roots)
            if finder:
                yield "fzf", finder
    except ValueError as why:
        yield "fzf", Unavailable(str(why))
    try:
        skill = atlassian_skill(state)
        if skill:
            yield "atlassian", skill
    except Unavailable as why:
        yield "atlassian", why


def workspace_skill():
    """The workspace skill, unless aurora.local.json allows no project. Which
    ones a session works on is attached in the page, within its roots."""
    if os.environ.get("AURORA_PROJECT_ROOTS") == "":
        return None
    return json.loads((ROOT / "skills/workspace.json.in").read_text())


if __name__ == "__main__":
    out = Path(sys.argv[1])
    workspace = workspace_skill()
    if workspace:
        (out / "workspace.json").write_text(json.dumps(workspace))
    for name, skill in configured():
        if isinstance(skill, Unavailable):
            print(f"› {name}: not offered: {skill}", file=sys.stderr)
            continue
        (out / (name + ".json")).write_text(json.dumps(skill))
