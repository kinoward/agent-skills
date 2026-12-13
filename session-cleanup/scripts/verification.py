"""Compare requested outcomes against the local filesystem without mutating it."""
import hashlib
import json
import os
import subprocess
from pathlib import Path

import git_guard
import processes
from inventory import stamp
from protection import canonical


def fingerprint(payload):
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("ascii")).hexdigest()


def present(path):
    try:
        os.lstat(path)
        return True
    except FileNotFoundError:
        return False


def changed(watches):
    issues = []
    for path, before in watches.items():
        try:
            if stamp(canonical(path)) != before:
                issues.append(dict(path=path, reason="watch changed"))
        except (OSError, ValueError, RuntimeError):
            issues.append(dict(path=path, reason="watch missing or inaccessible"))
    return issues


def verify(receipt):
    if receipt.get("type") != "receipt":
        raise ValueError("verify expects the JSON output of apply")
    issues = changed(receipt["watch"])
    for row in receipt["results"]:
        state = row["status"]
        if state in ("removed", "trashed", "skipped") and "path" in row:
            try:
                if present(canonical(row["path"])):
                    issues.append(dict(path=row["path"], reason="path exists again"))
            except (OSError, ValueError, RuntimeError):
                issues.append(dict(path=row["path"], reason="cannot verify path after action"))
        if state in ("stopped", "skipped") and "pid" in row:
            if processes.inspect_process(row["pid"])["state"] != "missing":
                issues.append(dict(pid=row["pid"], reason="recheck PID, possibly reused"))
            try:
                if processes._busy(row["tcp_ports"]):
                    issues.append(dict(pid=row["pid"], reason="TCP port listening again"))
            except (OSError, ValueError, subprocess.SubprocessError):
                issues.append(dict(pid=row["pid"], reason="cannot verify listener"))
    for root, expected in receipt["repositories"].items():
        now = git_guard.inspect_git(Path(root))
        if now["state"] != "repository" or any(now.get(k) != v for k, v in expected.items()):
            issues.append(dict(path=root, reason="repository identity, HEAD or index changed"))
    return issues


def report(results, watches, repositories):
    totals = {k: sum(r["bytes"] for r in results if r["status"] == k)
              for k in ("trashed", "removed")}
    receipt = dict(type="receipt", results=results, bytes=totals, watch=watches,
                   repositories=repositories)
    receipt["issues"] = verify(receipt)
    return receipt
