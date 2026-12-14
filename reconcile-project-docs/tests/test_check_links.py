from test_inspect_docs import DocumentProject


class TestLinks(DocumentProject):
    def check(self, *args, **kwargs):
        return self.run_tool("check_links.py", *args, **kwargs)

    def test_offline_markdown_paths_and_fragments(self):
        self.put("README.md", """[URL](https://example.invalid/doc)
[中文](a%20b.md#%E6%A0%87%E9%A2%98)
[fragment](<a b.md#标题-1>)
![image](img/(a).png "title")
[left](guide.md?x=1#sample-section)
[right](guide.md#named)
""")
        self.put("a b.md", "## 标题\n## 标题")
        self.put("img/(a).png", "stub")
        self.put("guide.md", '# Sample Section\n<a id="named"></a>')
        result = self.check()
        self.assertEqual(result["external_skipped"], 1)
        self.assertEqual(result["links"], 5)
        self.assertEqual(result["unchecked"], [])

    def test_broken_local_targets_and_anchors(self):
        self.put("README.md", "# Hello\n[a](#hello)\n[b](#missing)\n![img](missing.png)\n[x]: a.md#no")
        self.put("a.md", "# Other")
        self.assertEqual([e["line"] for e in self.check(code=1)["errors"]], [3, 4, 5])

    def test_fences_comments_and_code_do_not_add_targets(self):
        self.put("README.md", "~~~\n# ghost\n[ghost](missing.md)\n~~~\n<!-- [x](fake.md) -->\n"
                              "\x60[link](no.md)\x60\n[heading](#ghost)")
        result = self.check(code=1)
        self.assertEqual(result["links"], 1)
        self.assertEqual(result["errors"][0]["line"], 7)

    def test_escaping_link_and_link_to_symlink(self):
        self.put("docs/a.md", "[x](../../outside.md)\n[b](%2e%2e/%2e%2e/secret)\n[z](../alias.md)")
        (self.root / "alias.md").symlink_to("docs/a.md")
        result = self.check(code=1)
        self.assertEqual(len(result["errors"]), 2)
        self.assertEqual(len(result["unchecked"]), 1)

    def test_subfolder_parent_link_and_named_heading(self):
        self.put("llms.txt", "[question](docs/a.md) → \x60## 名称\x60")
        self.put("docs/a.md", "## 名称\n[up](../llms.txt)")
        self.assertEqual(self.check()["links"], 2)
        self.put("docs/a.md", "## 名称\n## 名称")
        self.assertEqual(self.check(code=1)["errors"][0]["file"], "llms.txt")

    def test_exact_title_not_attributed_to_preceding_link(self):
        self.put("llms.txt", "[one](a.md) → \x60## 开始\x60 [two](b.md) → \x60## 结束\x60")
        self.put("a.md", "## 开始")
        self.put("b.md", "## 结束")
        self.assertEqual(self.check()["links"], 2)

    def test_repeated_title_and_literal_numeric_suffix(self):
        self.put("guide.md", "# x\n# x-1\n# x\n[ok](#x-2)\n[err](#x-3)")
        result = self.check(code=1)
        self.assertEqual([item["line"] for item in result["errors"]], [5])

    def test_archive_names_do_not_unprotect_session_data(self):
        self.put("archived_sessions/records.md", "").write_bytes(b"\xff")
        self.assertEqual(self.check("--include-archive")["documents"], 0)

    def test_badge_both_targets_and_navigation(self):
        self.put("README.md", "[![logo](img/(a).png)](guide.md#intro)\n"
                              "[![build](https://example.invalid/badge)](#gone)\n"
                              "[![alt](gone.svg)](missing.md)")
        self.put("img/(a).png", "placeholder")
        self.put("guide.md", "## Intro")
        result = self.run_tool("inspect_docs.py", code=1)
        self.assertEqual(result["unreachable_candidates"], [])
        self.assertEqual([x["line"] for x in result["errors"]], [2, 3, 3])
        self.assertEqual(result["external_skipped"], 1)

    def test_mixed_badge_text_and_escaped_outer_bracket(self):
        self.put("README.md", r"""\[![a](logo.svg)](ignored.md)
\\[![a](logo.svg)](missing.md)
[![a](logo.svg) now](guide.md#ok)
> ~~~
> [demo](not-checked)
> ~~~
[![a](logo.svg)](guide.md) → `## OK`
""")
        self.put("logo.svg", "logo")
        self.put("guide.md", "## OK")
        result = self.run_tool("inspect_docs.py", code=1)
        self.assertEqual([x["line"] for x in result["errors"]], [2])
        self.assertEqual(result["unreachable_candidates"], [])
