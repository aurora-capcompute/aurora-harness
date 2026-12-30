"""Render the host integrations set up and working here into the launcher's opt-in
directory. ./aurora init records which are enabled, with their options, in
.local/integrations.json; environment variables (AURORA_GIT_REPOS, AURORA_FZF_ROOTS,
AURORA_TWG_PATH) override it. One that cannot work is left out with the reason; a declined one is left
out silently."""
import json
import os
from pathlib import Path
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
    # Earlier installations kept the finder roots under git.
    choice = state.get("fzf", state.get("git"))
    repos = os.environ.get("AURORA_GIT_REPOS")
    if not repos and choice is not None and not choice.get("enabled"):
        return []
    paths = [Path(p) for p in (repos.split(os.pathsep) if repos else (choice or {}).get("repos", []))]
    if "AURORA_PROJECT_ROOTS" in os.environ:
        paths = [Path(p) for p in os.environ["AURORA_PROJECT_ROOTS"].split(os.pathsep) if p]
    for p in paths:
        if "AURORA_PROJECT_ROOTS" not in os.environ and not (p.is_absolute() and (p / ".git").exists()):
            raise Unavailable(f"{p} is not the absolute path of a Git checkout")
    roots = sorted({str(p.resolve()) for p in paths})
    library = ROOT / "library"
    if library.is_dir() and not library.is_symlink():
        roots.append(str(library))
    return roots


def finder_skill(state):
    """The fzf skill over its directories; None when there are none."""
    # An explicit override (including an empty value) replaces all defaults.
    explicit = os.environ.get("AURORA_FZF_ROOTS")
    paths = finder_defaults(state) if explicit is None else explicit.split(os.pathsep) if explicit else []
    if not paths:
        return None
    for path in map(Path, paths):
        if not path.is_absolute() or not path.is_dir() or path.resolve() == Path("/"):
            raise Unavailable(f"it searches absolute directories other than /, not {str(path)!r}")
    skill = json.loads((ROOT / "skills/fzf.json.in").read_text())
    skill["drivers"][0]["settings"].update(roots=sorted({str(Path(p).resolve()) for p in paths}))
    return skill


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
    for name, build in (("fzf", finder_skill), ("atlassian", atlassian_skill)):
        try:
            skill = build(state)
        except Unavailable as why:
            skill = why
        if skill:
            yield name, skill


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
