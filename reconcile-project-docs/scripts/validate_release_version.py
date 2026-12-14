#!/usr/bin/env python3
"""Read-only release planning and validation for a single version line."""
from __future__ import annotations

import argparse
import datetime
import fnmatch
import json
import os
import re
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_read import GitReader
from doc_graph import ARCHIVE, EXCLUDED, INLINE_CODE, _directory, prose

STABLE = re.compile(r"v?(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")
VERSION = r"v?[0-9]+(?:\.[0-9]+){2,3}(?:-[\w.-]+)?(?:\+[\w.-]+)?"
HEADING = re.compile(rf"^## +(?:\[({VERSION})\]|({VERSION}))(?: +- +(\d{{4}}-\d{{2}}-\d{{2}}))? *$")
PENDING = re.compile(r"^## +\[?(Unreleased|未发布)\]? *$", re.I)
README_MARK = re.compile(rf"^(?:version|版本)[:：]\s*[\x60*v]*({VERSION})", re.M | re.I)
BADGE = re.compile(r"/badge/version-v?([0-9]+(?:\.[0-9]+){2,3})-[-\w]+[?) ]", re.I)
PREFIX = r"(?P<prefix>(?P<type>[^\W\d_][\w-]*)(?:\([^()]+\))?(?P<bang>!)?)"
HEADER = re.compile(PREFIX + r": \S")
ENTRY = re.compile(r"^-\s+\x60(?P<hash>[0-9a-f]{7,64})\x60\s+\x60" + PREFIX + r"\x60:\s+\S")
BREAKING = re.compile(r"^BREAKING[ -]CHANGE:", re.M)
LOG = ("log", "--no-notes", "--no-show-signature", "--no-decorate")


def ignored(git, paths):
    if not git or not paths:
        return set()
    query = b"".join(b"./" + os.fsencode(path) + b"\0" for path in paths)
    output = git("check-ignore", "--stdin", "-z", stdin=query, optional=True)
    return {Path(os.fsdecode(raw)) for raw in output.split(b"\0") if raw}


def read(repo, rel, git):
    """Re-open each path relative to the same trusted root, even without Git."""
    rel = Path(rel)
    parent = _directory(repo, rel.parent)
    try:
        try:
            mode = os.stat(rel.name, dir_fd=parent, follow_symlinks=False).st_mode
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(mode):
            raise ValueError(f"{rel.name}: expected a regular file, not a link")
        if ignored(git, [rel]):
            raise ValueError("Release metadata is ignored by Git. Confirm project policy.")
        fd = os.open(rel.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, encoding="utf-8-sig") as file:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("Metadata changed. Inspect the current baseline.")
            return file.read()
    finally:
        os.close(parent)


def normalized(text: str) -> str:
    if not isinstance(text, str) or not re.fullmatch(VERSION, text):
        raise ValueError("Unrecognized version format. Check project version policy.")
    return "v" + text.removeprefix("v")


def parts(version: str) -> tuple[int, ...]:
    if not STABLE.fullmatch(version):
        raise ValueError("Automatic progression needs a stable X.Y.Z. Use --files-only for other formats.")
    return tuple(map(int, version.removeprefix("v").split(".")))


def workspace_patterns(text: str):
    """Support simple pnpm block and inline package lists, not arbitrary YAML."""
    inside = False
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("packages:"):
            value = line[9:].strip()
            if not value:
                inside = True
                continue
            if value[:1] != "[" or value[-1:] != "]":
                raise ValueError("Unsupported pnpm workspace list. Inspect the project policy.")
            yield from (v.strip().strip("'\"") for v in value[1:-1].split(",") if v.strip())
            return
        if inside:
            if not line.startswith("- "):
                return
            yield line[2:].strip().strip("'\"")


