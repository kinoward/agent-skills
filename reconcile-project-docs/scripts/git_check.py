#!/usr/bin/env python3
"""Read a literal Git scope. A baseline binds HEAD, branch, index entries and scope."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_read import GitReader, UnsafeContext
from common import local_path, report


DIFF = ("diff", "--no-renames", "--no-ext-diff", "--no-textconv", "--ignore-submodules=all")


def named(git, *args):
    return [os.fsdecode(item) for item in git(*args).split(b"\0") if item]


def changes(git, scope, mode="working"):
    flags = []
    if mode.startswith("since:"):
        ref = mode[6:]
        commit = git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip()
        flags = [commit.decode("ascii")]
    elif mode not in ("working", "staged"):
        raise ValueError("use working, staged or since:<ref>")
    staged = named(git, *DIFF, "--cached", "--name-only", "-z", *scope)
    if mode == "staged":
        return {"staged": staged}
    modified = named(git, *DIFF, "--name-only", "-z", *flags, *scope)
    untracked = named(git, "ls-files", "--others", "--exclude-standard", "-z", *scope)
    return {"staged": staged, "modified": modified, "untracked": untracked}


def preflight(git, scope):
    entries = git("ls-files", "--stage", "-z", *scope)
    records = entries.rstrip(b"\0").split(b"\0") if entries else []
    # Never ask diff to recurse into child repositories. Report skipped links.
    submodules = [os.fsdecode(row.partition(b"\t")[2]) for row in records
                  if row.startswith(b"160000 ")]
    config = git("config", "--null", "--name-only", "--get-regexp",
                 r"^filter\..*\.(clean|process)$", optional=True)
    drivers = {key[7:key.rfind(b".")] for key in config.split(b"\0") if key}
    if drivers and records:
        paths = b"".join(row.partition(b"\t")[2] + b"\0" for row in records)
        attrs = git("check-attr", "-z", "--stdin", "filter", stdin=paths)
        fields = attrs.removesuffix(b"\0").split(b"\0")
        if len(fields) != 3 * len(records) or drivers.intersection(fields[2::3]):
            raise UnsafeContext("active Git clean/process filter, use a supplied patch instead")
    return entries, submodules


def target(repo, paths, index_file):
    base = Path(repo).resolve(strict=True)
    reader = GitReader(base, index_file)
    relative = base.relative_to(reader.root)
    limits = sorted({str(relative / local_path(base, path)) for path in paths or ["."]})
    return reader, ["--", *limits]


def identity(git, scope):
    entries, skipped = preflight(git, scope)
    head = git("rev-parse", "--quiet", "--verify", "HEAD", optional=True).strip()
    branch = git("symbolic-ref", "--quiet", "HEAD", optional=True).rstrip(b"\n")
    context = dict(root=str(git.root), git_dir=str(git.git_dir), index=str(git.index),
                   paths=scope[1:], head=head.decode("ascii") or None,
                   branch=os.fsdecode(branch) or None)
    key = json.dumps(context, sort_keys=True).encode("ascii")
    operations = [marker for marker in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD",
                                        "REBASE_HEAD", "rebase-apply", "rebase-merge",
                                        "sequencer", "BISECT_LOG")
                  if os.path.lexists(git.git_dir / marker)]
    context.update(operations=operations, baseline=hashlib.sha256(key + b"\0" + entries).hexdigest(),
                   index_locked=os.path.lexists(str(git.index) + ".lock"),
                   conflicts=sorted({os.fsdecode(line.partition(b"\t")[2])
                                     for line in entries.split(b"\0") if line
                                     and not line.partition(b"\t")[0].endswith(b" 0")}),
                   skipped_submodules=skipped)
    return context


def run(args):
    git, scope = target(args.repo, args.paths, args.index_file)
    before = identity(git, scope)
    result = dict(before, status="ok")
    if args.check is not None and before["baseline"] != args.check:
        return dict(result, status="changed", reason="HEAD, branch, worktree, index or scope changed")
    if before["conflicts"] or before["index_locked"] or before["operations"]:
        return dict(result, status="blocked", reason="check pending Git operations, locks and conflicts before editing")
    result.update(changes(git, scope))
    if args.check is not None:
        for layer, options in (("unstaged", []), ("staged", ["--cached"])):
            try:
                git(*DIFF, "--check", *options, *scope)
            except subprocess.CalledProcessError as exc:
                if exc.returncode != 2 or not exc.stdout or exc.stderr:
                    raise
                result.setdefault("whitespace_issues", []).append(layer)
                result["status"] = "review"
    # Catch concurrent updates to identity or staging during the check.
    if before != identity(git, scope):
        return dict(result, status="changed", reason="baseline changed during inspection")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-C", "--repo", default=".")
    parser.add_argument("--check", metavar="BASELINE")
    parser.add_argument("--index-file")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("paths", nargs="*")
    args = parser.parse_args()
    return report(args, run)


if __name__ == "__main__":
    sys.exit(main())
