"""只在隔离的临时 Git 仓库中验证暂存扫描。"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "sensitive_files.py"


class SensitiveFilesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(HOME=temp.name, XDG_CONFIG_HOME=temp.name,
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.git("init", "-q", "--template=")
        self.git("config", "core.hooksPath", str(self.base / "no-hooks"))
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "test@example.invalid")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env)

    def stage(self, name, contents):
        target = self.repo / name
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(contents)
        self.git("add", "--", name)
        return target

    def scan(self, code=0, repo=None):
        result = subprocess.run(
            [sys.executable, "-IB", str(SCRIPT), "--repo", str(repo or self.repo),
             "--staged", "--json"], env=self.env, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        self.assertEqual(result.stderr, b"")
        return json.loads(result.stdout)

    def test_only_index_no_worktree_or_external_diff(self):
        self.git("config", "diff.external", "nonexistent-test-command")
        target = self.stage("普通 file\t1.txt", b"clean\n")
        target.write_bytes(b"password" + b"='not-for-index'\n")
        self.assertEqual(self.scan()["status"], "ok")
        self.git("add", ".")
        target.write_bytes(b"other change\n")
        index = self.repo / ".git/index"
        before = index.read_bytes()
        report = self.scan(1)
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["findings"][0]["path"], target.name)
        self.assertNotIn("not-for-index", str(report))
        self.assertEqual(index.read_bytes(), before)
        self.assertEqual(target.read_bytes(), b"other change\n")

    def test_short_unquoted_value(self):
        self.stage("settings.ini", b"password" + b"=abc123\n")
        report = self.scan(1)
        self.assertEqual(report["status"], "blocked")
        self.assertNotIn("abc123", str(report))

    def test_template_values_redaction_and_multiple_hits(self):
        self.stage(".env.example", b"API_KEY=your-key-here\nTOKEN=\nSECRET=$" + b"{SECRET}\n")
        self.assertEqual(self.scan()["findings"], [])
        fake = b"ghp_" + b"A" * 36
        field = "password"
        self.stage(".env.example", json.dumps({field: "only-test-value"}).encode() + b"\n" +
                   b"-----BEGIN " + b"OPENSSH PRIVATE KEY-----\n" + fake)
        report = self.scan(1)
        self.assertEqual([(i["reason"], i["line"]) for i in report["findings"]],
                         [("possible-credential", 1), ("private-key", 2), ("token-pattern", 3)])
        self.assertNotIn("only-test-value", str(report))
        self.assertNotIn(fake.decode(), str(report))

    def test_skips_and_previously_tracked_files(self):
        target = self.stage("dist/build.log", b"first\n")
        self.git("commit", "-qm", "fixture")
        self.assertEqual(self.scan()["checked"], 0)
        self.stage("dist/build.log", b"second\n")
        self.stage(".env", b"PORT=3000\n")
        self.stage("a.bin", b"abc\0def")
        self.stage("big.dat", b"t" * (1024 * 1024 + 1))
        head = self.git("rev-parse", "HEAD").decode().strip()
        self.git("update-index", "--add", "--cacheinfo", f"160000,{head},sub")
        (self.repo / "link").symlink_to(target)
        self.git("add", "link")
        report = self.scan(1)
        self.assertEqual(report["status"], "review")
        self.assertEqual(report["scanned"], 2)
        self.assertEqual({r["reason"] for r in report["skipped"]},
                         {"binary", "large-file", "gitlink", "symlink"})
        self.assertIn("possible-artifact", str(report))
        self.assertIn("environment-file", str(report))

    def test_deleted_path_and_multiple_batches(self):
        self.stage(".env", b"PORT=3000\n")
        self.git("commit", "-qm", "fixture")
        self.git("rm", "-q", ".env")
        for i in range(35):
            (self.repo / f"file {i}").write_bytes(str(i).encode())
        self.git("add", ".")
        report = self.scan()
        self.assertEqual(report["scanned"], 35)
        self.assertEqual(report["skipped"], [{"path": ".env", "reason": "deleted"}])

    def test_git_failure_is_not_a_clean_scan(self):
        report = self.scan(2, self.base / "absent")
        self.assertEqual(report["status"], "error")
        self.assertNotEqual(report["git_exit"], 0)

    def test_conflict_blocks_and_missing_objects_fail(self):
        self.stage("fixture", b"test")
        oid = self.git("rev-parse", ":fixture").strip()
        subprocess.run(
            ["git", "update-index", "--index-info"], cwd=self.repo, env=self.env,
            input=b"100644 " + oid + b" 2\tunresolved\n", check=True,
        )
        report = self.scan(1)
        self.assertEqual(report["status"], "blocked")
        self.assertIn({"path": "unresolved", "reason": "unmerged"}, report["skipped"])
        self.git("update-index", "--add", "--cacheinfo", "100644," + "1" * len(oid) + ",missing")
        self.assertEqual(self.scan(2)["status"], "error")


if __name__ == "__main__":
    unittest.main()
