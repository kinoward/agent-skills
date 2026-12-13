"""只在隔离的临时 Git 仓库中验证暂存扫描。"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "sensitive_files.py"


class SensitiveFilesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(HOME=temp.name, XDG_CONFIG_HOME=temp.name,
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.git("init", "-q", "--template=")
        self.git("config", "core.hooksPath", str(self.base / "no-hooks"))
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "test@example.invalid")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env)

    def stage(self, name, contents):
        target = self.repo / name
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(contents)
        self.git("add", "--", name)
        return target

    def scan(self, code=0, repo=None):
        result = subprocess.run(
            [sys.executable, "-IB", str(SCRIPT), "--repo", str(repo or self.repo),
             "--staged", "--json"], env=self.env, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        self.assertEqual(result.stderr, b"")
        return json.loads(result.stdout)

    def test_only_index_no_worktree_or_external_diff(self):
        self.git("config", "diff.external", "nonexistent-test-command")
        target = self.stage("普通 file\t1.txt", b"clean\n")
        target.write_bytes(b"password" + b"='not-for-index'\n")
        self.assertEqual(self.scan()["status"], "ok")
        self.git("add", ".")
        target.write_bytes(b"other change\n")
        index = self.repo / ".git/index"
        before = index.read_bytes()
        report = self.scan(1)
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["findings"][0]["path"], target.name)
        self.assertNotIn("not-for-index", str(report))
        self.assertEqual(index.read_bytes(), before)
        self.assertEqual(target.read_bytes(), b"other change\n")

    def test_short_unquoted_value(self):
        self.stage("settings.ini", b"password" + b"=abc123\n")
        report = self.scan(1)
        self.assertEqual(report["status"], "blocked")
        self.assertNotIn("abc123", str(report))

    def test_empty_values_and_direct_environment_references(self):
        self.stage("config.js", b"const token = process.env.TOKEN;\n"
                   b"const apiKey = process.env['KEY'];\nlet password = undefined;\n")
        self.stage("config.py", b"token = None\npassword = os.environ['PASSWORD']\n"
                   b"secret = os.getenv('SECRET')\napi_key = os.environ.get('KEY')\n")
        self.stage("settings.json", b'{"token": null, "password": ""}')
        self.stage(".env.example", b"TOKEN=\nSECRET=" + b"${SECRET}\nAPI_KEY=$KEY\n")
        report = self.scan()
        self.assertEqual(report["scanned"], 4)
        self.assertEqual(report["findings"], [])

    def test_adjacent_punctuation_is_part_of_the_value(self):
        self.stage("config.py", b"token = None  # no token\n")
        self.stage("config.js", b"const token = process.env.TOKEN // external\n")
        self.assertEqual(self.scan()["status"], "ok")
        for i, value in enumerate([b"#fixture", b"null#fixture", b"undefined//fixture", b"=fixture"]):
            self.stage(f"var{i}.sh", b"export PASSWORD=" + value)
        report = self.scan(1)
        self.assertEqual({r["path"] for r in report["findings"] if r["severity"] == "block"},
                         {f"var{i}.sh" for i in range(4)})
        self.assertNotIn("fixture", str(report))

    def test_multiline_values_and_camel_case_defaults_are_blocked(self):
        samples = {
            "config.json": b'{\r\n  "accessToken"' + b':\r\n    "fixture-value"\r\n}',
            "split.json": b'{\n  "password"\n  : "fixture-value"\n}',
            "config.js": b'\nconst clientSecret' + b' =\n  process.env.KEY ??\n  "fixture-value";',
            "index.ts": b'\nconst refreshToken' + b' = process.env["KEY"]\n  || "fixture-value";',
            "wrapped.js": b'\nconst token' + b' = (\n  process.env.TOKEN ||\n  "fixture-value"\n);',
            "settings.py": b'\napi_key' + b' = os.getenv(\n    "KEY",\n    "fixture-value"\n)',
        }
        for name, content in samples.items():
            self.stage(name, content)
        report = self.scan(1)
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["findings"], [
            {"path": name, "line": 2, "severity": "block", "reason": "possible-credential"}
            for name in sorted(samples)
        ])
        self.assertNotIn("fixture-value", str(report))

    def test_multiline_literals_with_padding_and_inline_comments(self):
        examples = {
            "config.yaml": b"DBPassword" + b":\n  abcdefg12345==\n",
            "auth.go": b"APISecret" + b' := "fixture-value"\n',
            "app.js": b"const clientSecret" + b' = process.env.KEY // fallback\n ?? "fixture-value";',
        }
        for path, value in examples.items():
            self.stage(path, value)
        report = self.scan(1)
        self.assertEqual({r["path"] for r in report["findings"] if r["severity"] == "block"},
                         set(examples))
        self.assertNotIn("fixture-value", str(report))

    def test_yaml_comment_continuation_and_empty_mapping_value(self):
        self.stage("config.yaml", b"password: # intentionally empty\nname: ordinary\n")
        self.stage("empty.yml", b"token:\n  # no value\n'next': normal\n")
        self.assertEqual([], self.scan()["findings"])
        self.stage("config.yaml", b'password: # notes\r\n  # continued\r\n  "fixture-value"\r\n')
        report = self.scan(1)
        self.assertEqual(report["findings"], [
            {"path": "config.yaml", "line": 1, "severity": "block", "reason": "possible-credential"}
        ])
        self.assertNotIn("fixture-value", str(report))

    def test_multiline_references_and_comparisons_are_clean(self):
        self.stage("config.js", b"const accessToken =\n  process.env.TOKEN;\n"
                   b"if (token===value || clientSecret==value) return;\n")
        self.stage("config.py", b"if token==other:\n    pass\n")
        self.stage("settings.json", b'{"clientSecret":\n  null, "accessToken":\n  ""}')
        self.stage(".env.example", b"TOKEN=\nOTHER=ok\nPASSWORD=\n")
        self.assertEqual(self.scan()["findings"], [])

    def test_dynamic_values_need_review_but_configuration_and_quotes_are_literals(self):
        self.stage("main.py", b"token" + b"=digest\n")
        self.stage("main.js", b"const clientSecret" + b" =\n  readSecret();\n")
        self.stage("config.ts", b"const token" + b" = process.env.TOKEN\n  ?? getToken();\n")
        report = self.scan(1)
        self.assertEqual(report["status"], "review")
        self.assertEqual(report["findings"], [
            {"path": name, "line": 1, "severity": "review", "reason": "credential-expression"}
            for name in ("config.ts", "main.js", "main.py")
        ])
        self.stage("settings.ini", b"token" + b"=digest\n")
        self.stage("quoted.py", b"clientSecret" + b"='digest'\n")
        report = self.scan(1)
        self.assertEqual({r["path"] for r in report["findings"] if r["severity"] == "block"},
                         {"settings.ini", "quoted.py"})
        self.assertNotIn("digest", str(report))

    def test_quoted_literals_and_hardcoded_defaults_stay_blocked(self):
        shell_default = b"${TOKEN" + b":-fixture-value}"
        samples = [
            b'"None"', b'"null"', b'"process.env.TOKEN"', b"'undefined'",
            b'os.getenv("KEY", "fixture-value")', b'process.env.TOKEN ?? "fixture-value"',
            b'process.env.TOKEN || "fixture-value"', b'"' + shell_default + b'"',
            b'process.env["KEY"] ?? "fixture-value"', b'os.getenv("KEY") or "fixture-value"',
            shell_default, b'"example-fixture-value"',
        ]
        for number, sample in enumerate(samples):
            self.stage(f"{number}.txt", b"token = " + sample)
        report = self.scan(1)
        self.assertEqual(report["status"], "blocked")
        self.assertEqual({r["path"] for r in report["findings"] if r["severity"] == "block"},
                         {f"{n}.txt" for n in range(len(samples))})
        self.assertNotIn("fixture-value", str(report))

    def test_expressions_need_review_without_hiding_a_later_literal(self):
        data = b"if token == other:\n    token = read_value()\n"
        self.stage("config.py", data)
        report = self.scan(1)
        self.assertEqual(report["status"], "review")
        self.assertEqual(report["findings"], [
            {"path": "config.py", "line": 2, "reason": "credential-expression", "severity": "review"}
        ])
        self.stage("config.py", data + b"token = config.token; password" + b" = 'fixture-value'\n")
        report = self.scan(1)
        self.assertEqual(report["status"], "blocked")
        self.assertIn({"path": "config.py", "line": 3, "reason": "possible-credential",
                       "severity": "block"}, report["findings"])
        self.assertNotIn("fixture-value", str(report))

    def test_template_values_redaction_and_multiple_hits(self):
        self.stage(".env.example", b"API_KEY=your-key-here\nTOKEN=\nSECRET=$" + b"{SECRET}\n")
        self.assertEqual(self.scan()["findings"], [])
        fake = b"ghp_" + b"A" * 36
        field = "password"
        self.stage(".env.example", json.dumps({field: "only-test-value"}).encode() + b"\n" +
                   b"-----BEGIN " + b"OPENSSH PRIVATE KEY-----\n" + fake)
        report = self.scan(1)
        self.assertEqual([(i["reason"], i["line"]) for i in report["findings"]],
                         [("possible-credential", 1), ("private-key", 2), ("token-pattern", 3)])
        self.assertNotIn("only-test-value", str(report))
        self.assertNotIn(fake.decode(), str(report))

    def test_skips_and_previously_tracked_files(self):
        target = self.stage("dist/build.log", b"first\n")
        self.git("commit", "-qm", "fixture")
        self.assertEqual(self.scan()["checked"], 0)
        self.stage("dist/build.log", b"second\n")
        self.stage(".env", b"PORT=3000\n")
        self.stage("a.bin", b"abc\0def")
        self.stage("big.dat", b"t" * (1024 * 1024 + 1))
        head = self.git("rev-parse", "HEAD").decode().strip()
        self.git("update-index", "--add", "--cacheinfo", f"160000,{head},sub")
        (self.repo / "link").symlink_to(target)
        self.git("add", "link")
        report = self.scan(1)
        self.assertEqual(report["status"], "review")
        self.assertEqual(report["scanned"], 2)
        self.assertEqual({r["reason"] for r in report["skipped"]},
                         {"binary", "large-file", "gitlink", "symlink"})
        self.assertIn("possible-artifact", str(report))
        self.assertIn("environment-file", str(report))

    def test_deleted_path_and_multiple_batches(self):
        self.stage(".env", b"PORT=3000\n")
        self.git("commit", "-qm", "fixture")
        self.git("rm", "-q", ".env")
        for i in range(35):
            (self.repo / f"file {i}").write_bytes(str(i).encode())
        self.git("add", ".")
        report = self.scan()
        self.assertEqual(report["scanned"], 35)
        self.assertEqual(report["skipped"], [{"path": ".env", "reason": "deleted"}])

    def test_git_failure_is_not_a_clean_scan(self):
        report = self.scan(2, self.base / "absent")
        self.assertEqual(report["status"], "error")
        self.assertNotEqual(report["git_exit"], 0)

    def test_conflict_blocks_and_missing_objects_fail(self):
        self.stage("fixture", b"test")
        oid = self.git("rev-parse", ":fixture").strip()
        subprocess.run(
            ["git", "update-index", "--index-info"], cwd=self.repo, env=self.env,
            input=b"100644 " + oid + b" 2\tunresolved\n", check=True,
        )
        report = self.scan(1)
        self.assertEqual(report["status"], "blocked")
        self.assertIn({"path": "unresolved", "reason": "unmerged"}, report["skipped"])
        self.git("update-index", "--add", "--cacheinfo", "100644," + "1" * len(oid) + ",missing")
        self.assertEqual(self.scan(2)["status"], "error")


if __name__ == "__main__":
    unittest.main()
