#!/usr/bin/env python3
"""只读汇总一个 Git 工作树。路径相对于仓库根目录，远端信息仅来自本地引用。"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def git(repo, *args):
    # 避免状态查询刷新索引、启动 fsmonitor 或触发按需取回对象。
    return subprocess.run(
        ["git", "--no-optional-locks", "--no-pager", "-c", "core.fsmonitor=false",
         "-c", "diff.autoRefreshIndex=false", "-C", str(repo), *args],
        env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0",
                 GIT_NO_REPLACE_OBJECTS="1"),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
    ).stdout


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


def worktrees(root):
    raw = git(root, "worktree", "list", "--porcelain", "-z")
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


def inspect(repo):
    root = Path(os.fsdecode(git(repo, "rev-parse", "--show-toplevel").removesuffix(b"\n")))
    git_dir = Path(os.fsdecode(git(root, "rev-parse", "--absolute-git-dir").removesuffix(b"\n")))
    state = {k: [] for k in ("staged", "modified", "untracked", "conflicts", "deleted", "renamed")}
    entries = git(root, "ls-files", "--stage", "-z")
    # 只比较暂存条目。工作树内容变化不一定改变此摘要。
    state["index_sha256"] = hashlib.sha256(entries).hexdigest()
    submodules = {os.fsdecode(item.split(b"\t", 1)[1]): None
                  for item in entries.split(b"\0") if item.startswith(b"160000 ")}
    output = git(root, "status", "--porcelain=v2", "--branch", "--ahead-behind",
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
    # 让 Git 定位实际索引，兼顾关联工作树、子模块及 GIT_INDEX_FILE。
    index = git(root, "rev-parse", "--path-format=absolute", "--git-path", "index").removesuffix(b"\n")
    lock = Path(os.fsdecode(index + b".lock"))
    return {
        "root": str(root),
        "index_locked": lock.is_symlink() or lock.exists(),
        "branch": None if branch == "(detached)" else branch,
        "head": None if head == "(initial)" else head,
        "upstream": headers.get("branch.upstream"), "ahead": ahead, "behind": behind,
        "operation": operation(git_dir), **state, "worktrees": worktrees(root),
        "submodules": [{"path": k, "status": v} for k, v in submodules.items()],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--json", action="store_true", help="输出紧凑 JSON")
    args = parser.parse_args()
    try:
        report = inspect(args.repo)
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
