import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import local_skills
import runtime


class SettingsTest(unittest.TestCase):
    def test_local_settings_are_only_this_machines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "aurora.json").write_text((runtime.ROOT / "aurora.json").read_text())
            path = root / "aurora.local.json"
            for invalid in ('{"skills":{}}', '{"workspace":{"roots":["/"]}}', '{"workspace":{},"workspace":{}}'):
                path.write_text(invalid)
                with self.assertRaises(ValueError):
                    runtime.settings(root)
            path.write_text(json.dumps({"workspace":{"roots":[str(root)]}}))
            with patch.dict(os.environ, runtime.settings(root), clear=True):
                self.assertEqual(local_skills.finder_defaults({})[0], str(root))
                # The session's projects are the mounts: the skill names no folder.
                for environment in local_skills.workspace_skill()["drivers"][0]["settings"]["environments"]:
                    self.assertEqual(environment["mounts"], {"session": "projects"})
            path.write_text('{"workspace":{"roots":[]}}')
            with patch.dict(os.environ, runtime.settings(root), clear=True):
                self.assertIsNone(local_skills.workspace_skill())
