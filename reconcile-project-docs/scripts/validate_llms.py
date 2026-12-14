#!/usr/bin/env python3
"""验证 llms.txt 的覆盖范围、章节、链接和锚点。"""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from doc_graph import Graph, MAP, parser, relative, run

SECTIONS = ("Key Files", "Boundaries", "Validation", "Related")


def validate(scope, args):
    graph = Graph(scope)
    maps = {p for p in scope.files if p.name == MAP.name}
    modules = {relative(m) for m in args.module}
    if args.coverage != "modules" and modules:
        raise ValueError("--module 只适用于 modules 模式")
    expected = {MAP} if scope.selected(MAP) else set()
    if args.coverage == "all":
        expected.update(d / MAP for d in scope.dirs)
    for d in modules:
        if not scope.selected(d / MAP) or scope.excluded_path(d):
            raise ValueError("指定模块地图不在检查范围内")
        expected.add(d / MAP)
    for p in sorted(expected - maps):
        graph.report(p, "缺少所需地图，请核对覆盖约定及忽略规则")
    if args.coverage == "root":
        for p in sorted(maps - {MAP}):
            graph.report(p, "出现根目录以外的地图，请核对项目约定")
    if not expected and not maps:
        graph.report(".", "范围内无待查地图，未检查覆盖", skip=True)

    required = ["## " + s.removeprefix("## ").strip() for s in (args.section or SECTIONS)]
    for path in sorted(maps):
        page = graph.page(path)
        if not page.titles or not page.titles[0].startswith("# "):
            graph.report(path, "首个标题应为一级标题", 1)
        lines = page.header
        if len(lines) < 3 or not lines[0].startswith("# ") or lines[1] or not lines[2].startswith("> "):
            graph.report(path, "请在首行给出一级标题、空一行、第三行用 > 给出概述", 1)
        for section in required:
            if page.titles.count(section) != 1:
                graph.report(path, f"{section} 缺失或重复，请核对项目栏目")
    graph.check(maps)
    return {**graph.result(), "coverage": args.coverage, "expected": len(expected)}


if __name__ == "__main__":
    cli = parser(__doc__)
    cli.add_argument("--coverage", choices=("modules", "root", "all"), default="modules",
                     help="根及指定模块 / 仅根 / 所有非排除目录")
    cli.add_argument("--module", action="append", default=[], help="独立模块目录，可重复")
    cli.add_argument("--section", action="append", default=[], help="指定应存在的二级标题，可重复，取代默认列表")
    sys.exit(run(cli.parse_args(), validate))
