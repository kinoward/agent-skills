"""Path policy shared by discovery, planning and execution. Never open record contents."""
import fnmatch
import glob
import os
import pwd
import re
import stat
import sys
import unicodedata
from pathlib import Path

PARTS = frozenset("""
.git .hg .svn .agents .claude .codex .gemini .antigravity .cursor .hermes .orca
.dsh .dsh-tui .opencode .specstory .ssh .gnupg .aws .kube .docker .config .trash .trashes
.agents-session-trash sessions archived_sessions transcripts conversations
agent-session-attachments agent-session-runtimes agent-session-domain attachments
codex-accounts antigravity-accounts .secrets .keychains
""".split())
GLOBS = (
    "*.jsonl", "*.jsonl.*", "*.ndjson", "*.ndjson.*", "*.db", "*.db-*",
    "*.sqlite*", "*.keychain*", ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx",
    "id_rsa*", "id_ed25519*", "credentials*", "auth.json", "secrets.*", ".netrc",
    ".git-credentials", ".gitconfig", ".dockercfg", ".trash-[0-9]*",
    ".npmrc", ".pypirc", "agents.md", "claude.md", "gemini.md", ".claude.json*",
    "history.json", "session-index.json", "agent-session-*", "memory.md",
)
HOME_DATA = (
    ".agents", ".claude", ".codex", ".gemini", ".antigravity", ".cursor",
    ".hermes", ".orca", ".dsh", ".dsh-tui", ".opencode", ".config",
    ".gnupg", ".ssh", ".aws", ".kube", ".Trash", ".docker", ".docker/config.json",
    ".dockercfg", ".git-credentials", ".gitconfig", ".npmrc", ".netrc", ".pypirc",
    ".config/git", ".config/git/config", ".config/git/credentials",
    ".local/share/opencode", ".local/state/opencode", ".local/share/Claude",
    "Library/Application Support/@deepseek-ai", "Library/Application Support/Claude",
    "Library/Application Support/Antigravity", "Library/Application Support/OpenCode",
    "Library/Application Support/Codex", "Library/Keychains", ".local/share/Trash",
)
ENV_ROOTS = (
    "CODEX_HOME", "CLAUDE_CONFIG_DIR", "GEMINI_CLI_HOME", "ANTIGRAVITY_HOME",
    "OPENCODE_CONFIG_DIR", "OPENCODE_HOME", "DSH_HOME", "DSH_TUI_HOME",
    "DEEPSEEK_HOME", "AGENTS_SKILLS_DIR", "ORCA_HOME",
    "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM",
)
NOT_TARGETS = ("/", "/tmp", "/var", "/private", "/private/var", "/var/tmp",
               "/var/folders", "/Users", "/home", "/Volumes", "/mnt", "/media")
SYSTEM = ("/bin", "/dev", "/etc", "/proc", "/root", "/sbin", "/sys", "/usr",
          "/boot", "/opt", "/run", "/System", "/Applications", "/Library",
          "/private/etc", "/var/db", "/var/lib", "/var/log", "/var/run")


class Refused(ValueError):
    """A protected path cannot become a cleanup target."""


def folded(text):
    return unicodedata.normalize("NFC", str(text)).casefold()


def absolute(value):
    p = Path(value).expanduser()
    if ".." in p.parts:
        raise Refused("parent traversal")
    if not p.is_absolute():
        p = Path.cwd() / p
    # Darwin's OS-provided aliases are not arbitrary user symlinks.
    if sys.platform == "darwin" and p.parts[1:2] in (("tmp",), ("var",)):
        if Path("/", p.parts[1]).resolve() == Path("/private", p.parts[1]):
            p = Path("/private", *p.parts[1:])
    return p


def canonical(value):
    p = absolute(value)
    if p.resolve(strict=False) != p:
        raise Refused("symbolic link or path alias")
    return p


def contextual_keep(rule):
    return str(rule).partition("/")[0] in (".", "~")


def keep_pattern(rule):
    """Resolve only the literal prefix. Never expand a user glob into a list."""
    pattern = str(rule)
    path = Path(pattern)
    if not pattern or ".." in path.parts:
        raise Refused("empty keep rule or parent traversal")
    if contextual_keep(pattern):
        prefix, _, rest = pattern.partition("/")
        base = Path.cwd() if prefix == "." else Path.home()
        parts = Path(rest.lstrip("/")).parts
    elif path.is_absolute():
        base, parts = Path("/"), path.parts[1:]
    else:
        return str(path)  # Plain names and suffix globs are scope independent.
    boundary = next((i for i, part in enumerate(parts) if glob.escape(part) != part), len(parts))
    fixed = base.joinpath(*parts[:boundary]).resolve()
    return str(Path(glob.escape(str(fixed))).joinpath(*parts[boundary:]))


def overlaps(a, b):
    a, b = folded(a).rstrip("/") + "/", folded(b).rstrip("/") + "/"
    return a.startswith(b) or b.startswith(a)


