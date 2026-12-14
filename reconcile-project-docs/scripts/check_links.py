#!/usr/bin/env python3
"""离线检查 Markdown 与 llms.txt 的本地链接和锚点。"""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from doc_graph import Graph, is_doc, parser, run


def check(scope, args):
    graph = Graph(scope)
    graph.check(p for p in scope.files if is_doc(p))
    return graph.result()


if __name__ == "__main__":
    sys.exit(run(parser(__doc__).parse_args(), check))
