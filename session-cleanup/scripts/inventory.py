"""Bounded output for discovery. Whole-tree fingerprints for selected targets only."""
import hashlib
import os
import re
import stat
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

import git_guard
from protection import Refused, canonical, folded, identity, validate_entry


@contextmanager
def directory(p, parent=None):
    """Open each component without following links, including intermediate ones."""
    fd = None
    try:
        for part in (Path(p).parts if parent is None else (p,)):
            new = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                          dir_fd=parent if fd is None else fd)
            if fd is not None:
                os.close(fd)
            fd = new
        yield fd
    finally:
        if fd is not None:
            os.close(fd)


def stamp(p):
    # Preserve nanosecond timestamps across JSON clients using IEEE-754 numbers.
    return hashlib.sha256(str(identity(p.lstat())).encode("ascii")).hexdigest()


def is_bare(names):
    return "HEAD" in names and ("refs" in names or "objects" in names)


def snapshot(path, policy, repo=False):
    """Capture identities for descriptor-relative deletion and a compact plan digest."""
    p = canonical(path)
    policy.guard(p)
    initial = p.lstat()
    if p.is_mount():
        raise Refused("mount point")
    git = git_guard.inspect_git(p, disposable=repo)
    if git["state"] == "review":
        raise ValueError(git["reason"])
    if git["state"] not in ({"disposable"} if repo else {"plain", "untracked"}):
        raise Refused(git["reason"])
    entries = {}
    digest = hashlib.sha256()
    size = 0
    meta = p / ".git" if repo else None

    def visit(current, parent):
        nonlocal size
        policy.child(current, metadata=meta)
        st = os.stat(current.name, dir_fd=parent, follow_symlinks=False)
        validate_entry(st, initial.st_dev)
        key = str(current.relative_to(p))
        value = identity(st)
        entries[key] = value
        size += st.st_blocks * 512
        digest.update(os.fsencode(key) + b"\0" + str(value).encode("ascii") + b"\0")
        if stat.S_ISLNK(st.st_mode):
            # Only inert links inside a tree may be unlinked. Never dereference them.
            if current == p or repo:
                raise Refused("symbolic link")
            link = os.readlink(current.name, dir_fd=parent)
            dest = (current.parent / link).resolve(strict=False)
            # A venv normally links its interpreter outside the tree. Only the
            # link entry is selected. Custom keep rules still apply to its target.
            python = r"python(?:3(?:\.\d+)?)?"
            interpreter = (current.parent == p / "bin" and (p / "pyvenv.cfg").is_file()
                           and re.fullmatch(python, current.name, re.I)
                           and re.fullmatch(python, dest.name, re.I)
                           and os.access(dest, os.X_OK) and dest.is_file())
            if p not in dest.parents and not interpreter:
                raise Refused("external link in selection")
            policy.guard(dest, target=False, interpreter_link=bool(interpreter))
        if stat.S_ISDIR(st.st_mode):
            with directory(current.name, parent) as fd:
                if identity(os.fstat(fd)) != value:
                    raise Refused("directory changed during inspection")
                names = sorted(os.listdir(fd))
                logs = (p if git.get("bare") else meta) / "logs" if repo else None
                if is_bare(names) and not (repo and (current in (p, meta)
                                           or (current == logs and "objects" not in names))):
                    raise Refused("nested Git metadata")
                for name in names:
                    visit(current / name, fd)
                if identity(os.fstat(fd)) != value:
                    raise Refused("directory changed during inspection")

    with directory(p.parent) as parent:
        visit(p, parent)
    if entries["."] != identity(initial):
        raise Refused("selection changed during inspection")
    return dict(path=str(p), git=git, fingerprint=digest.hexdigest(), entries=len(entries),
                bytes=size, directory=stat.S_ISDIR(initial.st_mode)), entries


def check(path, policy, repo=False):
    try:
        data, _ = snapshot(path, policy, repo)
        return dict(data, status="candidate")
    except FileNotFoundError:
        try:
            canonical(path).lstat()
        except FileNotFoundError:
            return dict(path=str(path), status="missing", reason="already absent")
        except (OSError, ValueError, RuntimeError) as exc:
            return dict(path=str(path), status="review", reason=str(exc))
        return dict(path=str(path), status="review", reason="child disappeared during inspection")
    except Refused as exc:
        return dict(path=str(path), status="protected", reason=str(exc))
    except (OSError, RuntimeError, ValueError) as exc:
        return dict(path=str(path), status="review", reason=str(exc))


def category(name):
    if name in {"node_modules", ".venv", "venv", "vendor"}:
        return "dependencies"
    if name in {"build", "target", "dist", ".next", "out"}:
        return "build"
    if name in {"__pycache__", ".cache", ".mypy_cache", ".pytest_cache"}:
        return "cache"
    return "other"


def scan(base, policy, limit=30):
    """One pass per scope. No claim about ownership, eligibility or free space."""
    base = canonical(base)
    policy.guard(base, target=False)
    if folded(base) in policy.boundaries or len(base.parts) < 3:
        raise Refused("select a specific project or task directory")
    git = git_guard.summary(base)
    counts, sizes = Counter(), Counter()
    rows, seen = [], set()
    dev = base.stat().st_dev

    def measure(path, parent, row):
        try:
            policy.child(path)
            st = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
            if st.st_dev != dev or stat.S_ISLNK(st.st_mode):
                raise Refused("other device or link")
            if st.st_nlink == 1 or (st.st_dev, st.st_ino) not in seen:
                row["bytes"] += st.st_blocks * 512
                if st.st_nlink > 1 and stat.S_ISREG(st.st_mode):
                    seen.add((st.st_dev, st.st_ino))
            row["entries"] += 1
            if stat.S_ISDIR(st.st_mode):
                with directory(path.name, parent) as fd:
                    for child in os.listdir(fd):
                        measure(path / child, fd, row)
        except Refused:
            row["protected"] += 1
        except OSError:
            row["unreadable"] += 1

    with directory(base) as fd:
        for name in sorted(os.listdir(fd)):
            row = dict(name=name, category=category(name), bytes=0, entries=0,
                       protected=0, unreadable=0)
            measure(base / name, fd, row)
            counts[row["category"]] += 1
            sizes[row["category"]] += row["bytes"]
            rows.append(row)
    rows.sort(key=lambda r: -r["bytes"])
    return dict(path=str(base), git=git, counts=dict(counts), allocated=dict(sizes),
                protected=sum(r["protected"] for r in rows),
                unreadable=sum(r["unreadable"] for r in rows),
                shown=rows[:limit], omitted=max(0, len(rows) - limit))
