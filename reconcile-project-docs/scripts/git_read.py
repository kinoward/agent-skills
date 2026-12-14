"""Read a verified worktree with literal paths and optional locks disabled."""
import os
import mmap
from pathlib import Path
import subprocess


class UnsafeContext(ValueError):
    """Messages may name a setting, never its value or captured Git output."""


# Respect the caller's configuration files and discovery limits. Do not inherit
# trace destinations, injected command-line settings, object stores or pathspecs.
CONFIG_ENV = {
    "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_NOSYSTEM",
    "GIT_CEILING_DIRECTORIES", "GIT_DISCOVERY_ACROSS_FILESYSTEM",
}
REDIRECTS = {
    "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_SHALLOW_FILE",
    "GIT_QUARANTINE_PATH", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG",
}


class GitReader:
    def __init__(self, repo, index_file=None, *, submodule=False):
        for key in sorted(REDIRECTS):
            if key in os.environ:
                raise UnsafeContext(f"检测到 {key}，请先核实目标并在无重定向的环境中重试。")
        if os.environ.get("GIT_CONFIG_COUNT", "0") != "0":
            raise UnsafeContext("请先核实 GIT_CONFIG_COUNT 注入的配置。")
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith("GIT_") or k in CONFIG_ENV}
        self.env.update(GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0",
                        GIT_NO_REPLACE_OBJECTS="1", LC_ALL="C")
        requested = self.root = Path(repo).resolve(strict=True)
        for directory in (requested, *requested.parents):
            marker = directory / ".git"
            if marker.is_symlink():
                raise UnsafeContext("Refusing a symlinked .git marker.")
            if marker.exists():
                break
        self.git_dir = self._path("--absolute-git-dir")
        self.root = self._path("--show-toplevel")
        if (requested != self.root and self.root not in requested.parents) or (
                submodule and requested != self.root):
            raise UnsafeContext("实际工作树与目标路径不一致。")
        if requested != self.root and self._path("--absolute-git-dir") != self.git_dir:
            raise UnsafeContext("切换至工作树根目录后 Git 目录发生变化，已停止检查。")
        self.index = self._path("--path-format=absolute", "--git-path", "index")
        # Relative environment paths can resolve differently under git -C.
        inherited = None if submodule else os.environ.get("GIT_INDEX_FILE")
        if index_file is not None or inherited is not None:
            if not inherited or not Path(inherited).is_absolute():
                raise UnsafeContext("独立索引需要绝对路径 GIT_INDEX_FILE。")
            actual = Path(inherited)
            if actual != self.index and index_file is None:
                raise UnsafeContext("检测到非默认 GIT_INDEX_FILE，需用 --index-file 明确核准。")
            if index_file is not None and Path(index_file) != actual:
                raise UnsafeContext("--index-file 与 GIT_INDEX_FILE 不一致。")
            self.index = actual
            self.env["GIT_INDEX_FILE"] = str(actual)
        if self.index.is_symlink() or (self.index.exists() and not self.index.is_file()):
            raise UnsafeContext("索引不是普通文件。")

        # Even ls-files and check-ignore freshen sharedindex.*. The rev-parse
        # discovery calls above do not load index entries. Fail closed before
        # any index read, including linked worktrees and alternate indexes.
        if self.index.is_file() and self.index.stat().st_size:
            # The 'link' extension can refer to files beside an alternate
            # index as well as in git_dir. Inspect only the approved index.
            with self.index.open("rb") as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as data:
                at = data.find(b"link", 12)
                while at != -1:
                    size = int.from_bytes(data[at + 4:at + 8], "big")
                    # "link" may also be part of a tracked filename. Only
                    # an existing shared file can be freshened by Git.
                    for width in (20, 32):
                        if width <= size <= len(data) - at - 8:
                            name = "sharedindex." + data[at + 8:at + 8 + width].hex()
                            for folder in {self.git_dir, self.index.parent}:
                                if os.path.lexists(folder / name):
                                    raise UnsafeContext("Split index detected. Use a supplied patch or direct file review.")
                    at = data.find(b"link", at + 4)

    def _path(self, *flags):
        raw = self("rev-parse", *flags).removesuffix(b"\n")
        path = Path(os.fsdecode(raw))
        if not path.is_absolute():
            raise UnsafeContext("无法核实 Git 路径。")
        return path

    def __call__(self, *args, stdin=b"", optional=False):
        result = subprocess.run(
            ["git", *([] if args[0] == "check-ignore" else ["--literal-pathspecs"]),
             "--no-optional-locks", "--no-pager", "-c", "core.fsmonitor=false",
             "-c", "diff.autoRefreshIndex=false", "-c", "status.submoduleSummary=false",
             "-c", "core.untrackedCache=false", "-C", str(self.root), *args],
            env=self.env, input=stdin, capture_output=True,
        )
        if optional and result.returncode == 1 and not result.stderr:
            return b""
        result.check_returncode()
        return result.stdout
