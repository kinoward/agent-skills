"""Inspect an explicit PID and stop only an unchanged, selected temporary process."""

import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import struct
import subprocess
import sys
import time

from protection import Policy, Refused, canonical, folded


def _output(*argv, empty_ok=False):
    # Keep command arguments and tool diagnostics out of the public report.
    p = subprocess.run(argv, capture_output=True, timeout=5, env={"LC_ALL": "C", "PATH": os.defpath})
    if p.returncode == 1 and empty_ok and not p.stderr and not p.stdout:
        return ""
    if p.returncode or p.stderr:
        raise ValueError("incomplete process query: " + Path(argv[0]).name)
    return os.fsdecode(p.stdout).rstrip("\n")


def _identity(pid):
    """Return start ID, parent PID and effective UID. Zombies have already exited."""
    if sys.platform == "darwin":
        # libproc.h, sys/proc_info.h: PROC_PIDTBSDINFO, struct proc_bsdinfo.
        # ps lstart rounds to seconds, too coarse to detect quick PID reuse.
        fmt = struct.Struct("=12I48s6I2Q")
        buf = ctypes.create_string_buffer(fmt.size)
        lib = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
        size = lib.proc_pidinfo(pid, 3, ctypes.c_uint64(0), buf, fmt.size)
        if size != fmt.size:
            # macOS can omit a zombie from proc_pidinfo until its parent reaps it.
            status = _output("/bin/ps", "-p", str(pid), "-o", "state=", empty_ok=True)
            if status.strip().startswith("Z"):
                raise ProcessLookupError
            os.kill(pid, 0)  # Distinguish a vanished target from a denied query.
            raise ValueError("start identity unavailable")
        info = fmt.unpack(buf.raw)
        if info[3] != pid or info[5] != info[7] or info[0] & 1:
            raise ValueError("system process or inconsistent identity")
        if info[1] == 5:  # SZOMB
            raise ProcessLookupError
        return f"{info[-2]}.{info[-1]:06d}", info[4], info[5]
    if sys.platform.startswith("linux"):
        root = Path("/proc") / str(pid)
        try:
            fields = (root / "stat").read_bytes().rsplit(b") ", 1)[1].split()
            if fields[0] in {b"Z", b"X"}:
                raise ProcessLookupError
            uid = root.stat().st_uid
        except FileNotFoundError:
            os.kill(pid, 0)
            raise ValueError("process metadata unavailable")
        # Field 22 is a monotonic tick count since boot, not a wall clock.
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        return boot + ":" + fields[19].decode(), int(fields[1]), uid
    raise ValueError("no reliable start identity on this platform")


def _children(pid):
    lines = _output("/usr/bin/pgrep", "-P", str(pid), empty_ok=True)
    return sorted(int(i) for i in lines.split())


def _lsof_names(pid, *args):
    out = _output("/usr/sbin/lsof", "-nP", "-a", "-p", str(pid), *args, "-Fn0", empty_ok=True)
    return [field[1:] for field in out.split("\0") if field.startswith("n")]


def _linux_listeners(root, sockets=None):
    ports = set()
    for proto in ("tcp", "tcp6"):
        table = root / "net" / proto
        if proto == "tcp6" and not table.exists():
            continue
        for line in table.read_text().splitlines()[1:]:
            fields = line.split()
            if sockets is not None:
                if f"socket:[{fields[9]}]" not in sockets:
                    continue
                if fields[3] != "0A":
                    raise ValueError("active TCP connection")
            if fields[3] == "0A":
                ports.add(int(fields[1].split(":")[-1], 16))
    return sorted(ports)


def _details(pid):
    if sys.platform == "darwin":
        buf = ctypes.create_string_buffer(4096)
        if ctypes.CDLL("/usr/lib/libproc.dylib").proc_pidpath(pid, buf, len(buf)) <= 0:
            raise ValueError("executable unavailable")
        exe = os.fsdecode(buf.value)
        args = _output("/bin/ps", "-ww", "-p", str(pid), "-o", "args=").split()
        cwd, = _lsof_names(pid, "-d", "cwd")
        listeners = _lsof_names(pid, "-iTCP")
        if any("->" in name for name in listeners):
            raise ValueError("active TCP connection")
        ports = sorted({int(name.rsplit(":", 1)[1]) for name in listeners})
    else:
        root = Path("/proc") / str(pid)
        exe = os.readlink(root / "exe")
        args = os.fsdecode((root / "cmdline").read_bytes()).rstrip("\0").split("\0")
        cwd = os.readlink(root / "cwd")
        ports = _linux_listeners(root, {os.readlink(fd) for fd in (root / "fd").iterdir()})
    if not os.path.isabs(cwd) or not os.path.isdir(cwd) or not args:
        raise ValueError("cannot verify working directory or command")
    return exe, args, cwd, ports


