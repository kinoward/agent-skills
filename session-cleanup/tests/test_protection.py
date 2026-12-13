import os
import io
from unittest.mock import patch

from fixture import Sandbox
from inventory import check, scan
from protection import Policy, Refused, canonical, folded, _linux_mounts


class ProtectionTests(Sandbox):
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

    def test_untrusted_links_and_aliases(self):
        path = self.make("sensitive/asset")
        (self.root / "linked").symlink_to(path.parent)
        for p in (self.root / "linked", self.root / "linked/asset"):
            self.assertEqual("protected", check(p, Policy())["status"])
        os.link(path, self.root / "duplicate")
        self.assertEqual("protected", check(self.root / "duplicate", Policy())["status"])
        self.assertEqual("sample", path.read_text())
