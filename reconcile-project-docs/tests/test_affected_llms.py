from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_git_check import Repo


class Mapping(Repo):
    def maps(self, *args, **kwargs):
        return self.check(*args, tool="affected_llms", **kwargs)

    def test_both_layers_and_since(self):
        self.file("llms.txt")
        for sub in ("docs", "tests", "web"):
            self.file(sub + "/llms.txt")
        self.git("add", ".")
        self.git("commit", "-qm", "docs: maps")
        self.file("docs/new file")
        self.git("add", "docs")
        self.file("web/llms.txt", "changed")
        self.file("tests/新\n文档")
        self.assertEqual(self.maps("--git", "staged")["primary"], ["docs/llms.txt"])
        for mode in ("working", "since:HEAD"):
            result = self.maps("--git", mode)
            self.assertEqual(result["primary"], ["docs/llms.txt", "tests/llms.txt", "web/llms.txt"])
            self.assertEqual(result["parents"], ["llms.txt"])

    def test_non_git_explicit_paths(self):
        plain = self.base / "plain"
        plain.mkdir()
        self.maps("--paths", "gone", repo=plain, expected=1)
        (plain / "llms.txt").touch()
        self.assertEqual(self.maps("--paths", "a/b/gone", repo=plain)["primary"], ["llms.txt"])

    def test_ignored_and_agents(self):
        self.file("llms.txt")
        self.file(".gitignore", "hidden/\n")
        self.file("hidden/llms.txt")
        self.assertEqual(self.maps("--paths", "hidden/other")["primary"], [])
        self.assertEqual(self.maps("--paths", ".agents/skills/demo/SKILL.md")["primary"], ["llms.txt"])

    def test_ignore_individual_file_in_visible_directory(self):
        self.file("llms.txt")
        self.file("module/llms.txt")
        self.file(".gitignore", "*.private\n")
        self.file("module/no.private")
        result = self.maps("--paths", "module/no.private")
        self.assertEqual(result["primary"], [])
        self.assertEqual(result["excluded"], ["module/no.private"])
        self.assertEqual(self.maps("--paths", "module/no.private", "module/ok")["primary"],
                         ["module/llms.txt"])

    def test_subdirectory_cannot_bypass_ignore_rules(self):
        self.file("llms.txt")
        self.file(".gitignore", "private/\n")
        self.file("private/llms.txt")
        self.maps("--paths", "doc.md", repo=self.root / "private", expected=2)

    def test_sibling_and_external_link(self):
        self.file("llms.txt")
        self.file("a/b/llms.txt")
        self.assertEqual(self.maps("--paths", "a/b")["primary"], ["a/b/llms.txt"])
        (self.root / "outside").symlink_to(self.base)
        self.maps("--paths", "../x", expected=2)
        self.maps("--paths", "outside/map", expected=2)

    def test_skip_discovered_symlinks_without_losing_other_candidates(self):
        self.file("llms.txt")
        self.file("docs/llms.txt")
        (self.root / "CLAUDE.md").symlink_to(self.base / "private")
        self.git("add", "CLAUDE.md")
        (self.root / "new").symlink_to("docs", target_is_directory=True)
        result = self.maps("--git", "working")
        self.assertEqual(result["excluded"], ["CLAUDE.md", "new"])
        self.assertIn("docs/llms.txt", result["primary"])
        self.maps("--paths", "CLAUDE.md", expected=2)

    def test_mapped_skills_obey_project_ignores(self):
        self.file("llms.txt")
        self.file(".gitignore", ".agents/skills/local/\n")
        ignored = ".agents/skills/local/SKILL.md"
        self.file(ignored)
        self.assertEqual(self.maps("--paths", ignored)["primary"], [])
        self.assertEqual(self.maps("--paths", ignored, ".agents/skills/public/SKILL.md")["primary"],
                         ["llms.txt"])

    def test_git_skip_symlinks_inside_mapped_skill_directory(self):
        self.file("llms.txt")
        self.git("add", "llms.txt")
        self.git("commit", "-qm", "docs: map")
        link = self.root / ".agents/skills/latest"
        link.parent.mkdir(parents=True)
        link.symlink_to(self.base)
        result = self.maps("--git", "working")
        self.assertEqual(result["excluded"], [".agents/skills/latest"])
        self.assertEqual(result["primary"], [])
