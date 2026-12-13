"""Local Git boundaries. No repository writes, remote queries or filter execution."""

import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import unicodedata


class _Uncertain(Exception):
    pass


def _git(root, *args, optional=False):
    # Do not inherit another repository, index, trace destination or injected config.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1", GIT_ALLOW_PROTOCOL="",
               GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    result = subprocess.run(
        ["git", "--no-optional-locks", "--no-pager", "-c", "core.fsmonitor=false",
         "-c", "core.hooksPath=/dev/null", "-c", "core.untrackedCache=false",
         "-c", "status.submoduleSummary=false", "-c", "diff.autoRefreshIndex=false",
         "-C", str(root), *args],
        stdin=subprocess.DEVNULL, capture_output=True, timeout=30, env=env,
    )
    if optional and result.returncode == 1 and not result.stderr:
        return b""
    if result.returncode or result.stderr:
        # Git diagnostics may include remote credentials.
        raise _Uncertain("git " + args[0] + " could not verify local state")
    return result.stdout


def _exists(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def _find(path):
    """Do not interpret discovery errors or a malformed .git as plain files."""
    for directory in (path, *path.parents) if path.is_dir() else path.parents:
        if directory.name.casefold() == ".git":
            raise _Uncertain("inside Git metadata")
        marker = directory / ".git"
        if _exists(marker):
            if marker.is_symlink() or not (marker.is_file() or marker.is_dir()):
                raise _Uncertain("unsafe Git marker")
            return directory, False
        if _exists(directory / "HEAD") and (
                _exists(directory / "objects") or _exists(directory / "refs")):
            return directory, True
    return None, False


def _snapshot(root, bare):
    gd = Path(os.fsdecode(_git(root, "rev-parse", "--absolute-git-dir").removesuffix(b"\n")))
    if bare:
        if gd != root or _git(root, "rev-parse", "--is-bare-repository") != b"true\n":
            raise _Uncertain("Git administrative directory")
    else:
        top = os.fsdecode(_git(root, "rev-parse", "--show-toplevel").removesuffix(b"\n"))
        if Path(top) != root:
            raise _Uncertain("redirected Git worktree")
    if _exists(gd / "index.lock"):
        raise _Uncertain("busy Git index")
    # Resolve the reference without peeling. A missing object must fail --with-tree
    # below, not masquerade as an unborn branch after a staged deletion.
    head = _git(root, "rev-parse", "-q", "--verify", "HEAD", optional=True)
    if not head and not _git(root, "symbolic-ref", "-q", "HEAD").startswith(b"refs/heads/"):
        raise _Uncertain("unknown Git HEAD")
    index = gd / "index"
    digest = None
    if _exists(index):
        if not index.is_file() or index.is_symlink():
            raise _Uncertain("unsafe Git index")
        h = hashlib.sha256()
        with index.open("rb") as handle:
            for chunk in iter(lambda: handle.read(262144), b""):
                h.update(chunk)
        digest = h.hexdigest()
    return gd, dict(root=str(root), git_dir=str(gd), bare=bare,
                    head=head.decode("ascii").strip() or None, index_sha256=digest)


def _status(root):
    # git status can run a clean/process filter even with --no-optional-locks.
    if _git(root, "config", "--name-only", "--get-regexp",
            r"^filter\..*\.(clean|process)$", optional=True):
        raise _Uncertain("external Git filters may run during status")
    out = _git(root, "status", "--porcelain=v2", "--branch", "--ahead-behind",
               "--no-renames", "--ignore-submodules=dirty", "--untracked-files=normal",
               "--ignored=matching", "-z")
    counts = dict(staged=0, modified=0, untracked=0, ignored=0, conflicts=0)
    headers = {}
    for row in out.rstrip(b"\0").split(b"\0"):
        if row.startswith(b"# "):
            key, value = os.fsdecode(row[2:]).split(" ", 1)
            headers[key] = value
        elif row.startswith(b"1 "):
            counts["staged"] += row[2:3] != b"."
            counts["modified"] += row[3:4] != b"."
        elif row.startswith(b"u "):
            counts["conflicts"] += 1
        elif row.startswith(b"? "):
            counts["untracked"] += 1
        elif row.startswith(b"! "):
            counts["ignored"] += 1
        else:
            raise _Uncertain("unknown Git status record")
    branch = headers.get("branch.head")
    ahead = behind = None
    if "branch.ab" in headers:
        plus, minus = headers["branch.ab"].split()
        ahead, behind = int(plus), -int(minus)
    return dict(**counts, branch=None if branch == "(detached)" else branch,
                upstream=headers.get("branch.upstream"), ahead=ahead, behind=behind)


def _worktrees(root):
    raw = _git(root, "worktree", "list", "--porcelain", "-z")
    return [os.fsdecode(line[9:]) for line in raw.split(b"\0") if line.startswith(b"worktree ")]


def _walk_error(error):
    raise error


def _metadata(root, gd, meta, refs):
    """Git status does not cover the administrative directory, even in a clone."""
    directories = {"branches", "hooks", "info", "objects", "objects/info", "objects/pack",
                   "refs", "refs/heads", "refs/tags"}
    files = {"HEAD", "config"}
    # Compare only with the Git installation, never a configured template directory.
    libexec = Path(os.fsdecode(_git(root, "--exec-path").removesuffix(b"\n")))
    templates = libexec.parent.parent / "share/git-core/templates"
    if not meta["bare"]:
        files.add("index")
    width = len(meta["head"] or "")
    if width:
        files.update(("packed-refs", "logs/HEAD"))
        for ref in refs:
            name = Path(os.fsdecode(ref))
            for path in (name, "logs" / name):
                files.add(str(path))
                directories.update(str(parent) for parent in path.parents)
    for folder, dirs, names in os.walk(gd, onerror=_walk_error):
        base = Path(folder)
        for name in dirs:
            path = base / name
            rel = str(path.relative_to(gd))
            fanout = width and re.fullmatch(r"objects/[0-9a-f]{2}", rel)
            if path.is_symlink() or (rel not in directories and not fanout):
                raise _Uncertain("extra Git metadata directory")
        for name in names:
            path = base / name
            st = path.lstat()
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                raise _Uncertain("linked or special Git metadata")
            rel = str(path.relative_to(gd))
            if rel in files:
                if rel.startswith("logs/"):
                    # Git can ignore non-reflog text appended to an otherwise valid log.
                    oid = rb"[0-9a-f]{%d} " % width
                    record = re.compile(oid + oid + rb"[^\n]*<[^>]*> \d+ [+-]\d{4}(?:\t.*)?\n")
                    with path.open("rb") as stream:
                        if any(not record.fullmatch(line) for line in stream):
                            raise _Uncertain("unexpected reflog content")
                continue
            if rel in ("description", "info/exclude") or (base == gd / "hooks" and name.endswith(".sample")):
                sample = templates / rel
                if (not sample.is_absolute() or not sample.is_file() or sample.is_symlink()
                        or st.st_size != sample.stat().st_size or path.read_bytes() != sample.read_bytes()):
                    raise _Uncertain("custom or unverifiable Git template")
                continue
            if width and re.fullmatch(r"objects/[0-9a-f]{2}/[0-9a-f]{%d}" % (width - 2), rel):
                continue
            if (width and re.fullmatch(r"objects/pack/pack-[0-9a-f]{%d}\.(pack|idx|rev)" % width, rel)
                    and path.with_suffix(".pack").is_file() and path.with_suffix(".idx").is_file()):
                continue
            raise _Uncertain("extra Git metadata file")
    # Inspect local key names only. Config values may include credentials.
    keys = _git(root, "config", "--local", "--no-includes", "--name-only", "-z", "--list")
    for key in keys.rstrip(b"\0").split(b"\0"):
        if not width and key.startswith((b"remote.", b"branch.")):
            raise _Uncertain("local branch or remote settings in empty repository")
        if not re.fullmatch(rb"core\.(repositoryformatversion|filemode|bare|logallrefupdates|"
                            rb"ignorecase|precomposeunicode|symlinks)|extensions\.objectformat|"
                            rb"remote\..+\.(url|fetch)|branch\..+\.(remote|merge)", key):
            raise _Uncertain("custom local Git configuration")


def _independent(root, gd, meta):
    if _find(root.parent)[0] or gd != (root if meta["bare"] else root / ".git"):
        raise _Uncertain("nested repository or external Git metadata")
    markers = ("commondir", "gitdir", "modules", "worktrees", "shallow", "objects/info/alternates",
               "info/grafts", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG",
               "rebase-apply", "rebase-merge", "sequencer")
    if any(_exists(gd / marker) for marker in markers) or _worktrees(root) != [str(root)]:
        raise _Uncertain("shared, incomplete or busy repository")
    if meta["bare"] and meta["head"]:
        raise _Uncertain("bare history cannot be verified as disposable")
    refs = []
    for row in _git(root, "for-each-ref", "--format=%(objecttype) %(refname)").splitlines():
        kind, ref = row.split(b" ", 1)
        # Remote-tracking commits prove neither a tag name nor its annotation is backed up.
        if kind == b"tag" or ref.startswith(b"refs/tags/"):
            raise _Uncertain("local Git tags have no verified backup")
        if kind != b"commit" or not ref.startswith((b"refs/heads/", b"refs/remotes/")):
            raise _Uncertain("stash or special refs")
        refs.append(ref)
    _metadata(root, gd, meta, refs)
    if not meta["bare"]:
        info = _status(root)
        if any(info[k] for k in ("staged", "modified", "conflicts", "untracked", "ignored")):
            raise _Uncertain("local changes or ignored files")
        entries = _git(root, "ls-files", "--stage", "-v", "-z").split(b"\0")
        if any(row and (not row.startswith(b"H ") or row.startswith(b"H 160000 "))
               for row in entries):
            raise _Uncertain("submodule, hidden index entry or conflict")
    if not meta["head"]:
        if refs or _git(root, "count-objects").split()[0] != b"0" or any((gd / "objects/pack").iterdir()):
            raise _Uncertain("repository is not empty")
    else:
        # A local upstream is evidence only. Never contact a remote to prove recoverability.
        remotes = tuple(b"refs/remotes/" + name + b"/" for name in _git(root, "remote").splitlines())
        tracked = [r for r in refs if r.startswith(b"refs/remotes/")]
        if len(remotes) != 1 or not tracked or not all(ref.startswith(remotes) for ref in tracked):
            raise _Uncertain("no local remote-tracking evidence")
        if any(remotes[0] + ref[len(b"refs/heads/"):] not in tracked
               for ref in refs if ref.startswith(b"refs/heads/")):
            raise _Uncertain("local branch name has no corresponding tracking reference")
        if _git(root, "rev-list", "--max-count=1", "HEAD", "--all", "--reflog",
                "--not", "--remotes") or _git(root, "fsck", "--connectivity-only", "--unreachable"):
            raise _Uncertain("local-only history, reflog or objects")


def _inspect(path, *, overview=False, disposable=False):
    info = {}
    try:
        path = Path(path).absolute()
        path.lstat()
        if path.resolve(strict=True) != path:
            raise _Uncertain("path alias")
        root, bare = _find(path)
        external = any(k in os.environ for k in (
            "GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"))
        if external and (not root or overview or disposable):
            raise _Uncertain("environment redirects the repository or index")
        if not root:
            return dict(state="plain", reason="outside Git")
        info["root"] = str(root)
        gd, info = _snapshot(root, bare)
        if overview:
            if not bare:
                info.update(_status(root))
            info["worktrees"] = _worktrees(root)
        elif path == root and disposable:
            _independent(root, gd, info)
            return dict(info, state="disposable", reason="verified independent temporary candidate")
        elif path != root and not bare:
            # --with-tree includes staged deletions. Treat pathspec syntax as data.
            rel = str(path.relative_to(root))
            variants = {rel, unicodedata.normalize("NFC", rel), unicodedata.normalize("NFD", rel)}
            specs = sorted(":(icase,literal)" + name for name in variants)
            args = ["ls-files", "-z", *(["--with-tree=HEAD"] if info["head"] else [])]
            hits = _git(root, *args, "--", *specs)
            if not hits and not rel.isascii():
                def fold(name):
                    return unicodedata.normalize("NFC", name).casefold() + "/"
                prefix = fold(rel)
                hits = any(fold(os.fsdecode(name)).startswith(prefix)
                           for name in _git(root, *args).split(b"\0") if name)
            if hits:
                return dict(info, state="tracked", reason="tracked by index or HEAD")
            if _find(root.parent)[0]:
                raise _Uncertain("nested repository; outer worktree may own this selection")
            if external:
                raise _Uncertain("environment redirects the repository or index")
            return dict(info, state="untracked", reason="no tracked entries in selection")
        return dict(info, state="repository", reason="repository boundary")
    except _Uncertain as exc:
        return dict(info, state="review", reason=str(exc))
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return dict(info, state="review", reason="Git or filesystem check incomplete")


def inspect_git(path: Path, *, disposable=False) -> dict:
    """Check a single selection. Explicit temporary status still needs agent evidence."""
    return _inspect(path, disposable=disposable)


def summary(path: Path) -> dict:
    """Count status entries (untracked directories collapsed) and list local worktrees."""
    return _inspect(path, overview=True)
