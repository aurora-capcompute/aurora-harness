import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import local_skills
import runtime


class SettingsTest(unittest.TestCase):
    def test_local_settings_cannot_replace_flow_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "aurora.json").write_text((runtime.ROOT / "aurora.json").read_text())
            path = root / "aurora.local.json"
            for invalid in ('{"flow":{}}', '{"workspace":{"roots":["/"]}}', '{"tools":{},"tools":{}}'):
                path.write_text(invalid)
                with self.assertRaises(ValueError):
                    runtime.settings(root)
            path.write_text(json.dumps({"workspace":{"roots":[str(root)]}}))
            with patch.dict(os.environ, runtime.settings(root), clear=True):
                self.assertEqual(local_skills.finder_defaults({})[0], str(root))
                for environment in local_skills.workspace_skill()["drivers"][0]["settings"]["environments"]:
                    self.assertEqual(environment["mounts"], [{"source": str(root), "writable": True}])
                targets = [m["target"] for m in local_skills.project_mounts(["/a/app", "/b/App", "/c/.x y"])]
                self.assertEqual(targets, ["/workspace/app", "/workspace/App-2", "/workspace/x-y"])
            path.write_text('{"workspace":{"roots":[]}}')
            with patch.dict(os.environ, runtime.settings(root), clear=True):
                self.assertIsNone(local_skills.workspace_skill())
