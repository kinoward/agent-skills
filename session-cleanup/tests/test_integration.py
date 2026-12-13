"""End-to-end CLI checks. Never dispatch to the system trash."""
import json
from pathlib import Path
import subprocess
import sys

from fixture import Sandbox, SCRIPTS


class CliTests(Sandbox):
    def cli(self, *args, data=None, code=0):
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(SCRIPTS / "sweep.py"), *map(str, args), "--json"],
            cwd=self.root, capture_output=True, input=json.dumps(data) if data is not None else "",
            text=True, timeout=20)
        self.assertEqual(code, result.returncode, (result.stdout, result.stderr))
        return json.loads(result.stdout)

    def test_read_only_and_explicit_execution(self):
        p = self.make("temporary environment/.venv/lib/cache.bin")
        q = self.make("source.py")
        index = self.root / ".git/index"
        self.git("init", "-q")
        self.git("add", "source.py")
        self.git("commit", "-qm", "initial")
        before = (p.stat(), q.stat(), index.read_bytes(), index.stat().st_mtime_ns)
        view = self.cli("scan", ".", "--limit", 1)
        self.assertEqual(view["scopes"][0]["git"]["untracked"], 1)
        self.assertEqual("candidate", self.cli("check", p)["results"][0]["status"])
        self.assertEqual("protected", self.cli("check", q, code=1)["results"][0]["status"])
        target = p.parents[1]
        plan = self.cli("plan", "--root", ".", "--remove", target, "--whole-tree",
                        "--watch", q, "--reason", "isolated test environment")
        self.cli("apply", "--execute", plan["id"], data=plan, code=2)
        self.assertEqual(before, (p.stat(), q.stat(), index.read_bytes(), index.stat().st_mtime_ns))
        receipt = self.cli("apply", "--execute", plan["id"], "--allow-permanent", data=plan)
        self.assertFalse(target.exists())
        self.assertTrue(q.exists())
        self.assertEqual("removed", receipt["results"][0]["status"])
        self.assertFalse(self.cli("verify", data=receipt)["issues"])
        self.assertEqual(before[2:], (index.read_bytes(), index.stat().st_mtime_ns))
        self.make(target / "new")
        self.assertTrue(self.cli("verify", data=receipt, code=1)["issues"])

    def test_cli_protects_keep_and_rejects_stale_plan(self):
        p = self.make("test/tmp")
        self.cli("plan", "--root", ".", "--remove", p, "--keep", "test/*",
                 "--reason", "fixture", code=2)
        plan = self.cli("plan", "--root", ".", "--remove", p, "--reason", "fixture")
        self.make("test/other", "independent").replace(p)
        result = self.cli("apply", "--execute", plan["id"], "--allow-permanent", data=plan, code=1)
        self.assertEqual("protected", result["results"][0]["status"])
        self.assertEqual("independent", p.read_text())

    def test_cli_scratch_uses_requested_session_only(self):
        root = self.orca / "chat-scratch/a"
        p = self.make(root / "preview.html")
        alt = self.make(self.orca / "chat-scratch/b/preview.html")
        self.cli("scan", self.orca, "--scratch", root, code=2)
        self.cli("plan", "--root", root, "--scratch", root, "--trash", alt,
                 "--reason", "wrong session", code=2)
        plan = self.cli("plan", "--root", root, "--scratch", root, "--trash", p,
                        "--reason", "unlinked fixture")
        self.assertEqual([str(p)], [item["path"] for item in plan["items"]])
        self.assertEqual(str(root), plan["rules"]["scratch"])
        self.assertTrue(p.exists())

    def test_explicit_keep_excludes_both_actions_and_ancestor_trees(self):
        path = self.make("previews/keep.html")
        for action in ("--remove", "--trash"):
            for item in (path, path.parent):
                self.cli("plan", "--root", ".", action, item, "--whole-tree",
                         "--keep", "./previews/keep.html", "--reason", "fixture", code=2)
        self.assertEqual("sample", path.read_text())

    def test_malformed_requests_never_change_data(self):
        p = self.make("retained")
        self.cli("apply", "--execute", "bogus", data={"type": "plan"}, code=2)
        self.cli("plan", "--root", ".", "--reason", "no selection", code=2)
        self.cli("plan", "--root", ".", "--reason", "mixed", "--remove", p, "--stop", 1, code=2)
        self.cli("scan", ".", ".", code=2)
        self.assertEqual("sample", Path(p).read_text())
