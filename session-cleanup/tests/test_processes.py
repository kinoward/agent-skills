"""Exercise only isolated children launched directly by this test."""

import json
import os
import socket
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import processes
import cleanup


class ProcessTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def launch(self, *command, cwd=None):
        process = subprocess.Popen(command, cwd=cwd or self.root,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)

        def release():
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=5)

        self.addCleanup(release)
        return process

    def observe(self, process, expected):
        deadline = time.monotonic() + 5
        while True:
            self.assertIsNone(process.poll(), "fixture process exited early")
            row = processes.inspect_process(process.pid)
            if row["state"] == expected or time.monotonic() >= deadline:
                self.assertEqual(row["state"], expected, row)
                return row
            time.sleep(0.05)

    def test_rejects_process_group_caller_and_parent(self):
        for pid in (-7, 0, 1, True, 2**31, os.getpid(), os.getppid()):
            self.assertEqual(processes.inspect_process(pid)["state"], "protected")

    def test_timer_identity_must_match_exact_pid(self):
        first = self.launch("/bin/sleep", "30")
        second = self.launch("/bin/sleep", "30")
        token = self.observe(first, "candidate")["token"]
        self.assertEqual(processes.stop_process(second.pid, token)["status"], "review")
        self.assertIsNone(second.poll())
        self.assertEqual(processes.stop_process(first.pid, token)["status"], "stopped")
        first.wait(timeout=3)
        self.assertEqual(processes.stop_process(first.pid, token)["status"], "skipped")
        self.assertIsNone(second.poll())

    def test_bound_preview_and_listener_verification(self):
        server = self.launch(sys.executable, "-IB", "-m", "http.server", "0", "--bind", "127.0.0.1")
        row = self.observe(server, "candidate")
        self.assertEqual(row["ppid"], os.getpid())
        self.assertEqual(row["cwd"], str(self.root))
        self.assertEqual(len(row["tcp_ports"]), 1)
        self.assertEqual(processes.stop_process(server.pid, row["token"])["status"], "stopped")
        self.assertEqual(processes._busy(row["tcp_ports"]), [])

    def test_in_use_server_is_retained_after_plan(self):
        server = self.launch(sys.executable, "-IB", "-m", "http.server", "0", "--bind", "127.0.0.1")
        row = self.observe(server, "candidate")
        with socket.create_connection(("127.0.0.1", row["tcp_ports"][0]), timeout=3):
            self.observe(server, "review")
            self.assertEqual(processes.stop_process(server.pid, row["token"])["status"], "review")
            self.assertIsNone(server.poll())

    def test_exit_before_apply_and_port_reuse(self):
        server = self.launch(sys.executable, "-IB", "-m", "http.server", "0", "--bind", "127.0.0.1")
        port, = self.observe(server, "candidate")["tcp_ports"]
        plan = cleanup.build(None, [], [server.pid], "preview finished", {})
        server.terminate()
        server.wait(timeout=5)
        replacement = self.launch(sys.executable, "-IB", "-m", "http.server", str(port),
                                  "--bind", "127.0.0.1")
        self.assertEqual([port], self.observe(replacement, "candidate")["tcp_ports"])
        receipt = cleanup.execute(plan, plan["id"])
        self.assertEqual("skipped", receipt["results"][0]["status"])
        self.assertTrue(receipt["issues"])
        self.assertIsNone(replacement.poll())

    def test_protected_working_directory(self):
        protected = self.root / ".dsh"
        protected.mkdir()
        timer = self.launch("/bin/sleep", "30", cwd=protected)
        self.assertNotIn("token", self.observe(timer, "protected"))
        self.assertIsNone(timer.poll())

    def test_unknown_command_redacts_arguments(self):
        worker = self.launch(sys.executable, "-IB", "-c", "import time; time.sleep(30)",
                             "-m", "http.server", "private-marker")
        row = self.observe(worker, "protected")
        self.assertNotIn("private-marker", json.dumps(row))
        self.assertEqual(processes.stop_process(worker.pid, "stale")["status"], "protected")
        self.assertIsNone(worker.poll())

    def test_active_children_are_never_group_signalled(self):
        # The fixture starts one timer and blocks until we request a normal exit.
        source = """
import subprocess
from pathlib import Path
import time
with subprocess.Popen(['/bin/sleep', '20']) as child:
    try:
        Path('ready').write_text(str(child.pid))
        while not Path('release').exists() and child.poll() is None:
            time.sleep(.025)
    finally:
        child.terminate()
"""
        worker = self.launch(sys.executable, "-IB", "-c", source)
        try:
            deadline = time.monotonic() + 4
            while not (self.root / "ready").exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            child = int((self.root / "ready").read_text())
            row = processes.inspect_process(worker.pid)
            self.assertIn(child, row["children"])
            self.assertNotEqual(row["state"], "candidate")
            self.assertIsNone(worker.poll())
        finally:
            (self.root / "release").touch()
            worker.wait(timeout=4)
