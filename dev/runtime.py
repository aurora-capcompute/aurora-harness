"""Read only machine-specific settings. Never merge them into the trust policy."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def settings(root):
    base = json.loads((root / "aurora.json").read_text(), object_pairs_hook=unique)
    if not isinstance(base.get("flow"), dict) or not base.get("skills", {}).get("default_profile"):
        raise ValueError("flow and default profile required")
    path = root / "aurora.local.json"
    local = json.loads(path.read_text(), object_pairs_hook=unique) if path.exists() or path.is_symlink() else {}
    if not isinstance(local, dict) or local.keys() - {"addr", "tools", "workspace"}:
        raise ValueError("only addr, tools and workspace are local settings")
    tools = local.get("tools", {})
    if not isinstance(tools, dict) or tools.keys() - {"fd", "fzf"}:
        raise ValueError("unknown local tool")
    workspace = local.get("workspace", {})
    if not isinstance(workspace, dict) or workspace.keys() - {"roots"}:
        raise ValueError("unknown workspace setting")
    values = {"AURORA_UI_ADDR": local.get("addr", base["addr"])}
    for name, value in tools.items():
        if not isinstance(value, str) or not os.path.isabs(value) or not os.access(value, os.X_OK) or not os.path.isfile(value):
            raise ValueError(f"{name} must be an absolute executable path")
        values[f"AURORA_{name.upper()}_PATH"] = value
    if "roots" in workspace:
        roots = workspace["roots"]
        if not isinstance(roots, list) or not all(isinstance(p, str) and os.path.isabs(p) and os.pathsep not in p for p in roots):
            raise ValueError("workspace.roots requires absolute paths")
        paths = [Path(p).resolve(strict=True) for p in roots]
        if any(not p.is_dir() or p == Path("/") or os.pathsep in str(p) for p in paths):
            raise ValueError("workspace.roots requires local directories other than /")
        values["AURORA_PROJECT_ROOTS"] = os.pathsep.join(dict.fromkeys(map(str, paths)))
    for key, value in values.items():
        if not isinstance(value, str) or any(ch in value for ch in "\r\n\0"):
            raise ValueError(f"invalid {key}")
    return values


if __name__ == "__main__":
    try:
        for key, value in settings(ROOT).items():
            print(f"{key}={value}")
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"Invalid runtime configuration: {error}")
