"""./aurora init: set up the skills that need something on this machine.

Each integration says what it does and asks its options. One that needs a
program of its own (Atlassian's twg) is set up only where that is installed.
The answer is recorded in .local/integrations.json: enabled with its options,
or declined. The launcher offers a skill only for an enabled integration that
can work at start (dev/local_skills.py). Run init again to change an answer.

Usage: init.py STATE_FILE [NAME...]   (no NAME: every integration)
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

STATE = Path(sys.argv[1])
# Where installers put programs, besides the terminal's PATH.
EXTRA_PATH = ["/opt/homebrew/bin", "/usr/local/bin", str(Path.home() / ".local/bin")]


def which(tool):
    return shutil.which(tool, path=os.pathsep.join([os.environ.get("PATH", ""), *EXTRA_PATH]))


def say(text=""):
    print(text, flush=True)


def ask(question, default=True):
    """A yes or no; the default on an empty answer or no terminal."""
    hint = "[Y/n]" if default else "[y/N]"
    try:
        answer = input(f"{question} {hint} ").strip().lower()
    except EOFError:
        answer = ""
    return default if not answer else answer.startswith("y")


def ask_text(question, default=""):
    try:
        answer = input(f"{question}{f' [{default}]' if default else ''}: ").strip()
    except EOFError:
        answer = ""
    return answer or default


# ---- the integrations ---------------------------------------------------------

def finder(previous):
    answer = ask_text("  Extra repositories for filename search (docs included, absolute paths, comma-separated)",
                      ",".join(previous.get("repos", [])))
    repos = []
    for item in (p.strip() for p in answer.split(",") if p.strip()):
        path = Path(item).expanduser().resolve()
        if (path / ".git").exists():
            repos.append(str(path))
        else:
            say(f"    {path} is not a Git checkout; left out")
    return {"repos": repos}


def atlassian(_):
    """Jira and Confluence, as the login and site that twg itself has."""
    twg = which("twg")

    def signed_in():
        try:
            return subprocess.run([twg, "doctor", "--basic"], capture_output=True, timeout=60).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    if signed_in():
        say("  ✓ twg is signed in")
    else:
        say("  ✗ twg doctor --basic fails: sign in with twg login, or the skill's calls will too")
    return {"path": os.path.abspath(twg)}


INTEGRATIONS = {
    "fzf": ("File search", "search filenames in chosen checkouts and request approval for previews", finder),
    "atlassian": ("Jira and Confluence", "search and read them, never write, through Atlassian's twg", atlassian),
}
# What an integration needs installed, and how: one without it is left alone.
NEEDS = {"atlassian": ("twg", "brew install --cask teamwork-graph-cli, then twg login")}


def main():
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    names = sys.argv[2:] or list(INTEGRATIONS)
    unknown = [n for n in names if n not in INTEGRATIONS]
    if unknown:
        sys.exit(f"init knows {', '.join(INTEGRATIONS)}; not {', '.join(unknown)}")
    for name in names:
        title, about, setup = INTEGRATIONS[name]
        previous = state.get(name, {})
        now = "enabled" if previous.get("enabled") else "declined" if name in state else "not set up"
        say(f"\n{title} ({name}): {about}. Now: {now}.")
        tool, install = NEEDS.get(name, (None, None))
        if tool and not which(tool):
            say(f"  {tool} is not installed. To use this: {install}, then ./aurora init {name}")
            continue
        # Someone who installed the tool most likely wants its skill.
        wanted = ask(f"Set up {title}?", default=previous.get("enabled", bool(tool)))
        settings = setup(previous) if wanted else None
        if settings is None:
            state[name] = {**previous, "enabled": False}
            say(f"  {title} is left out; ./aurora init {name} sets it up later")
        else:
            state[name] = {"enabled": True, **settings}
            say(f"  {title} is ready: the skill loader adds it when a task needs it")
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, indent=2) + "\n")
    say("\nDone. ./aurora restart offers what you enabled.")


if __name__ == "__main__":
    main()
