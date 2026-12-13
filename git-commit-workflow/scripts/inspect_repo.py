#!/usr/bin/env python3
"""只读汇总一个 Git 工作树。路径相对于仓库根目录，远端信息仅来自本地引用。"""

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


def operation(git_dir):
    # 使用当前工作树的 git-dir，不假设 .git 是目录或与其他工作树共用。
    for marker, action in (
        ("rebase-apply/applying", "am"), ("rebase-apply", "rebase"),
        ("rebase-merge", "rebase"), ("MERGE_HEAD", "merge"),
        ("CHERRY_PICK_HEAD", "cherry-pick"), ("REVERT_HEAD", "revert"),
        ("sequencer", "sequencer"), ("BISECT_LOG", "bisect"),
    ):
        if (git_dir / marker).exists():
            return action
    return None


def worktrees(git):
    raw = git("worktree", "list", "--porcelain", "-z")
    result = []
    for record in raw.removesuffix(b"\0\0").split(b"\0\0"):
        fields = {}
        for line in record.split(b"\0"):
            key, _, value = line.partition(b" ")
            fields[key] = os.fsdecode(value)
        row = {"path": fields[b"worktree"], "branch": None}
        if b"branch" in fields:
            row["branch"] = fields[b"branch"].removeprefix("refs/heads/")
        for flag in ("bare", "detached", "locked", "prunable"):
            if flag.encode() in fields:
                row[flag] = True
        result.append(row)
    return result


def preflight_status(git, entries):
    """Check active clean/process drivers before status visits the worktree."""
    configured = git("config", "--null", "--name-only", "--get-regexp",
                     r"^filter\..*\.(clean|process)$", optional=True)
    drivers = {key[7:key.rfind(b".")] for key in configured.split(b"\0") if key}
    if drivers and entries:
        names = b"".join(e.partition(b"\t")[2] + b"\0" for e in entries.split(b"\0") if e)
        attrs = git("check-attr", "-z", "--stdin", "filter", stdin=names)
        values = attrs.removesuffix(b"\0").split(b"\0")
        if len(values) != 3 * names.count(b"\0") or drivers.intersection(values[2::3]):
            raise UnsafeContext("工作树可能运行外部 Git 过滤器，已停止状态检查。")

    links = {os.fsdecode(e.partition(b"\t")[2]): None for e in entries.split(b"\0")
             if e.startswith(b"160000 ")}
    for rel in links:
        path = git.root / rel
        if path.resolve() != path or git.root not in path.parents:
            raise UnsafeContext("无法核实子模块路径。")
        if os.path.lexists(path / ".git"):
            child = GitReader(path, submodule=True)
            preflight_status(child, child("ls-files", "--stage", "-z"))
    return links


def inspect(repo, index_file=None):
    git = GitReader(repo, index_file)
    state = {k: [] for k in ("staged", "modified", "untracked", "conflicts", "deleted", "renamed")}
    entries = git("ls-files", "--stage", "-z")
    # 只比较暂存条目。工作树内容变化不一定改变此摘要。
    state["index_sha256"] = hashlib.sha256(entries).hexdigest()
    submodules = preflight_status(git, entries)
    output = git("status", "--porcelain=v2", "--branch", "--ahead-behind",
                 "--renames", "--untracked-files=all", "--ignore-submodules=none", "-z")
    headers = {}
    records = iter(output.removesuffix(b"\0").split(b"\0"))
    for raw in records:
        line = os.fsdecode(raw)
        kind = line[0]
        if kind == "#":
            _, key, value = line.split(" ", 2)
            headers[key] = value
        elif kind == "?":
            state["untracked"].append(line[2:])
        elif kind == "u":
            state["conflicts"].append(line.split(" ", 10)[10])
        elif kind in ("1", "2"):
            # porcelain v2 -z 的重命名记录先给新路径，下一条才是原路径。
            _, xy, sub, *_, path = line.split(" ", 8 if kind == "1" else 9)
            if xy[0] != ".":
                state["staged"].append(path)
            if xy[1] != ".":
                state["modified"].append(path)
            if "D" in xy:
                state["deleted"].append(path)
            if kind == "2":
                state["renamed"].append({"from": os.fsdecode(next(records)), "to": path})
            if sub.startswith("S"):
                submodules[path] = sub

    branch, head = headers["branch.head"], headers["branch.oid"]
    ahead = behind = None
    if "branch.ab" in headers:
        plus, minus = headers["branch.ab"].split()
        ahead, behind = int(plus), -int(minus)
    lock = Path(str(git.index) + ".lock")
    return {
        "root": str(git.root), "git_dir": str(git.git_dir), "index": str(git.index),
        "index_locked": lock.is_symlink() or lock.exists(),
        "branch": None if branch == "(detached)" else branch,
        "head": None if head == "(initial)" else head,
        "upstream": headers.get("branch.upstream"), "ahead": ahead, "behind": behind,
        "operation": operation(git.git_dir), **state, "worktrees": worktrees(git),
        "submodules": [{"path": k, "status": v} for k, v in submodules.items()],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--index-file", type=Path, help="核准与 GIT_INDEX_FILE 一致的绝对路径")
    parser.add_argument("--json", action="store_true", help="输出紧凑 JSON")
    args = parser.parse_args()
    try:
        report = inspect(args.repo, args.index_file)
    except UnsafeContext as error:
        print(error, file=sys.stderr)
        return 2
    except (OSError, RuntimeError) as error:
        print(f"无法核实 Git 上下文（{type(error).__name__}）。", file=sys.stderr)
        return 2
    except subprocess.CalledProcessError as error:
        # 仓库配置、过滤器或子进程的原始 stderr 可能带远端凭据。
        command = error.cmd[error.cmd.index("-C") + 2]
        print(f"git {command} 失败（退出码 {error.returncode}），请检查工作树路径、仓库状态和 Git 版本。", file=sys.stderr)
        return error.returncode
    print(json.dumps(report, indent=None if args.json else 2,
                     separators=(",", ":") if args.json else None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
