"""./aurora init: set up the skills that need something on this machine.

Each integration says what it does, what it needs (its system requirements),
and what it asks (its options). init checks the machine, offers to install
what is missing with Homebrew, asks the options, runs any sign-in, and records
the answer in .local/integrations.json: enabled with its options, or declined.
The launcher offers a skill only for an enabled integration whose own check
passes at start (dev/local_skills.py). Run init again to change an answer.

Usage: init.py STATE_FILE AURORA_SCRIPT [NAME...]   (no NAME: every integration)
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

STATE, AURORA = Path(sys.argv[1]), sys.argv[2]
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

def atlassian(previous):
    """Jira and Confluence, through Atlassian's Teamwork Graph CLI."""
    if not ensure_all([Need("twg", "Atlassian's Teamwork Graph CLI", "--cask teamwork-graph-cli")]):
        return None
    twg = which("twg")
    def signed_in():
        return subprocess.run([twg, "doctor", "--basic"], capture_output=True, timeout=60).returncode == 0
    if signed_in():
        say("  ✓ signed in (twg doctor --basic)")
    else:
        say("  ✗ not signed in to Atlassian")
        if not ask("    Sign in now (twg login opens your browser)?"):
            return None
        subprocess.run([twg, "login"])
        if not signed_in():
            say("    twg doctor --basic still fails; run ./aurora init atlassian once twg login works")
            return None
        say("  ✓ signed in")
    settings = {"path": twg}
    site = ask_text("  Atlassian site, if your account has several (leave empty for the default)", previous.get("site", ""))
    if site:
        settings["site"] = site
    return settings


SERENA_LANGUAGES = {
    "python": ([], "bundled with Serena"),
    "typescript": ([Need("node", "Node.js, for the TypeScript and JavaScript server", "node")], "Node.js"),
    "go": ([Need("gopls", "the Go language server", "gopls", ["gopls", "version"])], "gopls"),
    "rust": ([Need("rust-analyzer", "the Rust language server", "rust-analyzer")], "rust-analyzer"),
}


def serena(previous):
    """Code by its symbols, over language servers: one Serena server per project."""
    if not ensure_all([Need("uvx", "uv, which runs Serena", "uv")]):
        return None
    say("  Languages: " + ", ".join(f"{name} ({about})" for name, (_, about) in SERENA_LANGUAGES.items()))
    chosen = ask_text("  Which languages should Serena understand (comma-separated)",
                      ",".join(previous.get("languages", [])) or "python")
    languages = [l.strip().lower() for l in chosen.split(",") if l.strip()]
    unknown = [l for l in languages if l not in SERENA_LANGUAGES]
    if unknown:
        say(f"  Serena here knows {', '.join(SERENA_LANGUAGES)}; leaving out {', '.join(unknown)}")
    languages = [l for l in languages if l in SERENA_LANGUAGES and ensure_all(SERENA_LANGUAGES[l][0])]
    if not languages:
        say("  No language is ready; Serena is left out")
        return None
    projects = list(previous.get("projects", []))
    say("  Projects: each is a server of its own, offered as the skill serena-<name>.")
    while True:
        project = ask_text("  Add a project directory (leave empty to finish)")
        if not project:
            break
        path = Path(project).expanduser().resolve()
        if not path.is_dir():
            say(f"    {path} is not a directory")
            continue
        if subprocess.run([AURORA, "mcp", "serena", "add", str(path), "--languages", ",".join(languages)]).returncode == 0:
            projects.append(str(path))
    if not projects:
        say("  No project added yet: run ./aurora init serena, or ./aurora mcp serena add DIR, to add one")
    return {"languages": languages, "projects": sorted(set(projects))}


def git(previous):
    """Read-only Git inspection of chosen checkouts, in the macOS sandbox."""
    if not Path("/usr/bin/sandbox-exec").is_file():
        say("  ✗ macOS sandbox-exec is missing: the Git skill runs only on macOS")
        return None
    say("  ✓ git and the macOS sandbox")
    answer = ask_text("  Repositories the agent may read (absolute paths, comma-separated)",
                      ",".join(previous.get("repos", [])))
    repos = []
    for item in (p.strip() for p in answer.split(",") if p.strip()):
        path = Path(item).expanduser().resolve()
        if (path / ".git").exists():
            repos.append(str(path))
        else:
            say(f"    {path} is not a Git checkout; left out")
    return {"repos": repos} if repos else None


def intellij(previous):
    """IntelliJ IDEA's own MCP server, on loopback: navigate, inspect, refactor."""
    apps = [p for d in ("/Applications", str(Path.home() / "Applications")) for p in Path(d).glob("IntelliJ IDEA*.app")]
    if not apps:
        say("  ✗ IntelliJ IDEA is not installed")
        if not ask("    Install IntelliJ IDEA Community (brew install --cask intellij-idea-ce)?", default=False):
            return None
        if subprocess.run([which("brew") or "brew", "install", "--cask", "intellij-idea-ce"]).returncode != 0:
            return None
    else:
        say(f"  ✓ {apps[0].name}")
    say("  Turn on its MCP server: Settings → Tools → MCP Server, and note its port.")
    port = ask_text("  The MCP server's port", str(previous.get("port", 64342)))
    if not port.isdigit() or not 1 <= int(port) <= 65535:
        say("    not a port number; IntelliJ is left out")
        return None
    say("  Aurora talks to IntelliJ only without the gateway: start it with ./aurora up --no-gateway.")
    return {"port": int(port)}


INTEGRATIONS = {
    "git": ("Git", "lets the agent read your chosen repositories (history, files, changes), read-only, each query approved", git),
    "atlassian": ("Jira and Confluence", "lets the agent search and read Jira issues and Confluence pages, read-only, each call approved", atlassian),
    "serena": ("Serena", "lets the agent navigate and edit a project's code by its symbols, each call approved", serena),
    "intellij-idea": ("IntelliJ IDEA", "lets the agent navigate, inspect and refactor code through your IDE, each call approved", intellij),
}


def main():
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    names = sys.argv[3:] or list(INTEGRATIONS)
    unknown = [n for n in names if n not in INTEGRATIONS]
    if unknown:
        sys.exit(f"init knows {', '.join(INTEGRATIONS)}; not {', '.join(unknown)}")
    for name in names:
        title, about, setup = INTEGRATIONS[name]
        previous = state.get(name, {})
        now = "enabled" if previous.get("enabled") else "declined" if name in state else "not set up"
        say(f"\n{title} ({name}): {about}. Now: {now}.")
        if not ask(f"Set up {title}?", default=bool(previous.get("enabled"))):
            state[name] = {**previous, "enabled": False}
            say(f"  {title} is left out; ./aurora init {name} sets it up later")
            continue
        settings = setup(previous)
        if settings is None:
            state[name] = {**previous, "enabled": False}
            say(f"  {title} is left out for now; ./aurora init {name} tries again")
        else:
            state[name] = {"enabled": True, **settings}
            say(f"  {title} is ready: the skill loader adds it when a task needs it")
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, indent=2) + "\n")
    say("\nDone. ./aurora restart offers what you enabled.")


if __name__ == "__main__":
    main()
