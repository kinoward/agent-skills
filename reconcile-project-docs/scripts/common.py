"""Shared path checks and CLI reporting for read-only tools."""
import json
from pathlib import Path
import subprocess
import sys


class LinkInPath(ValueError):
    """An explicit path crossed a link, or Git reported a link as changed."""


def local_path(root, name):
    """Resolve a literal path without following links, even on the last component."""
    if not name or "\x00" in str(name):
        raise ValueError("empty or invalid path")
    rel = Path(name)
    if rel.is_absolute():
        rel = rel.relative_to(root)
    if ".." in rel.parts or any(p.casefold() == ".git" for p in rel.parts):
        raise ValueError("path outside scope or inside Git metadata")
    node = root
    for part in rel.parts:
        node = node / part
        if node.is_symlink():
            raise LinkInPath("symbolic link in path")
    return rel


def report(args, run):
    try:
        result = run(args)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        # Never forward raw Git diagnostics, arbitrary paths or config values.
        message = str(error) if isinstance(error, ValueError) else type(error).__name__
        if args.json:
            print(json.dumps({"status": "error", "error": message}, ensure_ascii=False))
        else:
            print("Check failed:", message, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, sort_keys=True))
    else:
        for key, value in result.items():
            if isinstance(value, list):
                if value:
                    print(f"{key} ({len(value)}):", json.dumps(value[:30], ensure_ascii=False))
            elif value is not None:
                print(key, json.dumps(value, ensure_ascii=False) if not isinstance(value, str)
                      else (value if value.isprintable() else ascii(value)))
    return 0 if result["status"] == "ok" else 1
