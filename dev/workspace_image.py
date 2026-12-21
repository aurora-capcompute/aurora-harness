"""Prepare the workspace image using only the local daemon and a standalone recipe."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SOCKET = "unix:///var/run/docker.sock"


def prepare(config):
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
    if run("image", "inspect", "--format", "{{.Id}}", image, capture_output=True, timeout=15).returncode == 0:
        print(f"Workspace image {image} already installed.")
        return
    print(f"Building {image} from public Alpine packages. No project directories are sent.", flush=True)
    # A Dockerfile on stdin gives Docker an empty filesystem build context.
    recipe = (HERE / "workspace.Dockerfile").read_bytes()
    if run("build", "--load", "--tag", image, "-", input=recipe).returncode:
        sys.exit("Workspace image build failed. Check Docker Buildx and public image and package access.")
    print(f"Workspace image {image} ready.")


if __name__ == "__main__":
    try:
        with tempfile.TemporaryDirectory(prefix="workspace-build-") as tmp:
            prepare(Path(tmp))
    except (OSError, subprocess.TimeoutExpired):
        sys.exit("Workspace setup could not run Docker. Check the local CLI and daemon.")
