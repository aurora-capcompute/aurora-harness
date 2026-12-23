"""Check local integration bindings with disposable data."""
import os
from pathlib import Path
import tempfile
import unittest

from unittest.mock import patch

import local_skills


def offered(state=None):
    return {name: skill for name, skill in local_skills.configured(state or {}) if not isinstance(skill, local_skills.Unavailable)}


def refused(state=None):
    return {name: str(why) for name, why in local_skills.configured(state or {}) if isinstance(why, local_skills.Unavailable)}


class HostSkillsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        for name in ("skills", "dev"):
            (root / name).symlink_to(local_skills.ROOT / name)
        patcher = patch.object(local_skills, "ROOT", root)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_docs_are_finder_defaults_only(self):
        docs = local_skills.ROOT / "docs"
        docs.mkdir()
        with patch.dict(os.environ, {}, clear=True), patch.object(local_skills.runpy, "run_path", return_value={"bind": lambda roots: roots}):
            self.assertEqual(offered(), {"fzf": [str(docs)]})
            self.assertEqual(offered({"fzf": {"enabled": False}}), {})
            os.environ["AURORA_GIT_REPOS"] = "."
            self.assertEqual(offered(), {})
            self.assertIn("fzf", refused())
            os.environ["AURORA_FZF_ROOTS"] = ""
            self.assertEqual(list(local_skills.configured({})), [])

    def test_file_finder_binding(self):
        import fzf_skill
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True), \
                patch.object(fzf_skill, "tool", side_effect=lambda name: "/usr/bin/" + name):
            root = str(Path(directory).resolve())
            self.assertIsNone(fzf_skill.bind([]))
            os.environ["AURORA_FZF_ROOTS"] = root
            skill = fzf_skill.bind([])
            driver = skill["drivers"][0]
            self.assertEqual(driver["driver"], "core.fzf")
            self.assertEqual(driver["settings"], {"fd": "/usr/bin/fd", "fzf": "/usr/bin/fzf", "roots": [root]})
            find, read = driver["syscalls"]
            self.assertFalse(find["require_approval"])
            self.assertTrue(read["require_approval"])
            os.environ["AURORA_FZF_ROOTS"] = ""
            self.assertIsNone(fzf_skill.bind([root]))
            for value in ("/", "relative", root + ":"):
                os.environ["AURORA_FZF_ROOTS"] = value
                with self.assertRaises(ValueError):
                    fzf_skill.bind([root])

    def test_no_implicit_access(self):
        # Nothing set: no environment, and none of this machine's answers to
        # ./aurora init (.local/integrations.json).
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"PATH": tmp, "HOME": tmp}, clear=True), \
                patch.object(local_skills, "STATE", Path(tmp) / "integrations.json"):
            self.assertEqual(list(local_skills.configured()), [])

    def test_invalid_bindings_are_left_out_with_a_reason(self):
        with patch.dict(os.environ, {"AURORA_GIT_REPOS": "."}, clear=True):
            self.assertEqual(offered(), {})
            self.assertTrue(refused())

    def test_init_choices_are_used_and_a_decline_is_respected(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            (repo / ".git").mkdir(parents=True)
            choice = {"enabled": True, "repos": [str(repo)]}
            with patch.dict(os.environ, {}, clear=True), patch.object(local_skills.runpy, "run_path", return_value={"bind": lambda roots: roots}):
                for key in ("git", "fzf"):
                    self.assertEqual(offered({key: choice}), {"fzf": [str(repo.resolve())]})
                self.assertEqual(offered({"git": choice, "fzf": {"enabled": False}}), {})
