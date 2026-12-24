"""Render the host integrations set up and working here into the launcher's opt-in
directory. ./aurora init records which are enabled, with their options, in
.local/integrations.json; environment variables (AURORA_GIT_REPOS, AURORA_FZF_ROOTS)
override it. One that cannot work is left out with the reason; a declined one is left
out silently."""
import json
import os
from pathlib import Path
import re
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


def project_mounts(roots):
    if len(roots) == 1:
        return [{"source": roots[0], "writable": True}]
    mounts, taken = [], set()
    for root in roots:
        # A target is a plain name, its own in any case.
        base = re.sub(r"[^A-Za-z0-9._-]", "-", Path(root).name).lstrip(".-") or "project"
        name, n = base, 2
        while name.lower() in taken:
            name, n = f"{base}-{n}", n + 1
        taken.add(name.lower())
        mounts.append({"source": root, "target": "/workspace/" + name, "writable": True})
    return mounts


def workspace_skill():
    roots = os.environ.get("AURORA_PROJECT_ROOTS")
    if roots == "":
        return None
    skill = json.loads((ROOT / "skills/workspace.json.in").read_text())
    if roots:
        mounts = project_mounts(roots.split(os.pathsep))
        for environment in skill["drivers"][0]["settings"]["environments"]:
            environment["mounts"] = mounts
    return skill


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
