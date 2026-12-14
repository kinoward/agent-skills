import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from doc_graph import Scope


class DocumentProject(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

    def put(self, name, text):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def git(self, *args):
        subprocess.run(["git", "-c", f"core.hooksPath={os.devnull}", "-C", str(self.root), *args],
                       check=True, capture_output=True, env=self.env)

    def run_tool(self, name, *args, code=0, env=None):
        command = [sys.executable, "-IB", str(SCRIPTS / name), "--repo", str(self.root), "--json", *args]
        p = subprocess.run(command, text=True, capture_output=True, env=env or self.env)
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        self.assertEqual(p.stderr, "")
        return json.loads(p.stdout)


class TestInspection(DocumentProject):
    def inspect(self, *args, **kwargs):
        return self.run_tool("inspect_docs.py", *args, **kwargs)

    def test_navigation_follows_reachable_cycles_only(self):
        self.put("llms.txt", "[guide](docs/guide.md)")
        self.put("docs/guide.md", "[up](../llms.txt)")
        self.put("docs/a.md", "[next](b.md)")
        self.put("docs/b.md", "[prev](a.md)")
        self.assertEqual(self.inspect()["unreachable_candidates"], ["docs/a.md", "docs/b.md"])
        selected = self.inspect("--entry", "docs/a.md")
        self.assertEqual(selected["unreachable_candidates"], ["docs/guide.md", "llms.txt"])

    def test_scope_does_not_read_siblings(self):
        self.put("docs/guide.md", "[unknown](../outside.md#heading)")
        self.put("outside.md", "").write_bytes(b"\xff")
        result = self.inspect("--paths", "docs/guide.md", "--list")
        self.assertTrue(result["limited"])
        self.assertEqual(result["files"], ["docs/guide.md"])
        self.assertEqual(len(result["unchecked"]), 2)
        self.assertIsNone(result["unreachable_candidates"])
        self.inspect("--paths", "docs", "--entry", "outside.md", code=2)
        self.inspect("--paths", "../docs", code=2)

    def test_protected_paths_never_followed(self):
        self.put("README.md", "[skip](alias/info.md)")
        self.put("vendor/info.md", "").write_bytes(b"\xff")
        (self.root / "alias").symlink_to("vendor")
        self.put("archive/sample.md", "text")
        self.put("docs/.git/config", "")
        self.put("docs/private.md", "").write_bytes(b"\xff")
        self.put(".agents/skills/sample/SKILL.md", "")
        result = self.inspect("--list", "--exclude-name", "vendor")
        self.assertEqual(result["files"], ["README.md"])
        self.assertEqual(len(result["unchecked"]), 1)
        self.inspect("--paths", "alias/info.md", code=2)
        self.inspect("--paths", "archive/sample.md", code=2)
        self.assertIn("archive/sample.md", self.inspect("--include-archive", "--exclude-name",
                                                       "vendor", "--list")["files"])

    def test_git_ignored_paths_and_literal_names(self):
        self.git("init", "-q")
        self.put(".gitignore", "private.md\nignored/\n")
        self.put("README.md", "[safe](docs/%3A%28glob%29.md)")
        self.put("docs/:(glob).md", "OK")
        self.put("private.md", "").write_bytes(b"\xff")
        self.put("ignored/subdir/secret.md", "").write_bytes(b"\xff")
        self.git("add", "--", "README.md")
        index = self.root / ".git/index"
        before = (index.read_bytes(), index.stat().st_mtime_ns)
        result = self.inspect("--list")
        self.assertEqual(result["files"], ["README.md", "docs/:(glob).md"])
        self.assertEqual(before, (index.read_bytes(), index.stat().st_mtime_ns))
        self.inspect("--paths", "ignored/subdir/secret.md", code=2)
        self.inspect(env={**self.env, "GIT_DIR": str(self.root)}, code=2)

    def test_symlink_swap_after_inventory_is_refused(self):
        self.put("docs/content.md", "text")
        scope = Scope(self.root)
        (self.root / "docs").rename(self.root / "other")
        (self.root / "docs").symlink_to("other")
        with self.assertRaises(OSError):
            scope.read(Path("docs/content.md"))

    def test_non_document_not_read(self):
        self.put("data.bin", "").write_bytes(b"\xff")
        self.put("README.md", "[data](data.bin)")
        self.assertEqual(self.inspect()["documents"], 1)

    def test_missing_explicit_entry_and_empty_scope(self):
        self.assertTrue(self.inspect()["unchecked"])
        self.inspect("--entry", "README.md", code=2)
        self.inspect("--paths", "missing.md", code=2)
