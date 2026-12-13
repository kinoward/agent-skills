"""Build explicit plans. Revalidate from scratch before acting on any selection."""
import os
import stat
import subprocess
import sys
from pathlib import Path

import processes
from inventory import directory, snapshot, stamp
from protection import (Policy, Refused, canonical, contextual_keep, folded, identity,
                        keep_pattern, overlaps)
from verification import changed, fingerprint, present, report


def require(test, message):
    if not test:
        raise ValueError(message)


def policy_args(keep=(), protect=(), scratch=None):
    return dict(keep=[keep_pattern(x) for x in keep], protect=[str(canonical(x)) for x in protect],
                scratch=str(canonical(scratch)) if scratch else None)


def selection(root, action, path, policy, whole_tree):
    p = canonical(path)
    require(root in p.parents, "target must be strictly inside --root")
    policy.guard(root, target=False)
    device = root.stat().st_dev
    for component in (p, *p.parents):
        if component == root:
            break
        if (component.lstat().st_dev != device or component.is_mount()
                or folded(component) in policy.mounts):
            raise Refused("mount boundary inside selection scope")
    if policy.scratch:
        require(root == policy.scratch and action == "trash",
                "Orca previews require the exact scratch scope and recoverable handling")
    require(action in ("trash", "remove", "repo"), "unknown file action")
    data, entries = snapshot(p, policy, repo=action == "repo")
    if data["directory"] and data["entries"] > 1:
        require(whole_tree, "review all contents and use --whole-tree only for a single-purpose tree")
    return dict(data, action=action), entries


def build(root, actions, pids, reason, rules, whole_tree=False, watch=()):
    require(reason.strip(), "supply specific ownership and use evidence")
    require(bool(pids) != bool(actions), "select files or PIDs in separate plans")
    rules = policy_args(**rules)
    policy = Policy(**rules)
    guard = {str(canonical(w)): stamp(canonical(w)) for w in watch}
    selected = []
    if pids:
        require(not root and not whole_tree and not policy.scratch and not watch,
                "PID plans cannot include a file scope or watches")
        require(len(pids) == len(set(pids)), "duplicate PID")
        for pid in pids:
            row = processes.inspect_process(pid)
            require(row["state"] == "candidate", row.get("reason", "unknown process"))
            policy.guard(canonical(row["cwd"]), target=False)
            selected.append(dict(action="stop", **row))
    else:
        require(root, "file plans require --root")
        root = canonical(root)
        require(root.is_dir() and len(root.parts) > 1, "use a directory scope below /")
        paths = list(guard)
        for action, name in actions:
            item, _ = selection(root, action, name, policy, whole_tree)
            require(not any(overlaps(item["path"], x) for x in paths),
                    "overlapping targets or protected watches")
            selected.append(item)
            paths.append(item["path"])
    plan = dict(type="plan", version=1, root=str(root) if root else None,
                reason=reason, rules=rules, watch=guard, whole_tree=whole_tree, items=selected)
    plan["id"] = fingerprint(plan)
    return plan


def system_trash(path):
    """No arbitrary executable from PATH and no fallback to permanent deletion."""
    if sys.platform == "darwin" and os.access("/usr/bin/trash", os.X_OK):
        command = ["/usr/bin/trash"]
    elif sys.platform.startswith("linux") and os.access("/usr/bin/gio", os.X_OK):
        command = ["/usr/bin/gio", "trash"]
    else:
        raise OSError("no supported system trash")
    subprocess.run([*command, str(path)], stdin=subprocess.DEVNULL, capture_output=True,
                   check=True, timeout=60)
    return "system trash"


def assert_entry(parent, name, expected):
    actual = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if identity(actual) != expected:
        raise Refused("file identity changed before mutation")


def remove_tree(p, entries):
    """Only unlink reviewed names relative to pinned directories. Never follow a link."""
    children = {}
    for item in entries:
        if item != ".":
            children.setdefault(str(Path(item).parent), []).append(Path(item).name)

    def remove(parent, name, key):
        expected = entries[key]
        assert_entry(parent, name, expected)
        if not stat.S_ISDIR(expected[2]):
            os.unlink(name, dir_fd=parent)
            return
        with directory(name, parent) as fd:
            if identity(os.fstat(fd)) != expected:
                raise Refused("directory replaced")
            names = children.get(key, [])
            if sorted(os.listdir(fd)) != names:
                raise Refused("directory membership changed")
            for child in names:
                remove(fd, child, str(Path(key) / child))
            # Our own removals changed mtime, size and link count.
            if os.listdir(fd):
                raise Refused("new entries during cleanup")
            assert_entry(parent, name, identity(os.fstat(fd)))
            os.rmdir(name, dir_fd=parent)

    with directory(p.parent) as fd:
        remove(fd, p.name, ".")


