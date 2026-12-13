"""Check both Git helpers against isolated repositories and a harmless filter."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
INSPECT = ("inspect_repo.py",)
SCAN = ("sensitive_files.py", "--staged")


class GitReadTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.env = dict(PATH=os.defpath, HOME=str(self.home), GIT_ALLOW_PROTOCOL="file",
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="user@example.invalid",
                        GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="user@example.invalid")
        self.repo = self.home / "target"
        self.other = self.home / "other"
        for folder in (self.repo, self.other):
            folder.mkdir()
            self.git(folder, "init", "--template=", "-q", "-b", "main")
            (folder / folder.name).write_text("unique\n")
            self.git(folder, "add", ".")

    def git(self, where, *args, **env):
        return subprocess.run(["git", "-C", str(where), *args], check=True, capture_output=True,
                              env={**self.env, **env})

    def helper(self, script, *args, code=0, **env):
        result = subprocess.run([sys.executable, "-IB", str(SCRIPTS / script[0]), *script[1:],
                                 "--repo", str(self.repo), "--json", *args],
                                env={**self.env, **env}, cwd=self.home, capture_output=True)
        self.assertEqual(code, result.returncode, (result.stdout, result.stderr))
        if code == 2:
            self.assertNotIn(str(self.other).encode(), result.stdout + result.stderr)
            if script == SCAN:
                self.assertEqual("error", json.loads(result.stdout)["status"])
            else:
                self.assertFalse(result.stdout)
        else:
            return json.loads(result.stdout)

    def test_foreign_context_cannot_mix_worktree_and_index(self):
        for script in (INSPECT, SCAN):
            for key, target in {
                "GIT_DIR": self.other / ".git", "GIT_WORK_TREE": self.other,
                "GIT_COMMON_DIR": self.other / ".git",
                "GIT_INDEX_FILE": self.other / ".git/index",
                "GIT_OBJECT_DIRECTORY": self.other / ".git/objects",
                "GIT_ALTERNATE_OBJECT_DIRECTORIES": self.other / ".git/objects",
            }.items():
                with self.subTest(script=script, key=key):
                    self.helper(script, code=2, **{key: str(target)})
            self.helper(script, code=2, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.worktree",
                        GIT_CONFIG_VALUE_0=str(self.other))

    def test_explicit_alternate_index_for_both_helpers(self):
        alt = str(self.home / "alternate index")
        ordinary = (self.repo / ".git/index").read_bytes()
        (self.repo / "other.txt").write_text('password' + '="test-only-value"\n')
        self.git(self.repo, "add", "other.txt", GIT_INDEX_FILE=alt)
        for script in (INSPECT, SCAN):
            self.helper(script, "--index-file", alt, code=2)
            self.helper(script, "--index-file", alt, code=2, GIT_INDEX_FILE=alt + ".wrong")
            self.helper(script, "--index-file", "relative", code=2, GIT_INDEX_FILE="relative")
        self.assertEqual(self.helper(SCAN)["status"], "ok")
        args = ["--index-file", alt]
        report = self.helper(INSPECT, *args, GIT_INDEX_FILE=alt)
        self.assertEqual(report["staged"], ["other.txt"])
        self.assertEqual(report["git_dir"], str(self.repo / ".git"))
        self.assertEqual(report["index"], alt)
        self.assertEqual(self.helper(SCAN, *args, code=1, GIT_INDEX_FILE=alt)["status"], "blocked")
        self.assertEqual((self.repo / ".git/index").read_bytes(), ordinary)

    def test_redirected_root_cannot_rediscover_an_enclosing_repository(self):
        self.git(self.home, "init", "-q", "--template=")
        self.git(self.repo, "config", "core.worktree", str(self.home))
        for script in (INSPECT, SCAN):
            self.helper(script, code=2)

    def test_trace_settings_do_not_write_files(self):
        trace = self.home / "trace"
        for script in (INSPECT, SCAN):
            self.helper(script, GIT_TRACE=str(trace), GIT_TRACE2_EVENT=str(trace))
        self.assertFalse(trace.exists())

    def configure_filter(self, where, driver="clean"):
        (where / ".gitattributes").write_text("* filter=probe\n")
        self.git(where, "config", f"filter.probe.{driver}", "echo invoked > marker && cat")
        name = "target" if where == self.repo else "other"
        (where / name).write_text("mutate\n")  # Same size, different timestamp.
        os.utime(where / name, (1600000000, 1600000000))

    def test_read_only_status_does_not_launch_filters(self):
        for driver in ("clean", "process"):
            with self.subTest(driver=driver):
                self.configure_filter(self.repo, driver)
                self.helper(INSPECT, code=2)
                self.assertEqual(self.helper(SCAN)["status"], "ok")
                self.assertFalse((self.repo / "marker").exists())
                self.git(self.repo, "config", "--unset", f"filter.probe.{driver}")

    def test_unused_filter_is_not_an_obstacle(self):
        self.git(self.repo, "config", "filter.unused.clean", "echo invoked > marker && cat")
        self.assertEqual(self.helper(INSPECT)["staged"], ["target"])
        self.assertFalse((self.repo / "marker").exists())

    def test_filter_in_initialized_submodule(self):
        self.git(self.other, "commit", "-qm", "test: seed local module")
        self.git(self.repo, "submodule", "add", "-q", str(self.other), "module")
        module = self.repo / "module"
        self.configure_filter(module)
        self.helper(INSPECT, code=2)
        self.assertFalse((module / "marker").exists())
