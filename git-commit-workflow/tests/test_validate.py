"""用独立进程验证命令行、退出码及输出内容。"""

import json
import subprocess
import sys
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "validate.py"


class ValidateTests(unittest.TestCase):
    def run_cli(self, *args, data=b""):
        result = subprocess.run([sys.executable, "-IB", str(SCRIPT), *args],
                                input=data, capture_output=True)
        self.assertNotIn(b"private-marker", result.stdout + result.stderr)
        return result

    def check(self, mode, text, valid=True, warning=False):
        if mode == "branch":
            result = self.run_cli(mode, text, "--json")
        else:
            result = self.run_cli(mode, "--stdin", "--json", data=text.encode())
        self.assertEqual(result.returncode, 0 if valid else 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["valid"], valid)
        self.assertEqual(bool(report["errors"]), not valid)
        self.assertEqual(bool(report["warnings"]), warning)

    def test_branch_names(self):
        for name in ["main", "master", "develop", "feat/issue-123-view", "fix/a",
                     "chore/update-v2.1", "hotfix/auth", "release/v1.2.0"]:
            with self.subTest(name=name):
                self.check("branch", name)

    def test_valid_alternative_prefixes(self):
        for prefix in ["feature", "bugfix", "ai", "claude", "copilot", "cursor", "codex"]:
            with self.subTest(prefix=prefix):
                self.check("branch", prefix + "/a", warning=True)

    def test_malformed_branch_or_git_ref(self):
        for name in ["", "develop/", "wip/x", "fix/", "feat/ABC", "feat/私有", "feat/-x",
                     "fix/x.", "fix/a--b", "fix/a-.b", "fix/a.-b", "fix/x..y",
                     "fix/a_b", "fix/a b", "fix/a/b", "fix/private-marker.lock"]:
            with self.subTest(name=name):
                self.check("branch", name, valid=False)

    def test_subject_and_body(self):
        for text in ["fix: preserve UTF-8", "feat(api): add search\r\n\r\nExplanation.\r\n",
                     "docs: describe the café option", "docs(界面): document the 登录 button",
                     "fix!: remove the old endpoint", "feat(api)!: update the payload\n\nRefs: #2",
                     "fix: avoid stale results\n\nThe API caches responses.\n\nCloses #74"]:
            with self.subTest(text=text):
                self.check("message", text)

    def test_breaking_change(self):
        for marker in ["BREAKING CHANGE", "BREAKING-CHANGE"]:
            for body in ["", "Details.\n\n", "Details.\n\nRefs: #3\ncontinued\n"]:
                with self.subTest(marker=marker, body=body):
                    self.check("message", f"feat: replace API\n\n{body}{marker}: drop v1\nUse v2.")

    def test_style_warnings_do_not_block_valid_commits(self):
        for text in ["build-tools: update custom tool", "FIX: guard empty input",
                     "docs: update README.", "docs: " + "x" * 67]:
            with self.subTest(text=text):
                self.check("message", text, warning=True)

    def test_invalid_structure(self):
        for text in ["", "\nfix: blank", "private-marker", "feat(): blank", "fix( ): blank",
                     "fix: ", "fix:missing space", "fix: body\v\vnot a blank line", "fix!(): test", "feat!!: invalid",
                     "fix: body\nno blank line", "docs: x\0",
                     "feat: x\n\nbreaking change: drop v1", "feat: x\n\nBREAKING CHANGE: ",
                     "feat: x\n\nBREAKING-CHANGE:oops", "feat: x\n\nBody\nBREAKING CHANGE: drop v1"]:
            with self.subTest(text=text):
                self.check("message", text, valid=False)

    def test_cli_input_and_plain_output(self):
        result = self.run_cli("message", "--stdin", data=b"fix: private-marker")
        self.assertEqual(result.returncode, 0)
        self.assertTrue(result.stdout)
        self.assertEqual(self.run_cli("message").returncode, 2)
        invalid = self.run_cli("message", "--stdin", data=b"private-marker\xff")
        self.assertEqual(invalid.returncode, 2)
        self.assertNotIn(b"Traceback", invalid.stderr)


if __name__ == "__main__":
    unittest.main()
