"""Check local integration bindings with disposable data."""
import os
from pathlib import Path
import socket
import tempfile
import unittest

from unittest.mock import patch

import local_skills


def offered(probe=True, state=None):
    return {name: skill for name, skill in local_skills.configured(probe, state or {}) if not isinstance(skill, local_skills.Unavailable)}


def refused(probe=True, state=None):
    return {name: str(why) for name, why in local_skills.configured(probe, state or {}) if isinstance(why, local_skills.Unavailable)}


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
            self.assertEqual(offered(False), {"fzf": [str(docs)]})
            self.assertEqual(offered(False, {"fzf": {"enabled": False}}), {})
            os.environ["AURORA_GIT_REPOS"] = "."
            self.assertEqual(offered(False), {})
            self.assertIn("fzf", refused(False))
            os.environ["AURORA_FZF_ROOTS"] = ""
            self.assertEqual(list(local_skills.configured(False, {})), [])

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
                patch.object(local_skills, "TWG_DIRS", []), patch.object(local_skills, "STATE", Path(tmp) / "integrations.json"):
            self.assertEqual(list(local_skills.configured()), [])

    def test_explicit_bindings_and_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "twg"
            binary.touch(mode=0o700)
            config = {"AURORA_TWG_PATH": str(binary), "AURORA_IDEA_PORT": "12345",
                      "AURORA_TWG_SITE": "example.invalid", "HOME": tmp}
            with patch.dict(os.environ, config, clear=True):
                skills = offered(probe=False)
        idea = skills["intellij-idea"]["drivers"][0]
        self.assertEqual(idea["settings"]["url"], "http://127.0.0.1:12345/stream")
        for op in skills["atlassian"]["drivers"][0]["syscalls"]:
            self.assertEqual(op["path"], str(binary))
            self.assertEqual(op["env"]["TWG_SITE"], "example.invalid")
        for skill in skills.values():
            self.assertTrue(all(op["require_approval"] for op in skill["drivers"][0]["syscalls"]))

    def test_invalid_bindings_are_left_out_with_a_reason(self):
        for key, value in [("AURORA_GIT_REPOS", "."), ("AURORA_IDEA_PORT", "8080/other"),
                           ("AURORA_TWG_PATH", "twg")]:
            with self.subTest(key=key), patch.dict(os.environ, {key: value}, clear=True):
                self.assertEqual(offered(), {})
                self.assertTrue(refused())

    def test_a_tool_that_does_not_work_is_not_offered(self):
        # twg doctor --basic exits non-zero: not signed in. Nothing listens on
        # the IntelliJ port.
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            closed = s.getsockname()[1]
        config = {"AURORA_TWG_PATH": "/usr/bin/false", "AURORA_IDEA_PORT": str(closed), "HOME": "/tmp"}
        with patch.dict(os.environ, config, clear=True):
            self.assertEqual(offered(), {})
            self.assertEqual(set(refused()), {"atlassian", "intellij-idea"})

    def test_a_working_tool_is_offered(self):
        # twg doctor --basic exits 0, and IntelliJ listens.
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            config = {"AURORA_TWG_PATH": "/usr/bin/true", "AURORA_IDEA_PORT": str(s.getsockname()[1]), "HOME": "/tmp"}
            with patch.dict(os.environ, config, clear=True):
                self.assertEqual(set(offered()), {"atlassian", "intellij-idea"})

    def test_twg_on_the_path_is_found_once_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "twg"
            binary.write_text("#!/bin/sh\nexit 0\n")
            binary.chmod(0o700)
            with patch.dict(os.environ, {"PATH": tmp, "HOME": tmp}, clear=True):
                self.assertEqual(offered(), {}, "offered before init enabled it")
                enabled = {"atlassian": {"enabled": True}}
                self.assertEqual(offered(state=enabled)["atlassian"]["drivers"][0]["syscalls"][0]["path"], str(binary))

    def test_init_choices_are_used_and_a_decline_is_respected(self):
        with tempfile.TemporaryDirectory() as tmp, socket.socket() as s:
            repo = Path(tmp) / "repo"
            (repo / ".git").mkdir(parents=True)
            s.bind(("127.0.0.1", 0))
            s.listen()
            state = {"git": {"enabled": True, "repos": [str(repo)]},
                     "intellij-idea": {"enabled": True, "port": s.getsockname()[1]},
                     "atlassian": {"enabled": False, "path": "/usr/bin/true"}}
            with patch.dict(os.environ, {"HOME": tmp}, clear=True):
                got = offered(state=state)
            self.assertIn("intellij-idea", got)
            self.assertNotIn("atlassian", got, "a declined integration was offered")
            self.assertNotIn("git", got)
            with patch.dict(os.environ, {}, clear=True), patch.object(local_skills.runpy,"run_path",return_value={"bind":lambda roots: roots}):
                for key in ("git","fzf"):
                    self.assertEqual(offered(False,{key:state["git"]}),{"fzf":[str(repo.resolve())]})
                self.assertEqual(offered(False,{"git":state["git"],"fzf":{"enabled":False}}),{})