def packages(repo: Path, root_only: bool, git=None) -> dict[str, str]:
    """Expand workspace patterns one component at a time, without traversing links."""
    found = {}
    body = read(repo, "package.json", git)
    data = json.loads(body) if body is not None else {}
    if not isinstance(data, dict):
        raise ValueError("Invalid package.json object")
    if "version" in data:
        found["package.json"] = normalized(data["version"])
    if root_only:
        return found
    patterns = data.get("workspaces", [])
    if isinstance(patterns, dict):
        patterns = patterns.get("packages", [])
    if not isinstance(patterns, list):
        raise ValueError("Invalid workspaces list")
    patterns.extend(workspace_patterns(read(repo, "pnpm-workspace.yaml", git) or ""))
    excluded = EXCLUDED | ARCHIVE

    def expand(parent, pattern):
        fd = _directory(repo, parent)
        try:
            if parent.parts:
                try:
                    os.stat(".git", dir_fd=fd, follow_symlinks=False)
                except FileNotFoundError:
                    pass
                else:
                    return  # Nested working tree.
            if not pattern:
                yield parent
                return
            component = pattern[0]
            names = [name for name in os.listdir(fd)
                     if not name.startswith(".") and name.casefold() not in excluded
                     and fnmatch.fnmatchcase(name, component)]
            paths = {parent / name for name in names}
            children = []
            for path in sorted(paths - ignored(git, paths)):
                mode = os.stat(path.name, dir_fd=fd, follow_symlinks=False).st_mode
                if stat.S_ISLNK(mode):
                    raise ValueError("Workspace glob matches a symlink. Check the selected scope.")
                if stat.S_ISDIR(mode):
                    children.append(path)
        finally:
            os.close(fd)
        if component == "**":
            yield from expand(parent, pattern[1:])
        for path in children:
            yield from expand(path, pattern if component == "**" else pattern[1:])

    for raw in patterns:
        if not isinstance(raw, str) or raw.startswith("!") or "{" in raw:
            raise ValueError("Unsupported workspace pattern. Use the project validator.")
        pattern = Path(raw).parts
        if Path(raw).is_absolute() or ".." in pattern:
            raise ValueError("Workspace path escapes repository")
        if pattern and pattern[-1] == "package.json":
            pattern = pattern[:-1]
        for directory in expand(Path("."), pattern):
            path = directory / "package.json"
            body = read(repo, path, git)
            if body is not None:
                item = json.loads(body)
                if not isinstance(item, dict):
                    raise ValueError("Invalid workspace package.json object")
                if "version" in item:
                    found[path.as_posix()] = normalized(item["version"])
    return found


def confirmed_base(git, head, base, version):
    if base or version:
        if not base or not version or not re.fullmatch("[0-9a-f]{7,64}", base):
            raise ValueError("Use --base <commit hash> together with --base-version <X.Y.Z>.")
        oid = git("rev-parse", "--verify", f"{base}^{{commit}}").decode().strip()
        git("merge-base", "--is-ancestor", oid, head)
        # A merge can expose the explicit base via one parent while losing
        # commits on another. Every path in the selected window must be known.
        if git("rev-parse", "--is-shallow-repository").strip() == b"true":
            roots = git("rev-list", "--max-parents=0", f"{oid}..{head}", "--")
            for root in roots.decode("ascii").splitlines():
                # A true unrelated root has no parents in the stored commit.
                # Shallow boundaries conceal real parents from revision walks.
                header = git("cat-file", "commit", root).partition(b"\n\n")[0]
                if any(line.startswith(b"parent ") for line in header.splitlines()):
                    raise ValueError("Shallow release window is incomplete. Verify the full history before planning.")
        return oid, normalized(version)
    if git("rev-parse", "--is-shallow-repository").strip() == b"true":
        raise ValueError("Shallow history. Confirm --base and --base-version before planning.")
    tags = git("tag", "--list", "--merged", head, "--format=%(refname:strip=2)").decode().splitlines()
    candidates = [t for t in tags if STABLE.fullmatch(t)]
    if candidates:
        tag = max(candidates, key=parts)
        oid = git("rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}").decode().strip()
        return oid, normalized(tag)
    # Without tags the first recorded VERSION anchors the line. Later edits
    # must pass the same checks as edits following a tag.
    history = git(*LOG, "--first-parent", "--reverse", "--format=%H",
                  head, "--", "VERSION").decode().splitlines()
    oid = history[0] if history else None
    if not oid or not git("ls-tree", oid, "--", "VERSION").startswith(b"100"):
        raise ValueError("No reliable baseline. Confirm --base and --base-version.")
    return oid, normalized(git("cat-file", "blob", f"{oid}:VERSION").decode().strip())