def ensure_idle(p, tree):
    """Check open files where lsof is available. This cannot replace task evidence."""
    binary = next((x for x in ("/usr/sbin/lsof", "/usr/bin/lsof") if os.access(x, os.X_OK)), None)
    if not binary:
        raise ValueError("lsof unavailable; cannot check open resources")
    cmd = [binary, "-nP", "-Fp", *(["+D", str(p)] if tree else ["--", str(p)])]
    r = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
    if r.stdout or r.stderr or r.returncode != 1:
        raise ValueError("open resource or incomplete open-file check")


def apply_file(item, root, policy, whole_tree, watches):
    path, action = item["path"], item["action"]
    p = canonical(path)
    if not present(p):
        return dict(path=path, status="skipped", reason="already absent")
    fresh, entries = selection(root, action, p, policy, whole_tree)
    if fresh != item:
        raise Refused("selection changed since planning")
    ensure_idle(p, item["directory"])
    # The index or a watched file could change while lsof is running.
    if selection(root, action, p, policy, whole_tree)[0] != item or changed(watches):
        raise Refused("selection changed during open-file check")
    try:
        return mutate(p, action, entries, item)
    except (Refused, OSError, subprocess.SubprocessError) as exc:
        raise Incomplete(f"{exc}; inspect for partial changes") from exc


class Incomplete(RuntimeError):
    """A mutation was attempted, so a failure does not imply an unchanged target."""


def mutate(p, action, entries, item):
    if action == "remove":
        remove_tree(p, entries)
        status, destination = "removed", None
    else:
        with directory(p.parent) as fd:
            assert_entry(fd, p.name, entries["."])
            destination = system_trash(p)
        status = "trashed"
    if present(p):
        raise Refused("source still present or recreated; verify actual outcome")
    return dict(path=str(p), status=status, bytes=item["bytes"], destination=destination)


def execute(plan, expected_id, allow_permanent=False):
    """The digest binds the reviewed plan, not the user's authorization."""
    body = {k: v for k, v in plan.items() if k != "id"}
    require(plan.get("type") == "plan" and plan["version"] == 1
            and plan.get("id") == expected_id == fingerprint(body), "wrong or edited plan")
    items = plan["items"]
    require(items and plan["reason"].strip(), "empty plan or missing evidence")
    require(allow_permanent or not any(i["action"] == "remove" for i in items),
            "permanent removal needs separate --allow-permanent authorization")
    require(not any(contextual_keep(x) for x in plan["rules"]["keep"]),
            "unbound keep rule; rebuild the plan from its original directory")
    policy = Policy(**plan["rules"])
    root = canonical(plan["root"]) if plan["root"] else None
    watches, repos, results = plan["watch"], {}, []
    targets = list(watches)
    for item in items:
        if item["action"] == "stop":
            require(root is None and not watches, "use a separate PID plan")
        else:
            p = item["path"]
            require(root and root in Path(p).parents and
                    not any(overlaps(p, other) for other in targets), "invalid scope or overlap")
            targets.append(p)
            git = item["git"]
            if git["state"] == "untracked":
                repos[git["root"]] = {k: git[k] for k in ("git_dir", "index_sha256", "head")}
    halt = False
    for item in items:
        label = {k: item[k] for k in ("path", "pid") if k in item}
        if halt or changed(watches):
            halt = True
            results.append(dict(label, status="preserved", reason="safety stop; review next plan"))
            continue
        try:
            if item["action"] == "stop":
                policy.guard(canonical(item["cwd"]), target=False)
                result = processes.stop_process(item["pid"], item["token"])
                if result["status"] == "skipped":
                    result["tcp_ports"] = item["tcp_ports"]
            else:
                result = apply_file(item, root, policy, plan["whole_tree"], watches)
        except Incomplete as error:
            halt = True
            result = dict(label, status="failed", reason=str(error))
        except Refused as error:
            halt = True
            result = dict(label, status="protected", reason=str(error))
        except ValueError as error:
            result = dict(label, status="review", reason=str(error))
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            result = dict(label, status="failed", reason=f"{error}; check for partial changes")
        results.append(result)
    return report(results, watches, repos)
