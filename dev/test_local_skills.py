"""Exercise the actual macOS sandbox on disposable data. No real checkout or remote."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from unittest.mock import patch

import local_skills


class HostSkillsTest(unittest.TestCase):
    def test_no_implicit_access(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(list(local_skills.configured()), [])

    def test_explicit_bindings_and_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "twg"
            binary.touch(mode=0o700)
            config = {"AURORA_TWG_PATH": str(binary), "AURORA_IDEA_PORT": "12345",
                      "AURORA_TWG_SITE": "example.invalid", "HOME": tmp}
            with patch.dict(os.environ, config, clear=True):
                skills = dict(local_skills.configured())
        idea = skills["intellij-idea"]["drivers"][0]
        self.assertEqual(idea["settings"]["url"], "http://127.0.0.1:12345/stream")
        for op in skills["atlassian"]["drivers"][0]["syscalls"]:
            self.assertEqual(op["path"], str(binary))
            self.assertEqual(op["env"]["TWG_SITE"], "example.invalid")
        for skill in skills.values():
            self.assertTrue(all(op["require_approval"] for op in skill["drivers"][0]["syscalls"]))

    def test_reject_invalid_bindings(self):
        for key, value in [("AURORA_GIT_REPOS", "."), ("AURORA_IDEA_PORT", "8080/other"),
                           ("AURORA_TWG_PATH", "twg")]:
            with self.subTest(key=key), patch.dict(os.environ, {key: value}, clear=True):
                with self.assertRaises(ValueError):
                    list(local_skills.configured())


class GitInspectionTest(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("TEST_GIT_SANDBOX") == "1", "requires macOS sandbox-exec")
    def test_inspect_local_versions_without_writes_or_helpers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            env = {"PATH": "/usr/bin:/bin", "HOME": str(root), "GIT_CONFIG_NOSYSTEM": "1",
                   "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_ALLOW_PROTOCOL": "none"}
            def git(*args, data=None):
                return subprocess.run(["/usr/bin/git", "-C", tmp, *args], env=env,
                                      input=data, text=True, capture_output=True, check=True).stdout
            git("init", "-q", "-b", "main")
            git("fast-import", "--quiet", data="""commit refs/heads/main
committer Test <test@example.invalid> 1700000000 +0000
data 7
fixture
M 100644 inline source.txt
data 6
first

done
""")
            source = root / "source.txt"
            source.write_text("second\n")
            git("add", "source.txt")
            source.write_text("third\n")
            before = (root / ".git/index").read_bytes()
            params = dict(repo=str(root), path=".", file="source.txt", base="HEAD", rev="HEAD",
                          text="ir", count="25", skip="0")
            rules = local_skills.git_skill([str(root)])["drivers"][0]["syscalls"]
            def inspect(rule):
                return subprocess.run([rule["path"], *[a.format(**params) for a in rule["args"]]],
                                      cwd=rule["dir"], env=rule["env"], text=True, capture_output=True, timeout=10)
            expected = {"status":"MM", "diff":"third", "staged":"second", "read":"first",
                        "index":"second", "grep":"third", "grep-revision":"first", "blame":"first",
                        "changes":"fixture", "log":"fixture", "show":"fixture", "refs":"refs/heads/main",
                        "tree":"source.txt", "files":"source.txt", "merge-base":git("rev-parse","HEAD").strip(),
                        "compare":""}
            for rule in rules:
                with self.subTest(rule=rule["name"]):
                    result = inspect(rule)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn(expected.pop(rule["name"]), result.stdout)
            self.assertFalse(expected)
            self.assertEqual(before, (root / ".git/index").read_bytes())
            self.assertEqual(source.read_text(), "third\n")
            sandbox = [rules[0]["path"], *rules[0]["args"][:2]]
            for cmd in (["/usr/bin/touch", str(root / "blocked")], ["/bin/sh", "-c", "/bin/echo child; exit $?"]):
                self.assertNotEqual(subprocess.run(sandbox + cmd, env=env, capture_output=True).returncode, 0)
            self.assertFalse((root / "blocked").exists())
