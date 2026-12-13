"""在本地 bare 仓库执行指南中的 Git 示例，校验真实引用和索引。"""

import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


GUIDES = Path(__file__).resolve().parents[1] / "references"


class GitExamplesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.repo = self.home / "local repo"
        self.remote = self.home / "remote.git"
        self.repo.mkdir()
        self.env = dict(PATH=os.environ["PATH"], HOME=str(self.home),
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                        GIT_ALLOW_PROTOCOL="file", GIT_TERMINAL_PROMPT="0")
        self.git("init", "-qb", "main", "--template=")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.base = self.commit("initial")
        self.git("init", "-q", "--bare", "-b", "main", "--template=", str(self.remote))
        self.git("remote", "add", "origin", str(self.remote))
        self.git("push", "-q", "origin", "main")
        self.git("switch", "-qc", "feat/work")
        self.source = self.commit("approved")

    def git(self, *args, remote=False):
        return subprocess.check_output(
            ["git", *args], cwd=self.remote if remote else self.repo,
            env=self.env, text=True, stderr=subprocess.PIPE,
        ).strip()

    def commit(self, value):
        (self.repo / "item").write_text(value)
        self.git("add", "item")
        self.git("commit", "-qm", "test: " + value)
        return self.git("rev-parse", "HEAD")

    def example(self, command, **bindings):
        return subprocess.run(["bash", "-c", command], env=dict(self.env, **bindings),
                              cwd=self.home, capture_output=True)

    def push(self, oid):
        guide = (GUIDES / "remote-workflow.md").read_text(encoding="utf-8")
        command, = re.findall(r"```bash\n(.*?)```", guide, re.S)
        return self.example(command, repo=str(self.repo), remote="origin",
                            source_oid=oid, target="main")

    def test_never_push_empty_or_unverified_source(self):
        for oid in ("", "HEAD", self.source[:8]):
            with self.subTest(oid=oid):
                self.assertNotEqual(self.push(oid).returncode, 0)
                self.assertEqual(self.git("rev-parse", "main", remote=True), self.base)

    def test_fetch_mapping_must_not_change_local_branches(self):
        self.git("branch", "side", self.base)
        self.git("config", "remote.origin.fetch", "+refs/heads/main:refs/heads/side")
        self.assertNotEqual(self.push(self.source).returncode, 0)
        self.assertEqual(self.git("rev-parse", "side"), self.base)
        self.assertEqual(self.git("rev-parse", "main", remote=True), self.base)

    def test_oid_named_branch_does_not_redirect_push(self):
        other = self.commit("unrelated")
        self.git("branch", self.source, other)
        self.git("tag", "-am", "local only", "untouched", self.base)
        self.git("config", "push.followTags", "true")
        result = self.push(self.source)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git("show-ref", remote=True), self.source + " refs/heads/main")

    def test_fast_forward_advances_head_despite_squash_default(self):
        self.git("switch", "-q", "main")
        self.git("config", "branch.main.mergeOptions", "--squash")
        guide = (GUIDES / "branch-workflow.md").read_text(encoding="utf-8")
        command, = re.findall(r'`(git -C "\$target_tree" [^`]+ merge [^`]+)`', guide)
        result = self.example(command, source_oid=self.source, target_tree=str(self.repo))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.source)
        self.assertEqual(self.git("status", "--porcelain"), "")


if __name__ == "__main__":
    unittest.main()