def _kind(exe, args):
    # Match the entrypoint, never a substring in a shell command or a prompt.
    name = Path(exe).name.lower()
    if name == "sleep" and len(args) == 2 and re.fullmatch(r"\d+[smhd]?", args[1]):
        return "timer"
    if re.fullmatch(r"python(?:3(?:\.\d+)?)?", name):
        flags = args[1:]
        while flags and flags[0] in ("-B", "-I", "-IB", "-u", "-b", "-E", "-s", "-S"):
            flags = flags[1:]
        if flags[:2] == ["-m", "http.server"]:
            return "http-preview"
    if name in {"node", "nodejs"} and len(args) > 1:
        if re.search(r"/node_modules/(?:\.bin/(?:vite|http-server)|vite/bin/vite\.js)$", args[1]):
            return "node-preview"
    return None


def _inspect(pid):
    if type(pid) is not int or not (1 < pid <= 2**31 - 1) or pid in {os.getpid(), os.getppid()}:
        return {"pid": pid, "state": "protected", "reason": "invalid, system or caller PID"}
    start, parent, uid = identity = _identity(pid)
    row = {"pid": pid, "start": start, "ppid": parent, "uid": uid}
    if uid != os.geteuid() or parent <= 1:
        return dict(row, state="protected", reason="other user, orphan or service")
    exe, args, cwd, ports = _details(pid)
    children = _children(pid)
    try:
        policy = Policy()
        policy.guard(canonical(cwd), target=False)
        if folded(cwd) in policy.boundaries:
            raise Refused("shared working directory")
    except Refused as error:
        return dict(row, state="protected", reason=str(error))
    row.update(program=Path(exe).name, cwd=cwd, children=children, tcp_ports=ports)
    if _identity(pid) != identity:
        return dict(row, state="review", reason="identity changed during inspection")
    kind = _kind(exe, args)
    if not kind:
        return dict(row, state="protected", reason="outside supported temporary commands")
    if children:
        return dict(row, state="review", reason="live children; verify each independently")
    if (kind == "timer" and ports) or (kind != "timer" and not ports):
        return dict(row, state="review", reason="unexpected listener state")
    digest = hashlib.sha256(json.dumps([row, exe, args], sort_keys=True).encode()).hexdigest()
    return dict(row, state="candidate", kind=kind, token=digest)


def inspect_process(pid):
    """A token detects changes. Only the agent can establish task ownership."""
    try:
        return _inspect(pid)
    except ProcessLookupError:
        return {"pid": pid, "state": "missing", "reason": "already exited"}
    except (OSError, ValueError, IndexError, RuntimeError, subprocess.SubprocessError) as error:
        reason = "active TCP connection" if str(error) == "active TCP connection" else type(error).__name__
        return {"pid": pid, "state": "review", "reason": f"incomplete inspection ({reason})"}


def _busy(ports):
    if not ports:
        return []
    if sys.platform == "darwin":
        return [port for port in ports if _output(
            "/usr/sbin/lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-Fp", empty_ok=True)]
    return sorted(set(ports).intersection(_linux_listeners(Path("/proc/self"))))


def _stop(pid, token):
    snapshot = inspect_process(pid)
    if snapshot["state"] != "candidate":
        status = "skipped" if snapshot["state"] == "missing" else snapshot["state"]
        return {"pid": pid, "status": status, "reason": snapshot["reason"]}
    if token != snapshot["token"]:
        return {"pid": pid, "status": "review", "reason": "snapshot changed"}
    expected = snapshot["start"], snapshot["ppid"], snapshot["uid"]
    fd = None
    try:
        if sys.platform.startswith("linux"):
            if not (hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal")):
                return {"pid": pid, "status": "review", "reason": "pidfd unavailable"}
            fd = os.pidfd_open(pid)
        if _children(pid) or _identity(pid) != expected:
            return {"pid": pid, "status": "review", "reason": "identity or children changed"}
        if fd is None:
            os.kill(pid, signal.SIGTERM)
        else:
            signal.pidfd_send_signal(fd, signal.SIGTERM)
    except ProcessLookupError:
        return {"pid": pid, "status": "skipped", "reason": "already exited"}
    finally:
        if fd is not None:
            os.close(fd)
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        try:
            if _identity(pid)[0] != expected[0]:
                return {"pid": pid, "status": "review", "reason": "PID reused after signal"}
        except ProcessLookupError:
            busy = _busy(snapshot["tcp_ports"])
            if busy:
                return {"pid": pid, "status": "review", "reason": "listener remains", "tcp_ports": busy}
            return {"pid": pid, "status": "stopped", "tcp_ports": snapshot["tcp_ports"],
                    "reason": "exit and TCP listeners checked"}
        time.sleep(0.05)
    return {"pid": pid, "status": "failed", "reason": "exit not confirmed; no escalation"}


def stop_process(pid, token):
    """Reinspect before one SIGTERM. Never signal a process group or retry."""
    try:
        return _stop(pid, token)
    except (OSError, ValueError, IndexError, RuntimeError, subprocess.SubprocessError) as error:
        return {"pid": pid, "status": "failed", "reason": f"stop or verification failed ({type(error).__name__})"}
