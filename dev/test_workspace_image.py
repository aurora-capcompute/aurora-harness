"""Offline workspace initialization with a simulated local Docker CLI."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import workspace_image as workspace


class ImageTest(unittest.TestCase):
    def test_build_pin_and_reuse_only_verified_results(self):
        built = "sha256:" + "b" * 64
        other = "sha256:" + "c" * 64
        builds = []
        inspected = []

        def docker(argv, **kwargs):
            command = argv[3]
            if command == "build":
                builds.append(kwargs["input"])
                self.assertEqual(argv[-1], "-")
                Path(argv[argv.index("--iidfile")+1]).write_text(built)
            if command == "image":
                inspected.append(argv[-1])
            return subprocess.CompletedProcess(argv, 0, stdout=observed.encode())

        with tempfile.TemporaryDirectory() as tmp, patch.object(subprocess, "run", docker), \
                patch.object(Path, "is_file", lambda p: p.name == "docker"), \
                patch.object(workspace.os, "access", return_value=True):
            root = Path(tmp)
            pin = root / "state" / "workspace-image.json"
            observed = other
            with self.assertRaises(SystemExit):
                workspace.prepare(root, pin, b"recipe", "hash")
            self.assertFalse(pin.exists())
            observed = built
            workspace.prepare(root, pin, b"recipe", "hash")
            self.assertEqual(workspace.recorded(pin, "hash"), built)
            workspace.prepare(root, pin, b"recipe", "hash")
            self.assertEqual(builds, [b"recipe", b"recipe"])
            self.assertEqual(inspected, [built, built, built])
            self.assertEqual(workspace.recorded(pin, "changed"), "")
            pin.write_text("invalid")
            self.assertEqual(workspace.recorded(pin, "hash"), "")
