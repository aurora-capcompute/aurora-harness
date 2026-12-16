"""Exercise pinned builds against a local Git remote with network access disabled."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class PinnedSourceTest(unittest.TestCase):
    def test_fetch_exact_commit_and_reuse_it_offline(self):
        script = Path(__file__).with_name("pinned.sh").resolve()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            remote = root / "sample.git"
            env = dict(PATH=os.environ["PATH"], HOME=directory, GIT_CONFIG_NOSYSTEM="1",
                       GIT_ALLOW_PROTOCOL="file", ROOT=directory,
                       GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="url." + root.as_uri() + "/.insteadOf",
                       GIT_CONFIG_VALUE_0="https://github.com/aurora-capcompute/")

            def git(*args):
                return subprocess.check_output(["git", "-C", remote, *args], env=env, text=True).strip()

            def publish(text):
                (remote / "source").write_text(text)
                git("add", "source")
                git("-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", text)
                return git("rev-parse", "HEAD")

            def export(revision, dest, offline=False):
                return subprocess.run(
                    ["bash", "-euo", "pipefail", "-c",
                     '. "$1"; pinned_environment; export_pin sample "$2" "$3"',
                     "test", script, revision, root / dest],
                    env={**env, "AURORA_OFFLINE": str(int(offline))}, text=True, capture_output=True)

            remote.mkdir()
            git("init", "-q")
            first = publish("pinned")
            latest = publish("newer")
            result = export(first, "cold")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((root / "cold/source").read_text(), "pinned")
            self.assertNotEqual(export("HEAD", "invalid").returncode, 0)
            self.assertNotEqual(export(latest, "missing", offline=True).returncode, 0)
            remote.rename(root / "unavailable")
            result = export(first, "warm", offline=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((root / "warm/source").read_text(), "pinned")


if __name__ == "__main__":
    unittest.main()
