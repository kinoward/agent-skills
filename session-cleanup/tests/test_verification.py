from fixture import Sandbox
from verification import verify


class VerificationTests(Sandbox):
    def test_missing_file_which_returns_is_detected(self):
        p = self.make("temp")
        plan = self.plan(p)
        p.unlink()
        receipt = self.apply(plan)
        self.assertEqual("skipped", receipt["results"][0]["status"])
        self.assertFalse(receipt["issues"])
        self.make("temp", "new process")
        self.assertTrue(verify(receipt))

    def test_watch_changes_after_plan(self):
        p = self.make("tmp")
        proof = self.make("proof")
        plan = self.plan(p, watch=[proof])
        proof.write_text("new work")
        result = self.apply(plan)
        self.assertEqual("preserved", result["results"][0]["status"])
        self.assertTrue(result["issues"])
        self.assertTrue(p.exists())

    def test_recreated_source_and_changed_watch(self):
        p = self.make("old")
        q = self.make("kept")
        result = self.apply(self.plan(p, watch=[q]))
        self.assertFalse(verify(result))
        p.symlink_to(q)
        q.write_text("changed")
        self.assertEqual(2, len(verify(result)))

    def test_only_requested_paths_and_newly_arrived_files(self):
        p = self.make("first")
        receipt = self.apply(self.plan(p))
        next_file = self.make("later")
        self.assertFalse(verify(receipt))
        self.assertTrue(next_file.exists())
        self.assertEqual(1, len(receipt["results"]))
        self.assertRaises(ValueError, verify, self.plan(next_file))

    def test_unchanged_git_and_tracked_data(self):
        self.git("init", "-q")
        p = self.make("tracked")
        self.git("add", "tracked")
        self.git("commit", "-qm", "first")
        q = self.make("untracked")
        index = self.root / ".git/index"
        before = index.read_bytes()
        receipt = self.apply(self.plan(q, watch=[p]))
        self.assertEqual(before, index.read_bytes())
        self.assertFalse(verify(receipt))
        self.git("add", str(self.make("another")))
        self.assertTrue(verify(receipt))
