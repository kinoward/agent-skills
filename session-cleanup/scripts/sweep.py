#!/usr/bin/env python3
"""Inspect explicit resources and execute a previously reviewed JSON plan."""
import argparse
import json
import sys
from pathlib import Path

# Under -I only import siblings of this installed script, never caller modules.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cleanup
import inventory
import processes
import verification
from protection import Policy, canonical, overlaps


def parser():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = p.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("scan", "summarize explicit directories, including ignored artifacts"),
        ("check", "inspect exact paths and all descendants"),
        ("processes", "inspect selected PIDs"),
        ("plan", "build a read-only plan for explicit paths OR processes"),
        ("apply", "take a reviewed plan on stdin and execute it"),
        ("verify", "recheck an apply receipt on stdin"),
    ):
        s = sub.add_parser(name, help=help_text, allow_abbrev=False)
        s.add_argument("--json", action="store_true", help="machine-readable output")
        if name in ("scan", "check", "plan"):
            s.add_argument("--keep", action="append", default=[], metavar="GLOB")
            s.add_argument("--protect-root", action="append", default=[], metavar="DIR")
            s.add_argument("--scratch", metavar="DIR", help="one verified Orca scratch session")
        if name in ("scan", "check"):
            s.add_argument("paths", nargs="+")
        if name == "scan":
            s.add_argument("--limit", type=int, default=30)
        if name == "check":
            s.add_argument("--temporary-repo", action="store_true")
        if name == "processes":
            s.add_argument("pids", nargs="+", type=int)
        if name == "plan":
            s.add_argument("--root", help="enclosing directory for this file plan")
            s.add_argument("--reason", required=True, help="task evidence without secrets")
            for option in ("trash", "remove", "repo", "watch", "stop"):
                s.add_argument("--" + option, action="append", default=[],
                               type=int if option == "stop" else str,
                               metavar="PID" if option == "stop" else "PATH")
            s.add_argument("--whole-tree", action="store_true",
                           help="confirm every selected directory was reviewed in full")
        if name == "apply":
            s.add_argument("--execute", required=True, metavar="PLAN_ID",
                           help="full id from the trusted, reviewed plan")
            s.add_argument("--allow-permanent", action="store_true",
                           help="only with authority to permanently remove each --remove target")
    return p


def dispatch(args):
    op = args.command
    if op in ("apply", "verify"):
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        if op == "apply":
            return cleanup.execute(data, args.execute, args.allow_permanent)
        return dict(type="verification", issues=verification.verify(data),
                    previous_issues=data["issues"], results=data["results"])
    if op == "processes":
        return dict(type=op, results=[processes.inspect_process(pid) for pid in args.pids])
    rules = dict(keep=args.keep, protect=args.protect_root, scratch=args.scratch)
    if op == "plan":
        actions = [(a, p) for a in ("trash", "repo", "remove") for p in getattr(args, a)]
        return cleanup.build(args.root, actions, args.stop, args.reason, rules,
                             args.whole_tree, args.watch)
    policy = Policy(**rules)
    if op == "check":
        return dict(type=op, results=[inventory.check(p, policy, args.temporary_repo)
                                      for p in args.paths])
    if args.limit < 0:
        raise ValueError("negative limit")
    roots = []
    for path in args.paths:
        p = canonical(path)
        if any(overlaps(p, x) for x in roots):
            raise ValueError("select non-overlapping roots")
        roots.append(p)
    return dict(type=op, scopes=[inventory.scan(p, policy, args.limit) for p in roots])


def incomplete(data):
    return (data.get("issues") or data.get("previous_issues")
            or any(r.get("status", r.get("state")) in ("failed", "review", "protected", "preserved")
                   for r in data.get("results", []))
            or any(s["unreadable"] or s["git"]["state"] == "review" for s in data.get("scopes", [])))


def display(data, as_json):
    if as_json:
        print(json.dumps(data, separators=(",", ":"), sort_keys=True))
        return
    # Keep unusual filenames escaped even in human-oriented output.
    def line(obj):
        print(json.dumps(obj, ensure_ascii=False, sort_keys=True))
    if data.get("id"):
        print("PLAN", data["id"], "(read only)")
    for scope in data.get("scopes", []):
        line({k: v for k, v in scope.items() if k != "shown"})
        for row in scope["shown"]:
            line(row)
    for key in ("items", "results", "issues", "previous_issues"):
        for row in data.get(key, []):
            line(row)
    if "bytes" in data:
        print("Allocated bytes by outcome", data["bytes"])
    if data.get("error"):
        line(data)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        data = dispatch(args)
        display(data, args.json)
        return 1 if incomplete(data) else 0
    except (OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError) as exc:
        display(dict(error=str(exc), status="refused"), args.json)
        return 2


if __name__ == "__main__":
    sys.exit(main())
