"""Real isolated repositories. Never run hooks or use the user's Git configuration."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


class Repo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "root"
        self.root.mkdir()
        self.env = dict(HOME=str(self.base), PATH=os.environ["PATH"],
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        LC_ALL="C", GIT_TERMINAL_PROMPT="0")
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "core.hooksPath", os.devnull)
        self.file("a.md", "# A\n")
        self.git("add", ".")
        self.git("commit", "-qm", "initial")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, env=self.env).strip()

    def file(self, name, contents=""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding="utf-8")
        return path

    def check(self, *flags, expected=0, tool="git_check", repo=None, env=None):
        p = subprocess.run([sys.executable, "-IB", str(SCRIPTS / (tool + ".py")),
                            "--repo", str(repo or self.root), "--json", *flags],
                           cwd=self.base, env={**self.env, **(env or {})}, capture_output=True)
        self.assertEqual(p.returncode, expected, (p.stdout, p.stderr))
        return json.loads(p.stdout)


class GitChecks(Repo):
    def test_snapshot_does_not_refresh_git(self):
        def snapshot():
            return {p: (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).digest())
                    for p in self.root.rglob("*") if p.is_file()}
        self.file("a.md", "# A\n")
        self.file("b.md", "B")
        self.git("add", "b.md")
        self.file("b.md", "C")
        self.file("xy")
        before = snapshot()
        first = self.check()
        self.assertEqual(first["staged"], ["b.md"])
        self.assertEqual(first["modified"], ["b.md"])
        self.assertEqual(first["untracked"], ["xy"])
        self.check("--check", first["baseline"], env={"GIT_TRACE": str(self.root / "trace")})
        self.assertEqual(before, snapshot())

    def test_limited_path_and_literal_globs(self):
        names = ["-a", "中文 \t\n字", "a*.md", "a1.md"]
        for name in names:
            self.file(name)
        self.assertEqual(self.check("--", "a*.md")["untracked"], ["a*.md"])
        for name in names:
            self.assertEqual(self.check("--", name)["untracked"], [name])
        self.check("--", "../outside", expected=2)
        self.check("--", ".git", expected=2)

    def test_changed_index_head_and_scope(self):
        key = self.check()["baseline"]
        self.check("--check", key, "--", "a.md", expected=1)
        self.file("a.md", "B\n")
        self.git("add", ".")
        self.assertEqual(self.check("--check", key, expected=1)["status"], "changed")
        key = self.check()["baseline"]
        self.git("commit", "-qm", "fix: new head")
        self.check("--check", key, expected=1)
        key = self.check()["baseline"]
        self.git("switch", "-qc", "other")
        self.check("--check", key, expected=1)

    def test_linked_worktree_empty_scope_bound_to_identity(self):
        other = self.base / "other"
        self.git("worktree", "add", "-q", "--detach", str(other))
        key = self.check("--", "missing")["baseline"]
        self.check("--check", key, "--", "missing", expected=1, repo=other)

    def test_index_requires_explicit_approval(self):
        path = self.base / "index"
        shutil.copyfile(self.root / ".git/index", path)
        env = {"GIT_INDEX_FILE": str(path)}
        self.check(env=env, expected=2)
        self.check("--index-file", str(path), env=env)
        self.check("--index-file", str(path), expected=2)
        self.file(".git/index.lock")
        self.assertEqual(self.check(expected=1)["status"], "blocked")

    def test_split_index_mtime_is_preserved_across_entry_points(self):
        self.git("update-index", "--split-index")
        shared = list((self.root / ".git").glob("sharedindex.*"))
        self.assertTrue(shared)
        for path in shared:
            os.utime(path, (1712300000, 1712300000))
        times = {path: path.stat().st_mtime_ns for path in shared}
        for tool in ("git_check", "affected_llms", "inspect_docs", "check_links", "validate_llms"):
            self.check(tool=tool, expected=2)
            self.assertEqual(times, {path: path.stat().st_mtime_ns for path in shared})

    def test_link_in_normal_index_filename(self):
        for name in ("symlink", "x", "y"):
            self.file(name)
        self.git("add", ".")
        self.assertEqual(self.check()["staged"], ["symlink", "x", "y"])

    def test_split_alternate_index_outside_git_dir(self):
        self.git("update-index", "--split-index")
        metadata = self.root / ".git"
        for file in [metadata / "index", *metadata.glob("sharedindex.*")]:
            file.rename(self.base / file.name)
        index = str(self.base / "index")
        self.check("--index-file", index, env={"GIT_INDEX_FILE": index}, expected=2)

    def test_unfinished_operation_or_symbolic_git_marker(self):
        self.file(".git/MERGE_HEAD", self.git("rev-parse", "HEAD").decode() + "\n")
        result = self.check(expected=1)
        self.assertEqual(result["operations"], ["MERGE_HEAD"])
        sibling = self.base / "sibling"
        sibling.mkdir()
        (sibling / ".git").symlink_to(self.root / ".git")
        self.check(repo=sibling, expected=2)

    def test_redirects_rejected(self):
        for key in ("GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_CONFIG_COUNT",
                    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"):
            self.check(expected=2, env={key: "1"})

    def test_filters_never_executed(self):
        marker = self.base / "triggered"
        self.git("config", "filter.probe.clean", f"touch '{marker}' && cat")
        self.check()
        self.file(".gitattributes", "a.md filter=probe\n")
        self.file("a.md", "another size\n")
        self.check("--", "other.md")
        self.check(expected=2)
        self.check(tool="affected_llms", expected=2)
        self.assertFalse(marker.exists())

    def test_two_layers_whitespace(self):
        self.file("a.md", "space   \n")
        self.git("add", "a.md")
        self.file("a.md", "again  \n")
        key = self.check()["baseline"]
        self.assertEqual(self.check("--check", key, expected=1)["whitespace_issues"],
                         ["unstaged", "staged"])

    def test_nested_scope_does_not_include_sibling(self):
        self.file("sibling")
        self.file("inside/b")
        self.assertEqual(self.check(repo=self.root / "inside")["untracked"], ["inside/b"])

    def test_symlink_parent_rejected(self):
        (self.root / "link").symlink_to(self.base)
        self.check("--", "link/a", expected=2)