def metadata_only(git, oid, root_only):
    """Compare the blobs from this commit, independent of today's package layout."""
    changes = git("diff-tree", "--root", "-r", "-z", "--no-commit-id", "--raw", "--no-abbrev",
                  "--no-renames", "--no-ext-diff", "--no-textconv", oid, "--")
    fields = changes.split(b"\0")
    if len(fields) < 3 or len(fields) % 2 != 1 or fields[-1]:
        return False
    for header, raw_path in zip(fields[::2], fields[1::2]):
        path = os.fsdecode(raw_path)
        if path == "VERSION" or Path(path).name == "llms.txt" or re.fullmatch(
                r"(?:README|CHANGELOG)(?:\.[\w-]+)?\.md", path):
            continue
        old_mode, new_mode, old, new, status = header.decode("ascii").split()
        if (Path(path).name != "package.json" or status != "M" or old_mode != ":" + new_mode
                or not new_mode.startswith("100")):
            return False
        if root_only and path != "package.json":
            raise ValueError("--root-only cannot verify historical workspace package changes.")
        before, after = (json.loads(git("cat-file", "blob", blob)) for blob in (old, new))
        if not all(isinstance(item, dict) and isinstance(item.get("version"), str)
                   for item in (before, after)):
            return False
        if before.pop("version") == after.pop("version"):
            return False
        # Python equality conflates true with 1, even inside nested values.
        if json.dumps(before, sort_keys=True) != json.dumps(after, sort_keys=True):
            return False
    return True


@dataclass
class Plan:
    head: str
    base: str
    version: str
    computed: str
    target: str
    changes: dict[str, str]
    breaking: bool


def plan_release(git, head, base, version, expected=None):
    if expected and not STABLE.fullmatch(expected):
        raise ValueError("invalid --expected-version, use vX.Y.Z")
    major, minor, patch = parts(version)
    changes = {}
    breaking = False
    # Preserve the original reverse rev-list order. Never echo full commit messages.
    output = git(*LOG, "--reverse", "-z", "--format=%H%x00%s%x00%b", f"{base}..{head}", "--")
    fields = output.decode(errors="replace").split("\0")
    if len(fields) % 3 != 1 or fields[-1]:
        raise ValueError("Invalid git history output")
    for index in range(0, len(fields) - 1, 3):
        oid, subject, body = fields[index:index + 3]
        match = HEADER.match(subject)
        if not match:
            raise ValueError(f"{oid[:12]} lacks a Conventional Commit prefix. Review the scan base.")
        if match["bang"] or BREAKING.search(body):
            breaking = True
        elif match["type"].lower() == "feat":
            minor, patch = minor + 1, 0
        elif match["type"].lower() in {"fix", "perf"}:
            patch += 1
        else:
            continue
        changes[oid] = match["prefix"]
    computed = f"v{major}.{minor}.{patch}"
    target = normalized(expected) if expected else computed
    if breaking and not expected:
        raise ValueError("found a breaking change commit but no --expected-version was provided; confirm a major target")
    if breaking and parts(target)[0] <= major:
        raise ValueError("Breaking changes require an explicit higher major target.")
    if changes and parts(target) <= parts(version):
        raise ValueError("A confirmed release must advance the baseline.")
    if not changes and target != version:
        raise ValueError("No release-triggering commits found. Do not create a release.")
    return Plan(head, base, version, computed, target, changes, breaking)


