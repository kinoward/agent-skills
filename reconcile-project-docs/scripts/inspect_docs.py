#!/usr/bin/env python3
"""检查文档从指定入口沿已识别链接是否可达，仅输出候选。"""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from doc_graph import Graph, MAP, is_doc, parser, relative, run


def inspect(scope, args):
    documents = {p for p in scope.files if is_doc(p)}
    graph = Graph(scope)
    graph.check(documents)
    entries = {relative(e) for e in args.entry}
    if entries:
        if entries - documents:
            raise ValueError("入口不存在、不在授权范围内或非文档")
    else:
        entries = {MAP, Path("AGENTS.md"), Path("README.md")} & documents
    result = graph.result()
    result["entries"] = sorted(map(str, entries))
    if args.list:
        result["files"] = sorted(map(str, documents))
    if not entries:
        result["unreachable_candidates"] = None
        graph.report(".", "范围内无导航入口，未验证可达性。请按授权指定 --entry", skip=True)
    else:
        visited = set()
        todo = entries.copy()
        while todo:
            node = todo.pop()
            visited.add(node)
            todo.update(graph.edges[node] - visited)
        result["unreachable_candidates"] = sorted(map(str, documents - visited))
    return result


if __name__ == "__main__":
    cli = parser(__doc__)
    cli.add_argument("--entry", action="append", default=[], help="导航起点，可重复。限定读取请用 --paths")
    cli.add_argument("--list", action="store_true", help="同时列出范围内的文档")
    sys.exit(run(cli.parse_args(), inspect))
