"""Tests for validate_release_version.py with temporary git repositories."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
VALIDATOR = SCRIPTS / "validate_release_version.py"
sys.path.insert(0, str(SCRIPTS))
from validate_release_version import expected_latest_version


def _test_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               GIT_TERMINAL_PROMPT="0", GIT_TEMPLATE_DIR="")
    return env

PACKAGE_NAME = "sample-package"


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "core.hooksPath=" + os.devnull, "-C", str(repo), *args],
        env=_test_env(),
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def _write_package_json(
    path: Path,
    version: str,
    *,
    workspaces: list[str] | None = None,
    workspace_object: list[str] | None = None,
) -> None:
    data: dict[str, object] = {"name": PACKAGE_NAME, "version": version}
    if workspaces is not None:
        data["workspaces"] = workspaces
    if workspace_object is not None:
        data["workspaces"] = {"packages": workspace_object}

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data) + "\n", encoding="utf-8")


def _write_package_version_only(path: Path, version: str) -> None:
    if path.exists():
        try:
            data: dict = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {"name": PACKAGE_NAME}
    else:
        data = {"name": PACKAGE_NAME}

    data["version"] = version
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data) + "\n", encoding="utf-8")


def _init_repo(
    base_version: str,
    tmpdir: Path,
    *,
    include_readme: bool = True,
    readme_text: str | None = None,
    create_root_package: bool = True,
    root_workspaces: list[str] | None = None,
    root_workspace_object: list[str] | None = None,
    pnpm_workspace_globs: list[str] | None = None,
    workspace_package_dirs: list[str] | None = None,
) -> list[Path]:
    _git(tmpdir, "init", "-b", "main")
    _git(tmpdir, "config", "user.name", "Release Validator Test")
    _git(tmpdir, "config", "user.email", "validator@test.local")

    (tmpdir / "VERSION").write_text(f"v{base_version}\n", encoding="utf-8")
    if include_readme:
        (tmpdir / "README.md").write_text(
            readme_text or f"# repo\n\nVersion: v{base_version}\n",
            encoding="utf-8",
        )

    package_paths: list[Path] = []
    if create_root_package:
        root_package = tmpdir / "package.json"
        _write_package_json(
            root_package,
            base_version,
            workspaces=root_workspaces,
            workspace_object=root_workspace_object,
        )
        package_paths.append(root_package)

    workspace_package_dirs = workspace_package_dirs or []
    for directory in workspace_package_dirs:
        package_json = tmpdir / directory / "package.json"
        _write_package_json(package_json, base_version)
        package_paths.append(package_json)

    if pnpm_workspace_globs:
        (tmpdir / "pnpm-workspace.yaml").write_text(
            "packages:\n"
            + "\n".join(f"  - {entry}" for entry in pnpm_workspace_globs)
            + "\n",
            encoding="utf-8",
        )

    (tmpdir / "CHANGELOG.md").write_text(
        f"# Changelog\n\n## [v{base_version}] - 2026-01-01\n",
        encoding="utf-8",
    )
    (tmpdir / "work.txt").write_text("base\n", encoding="utf-8")

    _git(tmpdir, "add", ".")
    _git(tmpdir, "commit", "-m", f"chore(release): publish v{base_version}")
    _git(tmpdir, "tag", f"v{base_version}")

    return package_paths


def _add_commit(tmpdir: Path, subject: str, body: str | None = None) -> None:
    work = tmpdir / "work.txt"
    work.write_text(work.read_text(encoding="utf-8") + f"{subject}\n", encoding="utf-8")
    _git(tmpdir, "add", "work.txt")
    if body:
        _git(tmpdir, "commit", "-m", subject, "-m", body)
    else:
        _git(tmpdir, "commit", "-m", subject)


def _write_release_files(
    tmpdir: Path,
    version: str,
    changelog_body: str = "",
    package_paths: list[Path] | None = None,
    *,
    include_readme: bool = True,
    readme_text: str | None = None,
) -> None:
    package_paths = package_paths or [
        p for p in sorted(tmpdir.rglob("package.json")) if ".git" not in p.parts
    ]

    (tmpdir / "VERSION").write_text(f"v{version}\n", encoding="utf-8")
    if include_readme:
        (tmpdir / "README.md").write_text(
            readme_text or f"# repo\n\nVersion: v{version}\n",
            encoding="utf-8",
        )

    for package_path in package_paths:
        _write_package_version_only(package_path, version)

    (tmpdir / "CHANGELOG.md").write_text(
        f"# Changelog\n\n## [v{version}] - 2026-01-02\n"
        f"{changelog_body}\n"
        "\n## [v0.2.3] - 2026-01-01\n",
        encoding="utf-8",
    )


def _commit_release_files(
    tmpdir: Path,
    version: str,
    subject: str,
    changelog_body: str = "",
    package_paths: list[Path] | None = None,
) -> None:
    if package_paths is None:
        package_paths = [
            p
            for p in sorted(tmpdir.rglob("package.json"))
            if p.suffix == ".json" and ".git" not in p.parts
        ]

    _write_release_files(tmpdir, version, changelog_body, package_paths)
    _git(tmpdir, "add", "VERSION", "CHANGELOG.md")
    if (tmpdir / "README.md").exists():
        _git(tmpdir, "add", "README.md")
    for package_path in package_paths:
        _git(tmpdir, "add", str(package_path.relative_to(tmpdir)))
    _git(tmpdir, "commit", "-m", subject)


def _run_validator(tmpdir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-IB", str(VALIDATOR), "--repo", str(tmpdir), *args],
        env=_test_env(),
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


class ValidateReleaseVersionTests(unittest.TestCase):
    def test_non_trigger_commits_do_not_bump(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo("0.2.3", repo)

            _add_commit(repo, "docs(readme): update documentation")
            _add_commit(repo, "chore(repo): maintenance task")

            version, base_version, has_release_trigger = expected_latest_version(repo)
            self.assertEqual(version, "v0.2.3")
            self.assertEqual(base_version, "v0.2.3")
            self.assertFalse(has_release_trigger)

    def test_non_trigger_commit_types_do_not_bump(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo("0.2.3", repo)

            for subject in (
                "docs(readme): update documentation",
                "chore(repo): maintenance task",
                "refactor(core): simplify helper",
                "test(core): add coverage",
                "build(repo): tune build config",
                "ci(repo): update workflow",
                "style(ui): format controls",
            ):
                _add_commit(repo, subject)

            version, base_version, has_release_trigger = expected_latest_version(repo)
            self.assertEqual(version, "v0.2.3")
            self.assertEqual(base_version, "v0.2.3")
            self.assertFalse(has_release_trigger)

    def test_release_bookkeeping_commits_are_excluded(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            package_paths = _init_repo("0.2.3", repo)
            _commit_release_files(repo, "0.2.4", "chore(release): publish v0.2.4", package_paths=package_paths)

            version, base_version, has_release_trigger = expected_latest_version(repo)
            self.assertEqual(version, "v0.2.3")
            self.assertEqual(base_version, "v0.2.3")
            self.assertFalse(has_release_trigger)

    def test_release_bookkeeping_changelog_entry_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            package_paths = _init_repo("0.2.3", repo)
            _add_commit(repo, "fix(core): patch small bug")
            fix_hash = _git(repo, "rev-parse", "--short", "HEAD")
            _commit_release_files(
                repo,
                "0.2.4",
                "chore(release): update v0.2.4",
                "",
                package_paths=package_paths,
            )
            release_hash = _git(repo, "rev-parse", "--short", "HEAD")
            _write_release_files(
                repo,
                "0.2.4",
                "\n### Fixed\n\n"
                f"- `{fix_hash}` `fix(core)`: Patched a small bug.\n"
                f"- `{release_hash}` `chore(release)`: Published release.",
                package_paths=package_paths,
            )

            result = _run_validator(repo)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("release bookkeeping commit", result.stdout)

    def test_fix_mentioning_release_metadata_still_bumps(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo("0.2.3", repo)
            _add_commit(
                repo,
                "fix(api): repair metadata endpoint",
                "This fixes release metadata shown to users.",
            )

            version, base_version, has_release_trigger = expected_latest_version(repo)
            self.assertEqual(version, "v0.2.4")
            self.assertEqual(base_version, "v0.2.3")
            self.assertTrue(has_release_trigger)

    def test_fix_changelog_entry_can_mention_release_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            package_paths = _init_repo("0.2.3", repo)
            _add_commit(
                repo,
                "fix(api): repair release metadata endpoint",
                "This fixes release metadata shown to users.",
            )
            fix_hash = _git(repo, "rev-parse", "--short", "HEAD")
            _write_release_files(
                repo,
                "0.2.4",
                "\n### Fixed\n\n"
                f"- `{fix_hash}` `fix(api)`: Repaired release metadata endpoint.",
                package_paths=package_paths,
            )

            result = _run_validator(repo)
            self.assertEqual(result.returncode, 0, result.stdout)

    def test_release_must_preserve_previous_changelog_history(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            package_paths = _init_repo("0.2.3", repo)
            _add_commit(repo, "fix(core): patch small bug")
            fix_hash = _git(repo, "rev-parse", "--short", "HEAD")
            _write_release_files(
                repo,
                "0.2.4",
                "\n### Fixed\n\n"
                f"- `{fix_hash}` `fix(core)`: Patched a small bug.",
                package_paths=package_paths,
            )
            (repo / "CHANGELOG.md").write_text(
                "# Changelog\n\n"
                "## [v0.2.4] - 2026-01-02\n\n"
                "### Fixed\n\n"
                f"- `{fix_hash}` `fix(core)`: Patched a small bug.\n",
                encoding="utf-8",
            )

            result = _run_validator(repo)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("must preserve previous release history", result.stdout)

    def test_one_fix(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo("0.2.3", repo)
            _add_commit(repo, "fix(core): patch small bug")

            version, base_version, has_release_trigger = expected_latest_version(repo)
            self.assertEqual(version, "v0.2.4")
            self.assertEqual(base_version, "v0.2.3")
            self.assertTrue(has_release_trigger)

    def test_one_perf(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo("0.2.3", repo)
            _add_commit(repo, "perf(core): reduce latency")

            version, base_version, has_release_trigger = expected_latest_version(repo)
            self.assertEqual(version, "v0.2.4")
            self.assertEqual(base_version, "v0.2.3")
            self.assertTrue(has_release_trigger)

    def test_three_fixes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo("0.2.3", repo)
            _add_commit(repo, "fix(core): patch one")
            _add_commit(repo, "fix(ui): patch two")
            _add_commit(repo, "fix(web): patch three")

            version, base_version, has_release_trigger = expected_latest_version(repo)
            self.assertEqual(version, "v0.2.6")
            self.assertEqual(base_version, "v0.2.3")
            self.assertTrue(has_release_trigger)

    def test_feat_resets_patch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo("0.2.3", repo)
            _add_commit(repo, "feat(web): add new feature")

            version, base_version, has_release_trigger = expected_latest_version(repo)
            self.assertEqual(version, "v0.3.0")
            self.assertEqual(base_version, "v0.2.3")
            self.assertTrue(has_release_trigger)

    def test_fix_feat_fix_sequence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo("0.2.3", repo)
            _add_commit(repo, "fix(core): patch issue")
            _add_commit(repo, "feat(web): add feature")
            _add_commit(repo, "fix(core): patch after release feature")

            version, base_version, has_release_trigger = expected_latest_version(repo)
            self.assertEqual(version, "v0.3.1")
            self.assertEqual(base_version, "v0.2.3")
            self.assertTrue(has_release_trigger)

    def test_breaking_commit_requires_expected_version(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo("0.2.3", repo)
            _add_commit(
                repo,
                "feat(api)!: change payload format",
                "BREAKING CHANGE: payload schema changed",
            )

            with self.assertRaisesRegex(
                ValueError,
                "found a breaking change commit but no --expected-version",
            ):
                expected_latest_version(repo)

    def test_breaking_hyphen_footer_requires_expected_version(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo("0.2.3", repo)
            _add_commit(
                repo,
                "fix(api): change payload format",
                "BREAKING-CHANGE: payload schema changed",
            )

            with self.assertRaisesRegex(
                ValueError,
                "found a breaking change commit but no --expected-version",
            ):
                expected_latest_version(repo)

    def test_invalid_expected_version_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo("0.2.3", repo)
            _add_commit(
                repo,
                "feat(api)!: change payload format",
                "BREAKING CHANGE: payload schema changed",
            )

            result = _run_validator(repo, "--expected-version", "bad-version")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("invalid --expected-version", result.stdout)

    def test_docs_only_bump_is_rejected_by_cli(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo("0.2.3", repo)
            _add_commit(repo, "docs(readme): update documentation")
            _write_release_files(repo, "0.2.4")

            result = _run_validator(repo)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("No release-triggering commits", result.stdout)

    def test_breaking_run_with_expected_version(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo("0.2.3", repo)
            _add_commit(
                repo,
                "feat(api)!: change payload format",
                "BREAKING CHANGE: payload schema changed",
            )

            version, base_version, has_release_trigger = expected_latest_version(
                repo, "v1.0.0"
            )
            self.assertEqual(version, "v1.0.0")
            self.assertEqual(base_version, "v0.2.3")
            self.assertTrue(has_release_trigger)

    def test_breaking_after_nonbreaking_commits_with_expected_version(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo("0.2.3", repo)
            _add_commit(repo, "fix(core): patch issue")
            _add_commit(
                repo,
                "feat(api)!: change payload format",
                "BREAKING CHANGE: payload schema changed",
            )
            _add_commit(repo, "fix(core): follow-up fix")

            version, base_version, has_release_trigger = expected_latest_version(
                repo, "v1.0.0"
            )
            self.assertEqual(version, "v1.0.0")
            self.assertEqual(base_version, "v0.2.3")
            self.assertTrue(has_release_trigger)

    def test_root_only_package_json_without_app_or_package_folder(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            package_paths = _init_repo(
                "0.2.3",
                repo,
                workspace_package_dirs=[],
            )

            self.assertEqual(len(package_paths), 1)
            self.assertEqual(package_paths[0], repo / "package.json")

            result = _run_validator(repo)
            self.assertEqual(result.returncode, 0, result.stdout)

    def test_no_package_json_releases_validation_still_runs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo(
                "0.2.3",
                repo,
                create_root_package=False,
            )

            result = _run_validator(repo)
            self.assertEqual(result.returncode, 0, result.stdout)

    def test_pnpm_workspace_discovery_discovers_custom_workspace_packages(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            package_paths = _init_repo(
                "0.2.3",
                repo,
                pnpm_workspace_globs=["services/*"],
                workspace_package_dirs=["services/api", "services/ui"],
            )

            mismatched = package_paths[1]
            _write_package_version_only(mismatched, "0.2.4")

            result = _run_validator(repo)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("version is '0.2.4'", result.stdout)

    def test_root_workspaces_array_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            package_paths = _init_repo(
                "0.2.3",
                repo,
                root_workspaces=["modules/*"],
                workspace_package_dirs=["modules/core"],
            )

            mismatch = package_paths[1]
            _write_package_version_only(mismatch, "0.2.4")

            result = _run_validator(repo)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("version is '0.2.4'", result.stdout)

    def test_root_workspaces_object_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            package_paths = _init_repo(
                "0.2.3",
                repo,
                root_workspace_object=["libs/*"],
                workspace_package_dirs=["libs/core"],
            )

            mismatch = package_paths[1]
            _write_package_version_only(mismatch, "0.2.4")

            result = _run_validator(repo)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("version is '0.2.4'", result.stdout)

    def test_readme_can_be_missing_or_without_version_text(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo(
                "0.2.3",
                repo,
                include_readme=False,
            )

            result = _run_validator(repo)
            self.assertEqual(result.returncode, 0, result.stdout)

            (repo / "README.md").write_text(
                "# repo\n\nRelease docs without explicit version marker.\n",
                encoding="utf-8",
            )
            result = _run_validator(repo)
            self.assertEqual(result.returncode, 0, result.stdout)

    def test_release_bookkeeping_paths_are_driven_by_discovered_workspace_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            package_paths = _init_repo(
                "0.2.3",
                repo,
                pnpm_workspace_globs=["services/*"],
                workspace_package_dirs=["services/api"],
            )
            _add_commit(repo, "fix(core): patch small bug")
            fix_hash = _git(repo, "rev-parse", "--short", "HEAD")

            _commit_release_files(
                repo,
                "0.2.4",
                "chore(release): publish v0.2.4",
                "\n### Fixed\n\n"
                f"- `{fix_hash}` `fix(core)`: Patched a small bug.",
                package_paths=package_paths,
            )
            release_hash = _git(repo, "rev-parse", "--short", "HEAD")
            _write_release_files(
                repo,
                "0.2.4",
                "\n### Fixed\n\n"
                f"- `{fix_hash}` `fix(core)`: Patched a small bug.\n"
                f"- `{release_hash}` `chore(release)`: Published release.",
                package_paths=package_paths,
            )

            result = _run_validator(repo)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("references release bookkeeping commit", result.stdout)

    def test_release_bookkeeping_allows_nested_llms_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            package_paths = _init_repo("0.2.3", repo)
            _add_commit(repo, "fix(core): patch small bug")

            nested_llms = repo / "docs" / "agent" / "llms.txt"
            nested_llms.parent.mkdir(parents=True)
            nested_llms.write_text(
                "# Agent Docs\n\n"
                "> Agent documentation index.\n\n"
                "Details.\n\n"
                "## Key Files\n\n"
                "## Boundaries\n\n"
                "## Validation\n\n"
                "## Related\n",
                encoding="utf-8",
            )

            _commit_release_files(
                repo,
                "0.2.4",
                "chore(release): publish v0.2.4",
                package_paths=package_paths,
            )
            _git(repo, "add", "docs/agent/llms.txt")
            _git(repo, "commit", "--amend", "--no-edit")

            version, base_version, has_release_trigger = expected_latest_version(repo)
            self.assertEqual(version, "v0.2.4")
            self.assertEqual(base_version, "v0.2.3")
            self.assertTrue(has_release_trigger)



class ReleaseIntegrationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.repo = self.root / "example 版本"
        self.repo.mkdir()

    def report(self, *args, valid=True):
        result = _run_validator(self.repo, *args, "--json")
        self.assertEqual(result.returncode, 0 if valid else 1, (result.stdout, result.stderr))
        obj = json.loads(result.stdout)
        self.assertEqual(obj["valid"], valid, obj)
        return obj

    def test_plan_does_not_repeat_committed_release_when_tag_is_stale(self):
        _init_repo("0.2.3", self.repo)
        _add_commit(self.repo, "fix: first")
        first = _git(self.repo, "rev-parse", "--short", "HEAD")
        _add_commit(self.repo, "fix: second")
        second = _git(self.repo, "rev-parse", "--short", "HEAD")
        entries = f"- `{first}` `fix`: First change.\n- `{second}` `fix`: Second change."
        _commit_release_files(self.repo, "0.2.5", "chore(release): publish v0.2.5", entries)
        again = self.report("--plan")
        self.assertFalse(again["update_required"])
        self.assertEqual(again["base_version"], "v0.2.5")
        _add_commit(self.repo, "fix: third")
        self.assertEqual(self.report("--plan")["expected"], "v0.2.6")

    def test_tag_no_version_bilingual_changelog_with_unreleased(self):
        _git(self.repo, "init", "-b", "main")
        _git(self.repo, "config", "user.name", "Release Test")
        _git(self.repo, "config", "user.email", "release@test.local")
        doc = "# History\n\n## [Unreleased]\n\n## [1.2.0] - 2026-01-01\n- Historical entry.\n"
        for name in ("CHANGELOG.md", "CHANGELOG.zh-CN.md"):
            (self.repo / name).write_text(doc)
        (self.repo / "work.txt").write_text("sample\n")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "chore: baseline")
        _git(self.repo, "tag", "v1.2.0")
        self.report()
        _add_commit(self.repo, "Feat(core): new entry")
        oid = _git(self.repo, "rev-parse", "--short", "HEAD")
        self.assertEqual("v1.3.0", self.report("--plan")["expected"])
        updated = doc.replace("## [1.2.0]", f"## [1.3.0] - 2026-02-02\n- `{oid}` `Feat(core)`: New.\n\n## [1.2.0]")
        (self.repo / "CHANGELOG.md").write_text(updated)
        self.assertIn("mirrors", str(self.report(valid=False)))
        (self.repo / "CHANGELOG.zh-CN.md").write_text(updated.replace("New.", "新增。"))
        self.assertFalse(self.report()["update_required"])
        self.assertFalse(self.report("--plan")["update_required"])

    def test_files_only_non_git_four_parts_version(self):
        (self.repo / "VERSION").write_text("0.2.10.0\n")
        (self.repo / "CHANGELOG.md").write_text("## [0.2.10.0] - 2026-04-06\n")
        self.report("--files-only")
        (self.repo / "README.zh-CN.md").write_text("版本：0.2.10.1\n")
        self.report("--files-only", valid=False)

    def test_plan_requires_confirmed_major(self):
        _init_repo("0.2.3", self.repo)
        _add_commit(self.repo, "feat!: drop feature")
        self.report("--plan", valid=False)
        self.report("--plan", "--expected-version", "0.3.0", valid=False)
        approved = self.report("--plan", "--expected-version", "v1.0.0")
        self.assertTrue(approved["breaking"])
        self.assertEqual(approved["expected"], "v1.0.0")

    def test_non_conventional_subject_is_not_echoed(self):
        _init_repo("0.2.3", self.repo)
        _add_commit(self.repo, "arbitrary PRIVATE_SAMPLE text")
        self.assertNotIn("PRIVATE_SAMPLE", str(self.report("--plan", valid=False)))

    def test_refuses_metadata_and_workspace_symlinks(self):
        _init_repo("0.2.3", self.repo, root_workspaces=["apps/*"])
        (self.repo / "apps").symlink_to(self.root, target_is_directory=True)
        self.report("--plan", valid=False)
        self.report("--plan", "--root-only")
        (self.repo / "README.zh-CN.md").symlink_to(self.root / "missing")
        self.report("--files-only", "--root-only", valid=False)

    def test_workspace_parent_directory_is_rejected(self):
        _init_repo("0.2.3", self.repo, root_workspaces=["../other"])
        self.report("--files-only", valid=False)

    def test_workspace_ignores_versionless_member(self):
        _init_repo("0.2.3", self.repo, root_workspaces=["libs/*"], workspace_package_dirs=["libs/util"])
        (self.repo / "libs/util/package.json").write_text('{"name":"util"}')
        self.report()

    def test_missing_change_in_new_section_blocks_validation(self):
        _init_repo("0.2.3", self.repo)
        _add_commit(self.repo, "fix: first")
        first = _git(self.repo, "rev-parse", "--short", "HEAD")
        _add_commit(self.repo, "fix: second")
        one = f"- `{first}` `fix`: First."
        _write_release_files(self.repo, "0.2.5", one)
        self.assertIn("missing from", str(self.report(valid=False)))
        _write_release_files(self.repo, "0.2.5", one + "\n" + one)
        self.assertIn("duplicate", str(self.report(valid=False)))

    def test_no_tag_uses_version_baseline_and_never_leaks_git_settings(self):
        _init_repo("0.2.3", self.repo)
        _git(self.repo, "tag", "-d", "v0.2.3")
        base = _git(self.repo, "rev-parse", "HEAD")
        _add_commit(self.repo, "fix: fix one")
        self.assertEqual(self.report("--plan")["base"], base)
        self.assertEqual(self.report("--plan", "--base", base, "--base-version", "0.2.3")["expected"], "v0.2.4")
        proc = subprocess.run(
            [sys.executable, "-IB", str(VALIDATOR), "--repo", str(self.repo), "--plan", "--json"],
            env=dict(_test_env(), GIT_DIR="PRIVATE_SAMPLE"), capture_output=True, text=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("PRIVATE_SAMPLE", proc.stdout + proc.stderr)

    def test_plan_does_not_change_index_or_refs(self):
        _init_repo("0.2.3", self.repo)
        _add_commit(self.repo, "fix: small")
        (self.repo / "another").write_text("keep")
        _git(self.repo, "add", "another")
        index = self.repo / ".git/index"
        before = (index.read_bytes(), index.stat().st_mtime_ns, _git(self.repo, "show-ref"))
        first = self.report("--plan")
        self.assertEqual(first, self.report("--plan"))
        self.assertEqual(before, (index.read_bytes(), index.stat().st_mtime_ns, _git(self.repo, "show-ref")))

    def test_ignore_private_generated_metadata(self):
        _init_repo("0.2.3", self.repo)
        (self.repo / ".gitignore").write_text("README.zh-CN.md\n")
        (self.repo / "README.zh-CN.md").write_text("Version: 0.2.3")
        self.assertIn("ignored by Git", str(self.report("--files-only", valid=False)))

    def test_incomplete_release_is_invalid_before_and_after_commit(self):
        _init_repo("0.2.3", self.repo)
        _add_commit(self.repo, "fix: first")
        first = _git(self.repo, "rev-parse", "--short", "HEAD")
        _add_commit(self.repo, "fix: second")
        partial = f"- `{first}` `fix`: Only the first."
        _write_release_files(self.repo, "0.2.5", partial)
        self.assertIn("missing from", str(self.report(valid=False)))
        _commit_release_files(self.repo, "0.2.5", "chore(release): publish v0.2.5", partial)
        self.assertIn("missing from", str(self.report(valid=False)))
        self.assertIn("missing from", str(self.report("--plan", valid=False)))
        _git(self.repo, "tag", "-d", "v0.2.3")
        self.assertIn("missing from", str(self.report(valid=False)))

    def test_multiple_untagged_releases_with_interleaved_doc_edits(self):
        _init_repo("0.2.3", self.repo)
        for version in ["0.2.4", "0.2.5"]:
            _add_commit(self.repo, "fix: adjustment")
            fix = _git(self.repo, "rev-parse", "--short", "HEAD")
            log = self.repo / "CHANGELOG.md"
            history = log.read_text().split("\n", 1)[1]
            _write_release_files(self.repo, version)
            log.write_text(f"# Changelog\n\n## [v{version}] - 2026-02-01\n"
                           f"- `{fix}` `fix`: Adjustment.\n" + history)
            _git(self.repo, "add", ".")
            _git(self.repo, "commit", "-m", f"chore(release): publish {version}")
            oid = _git(self.repo, "rev-parse", "HEAD")
            log.write_text(log.read_text().replace("Adjustment.", "Revised explanation."))
            _git(self.repo, "add", "CHANGELOG.md")
            _git(self.repo, "commit", "-m", "docs: refine explanations")
            self.assertEqual(oid, self.report("--plan")["base"])
        _add_commit(self.repo, "perf: improve throughput")
        after = self.report("--plan")
        self.assertEqual("v0.2.6", after["expected"])
        self.assertEqual(1, len(after["triggers"]))

    def test_confirmed_breaking_release_can_be_rechecked_before_tagging(self):
        _init_repo("0.2.3", self.repo)
        _add_commit(self.repo, "feat!: incompatible interface")
        feature = _git(self.repo, "rev-parse", "--short", "HEAD")
        _commit_release_files(self.repo, "1.0.0", "chore(release): publish v1.0.0",
                              f"- `{feature}` `feat!`: Update the interface.")
        self.report(valid=False)
        self.assertFalse(self.report("--expected-version", "1.0.0")["update_required"])

    def test_untagged_invalid_version_does_not_advance_baseline(self):
        _init_repo("0.2.3", self.repo)
        _add_commit(self.repo, "fix: first")
        fix = _git(self.repo, "rev-parse", "--short", "HEAD")
        _commit_release_files(self.repo, "0.2.9", "chore(release): publish v0.2.9",
                              f"- `{fix}` `fix`: First.")
        self.assertIn("boundary", str(self.report("--plan", valid=False)))

    def test_ignored_workspace_is_pruned_before_enumerating_children(self):
        _init_repo("0.2.3", self.repo, root_workspaces=["services/**"])
        (self.repo / ".gitignore").write_text("services/ignore/\n")
        sub = self.repo / "services/ignore"
        sub.mkdir(parents=True)
        (sub / "link").symlink_to(self.root)
        (sub / "package.json").write_text("not valid metadata")
        self.report("--files-only")
        _write_package_json(self.repo / "services/public/package.json", "0.2.5")
        self.assertIn("0.2.5", str(self.report("--files-only", valid=False)))

    def test_non_git_metadata_and_workspace_refuse_links(self):
        _write_package_json(self.repo / "package.json", "0.2.3", workspaces=["apps/*"])
        (self.repo / "apps").mkdir()
        (self.repo / "apps/sample").symlink_to(self.root, target_is_directory=True)
        self.report("--files-only", valid=False)
        (self.repo / "apps/sample").unlink()
        (self.repo / "apps/sample").mkdir()
        (self.repo / "apps/sample/package.json").symlink_to(self.repo / "package.json")
        self.report("--files-only", valid=False)
        link = self.root / "link"
        link.symlink_to(self.repo)
        self.assertNotEqual(_run_validator(link, "--files-only", "--root-only").returncode, 0)

    def test_historical_package_bump_survives_a_later_workspace_rename(self):
        _init_repo("0.2.3", self.repo, root_workspaces=["apps/*"], workspace_package_dirs=["apps/old"])
        _add_commit(self.repo, "fix: first")
        fix = _git(self.repo, "rev-parse", "--short", "HEAD")
        _commit_release_files(self.repo, "0.2.4", "chore(release): publish v0.2.4",
                              f"- `{fix}` `fix`: First.")
        release = _git(self.repo, "rev-parse", "HEAD")
        _git(self.repo, "mv", "apps/old", "apps/new")
        _git(self.repo, "commit", "-m", "refactor: rename application")
        self.assertEqual(release, self.report("--plan")["base"])
        # A package edit that changes other keys is not pure bookkeeping.
        _add_commit(self.repo, "fix: second")
        second = _git(self.repo, "rev-parse", "--short", "HEAD")
        log = self.repo / "CHANGELOG.md"
        previous = log.read_text().split("\n", 1)[1]
        _write_release_files(self.repo, "0.2.5")
        log.write_text(f"# Changelog\n\n## [v0.2.5] - 2026-02-01\n"
                       f"- `{second}` `fix`: Second.\n" + previous)
        (self.repo / "apps/new/package.json").write_text('{"name":"renamed","version":"0.2.5"}')
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "chore(release): publish v0.2.5")
        self.assertIn("boundary", str(self.report("--plan", valid=False)))

    def test_draft_can_gain_date_without_changing_commit_coverage(self):
        _init_repo("0.2.3", self.repo)
        _add_commit(self.repo, "fix: correct wording")
        fix = _git(self.repo, "rev-parse", "--short", "HEAD")
        _write_release_files(self.repo, "0.2.4", f"- `{fix}` `fix`: Wording.")
        log = self.repo / "CHANGELOG.md"
        mirror = self.repo / "CHANGELOG.zh-CN.md"
        dated = log.read_text()
        draft = dated.replace(" - 2026-01-02", "")
        log.write_text(draft)
        mirror.write_text(draft)
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "chore(release): prepare v0.2.4")
        log.write_text(dated)
        self.assertIn("mirrors", str(self.report(valid=False)))
        mirror.write_text(dated)
        self.assertFalse(self.report()["update_required"])
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "docs: add publication date")
        self.assertFalse(self.report("--plan")["update_required"])
        log.write_text(dated.replace("`fix`", "`feat`"))
        mirror.write_text(log.read_text())
        self.assertIn("references", str(self.report(valid=False)))

    def test_root_only_refuses_before_reading_workspace_history(self):
        _init_repo("0.2.3", self.repo, root_workspaces=["apps/*"], workspace_package_dirs=["apps/sample"])
        package = self.repo / "apps/sample/package.json"
        # The old package is intentionally unparsable. Opening it would yield a JSON error.
        package.write_text("PRIVATE_SAMPLE")
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "fix: restore sample")
        fix = _git(self.repo, "rev-parse", "--short", "HEAD")
        _commit_release_files(self.repo, "0.2.4", "chore(release): publish v0.2.4",
                              f"- `{fix}` `fix`: First.")
        self.assertIn("--root-only", str(self.report("--plan", "--root-only", valid=False)))

    def test_changing_boolean_to_number_is_not_pure_bookkeeping(self):
        _init_repo("0.2.3", self.repo)
        package = self.repo / "package.json"
        package.write_text('{"version":"0.2.3","config":{"flag":true}}')
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "fix: adjust configuration")
        fix = _git(self.repo, "rev-parse", "--short", "HEAD")
        _write_release_files(self.repo, "0.2.4", f"- `{fix}` `fix`: First.")
        package.write_text('{"config":{"flag":1},"version":"0.2.4"}')
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "chore(release): publish v0.2.4")
        self.assertIn("boundary", str(self.report("--plan", valid=False)))

    def test_date_cannot_be_removed_or_rewritten_once_committed(self):
        _init_repo("0.2.3", self.repo)
        _add_commit(self.repo, "fix: first")
        fix = _git(self.repo, "rev-parse", "--short", "HEAD")
        _write_release_files(self.repo, "0.2.4", f"- `{fix}` `fix`: First.")
        log = self.repo / "CHANGELOG.md"
        mirror = self.repo / "CHANGELOG.zh-CN.md"
        dated = log.read_text()
        draft = dated.replace(" - 2026-01-02", "")
        for text, message in [(draft, "chore(release): draft v0.2.4"), (dated, "docs: publication date")]:
            log.write_text(text)
            mirror.write_text(text)
            _git(self.repo, "add", ".")
            _git(self.repo, "commit", "-m", message)
        self.report("--plan")
        for text in (draft, dated.replace("2026-01-02", "2026-01-03")):
            log.write_text(text)
            mirror.write_text(text)
            self.assertIn("changed recorded date", str(self.report(valid=False)))
        _git(self.repo, "add", ".")
        _git(self.repo, "commit", "-m", "docs: rewrite publication date")
        self.assertIn("changed recorded date", str(self.report("--plan", valid=False)))

    def test_genuine_root_in_complete_shallow_release_window(self):
        _init_repo("0.2.3", self.repo)
        _add_commit(self.repo, "docs: before base")
        _add_commit(self.repo, "docs: base")
        base = _git(self.repo, "rev-parse", "HEAD")
        _git(self.repo, "checkout", "-q", "--orphan", "side")
        _git(self.repo, "rm", "-q", "-rf", ".")
        (self.repo / "side").write_text("included in full")
        _git(self.repo, "add", "side")
        _git(self.repo, "commit", "-qm", "fix: independent component")
        _git(self.repo, "checkout", "-q", "main")
        _git(self.repo, "merge", "--allow-unrelated-histories", "-m", "chore: merge", "side")
        shallow = self.root / "partial"
        _git(self.root, "clone", "--depth=3", self.repo.as_uri(), str(shallow))
        self.repo = shallow
        result = self.report("--plan", "--base", base, "--base-version", "0.2.3")
        self.assertEqual(result["expected"], "v0.2.4")

    def test_shallow_side_branch_inside_release_window_is_incomplete(self):
        _init_repo("0.2.3", self.repo)
        base = _git(self.repo, "rev-parse", "HEAD")
        _git(self.repo, "checkout", "-qb", "branch")
        _add_commit(self.repo, "feat: hidden feature")
        _add_commit(self.repo, "fix: side")
        _git(self.repo, "checkout", "-q", "main")
        _git(self.repo, "merge", "--no-ff", "-m", "chore: merge", "branch")
        # Depth two exposes both direct parents (base and fix) but hides feat.
        shallow = self.root / "partial"
        _git(self.root, "clone", "--depth=2", self.repo.as_uri(), str(shallow))
        self.repo = shallow
        result = self.report("--plan", "--base", base, "--base-version", "0.2.3", valid=False)
        self.assertIn("incomplete", str(result["errors"]))

    def test_explicit_shallow_plan_warns_about_old_history_but_checks_new_commits(self):
        _init_repo("0.2.3", self.repo)
        _add_commit(self.repo, "fix: older")
        older = _git(self.repo, "rev-parse", "--short", "HEAD")
        _commit_release_files(self.repo, "0.2.4", "chore(release): baseline",
                              f"- `{older}` `fix`: Older.")
        base = _git(self.repo, "rev-parse", "HEAD")
        _add_commit(self.repo, "fix: newer")
        newer = _git(self.repo, "rev-parse", "--short", "HEAD")
        shallow = self.root / "shallow"
        _git(self.root, "clone", "--depth=2", self.repo.as_uri(), str(shallow))
        self.repo = shallow
        self.report("--plan", valid=False)
        explicit = ("--base", base, "--base-version", "0.2.4")
        result = self.report("--plan", *explicit)
        self.assertIn("not verified", str(result["warnings"]))
        self.assertEqual("v0.2.5", result["expected"])
        log = self.repo / "CHANGELOG.md"
        history = log.read_text().split("\n", 1)[1]
        _write_release_files(self.repo, "0.2.5")
        log.write_text(f"# Changelog\n\n## [0.2.5] - 2026-02-02\n"
                       f"- `{newer}` `feat`: Wrong prefix.\n" + history)
        self.assertIn("prefix", str(self.report("--plan", *explicit, valid=False)))
        log.write_text(log.read_text().replace("`feat`", "`fix`"))
        self.report(*explicit)

    def test_conflicting_secondary_sources_without_a_root_version(self):
        _init_repo("0.2.3", self.repo, root_workspaces=["apps/*"], workspace_package_dirs=["apps/sample"])
        for name in ("VERSION", "README.md", "CHANGELOG.md"):
            (self.repo / name).unlink()
        (self.repo / "package.json").write_text('{"workspaces":["apps/*"]}')
        _write_package_json(self.repo / "apps/second/package.json", "0.2.4")
        self.assertIn("conflict", str(self.report("--plan", valid=False)))
        _write_package_json(self.repo / "apps/second/package.json", "0.2.3")
        (self.repo / "CHANGELOG.zh-CN.md").write_text("## [0.2.5]\n")
        self.assertIn("conflict", str(self.report("--plan", valid=False)))

    def test_new_mirror_cannot_add_untraced_bullets(self):
        _init_repo("0.2.3", self.repo)
        _add_commit(self.repo, "fix: wording")
        fix = _git(self.repo, "rev-parse", "--short", "HEAD")
        _write_release_files(self.repo, "0.2.4", f"- `{fix}` `fix`: Wording.")
        log = (self.repo / "CHANGELOG.md").read_text()
        mirror = self.repo / "CHANGELOG.zh-CN.md"
        mirror.write_text(log.replace("Wording.", "已修复。\n- 无来源的新增条目。"))
        self.assertIn("CHANGELOG.zh-CN.md", str(self.report(valid=False)))
        mirror.write_text(log.replace("Wording.", "已修复。"))
        self.report()

    def test_readme_markers_skip_markdown_examples_but_keep_real_labels(self):
        _init_repo("0.2.3", self.repo)
        readme = self.repo / "README.md"
        examples = (
            "> ~~~\n> ![version](https://img.shields.io/badge/version-5.0.0-blue)\n> ~~~\n"
            "# Examples\n\n```yaml\nversion: 1.0.0\n```\n\n    version: 1.0.1\n"
            "<!--\nversion: 1.0.2\n-->\n"
            "`![version](https://img.shields.io/badge/version-2.0.0-blue)`\n"
            "`Version: 3.0.0`\n"
        )
        readme.write_text(examples + "Version: `0.2.3`\n")
        self.report("--files-only")
        readme.write_text(examples + "Version: `0.2.4`\n")
        self.assertIn("0.2.4", str(self.report("--files-only", valid=False)))
        readme.write_text(examples + "![version](https://img.shields.io/badge/version-0.2.5-blue)\n")
        self.assertIn("0.2.5", str(self.report("--files-only", valid=False)))


if __name__ == "__main__":
    unittest.main()
