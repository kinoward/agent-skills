#!/usr/bin/env python3
"""只读核对 Markdown 任务文件的章节、完成状态、重复项和截止日期。"""
import argparse
from datetime import date
import os
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import report
from doc_graph import prose, relative, Scope

DEFAULT = ["Next", "Backlog", "Blocked", "Done ✓"]
TASK = re.compile(r"^\s*- \[([ xX])\] (.+)")
CHECKBOX = re.compile(r"^\s*[-*+]\s+\[[^\]]*\](?![\[(])")
DUE = re.compile(r"(?<!\S)due:(\S*)")


def validate(text, title, sections):
    if not title.strip() or len(sections) < 2 or len(set(sections)) != len(sections) or not all(sections):
        raise ValueError("需要非空标题及至少两个互不相同的章节，最后一个为完成区")
    errors, seen, headings = [], {}, []
    done = total = 0
    section = None

    def issue(line, message):
        errors.append({"line": line, "message": message})

    if text.partition("\n")[0].rstrip("\r") != "# " + title:
        issue(1, "首行一级标题与指定名称不符，请检查 --title 或文件标题")

    for number, line in prose(text, include_indented=True):
        if line.startswith("## "):
            section = line[3:].strip()
            if section in sections:
                headings.append(section)
            continue
        if line.startswith("# ") and number > 1:
            issue(number, "出现额外的一级标题，请核对任务文件边界")
            section = None
            continue
        task = TASK.match(line)
        if not task or not task[2].strip():
            if CHECKBOX.match(line):
                issue(number, "任务需使用 - [ ] 或 - [x]，并包含任务说明")
            continue
        total += 1
        checked = task[1].lower() == "x"
        done += checked
        if section not in sections:
            issue(number, "任务位于约定章节之外，请核对章节或指定 --sections")
        elif (section == sections[-1]) != checked:
            issue(number, "勾选状态与完成区不一致，请先核实实际完成证据")
        content = task[2].strip()
        if content in seen:
            issue(number, f"与第 {seen[content]} 行任务相同，请核实是否重复")
        else:
            seen[content] = number
        dates = DUE.findall(content)
        if len(dates) > 1:
            issue(number, "同一任务只能有一个截止日期")
        for raw in dates:
            try:
                valid = re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", raw) and date.fromisoformat(raw).year >= 2000
            except ValueError:
                valid = False
            if not valid:
                issue(number, "截止日期须为有效的 due:YYYY-MM-DD，年份不早于 2000")

    if headings != sections:
        issue(0, "所需二级标题缺失、重复或次序错误，请按项目约定核对 --sections")
    return {"status": "invalid" if errors else "ok", "tasks": total, "done": done, "errors": errors}


def check(args):
    root = Path(args.repo).resolve(strict=True)
    if args.todo is None:
        candidates = [p for p in ("TODO.md", "TODOS.md") if os.path.lexists(root / p)]
        if len(candidates) != 1:
            raise ValueError("未找到唯一的 TODO.md 或 TODOS.md，请明确指定任务文件")
        args.todo = candidates[0]
    path = relative(args.todo)
    if path.suffix.lower() not in {".md", ".markdown", ".mdx"}:
        raise ValueError("仅支持项目内的 Markdown 任务文件")
    scope = Scope(root, [path], index_file=args.index_file, files_only=True)
    return {"file": str(path), **validate(scope.read(path), args.title, args.sections)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--repo", required=True, help="项目根目录")
    parser.add_argument("todo", nargs="?", help="相对 --repo 的任务文件，默认选择唯一的 TODO.md 或 TODOS.md")
    parser.add_argument("--title", default="TODO", help="一级标题正文，默认 TODO")
    parser.add_argument("--sections", nargs="+", default=DEFAULT, help="按顺序列出任务区的二级标题正文，最后一个为完成区")
    parser.add_argument("--index-file", help="匹配 GIT_INDEX_FILE 的绝对路径")
    parser.add_argument("--json", action="store_true")
    sys.exit(report(parser.parse_args(), check))