def expected_latest_version(repo, explicit_version=None):
    # Standalone API for the per-commit progression, including original regression tests.
    git = GitReader(repo)
    if git.root != repo.resolve():
        raise ValueError("Expected the requested repository root")
    head = git("rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    base, version = confirmed_base(git, head, None, None)
    plan = plan_release(git, head, base, version, explicit_version)
    return plan.target, plan.version, bool(plan.changes)


@dataclass
class Release:
    date: str | None
    entries: dict[str, str]
    untraced: int = 0


def parse_changelog(name: str, text: str, errors: list[str]) -> dict[str, Release]:
    sections = {}
    seen = set()
    current = None
    for number, line in prose(text):
        if line.startswith("## "):
            current = None
            if PENDING.match(line):
                continue
            heading = HEADING.match(line)
            if heading:
                version = normalized(heading[1] or heading[2])
                if version in sections:
                    errors.append(f"{name}:{number} duplicate release heading")
                if heading[3]:
                    try:
                        datetime.date.fromisoformat(heading[3])
                    except ValueError:
                        errors.append(f"{name}:{number} invalid release date")
                current = sections[version] = Release(heading[3], {})
            elif re.match(r"## +\[?v?\d", line):
                errors.append(f"{name}:{number} unsupported release heading. Review local conventions.")
        elif current and line.startswith("- "):
            entry = ENTRY.match(line)
            if entry:
                if entry["hash"] in seen:
                    errors.append(f"{name}:{number} duplicate commit reference")
                seen.add(entry["hash"])
                current.entries[entry["hash"]] = entry["prefix"]
            else:
                current.untraced += 1
    if not sections:
        errors.append(f"{name}: no recognized release heading")
    elif all(STABLE.fullmatch(v) for v in sections) and list(sections) != sorted(sections, key=parts, reverse=True):
        errors.append(f"{name}: release headings must be newest-first")
    return sections


def recorded_releases(git, base, version, head, logs, errors, approved, root_only):
    """Only advance past complete release windows, never past a cosmetic edit."""
    candidates = git(*LOG, "--first-parent", "--reverse", "--format=%H", f"{base}..{head}",
                     "--", "VERSION", "CHANGELOG.md").decode().splitlines()
    ambiguous = "Unconfirmed release boundary. Review history and supply --base and --base-version."
    dates = {}
    for oid in candidates:
        if not git("ls-tree", oid, "--", "CHANGELOG.md").startswith(b"100"):
            continue
        text = git("cat-file", "blob", f"{oid}:CHANGELOG.md").decode()
        records = parse_changelog("CHANGELOG.md", text, errors)
        # Only pin dates for confirmed untagged boundaries in this scan.
        # A later docs-only commit may fill a blank draft date.
        for key, date in dates.items():
            if date is None and key in records:
                dates[key] = records[key].date
        latest = next(iter(records), None)
        if latest == version:
            continue
        if (not latest or list(records)[1:2] != [version] or parts(latest) <= parts(version)
                or not git(*LOG, "-1", "--format=%s", oid).lower().startswith(b"chore(release):")
                or not metadata_only(git, oid, root_only)):
            raise ValueError(ambiguous)
        if git("ls-tree", oid, "--", "VERSION"):
            if normalized(git("cat-file", "blob", f"{oid}:VERSION").decode().strip()) != latest:
                raise ValueError(ambiguous)
        # Use the prior confirmed boundary. Never accept a new heading as proof
        # of the target or use its own hash list to infer which commits belong.
        target = approved if approved and normalized(approved) == latest else None
        plan = plan_release(git, oid, base, version, target)
        if plan.target != latest:
            raise ValueError(ambiguous)
        trace(git, plan, records[latest], errors, new=True, root_only=root_only)
        for name, log in logs.items():
            current = log.get(latest)
            original = records[latest]
            if not current or current.entries != original.entries or current.untraced or version not in log:
                if current:
                    trace(git, plan, current, errors, new=True, root_only=root_only)
                errors.append(f"{name}: missing or changed release references for {latest}.")
        if errors:
            raise ValueError(ambiguous)
        dates[latest] = records[latest].date
        base, version = oid, latest
    for key, date in dates.items():
        for name, log in logs.items():
            if date and key in log and log[key].date != date:
                errors.append(f"{name}: changed recorded date for {key}.")
    return base, version


def trace(git, plan, release, errors, *, new, root_only):
    """Resolve only this release's entries. Historical notes may predate hash tracing."""
    if new and release.untraced:
        errors.append("New CHANGELOG.md entries need a commit hash and Conventional Commit prefix.")
    if not release.entries:
        if new:
            errors.append("Missing traceable entries for the new release.")
        return
    if new:
        window = git("rev-list", f"{plan.base}..{plan.head}").decode().splitlines()
    else:
        window = git(*LOG, "--no-walk", "--format=%H", "--stdin",
                     stdin="\n".join(release.entries).encode() + b"\n").decode().splitlines()
        for oid in window:
            git("merge-base", "--is-ancestor", oid, plan.base)
    resolved = {}
    for key, prefix in release.entries.items():
        matches = [oid for oid in window if oid.startswith(key)]
        if len(matches) != 1:
            errors.append(f"{key}: missing or ambiguous in the release window")
            continue
        oid = matches[0]
        if oid in resolved:
            errors.append(f"{key}: duplicate commit reference")
        resolved[oid] = prefix
    for oid in set(plan.changes if new else ()) - resolved.keys():
        errors.append(f"{oid[:12]}: release-triggering commit missing from CHANGELOG.md")
    if not resolved:
        return
    output = git(*LOG, "--no-walk", "--format=%H %s", "--stdin", stdin="\n".join(resolved).encode() + b"\n")
    for line in output.decode(errors="replace").splitlines():
        oid, _, subject = line.partition(" ")
        header = HEADER.match(subject)
        if not header or resolved.get(oid) != header["prefix"]:
            errors.append(f"{oid[:12]}: changelog prefix does not match the commit header")
        if header and header["prefix"].lower() == "chore(release)" and metadata_only(git, oid, root_only):
            errors.append(f"CHANGELOG.md references release bookkeeping commit {oid[:12]}")


def collect_files(repo, package_files, git, errors):
    sources = dict(package_files)
    version = read(repo, "VERSION", git)
    if version is not None:
        sources["VERSION"] = normalized(version.strip())
    logs = {}
    for name in ("CHANGELOG.md", "CHANGELOG.zh-CN.md"):
        text = read(repo, name, git)
        if text is not None:
            records = parse_changelog(name, text, errors)
            if records:
                sources[name] = next(iter(records))
                logs[name] = records
    if len(logs) == 2:
        def index(records):
            return [(v, rec.date, rec.entries) for v, rec in records.items()]
        if index(logs["CHANGELOG.md"]) != index(logs["CHANGELOG.zh-CN.md"]):
            errors.append("Changelog mirrors differ in versions, dates or commit references.")
    for name in ("README.md", "README.zh-CN.md"):
        body = read(repo, name, git) or ""
        markers = set()
        for _, line in prose(body):
            # Keep the inline value in a real Version label, but ignore example badges.
            markers.update(normalized(v) for v in README_MARK.findall(line))
            markers.update(normalized(v) for v in BADGE.findall(INLINE_CODE.sub("", line)))
        if len(markers) > 1:
            errors.append(f"{name} has conflicting project version markers")
        elif markers:
            sources[name] = markers.pop()
    current = sources.get("VERSION") or sources.get("CHANGELOG.md") or sources.get("package.json")
    if current:
        for name, version in sources.items():
            if version != current:
                errors.append(f"{name} version is '{version[1:]}', expected {current}")
    elif len(set(sources.values())) > 1:
        errors.append("Secondary versions conflict. Check the project's independent package policy.")
    elif sources:
        errors.append("Only secondary version sources found. Confirm the project's version authority.")
    return current, logs


def validate(args, reply):
    if Path(args.repo).is_symlink():
        raise ValueError("Specify the real project directory.")
    repo = Path(args.repo).resolve(strict=True)
    errors = reply["errors"]
    if not repo.is_dir():
        raise ValueError("Expected a directory")
    git = None
    if args.files_only and (args.expected_version or args.base or args.base_version):
        raise ValueError("History flags cannot be used with --files-only")
    if (repo / ".git").is_symlink():
        raise ValueError("Refusing a symlinked .git")
    if os.path.lexists(repo / ".git"):
        git = GitReader(repo, args.index_file)
        if git.root != repo:
            raise ValueError("--repo must name the repository root")
    elif not args.files_only or args.index_file or any(os.path.lexists(p / ".git") for p in repo.parents):
        raise ValueError("Use the Git root or --files-only for a non-Git directory.")
    package_files = packages(repo, args.root_only, git)
    current, logs = collect_files(repo, package_files, git, errors)
    reply.update(current=current, mode="files" if args.files_only else "plan" if args.plan else "validate")
    if args.files_only:
        if not current:
            errors.append("No project version source found.")
        return
    head = git("rev-parse", "--verify", "HEAD^{commit}").decode().strip()
    oid, version = confirmed_base(git, head, args.base, args.base_version)
    confirmed = oid
    oid, version = recorded_releases(git, oid, version, head, logs, errors,
                                     args.expected_version, args.root_only)
    plan = plan_release(git, head, oid, version, args.expected_version)
    if git("rev-parse", "--verify", "HEAD^{commit}").decode().strip() != head:
        raise ValueError("HEAD changed, inspect history again.")
    reply.update(base=plan.base, base_version=plan.version, head=head,
                 computed=plan.computed, expected=plan.target, breaking=plan.breaking,
                 triggers=list(plan.changes), update_required=bool(plan.changes and current != plan.target))
    if args.plan and current in {None, plan.version}:
        if current in logs.get("CHANGELOG.md", {}):
            record = logs["CHANGELOG.md"][current]
            if (args.base and confirmed == plan.base and record.entries
                    and git("rev-parse", "--is-shallow-repository").strip() == b"true"):
                reply["warnings"] = ["Shallow history: references at the confirmed baseline were not verified."]
            else:
                trace(git, plan, record, errors, new=False, root_only=args.root_only)
        return
    if current != plan.target:
        if not plan.changes:
            errors.append(f"No release-triggering commits found. Expected {plan.version}.")
        else:
            errors.append(f"Project version differs from expected {plan.target}.")
    if "CHANGELOG.md" not in logs:
        errors.append("CHANGELOG.md is missing or lacks valid release headings.")
    for name, records in logs.items():
        if not plan.changes:
            continue
        if name != "CHANGELOG.md" and plan.target in records and records[plan.target].untraced:
            errors.append(f"{name}: new entries need a commit hash and Conventional Commit prefix.")
        if plan.version not in records:
            errors.append(f"{name} must preserve previous release history including {plan.version}.")
        elif plan.target in records and list(records).index(plan.version) != 1:
            errors.append(f"{name} contains intermediate releases in one run.")
    if plan.target in logs.get("CHANGELOG.md", {}):
        trace(git, plan, logs["CHANGELOG.md"][plan.target], errors,
              new=bool(plan.changes), root_only=args.root_only)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--repo", required=True, help="Repository root")
    parser.add_argument("--index-file", help="Confirmed absolute GIT_INDEX_FILE")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--expected-version", help="Explicitly approved release target")
    parser.add_argument("--base", help="Verified baseline commit hash")
    parser.add_argument("--base-version", help="Version at the verified baseline")
    parser.add_argument("--root-only", action="store_true", help="Do not inspect workspace packages")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plan", action="store_true", help="Preview the next version without requiring edits")
    mode.add_argument("--files-only", action="store_true", help="Check local metadata without Git history")
    args = parser.parse_args()
    reply = {"errors": []}
    try:
        validate(args, reply)
    except (OSError, subprocess.SubprocessError, UnicodeError, json.JSONDecodeError):
        reply["errors"].append("Cannot read release metadata or Git history. Check repository, permissions and JSON.")
    except ValueError as exc:
        reply["errors"].append(str(exc))
    reply["valid"] = not reply["errors"]
    reply["status"] = "ok" if reply["valid"] else "invalid"
    if args.json:
        print(json.dumps(reply, ensure_ascii=False))
    else:
        for warning in reply.get("warnings", ()):
            print("[WARNING]", warning)
        for error in reply["errors"]:
            print("[ERROR]", error)
        if "expected" in reply:
            print("Base:", reply["base_version"], "Computed:", reply["computed"], "Target:", reply["expected"])
        if reply["valid"]:
            print("Release check passed:", reply["mode"])
    return int(not reply["valid"])


if __name__ == "__main__":
    sys.exit(main())
