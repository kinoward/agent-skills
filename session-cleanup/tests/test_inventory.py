import os
from unittest.mock import patch

from fixture import Sandbox
from inventory import check, scan
from protection import Policy


class InventoryTests(Sandbox):
    def test_summary_includes_dependencies_and_restricts_output(self):
        file = self.make("node_modules/test/a", "a" * 8192)
        self.make(".venv/lib/py")
        self.make("dist/app")
        self.make(".cache/b")
        self.make("temp")
        self.make(".env")
        view = scan(self.root, Policy(), limit=1)
        self.assertEqual(1, len(view["shown"]))
        self.assertEqual(5, view["omitted"])
        self.assertEqual(2, view["counts"]["dependencies"])
        self.assertEqual(1, view["protected"])
        self.assertEqual(1, view["counts"]["build"])
        self.assertGreaterEqual(view["allocated"]["dependencies"], file.stat().st_blocks * 512)

    def test_hard_link_bytes_counted_once(self):
        path = self.make("one")
        os.link(path, self.root / "two")
        row = scan(self.root, Policy())
        self.assertEqual(path.stat().st_blocks * 512, row["allocated"]["other"])

    def test_tree_inspection_errors_are_not_empty_or_missing(self):
        p = self.make("dir/content")
        for error in (PermissionError(), FileNotFoundError()):
            with patch("inventory.os.listdir", side_effect=error):
                self.assertEqual("review", check(p.parent, Policy())["status"])
        self.assertEqual("missing", check(p.parent / "gone", Policy())["status"])

    def test_never_offer_mixed_or_nested_repositories(self):
        self.make("mixed/test")
        self.make("mixed/.env")
        self.assertEqual("protected", check(self.root / "mixed", Policy())["status"])
        self.git("init", "-q", "box/nested")
        self.git("init", "--bare", "-q", "box2/bare")
        for p in ("box", "box2"):
            self.assertEqual("protected", check(self.root / p, Policy())["status"])

    def test_directory_fingerprint_includes_grandchildren(self):
        p = self.make("root/sub/deep/data")
        root = self.root / "root"
        first = check(root, Policy())
        p.write_text("changed!")
        self.assertNotEqual(first["fingerprint"], check(root, Policy())["fingerprint"])
