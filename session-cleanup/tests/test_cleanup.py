import json
import os
from unittest.mock import patch

from fixture import Sandbox
import cleanup
from protection import Refused


class CleanupTests(Sandbox):
    def test_dry_run_and_separate_authority(self):
        p = self.make("cache/data.bin")
        plan = self.plan(p, action="remove")
        self.assertRaises(ValueError, self.apply, plan)
        self.assertTrue(p.exists())
        self.assertRaises(ValueError, cleanup.execute, plan, "wrong", True)
        edited = json.loads(json.dumps(plan))
        edited["items"][0]["path"] = str(self.make("other"))
        self.assertRaises(ValueError, self.apply, edited, True)
        self.assertTrue(p.exists())
        self.assertTrue((self.root / "other").exists())
        size = p.stat().st_blocks * 512
        report = self.apply(plan, True)
        self.assertFalse(p.exists())
        self.assertEqual(report["bytes"], {"removed": size, "trashed": 0})
        again = self.apply(plan, True)
        self.assertEqual(again["results"][0]["status"], "skipped")
        self.assertEqual(again["bytes"]["removed"], 0)

    def test_whole_tree_and_disjoint_scopes(self):
        p = self.make("tree/a")
        self.assertRaises(ValueError, self.plan, p, p)
        self.assertRaises(ValueError, self.plan, p.parent)
        self.assertRaises(ValueError, self.plan, p.parent, p, whole=True)
        self.assertRaises(ValueError, self.plan, p.parent, whole=True, watch=[p])
        self.assertRaises(ValueError, self.plan, self.root)
        self.assertRaises(ValueError, self.plan, p, action="other")

    def test_no_hard_delete_fallback(self):
        p = self.make("preview.html")
        plan = self.plan(p)
        with patch.object(cleanup, "system_trash", side_effect=OSError("unavailable")):
            result = self.apply(plan)
        self.assertEqual("failed", result["results"][0]["status"])
        self.assertEqual("sample", p.read_text())
        self.assertEqual({"removed": 0, "trashed": 0}, result["bytes"])

    def test_replacement_forces_safety_stop(self):
        p, q = self.make("one"), self.make("two")
        plan = self.plan(p, q)
        self.make("new", "replace").replace(p)
        report = self.apply(plan)
        self.assertEqual(["protected", "preserved"], [x["status"] for x in report["results"]])
        self.assertEqual(p.read_text(), "replace")
        self.assertTrue(q.exists())

    def test_directory_change_and_protected_descendants(self):
        p = self.make("tmp/child/a")
        plan = self.plan(p.parents[1], action="remove", whole=True)
        p.write_text("edit")
        self.assertEqual("protected", self.apply(plan, True)["results"][0]["status"])
        self.make("tmp/child/files.jsonl.zstd")
        self.assertRaises(Refused, self.plan, p.parents[1], action="remove", whole=True)
        self.assertTrue(p.exists())

    def test_link_swapped_between_plan_and_execution(self):
        p = self.make("one/tmp")
        target = self.make("two/tmp")
        plan = self.plan(p, action="remove")
        p.parent.rename(self.root / "old")
        p.parent.symlink_to(target.parent)
        self.assertEqual("protected", self.apply(plan, True)["results"][0]["status"])
        self.assertTrue(target.exists())

    def test_open_resource_does_not_block_an_independent_target(self):
        p, q = self.make("active"), self.make("done")
        plan = self.plan(p, q)
        with p.open():
            result = self.apply(plan)
        self.assertEqual(["review", "trashed"], [r["status"] for r in result["results"]])
        self.assertTrue(p.exists())
        self.assertFalse(q.exists())

    def test_new_entry_during_delete_does_not_get_unlinked(self):
        a = self.make("tmp/a")
        b = self.make("tmp/b")
        plan = self.plan(a.parent, action="remove", whole=True)
        unlink = os.unlink

        def create_after_unlink(name, **kwargs):
            unlink(name, **kwargs)
            if name == "a":
                self.make("tmp/new", "new data")

        with patch("cleanup.os.unlink", side_effect=create_after_unlink):
            result = self.apply(plan, True)
        self.assertEqual("failed", result["results"][0]["status"])
        self.assertEqual("new data", (b.parent / "new").read_text())
        self.assertEqual(0, result["bytes"]["removed"])

    def test_change_during_open_file_check(self):
        self.git("init", "-q")
        p = self.make("code")
        plan = self.plan(p)
        with patch.object(cleanup, "ensure_idle", side_effect=lambda *_: self.git("add", "code")):
            result = self.apply(plan)
        self.assertEqual("protected", result["results"][0]["status"])
        self.assertTrue(p.exists())
        self.assertTrue(result["issues"])

    def test_disposable_clone_only_recoverable(self):
        src = self.root / "src"
        src.mkdir()
        self.git("init", "-q", "src")
        self.make("src/readme.txt")
        self.git("-C", "src", "add", ".")
        self.git("-C", "src", "commit", "-qm", "fixture")
        self.git("clone", "--no-local", "-q", str(src), "clone")
        clone = self.root / "clone"
        self.assertRaises(Refused, self.plan, clone, action="remove", whole=True)
        report = self.apply(self.plan(clone, action="repo", whole=True))
        self.assertEqual("trashed", report["results"][0]["status"])
        self.assertTrue((self.bin / "clone/readme.txt").exists())
        self.assertTrue(src.exists())

    def test_venv_interpreter_links_are_unlinked_never_followed(self):
        import sys
        import venv
        from pathlib import Path

        env = self.root / ".venv"
        venv.EnvBuilder(with_pip=False, symlinks=True).create(env)
        interpreter = (env / "bin/python").resolve(strict=True)
        self.assertTrue(interpreter.samefile(Path(sys.executable)))
        before = interpreter.stat()
        self.assertRaises(Refused, self.plan, env, whole=True, keep=[str(interpreter)])
        result = self.apply(self.plan(env, action="remove", whole=True), True)
        self.assertEqual("removed", result["results"][0]["status"])
        self.assertFalse(env.exists())
        self.assertEqual(before.st_ino, interpreter.stat().st_ino)
