"""Bind the opt-in file finder to trusted directories and installed binaries."""
import json
import os
from pathlib import Path


def tool(name):
    for directory in ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"):
        path = Path(directory) / name
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)


def bind(defaults):
    configured = os.environ.get("AURORA_FZF_ROOTS")
    paths = defaults if configured is None else configured.split(os.pathsep) if configured else []
    if not paths:
        return None
    roots = set()
    for value in paths:
        path = Path(value)
        if not path.is_absolute() or not path.is_dir() or path.resolve() == Path("/"):
            raise ValueError("AURORA_FZF_ROOTS requires absolute local directories other than /")
        roots.add(str(path.resolve()))
    fd, fzf = tool("fd"), tool("fzf")
    if not fd or not fzf:
        return None
    source = Path(__file__).resolve().parents[1] / "skills/fzf.json.in"
    skill = json.loads(source.read_text())
    find, read = skill["drivers"][0]["syscalls"]
    find["path"] = fzf
    find["stdin"]["fd"] = fd
    for op in (find, read):
        op["stdin"]["roots"] = sorted(roots)
    return skill
