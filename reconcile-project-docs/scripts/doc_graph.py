"""Shared read-only inventory and offline Markdown checks, Python 3.9+."""
from __future__ import annotations

import argparse
import html
import os
from pathlib import Path
import re
import stat
import unicodedata
from urllib.parse import unquote

from git_read import GitReader
from common import report

EXCLUDED = {
    ".git", ".agents", ".claude", ".codex", ".gemini", ".dsh", ".ssh",
    ".local", ".cache", ".venv", ".pytest_cache", "__pycache__", ".vercel",
    ".next", ".turbo", "node_modules", "dist", "build", "coverage", "out",
    "tmp", "generated", ".env", ".gnupg", ".aws", ".config", ".kube",
    ".orca", ".opencode", ".dsh-tui", "agent-session-attachments", "archived_sessions",
}
ARCHIVE = {"archive", "archives"}
MAP = Path("llms.txt")


def relative(raw):
    path = Path(raw)
    if not raw or path.is_absolute() or ".." in path.parts or "\0" in str(path):
        raise ValueError("需要相对 --repo 的非空字面路径，禁止 ..")
    return path


def is_doc(path):
    return path.name == MAP.name or path.suffix.lower() in {".md", ".markdown", ".mdx"}


def _directory(root, directory):
    """Reopen each component without traversing symlinks, including after inventory."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(root, flags)
    try:
        for name in directory.parts:
            child = os.open(name, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


class Scope:
    """Walk only selected subtrees. Files outside this inventory are never opened."""

    def __init__(self, repo, paths=(), exclude=(), include_archive=False, index_file=None,
                 *, files_only=False, include_agents=False):
        self.root = Path(repo).resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("--repo 须为项目根目录")
        self.allowed = {relative(p) for p in paths} or {Path(".")}
        self.limited = Path(".") not in self.allowed
        names = EXCLUDED | set(exclude) | (set() if include_archive else ARCHIVE)
        if include_agents and ".agents" not in exclude:
            names.discard(".agents")
        self.excluded = {x.casefold() for x in names}
        self.files, self.dirs, self.skipped = set(), set(), set()
        git = None
        marker = self.root / ".git"
        if marker.is_symlink():
            raise ValueError("拒绝符号链接 .git")
        if marker.exists():
            git = GitReader(self.root, index_file)
            if git.root != self.root:
                raise ValueError("实际工作树根与指定项目不一致")
        elif any(os.path.lexists(parent / ".git") for parent in self.root.parents):
            raise ValueError("请从 Git 根目录使用 --paths 指定限读范围")
        elif index_file:
            raise ValueError("非 Git 目录不能指定独立索引")
        self._scan(git, files_only)

    def excluded_path(self, path):
        return any(part.casefold() in self.excluded or part.casefold().startswith(".env.")
                   for part in path.parts)

    def selected(self, path):
        return path in self.allowed or not self.allowed.isdisjoint(path.parents)

    def _scan(self, git, files_only):
        if files_only and not self.limited:
            raise ValueError("仅可指定文档文件")
        # A narrow request traverses only named ancestors. It never lists their siblings.
        frontier = {Path(".")}
        while frontier:
            candidates = {}
            for d in sorted(frontier):
                fd = _directory(self.root, d)
                try:
                    if d.parts and os.path.lexists(self.root / d / ".git"):
                        self.skipped.add(d)
                        continue
                    if self.selected(d):
                        self.dirs.add(d)
                        names = os.listdir(fd)
                    else:
                        names = {p.parts[len(d.parts)] for p in self.allowed if d in p.parents}
                    for name in names:
                        path = d / name
                        if self.excluded_path(path):
                            continue
                        mode = os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode
                        if stat.S_ISDIR(mode) or stat.S_ISREG(mode):
                            candidates[path] = stat.S_ISDIR(mode)
                        else:
                            self.skipped.add(path)
                finally:
                    os.close(fd)
            frontier = set()
            # Prefix ./ so filenames beginning with ':' can't select a pathspec mode.
            if git and candidates:
                raw = b"".join(b"./" + os.fsencode(p) + b"\0" for p in candidates)
                ignored = git("check-ignore", "--stdin", "-z", stdin=raw, optional=True)
                self.skipped.update(Path(os.fsdecode(p)) for p in ignored.split(b"\0") if p)
            for path, directory in candidates.items():
                if files_only and directory and path in self.allowed:
                    raise ValueError("指定路径是目录，请指定具体文件")
                if path not in self.skipped:
                    (frontier if directory else self.files).add(path)
        if self.allowed - self.dirs - self.files:
            raise ValueError("指定路径不存在、已排除、被忽略、属于嵌套仓库或不是普通文件/目录")

    def read(self, path):
        if path not in self.files or not is_doc(path):
            raise ValueError("读取范围外或非文档路径")
        parent = _directory(self.root, path.parent)
        try:
            fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
            with os.fdopen(fd, encoding="utf-8-sig") as f:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise ValueError("文件类型有变化，请重新检查")
                try:
                    return f.read()
                except UnicodeError as exc:
                    raise ValueError("文档编码异常，请确认 UTF-8") from exc
        finally:
            os.close(parent)


# Small common subset of Markdown. Never render templates, HTML or includes.
FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})")
HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.+)")
HTML_ID = re.compile(r"""<[a-zA-Z][^>]*?\s(?:id|name)=["']([^"']+)["']""")
INLINE_CODE = re.compile(r"(\x60+)([^\x60]*?)\1")
QUOTE = re.compile(r"^(?: {0,3}>[ \t]?)+")
REFERENCE = re.compile(r"^ {0,3}\[([^\]]+)\]:\s*(<[^>]+>|\S+)")
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
SECTION = re.compile(r"\s*→\s*\x60(#{1,6} [^\x60]+)\x60")


def slug(text):
    value = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    value = re.sub(r"<[^>]+>", "", value)
    return "".join("-" if c == " " else c for c in html.unescape(value).lower()
                   if c in " -_" or unicodedata.category(c)[0] in "LMN")


def destination(line, start):
    """Return a destination and the first position after its closing parenthesis."""
    while start < len(line) and line[start].isspace():
        start += 1
    i, stop, depth = start, None, 0
    if line[start:start+1] == "<":
        start += 1
        stop = line.find(">", start)
        if stop < 0:
            return None, len(line)
        i = stop + 1
    while i < len(line):
        if line[i] == "\\":
            i += 2
            continue
        if line[i] == "(":
            depth += 1
        elif line[i] == ")":
            if depth == 0:
                return line[start:i if stop is None else stop], i + 1
            depth -= 1
        elif stop is None and not depth and line[i].isspace():
            stop = i
        i += 1
    return None, len(line)


def inline_links(line):
    """Match balanced labels, including independently linked images in a label."""
    stack = []
    i = 0
    while i < len(line):
        if line[i] == "\\":
            i += 2
            continue
        image = line.startswith("![", i)
        if image or line[i] == "[":
            stack.append(image)
            i += 2 if image else 1
            continue
        if line[i] == "]" and stack:
            image = stack.pop()
            if line.startswith("](", i):
                target, i = destination(line, i + 2)
                yield i, target, image
                continue
        i += 1


def prose(text, *, include_indented=False):
    fence = None
    quote_depth = 0
    comment = False
    for number, line in enumerate(text.splitlines(), 1):
        quote = QUOTE.match(line)
        depth = quote[0].count(">") if quote else 0
        inner = line[quote.end():] if quote else line
        if fence and depth < quote_depth:
            fence = None  # A quoted fence cannot consume the next paragraph.
        if fence:
            if depth == quote_depth and re.fullmatch(r" {0,3}" + fence + r"\s*", inner):
                fence = None
            continue
        if comment:
            if "-->" not in line:
                continue
            comment = False
            line = line.partition("-->")[2]
        marker = FENCE.match(inner if quote else line)
        if marker:
            quote_depth = depth
            run = marker[1]
            fence = re.escape(run[0]) + "{%d,}" % len(run)
            continue
        if not include_indented and line.startswith(("    ", "\t")):
            continue
        line = re.sub(r"<!--.*?-->", "", line)
        if "<!--" in line:
            comment = True
            line = line.partition("<!--")[0]
        yield number, line


class Page:
    def __init__(self, text):
        self.header = text.splitlines()[:3]
        self.anchors, self.links, self.titles = set(), [], []
        suffixes = {}
        for number, line in prose(text):
            h = HEADING.match(line)
            if h:
                title = re.sub(r"\s+#+$", "", h[2].strip())
                self.titles.append(h[1] + " " + title)
                base = slug(title)
                candidate, count = base, suffixes.get(base, 0)
                while candidate in self.anchors:
                    count += 1
                    candidate = f"{base}-{count}"
                self.anchors.add(candidate)
                suffixes[base] = count
            plain = INLINE_CODE.sub(lambda m: " " * len(m[0]), line)
            self.anchors.update(HTML_ID.findall(plain))
            ref = REFERENCE.match(plain)
            if ref:
                self.links.append((number, ref[2].strip("<>"), None, False))
            for end, target, image in inline_links(plain):
                section = None if image else SECTION.match(line, end)
                self.links.append((number, target, section[1] if section else None, image))


def local_path(source, raw):
    """Resolve URI path and fragment separately, never using filesystem traversal."""
    raw = html.unescape(re.sub(r"\\([() ])", r"\1", raw))
    if SCHEME.match(raw) or raw.startswith("//"):
        return None, None
    url, _, fragment = raw.partition("#")
    decoded = unquote(url.partition("?")[0])
    if decoded.startswith("/") or "\0" in decoded or "\\" in decoded:
        raise ValueError("非仓内相对路径")
    target = source.parent if decoded else source
    for part in Path(decoded).parts:
        if part == "..":
            if not target.parts:
                raise ValueError("路径超出仓库")
            target = target.parent
        else:
            target /= part
    return target, unquote(fragment)


class Graph:
    def __init__(self, scope):
        self.scope = scope
        self.pages, self.edges = {}, {}
        self.issues, self.unchecked = [], []
        self.links = self.external = 0

    def report(self, path, message, line=0, *, skip=False):
        item = {"file": str(path), "line": line, "message": message}
        (self.unchecked if skip else self.issues).append(item)

    def page(self, path):
        if path not in self.pages:
            self.pages[path] = Page(self.scope.read(path))
        return self.pages[path]

    def check(self, documents):
        scope = self.scope
        for path in sorted(documents):
            edges = self.edges[path] = set()
            for number, raw, section, image in self.page(path).links:
                if raw is None:
                    self.report(path, "未识别的链接语法，请人工核对", number, skip=True)
                    continue
                try:
                    target, fragment = local_path(path, raw)
                except ValueError:
                    self.report(path, "路径越界或以 / 开头，请改用项目内相对路径", number)
                    continue
                if target is None:
                    self.external += 1
                    continue
                self.links += 1
                if (not scope.selected(target) or scope.excluded_path(target)
                        or not scope.skipped.isdisjoint((target, *target.parents))):
                    self.report(path, "链接超出检查范围或指向跳过的路径，请人工确认", number, skip=True)
                    continue
                if target not in scope.files and target not in scope.dirs:
                    self.report(path, "本地目标缺失，请修正路径或更新迁移引用", number)
                    continue
                if target in scope.dirs and target / "README.md" in scope.files:
                    target /= "README.md"
                if target in scope.files and is_doc(target):
                    page = self.page(target) if fragment or section else None
                    if fragment and fragment not in page.anchors:
                        self.report(path, "锚点未命中，请核对目标标题与渲染规则", number)
                        continue
                    if section and page.titles.count(section) != 1:
                        self.report(path, "地图指定标题缺失或不唯一，请核对目标章节", number)
                        continue
                    if not image:
                        edges.add(target)
                elif fragment or section:
                    self.report(path, "非 Markdown 锚点，请人工确认", number, skip=True)

    def result(self):
        return {
            "limited": self.scope.limited, "documents": len(self.edges),
            "links": self.links, "external_skipped": self.external,
            "ignored_or_special": len(self.scope.skipped),
            "errors": self.issues, "unchecked": self.unchecked,
        }


def parser(description):
    p = argparse.ArgumentParser(description=description, allow_abbrev=False)
    p.add_argument("--repo", required=True, help="项目根目录")
    p.add_argument("--paths", nargs="+", default=[], help="严格限定读取范围，仓内字面路径")
    p.add_argument("--index-file", help="匹配 GIT_INDEX_FILE 的绝对路径")
    p.add_argument("--exclude-name", action="append", default=[], help="附加排除项（按文件或目录名）")
    p.add_argument("--include-archive", action="store_true", help="在授权范围内查历史归档")
    p.add_argument("--include-agents", action="store_true", help="仅项目明确要求时纳入 .agents")
    p.add_argument("--json", action="store_true")
    return p


def run(args, check):
    def run_check(options):
        scope = Scope(options.repo, options.paths, options.exclude_name,
                      options.include_archive, options.index_file, include_agents=options.include_agents)
        result = check(scope, options)
        return {"status": "invalid" if result["errors"] else "ok", **result}

    return report(args, run_check)
