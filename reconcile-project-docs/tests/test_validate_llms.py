from test_inspect_docs import DocumentProject


def template(target="README.md"):
    return f"""# Project

> Read this for the entry point.

## Key Files

- [guide]({target})

## Boundaries

## Validation

## Related
"""


class TestLlms(DocumentProject):
    def setUp(self):
        super().setUp()
        self.put("llms.txt", template())
        self.put("README.md", "# Hello")

    def check(self, *args, **kwargs):
        return self.run_tool("validate_llms.py", *args, **kwargs)

    def test_modules_root_and_all_coverage(self):
        self.put("app/src/x.py", "")
        self.assertEqual(self.check()["expected"], 1)
        self.check("--module", "app", code=1)
        self.put("app/llms.txt", template("../README.md"))
        self.assertEqual(self.check("--module", "app")["expected"], 2)
        self.check("--coverage", "root", code=1)
        result = self.check("--coverage", "all", code=1)
        self.assertEqual(result["errors"][0]["file"], "app/src/llms.txt")
        self.check("--coverage", "all", "--exclude-name", "src")

    def test_missing_root(self):
        (self.root / "llms.txt").unlink()
        self.check(code=1)

    def test_partial_map_does_not_read_beyond_scope(self):
        self.put("api/llms.txt", template("../README.md#hello"))
        self.put("README.md", "").write_bytes(b"\xff")
        result = self.check("--paths", "api", "--module", "api")
        self.assertEqual(result["expected"], 1)
        self.assertEqual(len(result["unchecked"]), 1)
        self.check("--paths", "api", "--module", "../outside", code=2)

    def test_project_headings_do_not_force_standard_keys(self):
        self.put("llms.txt", "# 入口\n\n> 指南\n\n## 指南位置\n\n[入口](README.md#hello)")
        self.check(code=1)
        self.check("--section", "指南位置")

    def test_bad_heading_or_map_target(self):
        self.put("llms.txt", template("README.md#missing").replace("## Related", "## Related files"))
        result = self.check(code=1)
        self.assertEqual(len(result["errors"]), 2)
        self.assertFalse(result["unchecked"])

    def test_explicit_directory_policy_excludes_build_outputs(self):
        self.put("node_modules/invalid.md", "").write_bytes(b"\xff")
        self.put("build/llms.txt", "")
        self.assertEqual(self.check("--coverage", "all")["documents"], 1)

    def test_agents_coverage_only_on_explicit_request(self):
        self.put(".agents/test.md", "")
        self.check("--coverage", "all")
        result = self.check("--coverage", "all", "--include-agents", code=1)
        self.assertEqual(result["errors"][0]["file"], ".agents/llms.txt")

    def test_windows_newlines(self):
        (self.root / "llms.txt").write_bytes(template().replace("\n", "\r\n").encode())
        self.assertEqual(self.check()["status"], "ok")
