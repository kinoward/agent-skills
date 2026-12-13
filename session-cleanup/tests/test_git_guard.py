"""Exercise local Git boundaries with disposable repositories only."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from git_guard import inspect_git, summary


@unittest.skipUnless(shutil.which("git"), "local Git required")
class GitGuardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(HOME=str(self.home), XDG_CONFIG_HOME=str(self.home), GIT_CONFIG_NOSYSTEM="1",
                   GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid",
                   GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.invalid",
                   GIT_ALLOW_PROTOCOL="file", GIT_TEMPLATE_DIR="")
        self.env = patch.dict(os.environ, env, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.repo = self.home / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")

    def git(self, *args, repo=None):
        subprocess.run(["git", "-C", str(repo or self.repo), *args],
                       check=True, capture_output=True)

    def commit(self):
        (self.repo / "tracked").write_text("tracked\n")
        (self.repo / ".gitignore").write_text("ignored\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")

    def clone(self):
        self.commit()
        other = self.home / "copy"
        self.git("clone", "--no-local", "-q", str(self.repo), str(other), repo=self.home)
        return other

    def test_plain_and_bad_git_marker(self):
        p = self.home / "scratch"
        p.mkdir()
        self.assertEqual("plain", inspect_git(p)["state"])
        (p / ".git").write_text("not a valid gitdir")
        self.assertEqual("review", inspect_git(p)["state"])
        self.assertEqual("review", inspect_git(p / ".git")["state"])

    def test_unborn_and_bare(self):
        self.assertEqual("repository", inspect_git(self.repo)["state"])
        self.assertEqual("disposable", inspect_git(self.repo, disposable=True)["state"])
        bare = self.home / "remote.git"
        self.git("init", "-q", "--bare", str(bare))
        self.assertEqual("repository", inspect_git(bare / "objects")["state"])
        self.assertEqual("disposable", inspect_git(bare, disposable=True)["state"])
        (bare / "only-copy.txt").write_text("unrelated")
        self.assertEqual("review", inspect_git(bare, disposable=True)["state"])
        (self.repo / "fresh").write_text("new")
        self.git("add", "fresh")
        self.assertEqual("tracked", inspect_git(self.repo / "fresh")["state"])
        self.assertEqual("review", inspect_git(self.repo, disposable=True)["state"])

    def test_extra_metadata_in_unborn_bare_and_cloned_repositories(self):
        empty, bare = self.home / "empty", self.home / "bare"
        self.git("init", "-q", str(empty))
        self.git("init", "-q", "--bare", str(bare))
        for repo in (empty, bare, self.clone()):
            gd = repo if repo == bare else repo / ".git"
            self.assertEqual("disposable", inspect_git(repo, disposable=True)["state"])
            for name in ("only-copy.txt", "hooks/post-commit", "hooks/notes.sample",
                         "info/private", "objects/pack/backup", "objects/info/local"):
                with self.subTest(repo=repo.name, name=name):
                    extra = gd / name
                    extra.parent.mkdir(parents=True, exist_ok=True)
                    extra.write_text("unique")
                    self.assertEqual("review", inspect_git(repo, disposable=True)["state"])
                    self.assertEqual("unique", extra.read_text())
                    extra.unlink()
            self.git("config", "custom.local", "unique", repo=repo)
            self.assertEqual("review", inspect_git(repo, disposable=True)["state"])

    def test_clean_clone_with_default_templates_and_nested_branch(self):
        self.git("symbolic-ref", "HEAD", "refs/heads/topic/name")
        with patch.dict(os.environ):
            del os.environ["GIT_TEMPLATE_DIR"]
            repo = self.clone()
        self.assertEqual("disposable", inspect_git(repo, disposable=True)["state"])
        for name in ("logs/refs/heads/topic/private", "objects/ab/private", "description",
                     "info/exclude", "hooks/pre-commit.sample"):
            with self.subTest(name=name):
                extra = repo / ".git" / name
                extra.parent.mkdir(parents=True, exist_ok=True)
                original = extra.read_bytes() if extra.exists() else None
                extra.write_text("unique")
                self.assertEqual("review", inspect_git(repo, disposable=True)["state"])
                if original is None:
                    extra.unlink()
                else:
                    extra.write_bytes(original)

    def test_tags_on_a_remote_tracking_commit_need_review(self):
        repo = self.clone()
        self.git("tag", "local-name", repo=repo)
        self.assertEqual("review", inspect_git(repo, disposable=True)["state"])
        self.git("tag", "-d", "local-name", repo=repo)
        self.git("tag", "-a", "private", "-m", "only copy of annotation", repo=repo)
        self.assertEqual("review", inspect_git(repo, disposable=True)["state"])
        self.git("pack-refs", "--all", repo=repo)
        self.assertEqual("review", inspect_git(repo, disposable=True)["state"])
        self.git("update-ref", "refs/remotes/origin/tagged", "refs/tags/private", repo=repo)
        self.git("tag", "-d", "private", repo=repo)
        self.assertEqual("review", inspect_git(repo, disposable=True)["state"])

    def test_local_settings_and_nonstandard_reflog_content_need_review(self):
        empty = self.home / "empty"
        self.git("init", "-q", str(empty))
        self.git("remote", "add", "extra", str(self.repo), repo=empty)
        self.assertEqual("review", inspect_git(empty, disposable=True)["state"])
        clone = self.clone()
        self.git("remote", "add", "extra", str(self.repo), repo=clone)
        self.assertEqual("review", inspect_git(clone, disposable=True)["state"])
        self.git("remote", "remove", "extra", repo=clone)
        self.assertEqual("disposable", inspect_git(clone, disposable=True)["state"])
        log = clone / ".git/logs/HEAD"
        with log.open("ab") as stream:
            stream.write(b"private note\n")
        self.assertEqual("review", inspect_git(clone, disposable=True)["state"])

    def test_local_branch_name_needs_tracking_evidence(self):
        clone = self.clone()
        self.git("branch", "local-name", repo=clone)
        self.assertEqual("review", inspect_git(clone, disposable=True)["state"])

    def test_index_head_and_literal_pathspec(self):
        self.commit()
        self.git("rm", "--cached", "tracked")
        path = self.repo / "tracked"
        with patch.dict(os.environ, GIT_INDEX_FILE=str(self.home / "foreign"),
                        GIT_DIR=str(self.home / "wrong"), GIT_LITERAL_PATHSPECS="1"):
            self.assertEqual("tracked", inspect_git(path)["state"])
        for name in ("ignored", "[t]racked", "multi\nline", ":(glob)*"):
            path = self.repo / name
            path.write_text("scratch")
            self.assertEqual("untracked", inspect_git(path)["state"])
        self.assertEqual(1, summary(self.repo)["staged"])

    def test_symbolic_admin_path(self):
        scratch = self.home / "scratch"
        scratch.mkdir()
        (scratch / ".git").symlink_to(self.repo / ".git", target_is_directory=True)
        self.assertEqual("review", inspect_git(scratch, disposable=True)["state"])

    def test_git_failures_never_allow_cleanup(self):
        (self.repo / "pending").write_text("unsaved")
        (self.repo / ".git/index.lock").touch()
        self.assertEqual("review", inspect_git(self.repo / "pending")["state"])
        self.assertEqual("review", summary(self.repo)["state"])
        (self.repo / ".git/index.lock").unlink()
        with patch.dict(os.environ, PATH=""):
            self.assertEqual("review", inspect_git(self.repo / "pending")["state"])

    def test_outer_repository_may_track_inner_untracked_files(self):
        nested = self.repo / "sub"
        nested.mkdir()
        target = nested / "kept.txt"
        target.write_text("outer work")
        self.git("add", "sub/kept.txt")
        self.git("commit", "-qm", "outer")
        self.git("init", "-q", "sub")
        self.assertEqual("review", inspect_git(target)["state"])
        self.assertEqual("outer work", target.read_text())

    def test_unicode_tracking_uses_literal_and_normalized_paths(self):
        for name in ("\u00e9-e\u0301.txt", "测试.txt", "Ä.txt"):
            target = self.repo / name
            target.write_text("tracked")
            self.git("add", name)
            self.assertEqual("tracked", inspect_git(target)["state"])
            alias = self.repo / name.swapcase()
            if alias.exists():
                self.assertEqual("tracked", inspect_git(alias)["state"])
        self.commit()
        probe = self.repo / "测试-二.txt"
        probe.write_text("untracked")
        self.assertEqual("untracked", inspect_git(probe)["state"])

    def test_missing_head_object_is_not_an_unborn_branch(self):
        self.commit()
        path = self.repo / "tracked"
        head = inspect_git(path)["head"]
        self.git("rm", "--cached", "tracked")
        (self.repo / ".git/objects" / head[:2] / head[2:]).unlink()
        self.assertEqual("review", inspect_git(path)["state"])

    def test_ambiguous_external_repository(self):
        (self.repo / "new").write_text("new")
        with patch.dict(os.environ, GIT_DIR=str(self.repo / ".git")):
            self.assertEqual("review", inspect_git(self.home)["state"])
            self.assertEqual("review", inspect_git(self.repo / "new")["state"])

    def test_summary_and_index_unchanged(self):
        repo = self.clone()
        (repo / "tracked").write_text("change\n")
        (repo / "new").write_text("n\n")
        index = repo / ".git/index"
        before = index.read_bytes(), index.stat().st_mtime_ns
        info = summary(repo)
        self.assertEqual("repository", info["state"])
        self.assertEqual("origin/main", info["upstream"])
        self.assertEqual((0, 0), (info["ahead"], info["behind"]))
        self.assertEqual((1, 1), (info["modified"], info["untracked"]))
        self.assertEqual(before, (index.read_bytes(), index.stat().st_mtime_ns))
        self.assertEqual("review", inspect_git(repo, disposable=True)["state"])

    def test_no_filter_or_fsmonitor_execution(self):
        self.commit()
        marker = self.home / "external"
        self.git("config", "core.fsmonitor", "touch " + str(marker))
        self.assertEqual("repository", summary(self.repo)["state"])
        (self.repo / ".gitattributes").write_text("tracked filter=demo\n")
        self.git("config", "filter.demo.clean", "touch " + str(marker))
        (self.repo / "tracked").write_text("different data")
        self.assertEqual("review", summary(self.repo)["state"])
        self.assertEqual("review", inspect_git(self.repo, disposable=True)["state"])
        self.assertFalse(marker.exists())

    def test_clone_ignored_files_and_hidden_changes(self):
        repo = self.clone()
        self.assertEqual("disposable", inspect_git(repo, disposable=True)["state"])
        (repo / "ignored").write_text("unknown")
        self.assertEqual(1, summary(repo)["ignored"])
        self.assertEqual("review", inspect_git(repo, disposable=True)["state"])
        (repo / "ignored").unlink()
        self.git("update-index", "--assume-unchanged", "tracked", repo=repo)
        (repo / "tracked").write_text("important")
        self.assertEqual("review", inspect_git(repo, disposable=True)["state"])

    def test_linked_worktrees_and_local_history(self):
        repo = self.clone()
        linked = self.home / "linked"
        self.git("worktree", "add", "-q", "--detach", str(linked), repo=repo)
        self.assertIn(str(linked), summary(repo)["worktrees"])
        self.assertEqual("review", inspect_git(repo, disposable=True)["state"])
        self.assertEqual("review", inspect_git(linked, disposable=True)["state"])
        self.assertEqual("tracked", inspect_git(linked / "tracked")["state"])
        self.assertEqual("review", inspect_git(self.repo, disposable=True)["state"])

    def test_unpushed_or_reflog_only(self):
        repo = self.clone()
        self.git("commit", "--allow-empty", "-qm", "private", repo=repo)
        self.assertEqual(1, summary(repo)["ahead"])
        self.assertEqual("review", inspect_git(repo, disposable=True)["state"])
        self.git("reset", "--soft", "HEAD~", repo=repo)
        self.assertEqual("review", inspect_git(repo, disposable=True)["state"])

    def test_stash_and_submodule(self):
        repo = self.clone()
        (repo / "tracked").write_text("private")
        self.git("stash", "push", "-q", repo=repo)
        self.assertEqual("review", inspect_git(repo, disposable=True)["state"])
        self.git("submodule", "add", "-q", str(repo), "submodule")
        self.assertEqual("review", inspect_git(self.repo / "submodule", disposable=True)["state"])
        self.assertEqual("tracked", inspect_git(self.repo / "submodule/tracked")["state"])


if __name__ == "__main__":
    unittest.main()
