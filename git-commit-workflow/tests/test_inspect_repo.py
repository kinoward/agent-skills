"""所有写操作只发生在隔离的临时仓库中。"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "inspect_repo.py"


class InspectTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.repo = self.home / "test repo"
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(HOME=str(self.home), GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="file",
                        GIT_CEILING_DIRECTORIES=str(self.home.parent))
        self.git("init", "--template=", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")

    def git(self, *args, repo=None, check=True):
        return subprocess.run(["git", *args], cwd=repo or self.repo, env=self.env,
                              capture_output=True, check=check)

    def inspect(self, repo=None, check=True, extra=()):
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "--repo", str(repo or self.repo), "--json", *extra],
            cwd=self.home, env=self.env, capture_output=True, check=check,
        )
        return json.loads(result.stdout) if check else result

    def commit_file(self, value):
        (self.repo / "note").write_text(value, encoding="utf-8")
        self.git("add", "note")
        self.git("commit", "-m", "test: change note")

    def test_missing_repo_and_initial_branch(self):
        result = self.inspect(self.home, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b"")
        state = self.inspect()
        self.assertEqual(state["branch"], "main")
        self.assertIsNone(state["head"])
        self.assertIsNone(state["upstream"])
        self.assertIsNone(state["ahead"])
        self.assertFalse((self.repo / ".git/index").exists())

    def test_staged_unstaged_rename_delete_and_nonstandard_names(self):
        self.commit_file("one\n")
        (self.repo / "gone").write_text("to remove")
        self.git("add", "gone")
        self.git("commit", "-m", "test: add file")
        before = self.inspect()["index_sha256"]
        renamed = " 中文 file\twith spaces"
        untracked = "-another\nfile"
        self.git("mv", "note", renamed)
        index = self.repo / ".git/index"
        saved_bytes = index.read_bytes()
        stamp = index.stat().st_mtime_ns
        (self.repo / renamed).write_text("more\n")
        (self.repo / "gone").unlink()
        (self.repo / untracked).touch()
        child = self.repo / "nested"
        child.mkdir()
        state = self.inspect(child)
        self.assertEqual(state["root"], str(self.repo))
        self.assertEqual(state["renamed"], [{"from": "note", "to": renamed}])
        self.assertEqual(state["staged"], [renamed])
        self.assertCountEqual(state["modified"], [renamed, "gone"])
        self.assertEqual(state["deleted"], ["gone"])
        self.assertEqual(state["untracked"], [untracked])
        self.assertNotEqual(before, state["index_sha256"])
        self.assertEqual(saved_bytes, index.read_bytes())
        self.assertEqual(stamp, index.stat().st_mtime_ns)
        self.assertEqual((self.repo / renamed).read_text(), "more\n")

    def test_worktrees_upstream_and_detached_head(self):
        self.commit_file("start")
        self.git("branch", "base")
        self.git("branch", "--set-upstream-to=base", "main")
        self.commit_file("second")
        other = self.home / "linked tree"
        self.git("worktree", "add", "--detach", str(other))
        self.git("worktree", "lock", str(other))
        state = self.inspect()
        self.assertEqual((state["upstream"], state["ahead"], state["behind"]), ("base", 1, 0))
        self.assertIn({"path": str(other), "branch": None, "locked": True, "detached": True},
                      state["worktrees"])
        self.assertIsNone(self.inspect(other)["branch"])
        self.assertEqual(self.inspect(other)["head"], state["head"])

    def test_index_lock_is_local_to_the_worktree(self):
        self.commit_file("start")
        other = self.home / "linked tree"
        self.git("worktree", "add", "--detach", str(other))
        self.git("worktree", "lock", str(other))
        self.assertFalse(self.inspect(other)["index_locked"])
        git_dir = Path(self.git("rev-parse", "--absolute-git-dir", repo=other).stdout.decode().strip())
        lock = git_dir / "index.lock"
        lock.write_bytes(b"other process")
        self.assertTrue(self.inspect(other)["index_locked"])
        self.assertFalse(self.inspect()["index_locked"])
        self.assertEqual(lock.read_bytes(), b"other process")

    def test_alternate_index_lock_on_unborn_branch(self):
        index = self.home / "alternate index"
        self.env["GIT_INDEX_FILE"] = str(index)
        lock = self.home / "alternate index.lock"
        lock.touch()
        self.assertEqual(self.inspect(check=False).returncode, 2)
        state = self.inspect(extra=("--index-file", str(index)))
        self.assertEqual(state["index"], str(index))
        self.assertTrue(state["index_locked"])
        self.assertIsNone(state["head"])
        self.assertFalse(index.exists())
        self.assertTrue(lock.exists())

    def test_conflict_and_operation(self):
        self.commit_file("start")
        self.git("switch", "-c", "side")
        self.commit_file("side")
        self.git("switch", "main")
        self.commit_file("main")
        self.assertNotEqual(self.git("merge", "side", check=False).returncode, 0)
        state = self.inspect()
        self.assertEqual(state["operation"], "merge")
        self.assertEqual(state["conflicts"], ["note"])
        self.assertFalse(state["staged"] or state["modified"])

    def test_submodule_and_redaction(self):
        self.commit_file("one")
        source = self.home / "sub"
        self.git("clone", "--local", str(self.repo), str(source))
        self.git("submodule", "add", str(source), "lib one")
        self.git("commit", "-m", "test: add submodule")
        self.git("remote", "add", "origin", "https://private.example.invalid/repo")
        self.assertEqual(self.inspect()["submodules"], [{"path": "lib one", "status": None}])
        (self.repo / "lib one" / "note").write_text("two")
        state = self.inspect()
        self.assertEqual(state["submodules"], [{"path": "lib one", "status": "S.M."}])
        self.assertNotIn("private.example.invalid", json.dumps(state))

        sub = self.repo / "lib one"
        self.git("add", "note", repo=sub)
        (sub / "note").write_text("three")
        git_dir = Path(self.git("rev-parse", "--absolute-git-dir", repo=sub).stdout.decode().strip())
        index = git_dir / "index"
        saved = index.read_bytes(), index.stat().st_mtime_ns
        (git_dir / "index.lock").touch()
        parent = self.inspect()
        self.assertFalse(parent["index_locked"])
        self.assertEqual(parent["staged"], [])
        self.assertIn("lib one", parent["modified"])
        state = self.inspect(sub)
        self.assertTrue(state["index_locked"])
        self.assertEqual(state["staged"], ["note"])
        self.assertEqual(state["modified"], ["note"])
        self.assertEqual(saved, (index.read_bytes(), index.stat().st_mtime_ns))
        self.assertTrue((git_dir / "index.lock").exists())


if __name__ == "__main__":
    unittest.main()
