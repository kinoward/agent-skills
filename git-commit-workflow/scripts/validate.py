#!/usr/bin/env python3
"""只读检查 Conventional Branch 1.1.0 或 Conventional Commits 1.0.0 格式。"""

import argparse
import json
import re
import subprocess
import sys


TRUNKS = {"main", "master", "develop"}
SHORT_PREFIXES = {"feat", "fix", "hotfix", "release", "chore"}
LONG_PREFIXES = {"feature": "feat", "bugfix": "fix"}
AI_PREFIXES = {"ai", "copilot", "cursor", "claude", "codex"}
DESCRIPTION = re.compile(r"[a-z0-9]+(?:[.-][a-z0-9]+)*")

COMMON_TYPES = {"feat", "fix", "perf", "refactor", "docs", "test", "style",
                "build", "ci", "chore", "revert"}
HEADER = re.compile(r"(?P<type>[^\W\d_][\w-]*)(?:\((?P<scope>[^()]+)\))?!?: (?P<summary>\S.*)")
BREAKING_TOKEN = re.compile(r"breaking[ -]change(?:\s*[:#]|\s*$)", re.IGNORECASE)
BREAKING_FOOTER = re.compile(r"BREAKING[ -]CHANGE: \S.*")
TRAILER = re.compile(r"[\w-]+(?:: | #)\S")


def validate_branch(name: str) -> tuple[list[str], list[str]]:
    warnings = []
    if name in TRUNKS:
        return [], warnings
    prefix, _, description = name.partition("/")
    if prefix not in SHORT_PREFIXES | LONG_PREFIXES.keys() | AI_PREFIXES:
        return ["使用 Conventional Branch 1.1.0 支持的前缀或主干名。"], warnings
    if not DESCRIPTION.fullmatch(description):
        return ["分支描述只允许小写字母和数字，以单个连字符或点分隔。"], warnings
    # 规范允许的名称仍可能被 Git 拒绝，例如以 .lock 结尾的引用。
    result = subprocess.run(["git", "check-ref-format", "refs/heads/" + name],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if result.returncode:
        return ["Git 不接受该分支引用名称。"], warnings
    if prefix in LONG_PREFIXES:
        warnings.append(f"长前缀符合规范，新分支优先使用 {LONG_PREFIXES[prefix]}/。")
    if prefix in AI_PREFIXES:
        warnings.append("AI 来源前缀符合规范，新分支优先使用用途前缀。")
    return [], warnings


def validate_message(text: str) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    if "\0" in text:
        return ["提交信息不能包含 NUL。"], warnings
    text = text.replace("\r\n", "\n")
    lines = text.split("\n")
    if any(ch in text for ch in ("\v", "\f", "\x1c", "\x1d", "\x1e", "\r")):
        return ["提交信息中含异常控制字符，请使用常规换行。"], warnings
    header = lines[0] if lines else ""
    match = HEADER.fullmatch(header)
    if not match or (match["scope"] and not match["scope"].strip()):
        return ["标题应为 type(scope)!: description，scope 和 ! 可选。"], warnings
    if len(lines) > 1 and lines[1].strip():
        errors.append("标题与正文或脚注之间须空一行。")
    if match["type"].lower() not in COMMON_TYPES:
        warnings.append("自定义类型须符合项目约定。")
    if match["type"] != match["type"].lower():
        warnings.append("建议使用小写类型。")
    if len(header) > 72:
        warnings.append("标题超过 72 个字符，建议缩短。")
    if header.rstrip().endswith("."):
        warnings.append("标题末尾建议省略句号。")

    # 正文可自由书写。只识别有明确语法的破坏性标记，允许脚注连续排列和多行值。
    in_footers = False
    for i, line in enumerate(lines[2:], 2):
        after_blank = not lines[i - 1].strip()
        if BREAKING_TOKEN.match(line):
            if not BREAKING_FOOTER.fullmatch(line):
                errors.append(f"第 {i + 1} 行须使用 BREAKING CHANGE: 或 BREAKING-CHANGE: 加空格及说明。")
            if not after_blank and not in_footers:
                errors.append(f"第 {i + 1} 行与正文之间须空一行。")
            in_footers = True
        elif after_blank:
            in_footers = bool(TRAILER.match(line))
    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    branch = modes.add_parser("branch", help="检查一个分支名")
    branch.add_argument("name")
    message = modes.add_parser("message", help="检查 UTF-8 提交信息，不回显原文")
    message.add_argument("--stdin", required=True, action="store_true")
    for mode in (branch, message):
        mode.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        if args.mode == "branch":
            errors, warnings = validate_branch(args.name)
        else:
            errors, warnings = validate_message(sys.stdin.buffer.read().decode("utf-8"))
    except UnicodeDecodeError:
        parser.error("提交信息须使用 UTF-8 编码。")
    except OSError as exc:
        parser.error(f"无法读取输入或运行 Git，系统错误码 {exc.errno}。")
    if args.json:
        print(json.dumps({"valid": not errors, "errors": errors, "warnings": warnings},
                         ensure_ascii=False))
    else:
        for issue in warnings:
            print("建议", issue, file=sys.stderr)
        for issue in errors:
            print("错误", issue, file=sys.stderr)
        if not errors:
            print("格式检查通过")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
