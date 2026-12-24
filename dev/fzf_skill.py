"""Bind the opt-in file finder to trusted directories."""
import json
import os
from pathlib import Path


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
    source = Path(__file__).resolve().parents[1] / "skills/fzf.json.in"
    skill = json.loads(source.read_text())
    skill["drivers"][0]["settings"].update(roots=sorted(roots))
    return skill
