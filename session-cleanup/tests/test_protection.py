import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fixture import Sandbox
from inventory import check, scan
from protection import Policy, Refused, canonical, folded, _linux_mounts
from verification import fingerprint


class ProtectionTests(Sandbox):
    def test_same_device_mount_at_or_above_scope(self):
        p = self.make("old/output")
        plan = self.plan(p)
        for mount in (self.root, self.base):
            with self.subTest(mount=mount), patch("protection._linux_mounts",
                                                  return_value={"/", folded(mount)}):
                self.assertEqual("protected", check(p, Policy())["status"])
                self.assertRaises(Refused, scan, self.root, Policy())
                self.assertRaises(Refused, self.plan, p)
                self.assertEqual("protected", self.apply(plan)["results"][0]["status"])
                self.assertTrue(p.exists())

    def test_separate_work_volume_as_ancestor(self):
        policy = Policy()
        policy.mounts = {"/", folded(self.root)}
        with patch.object(Path, "stat", autospec=True,
                          side_effect=lambda p: SimpleNamespace(st_dev=int(p == self.root))):
            policy.guard(self.root, target=False)

    def test_mount_between_scope_and_target(self):
        p = self.make("mounted volume/old/output")
        mount = p.parents[1]
        with patch("protection._linux_mounts", return_value={folded(mount)}):
            self.assertRaises(Refused, self.plan, p)
        self.assertTrue(p.is_file())

    def test_mount_table_escaping(self):
        raw = b"11 1 0:1 /source /work/mounted\\040volume rw - tmpfs tmpfs rw\n"
        with patch("protection.sys.platform", "linux"), patch("builtins.open", return_value=io.BytesIO(raw)):
            self.assertEqual({"/work/mounted volume"}, _linux_mounts())

    def test_records_and_secrets_protected_outside_harness(self):
        policy = Policy()
        for name in ("a.jsonl", "log.jsonl.zst", "a.JSONL.ZSTD", "file.sqlite-wal",
                     "agent-session-domain.db-shm", ".env.local", "id_ed25519", "x.pem",
                     "archived_sessions/old", "transcripts/x", "AGENTS.md", ".gIt/config"):
            with self.subTest(name=name):
                self.assertEqual("protected", check(self.make(name), policy)["status"])

    def test_credentials_and_recycle_bins(self):
        custom = self.root / "custom"
        with patch.dict(os.environ, XDG_CONFIG_HOME=str(custom / "config"),
                        XDG_DATA_HOME=str(custom / "data"), DOCKER_CONFIG=str(custom / "docker"),
                        GIT_CONFIG_GLOBAL=str(custom / "global"), GIT_CONFIG_SYSTEM=str(custom / "system")):
            policy = Policy()
            for name in (".git-credentials", ".gitconfig", ".docker/config.json", ".dockercfg",
                         ".config/git/config", ".config/git/credentials", ".local/share/Trash/files/old",
                         ".Trash-1000/files/old", custom / "config/git/config",
                         custom / "config/git/credentials", custom / "data/Trash/files/old",
                         custom / "docker/config.json", custom / "global", custom / "system"):
                with self.subTest(name=name):
                    p = self.make(self.home / name)
                    self.assertEqual("protected", check(p, policy)["status"])
                    self.assertRaises(Refused, self.plan, p, root=self.base)
            self.assertEqual("candidate", check(self.make(custom / "data/other"), policy)["status"])

    def test_newly_protected_config_alias_stops_apply(self):
        docker = self.home / "custom-docker"
        docker.mkdir()
        with patch.dict(os.environ, DOCKER_CONFIG=str(docker)):
            for config in (self.home / ".gitconfig", docker / "config.json"):
                p = self.make("redirected-" + config.name)
                plan = self.plan(p)
                config.symlink_to(p)
                self.assertEqual("protected", self.apply(plan)["results"][0]["status"])
                self.assertTrue(p.exists())

    def test_harness_roots_and_sources(self):
        for folder in (".codex", ".claude", ".gemini", ".dsh", ".dsh-tui", ".agents",
                       "Library/Application Support/@deepseek-ai", ".local/share/opencode",
                       "custom-orca/agent-session-attachments"):
            path = self.make(self.home / folder / "input.png")
            self.assertEqual("protected", check(path, Policy())["status"])
        with patch.dict(os.environ, CODEX_HOME=str(self.root / "custom")):
            self.assertEqual("protected", check(self.make("custom/data"), Policy())["status"])

    def test_resolved_user_data_alias(self):
        target = self.make("somewhere/config.toml")
        (self.home / ".claude").symlink_to(target.parent, target_is_directory=True)
        self.assertEqual("protected", check(target, Policy())["status"])

    def test_scratch_exception_is_scoped_and_never_overrides_keep(self):
        chat = self.orca / "chat-scratch" / "current"
        good = self.make(chat / "preview.html")
        self.assertEqual("protected", check(good, Policy())["status"])
        policy = Policy(keep=["keep.html"], scratch=chat)
        self.assertEqual("candidate", check(good, policy)["status"])
        for name in ("../peer/preview.html", "nested/.git/HEAD", "keep.html", "trace.jsonl.zstd",
                     ".env", "nested/.env", "agent-session-attachments/preview.png"):
            bad = self.make((chat / name).resolve())
            self.assertEqual("protected", check(bad, policy)["status"], name)
        self.assertRaises(Refused, policy.guard, chat)
        self.assertRaises(Refused, Policy, scratch=chat.parent)
        self.assertRaises(ValueError, self.plan, good, root=chat, action="remove", scratch=chat)
        self.assertEqual("trashed", self.apply(self.plan(good, root=chat, scratch=chat))["results"][0]["status"])
        self.make(chat / ".git/HEAD")
        self.assertEqual("review", check(self.make(chat / "other"), policy)["status"])

    def test_scratch_does_not_unlock_an_ancestor_scan(self):
        chat = self.orca / "chat-scratch" / "a"
        self.make(chat / "file")
        self.make(self.orca / "chat-scratch/b/other")
        outer = self.base / "outer"
        outer.mkdir()
        self.orca.rename(outer / "orca")
        with patch.dict(os.environ, ORCA_USER_DATA_PATH=str(outer / "orca")):
            row = scan(outer, Policy(scratch=outer / "orca/chat-scratch/a"))
            self.assertEqual(0, row["shown"][0]["entries"])
            self.assertEqual(1, row["protected"])

    def test_keep_ancestor_and_scope_boundaries(self):
        secret = self.make("private/a/b.txt")
        for policy in (Policy(keep=["private"]), Policy(keep=["private/*"]),
                       Policy(protect=[self.root / "private"])):
            self.assertEqual("protected", check(secret, policy)["status"])
        policy = Policy()
        for p in (self.home, self.home.parent, self.orca, canonical("/")):
            self.assertRaises(Refused, policy.guard, p)
        self.assertRaises(ValueError, self.plan, self.make(self.base / "elsewhere"))
        self.assertRaises(Refused, canonical, self.root / "../work/a")

    def old_plan(self, path, rule):
        plan = self.plan(path, root=path.parent)
        plan["rules"]["keep"] = [rule]
        del plan["id"]
        plan["id"] = fingerprint(plan)
        return plan

    @unittest.skipUnless(sys.platform == "darwin", "uses Darwin's /tmp and /var aliases")
    def test_keep_darwin_aliases_and_old_plans(self):
        for prefix in ("/tmp", "/var/tmp"):
            with self.subTest(prefix=prefix), tempfile.TemporaryDirectory(dir=prefix) as work:
                alias = Path(prefix) / Path(work).name / "keep.html"
                p = alias.resolve()
                p.touch()
                for rule in (str(alias), str(alias.parent / "k*.[hH]tml"), str(alias.parent)):
                    self.assertEqual("protected", check(p, Policy(keep=[rule]))["status"])
                    self.assertRaises(Refused, self.plan, p, root=p.parent, keep=[rule])
                    result = self.apply(self.old_plan(p, rule))
                    self.assertEqual("protected", result["results"][0]["status"])
                    self.assertTrue(p.exists())

    def test_explicit_relative_keep_bound_to_original_directory(self):
        p = self.make("a[1]/keep.html")
        other = self.make("other/keep.html")
        with patch.object(Path, "cwd", return_value=p.parent):
            for rule in ("./keep.html", "./k*.html", "./k??p.[h]tml"):
                policy = Policy(keep=[rule])
                self.assertEqual("protected", check(p, policy)["status"])
                self.assertEqual("candidate", check(other, policy)["status"])
                self.assertRaises(Refused, self.plan, p, keep=[rule])
            self.assertEqual(1, scan(p.parent, policy)["protected"])
            plan = self.plan(other, keep=["./keep.html"])
        with patch.object(Path, "cwd", return_value=other.parent), patch("cleanup.ensure_idle"):
            self.assertEqual("protected", check(p, Policy(**plan["rules"]))["status"])
            self.assertEqual("trashed", self.apply(plan)["results"][0]["status"])
            self.assertRaisesRegex(ValueError, "rebuild", self.apply, self.old_plan(p, "./keep.html"))
        self.assertTrue(p.exists())

    def test_keep_aliases_are_resolved_before_matching(self):
        target = self.make(self.home / "actual files/keep.html")
        link = self.home / "alias"
        link.symlink_to(target.parent, target_is_directory=True)
        with patch.object(Path, "cwd", return_value=self.home):
            for rule in ("./alias/keep.html", "~/alias/k*.html", str(link / target.name),
                         "/" + str(target), str(target.parent / "keep.*")):
                with self.subTest(rule=rule):
                    self.assertEqual("protected", check(target, Policy(keep=[rule]))["status"])
                    for action in ("remove", "trash"):
                        self.assertRaises(Refused, self.plan, target, root=self.home,
                                          action=action, keep=[rule])
        self.assertTrue(target.is_file())

    def test_keep_home_ancestor_and_path_suffix_globs(self):
        p = self.make(self.home / "project/cache/one/file")
        for rule in ("~/project/cache", "cache/o?e", "cache/*/file", "file"):
            self.assertEqual("protected", check(p, Policy(keep=[rule]))["status"])
        self.assertRaises(Refused, Policy, keep=["../unsafe"])

    def test_untrusted_links_and_aliases(self):
        path = self.make("sensitive/asset")
        (self.root / "linked").symlink_to(path.parent)
        for p in (self.root / "linked", self.root / "linked/asset"):
            self.assertEqual("protected", check(p, Policy())["status"])
        os.link(path, self.root / "duplicate")
        self.assertEqual("protected", check(self.root / "duplicate", Policy())["status"])
        self.assertEqual("sample", path.read_text())
