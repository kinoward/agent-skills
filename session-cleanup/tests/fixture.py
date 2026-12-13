"""Test-only tree. Never use the host's trash, Git remotes or user configuration."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import cleanup


class Sandbox(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "work"
        self.bin = self.base / "recovered"
        self.home = self.base / "home"
        self.orca = self.home / "custom-orca"
        for p in (self.root, self.bin, self.orca):
            p.mkdir(parents=True)
        env = patch.dict(os.environ, {
            "HOME": str(self.home), "PATH": os.defpath, "LC_ALL": "C",
            "ORCA_USER_DATA_PATH": str(self.orca), "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid",
            "GIT_ALLOW_PROTOCOL": "file", "GIT_TEMPLATE_DIR": "",
        }, clear=True)
        env.start()
        self.addCleanup(env.stop)
        fake = patch.object(cleanup, "system_trash", self.recycle)
        fake.start()
        self.addCleanup(fake.stop)

    def recycle(self, p):
        target = self.bin / p.name
        self.assertIn(self.base, p.resolve().parents)
        self.assertFalse(target.exists())
        p.rename(target)
        return str(target)

    def make(self, name, text="sample"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf8")
        return path

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True)

    def plan(self, *paths, action="trash", root=None, watch=(), whole=False, **rules):
        return cleanup.build(root or self.root, [(action, p) for p in paths], [],
                             "temporary fixture", rules, whole, watch)

    def apply(self, plan, allow=False):
        return cleanup.execute(plan, plan["id"], allow)