def _roots(values):
    return {folded(Path(x).expanduser().resolve()) for x in values}


def _linux_mounts():
    """Include bind mounts even when their device number matches the parent."""
    if not sys.platform.startswith("linux"):
        return set()
    mounts = set()
    with open("/proc/self/mountinfo", "rb") as table:
        for line in table:
            point = line.split(b" ")[4]
            path = re.sub(rb"\\([0-7]{3})", lambda m: bytes([int(m[1], 8)]), point)
            mounts.add(folded(os.fsdecode(path)))
    return mounts


class Policy:
    def __init__(self, keep=(), protect=(), scratch=None):
        self.keep = tuple(folded(keep_pattern(x)) for x in keep)
        self.mounts = _linux_mounts()
        homes = {Path.home(), Path(pwd.getpwuid(os.getuid()).pw_dir)}
        orca = {home / "Library/Application Support/orca" for home in homes}
        if os.getenv("ORCA_USER_DATA_PATH"):
            orca.add(Path(os.environ["ORCA_USER_DATA_PATH"]))
        self.orca = _roots(orca)
        data = [home / name for home in homes for name in HOME_DATA]
        data += [os.environ[k] for k in ENV_ROOTS if os.getenv(k)]
        # Resolve credential files separately in case they symlink out of the directory.
        for key, names in (
            ("XDG_DATA_HOME", ("opencode", "Trash")),
            ("XDG_STATE_HOME", ("opencode",)),
            ("XDG_CONFIG_HOME", ("opencode", "git", "git/config", "git/credentials")),
            ("DOCKER_CONFIG", (".", "config.json")),
        ):
            if os.getenv(key):
                data.extend(Path(os.environ[key]) / name for name in names)
        self.roots = _roots([*data, *protect, Path(__file__).resolve().parents[1]])
        self.system = _roots(SYSTEM)
        shared = [h / folder for h in homes for folder in
                  ("Library", "Desktop", "Downloads", "Documents", ".cache", ".local")]
        self.boundaries = _roots([*homes, *NOT_TARGETS, *shared])
        self.scratch = canonical(scratch) if scratch else None
        if self.scratch and (folded(self.scratch.parent.parent) not in self.orca
                             or self.scratch.parent.name != "chat-scratch"):
            raise Refused("scratch must name one Orca chat-scratch/<session> directory")

    def guard(self, p, *, target=True, interpreter_link=False):
        """Check a canonical top-level path, including *all* ancestor names."""
        ancestors = (p, *p.parents)
        if target:
            if folded(p) in self.boundaries or p == Path.cwd() or p in Path.cwd().parents:
                raise Refused("system, home or working directory")
            if p == self.scratch or (len(p.parts) == 2 and p.is_dir()):
                raise Refused("scope root")
            if any(root.startswith(folded(p) + "/") for root in self.roots | self.orca | self.system):
                raise Refused("ancestor of protected data")
        for item in ancestors:
            if folded(item) in self.orca:
                if not self.scratch or (self.scratch != p and self.scratch not in p.parents):
                    raise Refused("Orca user data")
            self.child(item, ancestor=True, interpreter_link=interpreter_link and not target)

    def child(self, path, *, metadata=None, ancestor=False, interpreter_link=False):
        """Check a single new entry reached from an already checked parent."""
        full, name = folded(path), folded(path.name)
        if full in self.roots or (not ancestor and full in self.orca):
            raise Refused("protected data root")
        # A same-device mount above the scope can alias a protected directory.
        # Allow / and ordinary work volumes as ancestors, never nested mounts.
        if full in self.mounts and (not ancestor or (
                path != path.parent and path.stat().st_dev == path.parent.stat().st_dev)):
            raise Refused("mount boundary")
        if full in self.system and not interpreter_link:
            raise Refused("system directory")
        if name == "chat-scratch" and not (ancestor and self.scratch and path == self.scratch.parent):
            raise Refused("scratch area needs an exact session scope")
        if name in PARTS and not (name == ".git" and path == metadata):
            raise Refused("protected path component")
        if any(fnmatch.fnmatchcase(name, g) for g in GLOBS):
            raise Refused("record, configuration or credential")
        if any(fnmatch.fnmatchcase(name, g) or fnmatch.fnmatchcase(full, g)
               or fnmatch.fnmatchcase(full, "*/" + g) for g in self.keep):
            raise Refused("user keep rule")


def identity(st):
    return (st.st_dev, st.st_ino, st.st_mode, st.st_uid, st.st_size, st.st_mtime_ns,
            st.st_ctime_ns, st.st_nlink)


def validate_entry(st, device):
    if st.st_dev != device:
        raise Refused("cross-device entry")
    if st.st_uid != os.getuid():
        raise Refused("different owner")
    if not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode)):
        raise Refused("special file")
    if stat.S_ISREG(st.st_mode) and st.st_nlink > 1:
        raise Refused("hard-linked file")
