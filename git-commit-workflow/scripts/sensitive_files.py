#!/usr/bin/env python3
"""初筛暂存变更的完整文本，不含工作区版本。仅报告路径、风险类型及行号。"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import PurePosixPath


MAX_BYTES = 1024 * 1024
PRIVATE_KEY = re.compile(rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----")
TOKEN = re.compile(rb"\b(?:gh[pousr]_[a-zA-Z0-9]{30,}|github_pat_[a-zA-Z0-9_]{40,}|"
                   rb"AKIA[A-Z0-9]{16}|sk-(?:proj-)?[a-zA-Z0-9_-]{32,})\b")
ASSIGNMENT = re.compile(
    rb"""(?ix)(?:\b|_)(?:password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key)
    ["']?\s*[:=]\s* (?: "([^"]+)" | '([^']+)' | ([^\s"'(){};,]+)(?=\s*(?:$|[,;#}])) )"""
)
PLACEHOLDER = re.compile(
    rb"(?i)^(?:<.*>|\$\{.*\}|\$[a-z0-9_]+|x+|\*+|your[_-].*|"
    rb"(?:example|sample|dummy|placeholder|replace[_-]?me|change[_-]?me)(?:[_-].*)?)$"
)


def path_risks(path):
    p = PurePosixPath(path.lower())
    if (p.name == ".env" or p.name.startswith(".env.")) and p.suffix not in (
        ".example", ".sample", ".template", ".dist"
    ):
        yield "environment-file"
    if p.name in {"credentials.json", "id_rsa", "id_ed25519", ".netrc", ".npmrc"} or (
        p.suffix in {".pem", ".key", ".pfx", ".p12"}
    ):
        yield "credential-file"
    if p.name == ".ds_store" or p.suffix in {".log", ".tmp"} or (
        {"node_modules", "coverage", "build", "dist", "__pycache__"} & set(p.parts)
    ):
        yield "possible-artifact"


def content_risks(data):
    # 只报告每类首次匹配。模板文件也要检查，不能仅凭名称放行。
    seen = set()
    for number, line in enumerate(data.splitlines(), 1):
        if PRIVATE_KEY.search(line):
            reason = "private-key"
        elif TOKEN.search(line):
            reason = "token-pattern"
        elif any(not PLACEHOLDER.fullmatch(match[match.lastindex].strip())
                 for match in ASSIGNMENT.finditer(line)):
            reason = "possible-credential"
        else:
            continue
        if reason not in seen:
            seen.add(reason)
            yield reason, number


def staged_contents(git, blobs):
    """先查大小，再按批读取，避免把大型二进制文件载入内存。"""
    if not blobs:
        return
    sizes = git("cat-file", "--batch-check=%(objectsize)",
                stdin=b"".join(oid + b"\n" for _, oid in blobs)).splitlines()
    if len(sizes) != len(blobs) or not all(size.isdigit() for size in sizes):
        raise ValueError("incomplete Git object metadata")
    small = []
    for (path, oid), size in zip(blobs, sizes):
        if int(size) > MAX_BYTES:
            yield path, None
        else:
            small.append((path, oid, int(size)))
    for start in range(0, len(small), 32):
        batch = small[start:start + 32]
        data = git("cat-file", "--batch", stdin=b"".join(oid + b"\n" for _, oid, _ in batch))
        offset = 0
        for path, oid, size in batch:
            header = oid + b" blob " + str(size).encode() + b"\n"
            end = offset + len(header) + size
            if not data.startswith(header, offset) or data[end:end + 1] != b"\n":
                raise ValueError("incomplete Git object data")
            yield path, data[offset + len(header):end]
            offset = end + 1


def scan(repo):
    def git(*args, stdin=b""):
        return subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false",
             "-c", "diff.autoRefreshIndex=false", "-C", repo, *args],
            input=stdin, capture_output=True, check=True,
            env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1"),
        ).stdout

    # 用索引中的对象 ID 读取，避免跟随链接、读取工作树或把路径解释成修订表达式。
    raw = git("diff", "--cached", "--raw", "-z", "--no-abbrev", "--no-renames", "--no-relative",
              "--no-ext-diff", "--no-textconv", "--ignore-submodules=none",
              "--ita-invisible-in-index", "--")
    records = iter(raw.split(b"\0")[:-1])
    findings, skipped, blobs = [], [], []
    checked = scanned = 0

    def skip(path, reason, severity="review"):
        skipped.append({"path": path, "reason": reason})
        if severity:
            findings.append({"path": path, "reason": reason, "severity": severity})

    for header in records:
        path = os.fsdecode(next(records))
        _, mode, _, oid, status = header.split()
        checked += 1
        if status == b"D":
            skip(path, "deleted", None)
            continue
        for reason in path_risks(path):
            findings.append({"path": path, "reason": reason, "severity": "review"})
        if status == b"U":
            skip(path, "unmerged", "block")
        elif mode == b"160000":
            skip(path, "gitlink")
        elif mode == b"120000":
            skip(path, "symlink")
        else:
            blobs.append((path, oid))

    for path, chunk in staged_contents(git, blobs):
        if chunk is None:
            skip(path, "large-file")
        elif b"\0" in chunk:
            skip(path, "binary")
        else:
            scanned += 1
            for reason, number in content_risks(chunk):
                findings.append({"path": path, "severity": "block",
                                 "reason": reason, "line": number})

    status = "review" if findings else "ok"
    if any(item["severity"] == "block" for item in findings):
        status = "blocked"
    return dict(status=status, checked=checked, scanned=scanned,
                findings=findings, skipped=skipped)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--staged", action="store_true", required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        report = scan(args.repo)
    except subprocess.CalledProcessError as exc:
        # 不转发可能带有敏感参数或文件内容的 Git 错误输出。
        operation = exc.cmd[exc.cmd.index("-C") + 2]
        report = {"status": "error", "error": f"git {operation} failed", "git_exit": exc.returncode}
    except (OSError, ValueError) as exc:
        report = {"status": "error", "error": str(exc)}
    print(json.dumps(report, indent=None if args.json else 2))
    return {"ok": 0, "blocked": 1, "review": 1, "error": 2}[report["status"]]


if __name__ == "__main__":
    sys.exit(main())
