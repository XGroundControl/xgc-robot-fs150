"""Check passive UART classification without opening a flight-controller port."""
import os
from pathlib import Path
import pty
import shutil
import subprocess
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1] / "onboard/autostart/src/fs150_onboard_autostart"
CHECK = BASE / "scripts/wait-device"


class UartGate(unittest.TestCase):
    def test_kernel_rows(self):
        table = "17: uart:unknown port:0\n7: uart:unknown port:00000000 irq:0\n1: uart:16550A port:1\n"
        for node, missing in (("ttyS7", True), ("ttyS1", False), ("ttyS2", False),
                              ("ttyUSB7", False), ("ttyACM7", False), ("pts/7", False)):
            with self.subTest(node=node):
                result = subprocess.run(["bash", "-c", 'source "$1"; unknown_uart "$2"',
                                         "test", CHECK, "/dev/" + node], input=table, text=True)
                self.assertEqual(result.returncode, 0 if missing else 1)

    def test_delayed_pty_and_absent_devices(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, slave)
        self.addCleanup(os.close, master)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "uart"
            for invalid in (path, CHECK, "/dev/null"):
                result = subprocess.run([CHECK, invalid, "0"], capture_output=True)
                self.assertEqual(result.returncode, 1)
            with subprocess.Popen([CHECK, path, "3"]) as gate:
                with self.assertRaises(subprocess.TimeoutExpired):
                    gate.wait(timeout=0.1)
                path.symlink_to(os.ttyname(slave))
                self.assertEqual(gate.wait(timeout=4), 0)

    def test_managed_start_handles_only_missing_controller(self):
        unit = (BASE / "systemd/xgc2-fs150-mavlink-router.service").read_text()
        self.assertNotIn("ExecCondition=", unit)
        self.assertIn("ExecStart=/usr/lib/xgc2/fs150/autostart/start-communication --systemd", unit)
        self.assertIn("Restart=on-failure", unit)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            script = root / "start-communication"
            shutil.copy2(BASE / "scripts" / script.name, script)
            gate = root / "wait-device"
            gate.write_text('#!/bin/bash\nexit "$GATE_STATUS"\n')
            gate.chmod(0o755)
            router = root / "router"
            router.write_text("#!/bin/bash\ntouch routed\nexit 77\n")
            router.chmod(0o755)
            for status, args, expected in [(77, [], 77), (77, ["--systemd"], 0),
                                           (1, ["--systemd"], 1), (2, ["--systemd"], 2),
                                           (0, ["--systemd"], 77)]:
                env = dict(os.environ, ROUTER_BIN=str(router), ROUTER_CONF=str(script),
                           ROUTER_CONF_D=folder, GATE_STATUS=str(status))
                result = subprocess.run([script, *args], cwd=root, env=env, capture_output=True)
                self.assertEqual(result.returncode, expected, result.stderr)
                self.assertEqual((root / "routed").exists(), status == 0)


if __name__ == "__main__":
    unittest.main()
