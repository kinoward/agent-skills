"""Exercise task structure and the read-only CLI in a synthetic project."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1]
SCRIPT = SKILL / "scripts" / "validate_todo.py"
sys.path.insert(0, str(SCRIPT.parent))
from validate_todo import DEFAULT, validate

VALID = """# TODO

## Next

- [ ] Fix issue due:2028-02-29

## Backlog

- [ ] Check logs #ops

## Blocked

- [ ] Await design review +widget

## Done ✓

- [x] Ship docs @team
"""


class TaskFormatTests(unittest.TestCase):
    def check(self, content):
        return validate(content, "TODO", DEFAULT)

    def test_template(self):
        template = (SKILL / "assets" / "todo-template.md").read_text(encoding="utf-8")
        self.assertEqual(self.check(template)["tasks"], 0)
        self.assertEqual(self.check(template)["status"], "ok")

    def test_checkbox_counts(self):
        result = self.check(VALID.replace("[x]", "[X]"))
        self.assertEqual(result, {"status": "ok", "tasks": 4, "done": 1, "errors": []})

    def test_heading_order_and_uniqueness(self):
        reordered = "# TODO\n## Next\n## Blocked\n## Backlog\n## Done ✓\n"
        for bad in ["", VALID[1:], VALID.replace("## Backlog", "## Next"), VALID + "## Next\n", reordered]:
            with self.subTest(bad=bad):
                self.assertEqual(self.check(bad)["status"], "invalid")

    def test_bad_markers(self):
        for marker in ["- [x] Fix", "- [v] Fix", "- [xx] Fix", "- [] Fix", "- [ ]Fix", "* [ ] Fix", "- [ ] "]:
            with self.subTest(marker=marker):
                text = VALID.replace("- [ ] Fix issue due:2028-02-29", marker)
                self.assertEqual(self.check(text)["errors"][0]["line"], 5)
        self.assertEqual(self.check(VALID.replace("- [x]", "- [ ]"))["status"], "invalid")

    def test_tasks_outside_sections(self):
        invalid = VALID.replace("## Next", "- [ ] Outside\n## Next")
        self.assertEqual(self.check(invalid)["status"], "invalid")

    def test_dates_and_redaction(self):
        for value in ["", "2025-02-29", "1999-02-01", "2027-2-2", "2024-02-29 due:2025-01-01", "SECRET_TEST"]:
            with self.subTest(value=value):
                result = self.check(VALID.replace("2028-02-29", value))
                self.assertEqual(result["status"], "invalid")
                self.assertNotIn("SECRET_TEST", str(result))

    def test_duplicate_task_reported_without_text(self):
        result = self.check(VALID + "    - [x] Check logs #ops\n")
        self.assertEqual(result["status"], "invalid")
        self.assertNotIn("Check logs", str(result))

    def test_code_examples_and_comments_excluded(self):
        content = VALID + "\n~~~md\n## Next\n- [ ] Example\n~~~\n<!--\n- [ ] Hidden\n-->\n"
        self.assertEqual(self.check(content), self.check(VALID))


class TaskCliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(HOME=str(self.root), GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.todo = self.root / "TODO.md"

    def run_cli(self, code, *args):
        child = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), "--repo", str(self.root),
                                "--json", *args], env=self.env, capture_output=True, text=True)
        self.assertEqual(child.returncode, code, child.stderr + child.stdout)
        return json.loads(child.stdout)

    def test_autodetection_and_ambiguity(self):
        self.run_cli(2)
        (self.root / "TODOS.md").write_text(VALID, encoding="utf-8")
        self.assertEqual(self.run_cli(0)["file"], "TODOS.md")
        self.todo.write_text(VALID, encoding="utf-8")
        self.run_cli(2)
        self.assertEqual(self.run_cli(0, "TODO.md")["status"], "ok")

    def test_custom_project(self):
        path = self.root / "待办 事项.md"
        path.write_text("# Work\n## Future Work\n- [ ] Review\n## Completed\n- [x] Write\n", encoding="utf-8")
        self.run_cli(1, path.name)
        before = path.stat().st_mtime_ns
        result = self.run_cli(0, path.name, "--title", "Work", "--sections", "Future Work", "Completed")
        self.assertEqual((result["tasks"], result["done"]), (2, 1))
        self.assertEqual(path.stat().st_mtime_ns, before)

    def test_unreadable_or_out_of_scope(self):
        self.todo.symlink_to(self.root / "data.md")
        (self.root / "data.md").write_text(VALID, encoding="utf-8")
        (self.root / "dir.md").mkdir()
        (self.root / "bad.md").write_bytes(b"\xff")
        os.mkfifo(self.root / "pipe.md")
        for path in ["../other.md", "TODO.md", "dir.md", "bad.md", "pipe.md", ".git/file.md", "/tmp/file.md"]:
            with self.subTest(path=path):
                self.assertEqual(self.run_cli(2, path)["status"], "error")

    def test_git_ignored_todo(self):
        subprocess.run(["git", "-C", str(self.root), "init", "-q", "--template="], check=True, env=self.env)
        self.todo.write_text(VALID, encoding="utf-8")
        self.run_cli(0, "TODO.md")
        (self.root / ".gitignore").write_text("TODO.md\n", encoding="utf-8")
        self.run_cli(2, "TODO.md")
        self.assertFalse((self.root / ".git/index").exists())


if __name__ == "__main__":
    unittest.main()
