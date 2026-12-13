#!/usr/bin/env python3
"""初筛暂存变更的完整文本，不含工作区版本。仅报告路径、风险类型及行号。"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_read import GitReader


MAX_BYTES = 1024 * 1024
PRIVATE_KEY = re.compile(rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----")
TOKEN = re.compile(rb"\b(?:gh[pousr]_[a-zA-Z0-9]{30,}|github_pat_[a-zA-Z0-9_]{40,}|"
                   rb"AKIA[A-Z0-9]{16}|sk-(?:proj-)?[a-zA-Z0-9_-]{32,})\b")
SOURCE_SUFFIXES = {
    ".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts",
    ".go", ".rs", ".java", ".kt", ".rb", ".php", ".cs", ".swift", ".c", ".cpp",
}
FIELD = re.compile(
    rb"""(?x)(?:
        (?:\b|_)(?i:password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key)
        | (?<=[A-Za-z0-9])(?:Password|Passwd|Secret|Token|ApiKey|APIKey|AccessKey|PrivateKey)
    )["']?"""
)
# 配置值可能以等号开头，代码中的 == 和 === 则不是赋值。
ASSIGNMENT = re.compile(rb"(?:\s*(?::=|[:=])(?![=>])|(?P<double>=(?==\S)))[ \t]*")
NEXT_FIELD = re.compile(rb"(?:export[ \t]+)?[\w.-]+[ \t]*=(?!=)")
YAML_CONTINUATION = re.compile(rb"(?:(?:#[^\r\n]*)?\r?\n[ \t]*)+")
YAML_FIELD = re.compile(rb"""(?:[\w.-]+|"[^"\r\n]+"|'[^'\r\n]+')[ \t]*:(?=\s|$)""")
NONSPACE = re.compile(rb"\S")
# 只豁免完整的空值或引用，避免把含默认值的表达式当成单纯引用。
# 紧邻值的 # 和 // 也可能是值的一部分。仅将空白后的标记当作注释。
VALUE_END = rb"(?=[ \t]*(?:$|[\r\n,;})\]])|[ \t]+(?:[#]|//))"
REFERENCE = re.compile(
    rb"""(?x)(?:None|null|undefined|\$\{[A-Za-z_]\w*\}|process\.env\.[A-Za-z_]\w*
    | (?:process\.env|os\.environ)\[\s*(["'])[A-Za-z_]\w*\1\s*\]
    | (?:os\.getenv|os\.environ\.get)\(\s*(["'])[A-Za-z_]\w*\2\s*\)
    )""" + VALUE_END + rb"(?!(?:[ \t]*//[^\r\n]*)?\s*(?:\?\?|\|\||or\b|\+))"
)
LITERAL = re.compile(
    rb"""(?x)(?: "([^"]*)" | '([^']*)' | `([^`]*)` | ([^\s"'`(){};,]+) )""" + VALUE_END
)
LITERAL_DEFAULT = re.compile(
    rb"""(?x)(?:\(\s*)?(?:process\.env(?:\.\w+|\[\s*["']\w+["']\s*\])
    (?:[ \t]*//[^\r\n]*)?\s*(?:\?\?|\|\|)
    | (?:os\.getenv|os\.environ\.get)\(\s*["']\w+["']\s*(?:,|\)\s+or\b))
    \s*["'`][^"'`\s]"""
)
PLACEHOLDER = re.compile(
    rb"(?i)(?:<[\w .-]+>|\$\{[a-z_]\w*\}|\$[a-z_]\w*|x+|\*+|"
    rb"(?:your|example|sample|dummy|placeholder)(?:[_-](?:api[_-]?)?(?:key|token|password|secret))?"
    rb"(?:[_-]here)?|replace[_-]?me|change[_-]?me)"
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


def assignment_risk(data, field_end, is_source, is_yaml):
    operator = ASSIGNMENT.match(data, field_end)
    if not operator or (is_source and operator["double"]):
        return None
    start = operator.end()
    if start == len(data):
        return None
    if is_yaml and operator.group().strip() == b":":
        continuation = YAML_CONTINUATION.match(data, start)
        if continuation:
            start = continuation.end()
            if start == len(data) or YAML_FIELD.match(data, start):
                return None
    if data[start] in b"\r\n":
        following = NONSPACE.search(data, start)
        if not following:
            return None
        if (not is_source and operator.group().strip() == b"="
                and NEXT_FIELD.match(data, following.start())):
            return None
        start = following.start()
    if data[start - 1:start].isspace() and data.startswith(b"#", start):
        return None
    if LITERAL_DEFAULT.match(data, start):
        return "possible-credential"
    if REFERENCE.match(data, start):
        return None
    literal = LITERAL.match(data, start)
    if literal:
        value = literal[literal.lastindex].strip()
        if not value or PLACEHOLDER.fullmatch(value):
            return None
        if literal[4] and (re.fullmatch(rb"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+", value)
                           or is_source and re.fullmatch(rb"[A-Za-z_]\w*", value)):
            return "credential-expression"
        return "possible-credential"
    if data.startswith(b"${", start):
        return "possible-credential"
    return "credential-expression"


def content_risks(data, path):
    # 只报告每类首次匹配。模板文件也要检查，不能仅凭名称放行。
    seen = set()
    suffix = PurePosixPath(path).suffix.lower()
    is_source = suffix in SOURCE_SUFFIXES
    is_yaml = suffix in {".yaml", ".yml"}
    offset = 0
    for number, line in enumerate(data.splitlines(keepends=True), 1):
        if PRIVATE_KEY.search(line):
            reasons = ("private-key",)
        elif TOKEN.search(line):
            reasons = ("token-pattern",)
        else:
            # 只在本行找字段，操作符、值和默认值可以续行。行号始终指向字段。
            reasons = (assignment_risk(data, offset + match.end(), is_source, is_yaml)
                       for match in FIELD.finditer(line))
        for reason in reasons:
            if reason and reason not in seen:
                seen.add(reason)
                yield reason, number
        offset += len(line)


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


def scan(repo, index_file=None):
    git = GitReader(repo, index_file)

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
            for reason, number in content_risks(chunk, path):
                severity = "review" if reason == "credential-expression" else "block"
                findings.append({"path": path, "severity": severity,
                                 "reason": reason, "line": number})

    status = "review" if findings else "ok"
    if any(item["severity"] == "block" for item in findings):
        status = "blocked"
    return dict(status=status, checked=checked, scanned=scanned,
                findings=findings, skipped=skipped)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--index-file", type=Path, help="核准与 GIT_INDEX_FILE 一致的绝对路径")
    parser.add_argument("--staged", action="store_true", required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        report = scan(args.repo, args.index_file)
    except subprocess.CalledProcessError as exc:
        # 不转发可能带有敏感参数或文件内容的 Git 错误输出。
        operation = exc.cmd[exc.cmd.index("-C") + 2]
        report = {"status": "error", "error": f"git {operation} failed", "git_exit": exc.returncode}
    except (OSError, RuntimeError) as exc:
        report = {"status": "error", "error": type(exc).__name__}
    except ValueError as exc:
        report = {"status": "error", "error": str(exc)}
    print(json.dumps(report, indent=None if args.json else 2))
    return {"ok": 0, "blocked": 1, "review": 1, "error": 2}[report["status"]]


if __name__ == "__main__":
    sys.exit(main())
