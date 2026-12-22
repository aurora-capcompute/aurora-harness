"""Prepare the workspace image using only the local daemon and a standalone recipe."""
import hashlib
import json
import re
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SOCKET = "unix:///var/run/docker.sock"


RECIPE = HERE / "workspace.Dockerfile"
IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")


def recorded(path, digest):
    try:
        record = json.loads(path.read_text())
    except (OSError, ValueError):
        return ""
    if isinstance(record, dict) and record.get("recipe") == digest:
        image_id = record.get("image")
        if isinstance(image_id, str) and IMAGE_ID.fullmatch(image_id):
            return image_id
    return ""


def prepare(config, pin, recipe, digest):
    docker = next((p for p in (Path(d) / "docker" for d in ("/usr/local/bin", "/opt/homebrew/bin", "/usr/bin"))
                   if p.is_file() and os.access(p, os.X_OK)), None)
    if not docker:
        sys.exit("Workspace needs the Docker CLI and a local Docker engine.")
    # Start with no host credentials, proxies, context, or builder settings.
    plugin = docker.resolve().with_name("docker-buildx")
    if plugin.is_file():
        (config / "cli-plugins").mkdir()
        (config / "cli-plugins/docker-buildx").symlink_to(plugin)
    env = {"HOME": str(config), "DOCKER_CONFIG": str(config), "PATH": "/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin"}

    def run(*args, **kwargs):
        return subprocess.run([docker, "--host", SOCKET, *args], cwd=config, env=env, **kwargs)

    skill = json.loads((HERE.parent / "skills/workspace.json.in").read_text())
    image = skill["drivers"][0]["settings"]["image"]
    if run("version", "--format", "{{.Server.Version}}", capture_output=True, timeout=15).returncode:
        sys.exit("Workspace cannot reach Docker on /var/run/docker.sock. Start your local engine.")

    def installed(ref):
        result = run("image", "inspect", "--format", "{{.Id}}", ref, capture_output=True, timeout=15)
        return result.stdout.decode().strip() if result.returncode == 0 else ""

    previous = recorded(pin, digest)
    if previous and installed(previous) == previous:
        print(f"Verified local workspace image {previous}.")
        return
    print(f"Building {image} from public Alpine packages. No project directories are sent.", flush=True)
    # Buildx writes the result ID directly. A pre-existing tag is never a trust source.
    iid = config / "image.id"
    if run("build", "--load", "--iidfile", str(iid), "--tag", image, "-", input=recipe).returncode:
        sys.exit("Workspace image build failed. Check Docker Buildx and public image and package access.")
    image_id = iid.read_text().strip()
    if not IMAGE_ID.fullmatch(image_id) or installed(image_id) != image_id:
        sys.exit("Docker could not verify the built workspace image.")
    pin.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=pin.parent, delete=False) as out:
        json.dump({"recipe": digest, "image": image_id}, out)
    os.replace(out.name, pin)
    print(f"Workspace image {image_id} ready. Restart Aurora to use it.")


if __name__ == "__main__":
    try:
        pin = Path(sys.argv[1]) / "workspace-image.json"
        recipe = RECIPE.read_bytes()
        digest = hashlib.sha256(recipe).hexdigest()
        if sys.argv[2:] == ["--id"]:
            print(recorded(pin, digest))
            sys.exit(0)
        with tempfile.TemporaryDirectory(prefix="workspace-build-") as tmp:
            prepare(Path(tmp), pin, recipe, digest)
    except (OSError, subprocess.TimeoutExpired):
        sys.exit("Workspace setup could not run Docker. Check the local CLI and daemon.")
