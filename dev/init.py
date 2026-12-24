"""./aurora init: set up the skills that need something on this machine.

Each integration says what it does, what it needs (its system requirements),
and what it asks (its options). init checks the machine, offers to install
what is missing with Homebrew, asks the options, and records
the answer in .local/integrations.json: enabled with its options, or declined.
The launcher offers a skill only for an enabled integration whose own check
passes at start (dev/local_skills.py). Run init again to change an answer.

Usage: init.py STATE_FILE [NAME...]   (no NAME: every integration)
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

STATE = Path(sys.argv[1])
EXTRA_PATH = ["/opt/homebrew/bin", "/usr/local/bin", str(Path.home() / ".local/bin"),
              str(Path.home() / "go/bin"), str(Path.home() / ".cargo/bin"), "/opt/homebrew/opt/rustup/bin"]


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


class Need:
    """A system requirement: a tool found on PATH, installed with Homebrew."""

    def __init__(self, tool, about, brew, check=None):
        self.tool, self.about, self.brew = tool, about, brew
        self.check = check or [tool, "--version"]

    def present(self):
        path = which(self.tool)
        if not path:
            return False
        try:
            return subprocess.run([path, *self.check[1:]], capture_output=True, timeout=20).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def ensure(self):
        """True when the tool is here, installing it with the person's yes."""
        if self.present():
            say(f"  ✓ {self.tool} ({self.about})")
            return True
        say(f"  ✗ {self.tool} ({self.about}) is not installed")
        brew = which("brew")
        if not brew:
            say("    Homebrew is not installed: see https://brew.sh, then run ./aurora init again")
            return False
        command = [brew, "install", *self.brew.split()]
        if not ask(f"    Install it now ({' '.join(['brew', 'install', *self.brew.split()])})?"):
            return False
        if subprocess.run(command).returncode != 0 or not self.present():
            say(f"    {self.tool} did not install; see the output above")
            return False
        say(f"  ✓ {self.tool} installed")
        return True


def ensure_all(needs):
    return all([need.ensure() for need in needs])


# ---- the integrations ---------------------------------------------------------

def finder(previous):
    if not ensure_all([Need("fd", "lists the files", "fd"), Need("fzf", "matches them", "fzf")]):
        return None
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


INTEGRATIONS = {
    "fzf": ("File search", "search filenames in chosen checkouts and request approval for previews", finder),
}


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
        wanted = ask(f"Set up {title}?", default=bool(previous.get("enabled")))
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
