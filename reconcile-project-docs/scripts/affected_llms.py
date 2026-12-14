#!/usr/bin/env python3
"""Find candidate maps for literal paths or both layers of Git changes."""
import argparse
import os
from pathlib import Path
import stat
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import LinkInPath, local_path, report
from git_check import changes, preflight, target
from doc_graph import EXCLUDED, ARCHIVE


def run(args):
    root = Path(args.repo).resolve(strict=True)
    if not root.is_dir() or (root / ".git").is_symlink():
        raise ValueError("expected a project directory with no symlinked Git metadata")
    if not (root / ".git").exists() and any(os.path.lexists(p / ".git") for p in root.parents):
        raise ValueError("pass the Git root and explicit project-relative paths")
    git = None
    explicit = set(args.paths or [])
    names = explicit.copy()
    if (root / ".git").exists() or args.git or not names or args.index_file:
        git, scope = target(root, [], args.index_file)
        if git.root != root:
            raise ValueError("pass the project root, or supply explicit paths outside Git")
        if args.git or not names:
            preflight(git, scope)
            for paths in changes(git, scope, args.git or "working").values():
                names.update(paths)
    excluded = {x.casefold() for x in EXCLUDED | ARCHIVE | set(args.exclude_name)}
    if args.include_agents:
        excluded.discard(".agents")
    primary, parents, skipped, missing = set(), set(), set(), set()
    subjects = {}
    for name in names:
        path = Path(name)
        if path.is_absolute():
            path = path.relative_to(root)
        if ".." in path.parts or not name:
            raise ValueError("invalid relative path")
        mapped = (args.map_agent_skills_to_root and path.parts[:2] == (".agents", "skills")
                  and ".agents" not in args.exclude_name)
        parts = path.parts[1:] if mapped else path.parts
        if any(p.casefold() in excluded or p.casefold().startswith(".env.") for p in parts):
            skipped.add(str(path))
            continue
        try:
            path = local_path(root, path)
        except LinkInPath:
            if name in explicit:
                raise
            skipped.add(str(path))
            continue
        try:
            mode = (root / path).lstat().st_mode
        except (FileNotFoundError, NotADirectoryError):
            mode = 0  # A deletion still affects the nearest surviving map.
        directory = path if stat.S_ISDIR(mode) else path.parent
        if any(os.path.lexists(root / d / ".git") for d in (directory, *directory.parents) if d.parts):
            skipped.add(str(path))
            continue
        # Keep the original source path for Git ignore matching before mapping.
        subjects[path] = Path(".") if mapped else directory
    dirs = set(subjects.values())
    maps = {d / "llms.txt" for directory in dirs
            for d in (directory, *directory.parents)} | {Path("llms.txt")}
    if git:
        candidates = maps | dirs | set(subjects)
        ignored = git("check-ignore", "-z", "--stdin", optional=True,
                      stdin=b"".join(b"./" + os.fsencode(p) + b"\0" for p in sorted(candidates)))
        ignored = {Path(os.fsdecode(p)) for p in ignored.split(b"\0") if p}
        skipped.update(str(p) for p, d in subjects.items() if d in ignored or p in ignored)
        active = {d for p, d in subjects.items() if d not in ignored and p not in ignored}
        dirs = active
        maps -= ignored
    present = {p for p in maps if not (root / p).is_symlink() and (root / p).is_file()}
    if Path("llms.txt") not in present:
        missing.add("llms.txt")
    for directory in dirs:
        chain = [str(d / "llms.txt") for d in (directory, *directory.parents)
                 if d / "llms.txt" in present]
        if chain:
            primary.add(chain[0])
            parents.update(chain[1:])
    return {"status": "review" if missing else "ok",
            "primary": sorted(primary), "parents": sorted(parents - primary),
            "missing": sorted(missing), "excluded": sorted(skipped)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--git", help="working (staged + unstaged + untracked), staged, since:<ref>")
    parser.add_argument("--paths", nargs="+")
    parser.add_argument("--index-file")
    parser.add_argument("--exclude-name", action="append", default=[])
    parser.add_argument("--include-agents", action="store_true")
    parser.add_argument("--map-agent-skills-to-root", action=argparse.BooleanOptionalAction,
                        default=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    return report(args, run)


if __name__ == "__main__":
    sys.exit(main())
