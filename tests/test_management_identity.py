#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-XGC-NonCommercial-1.0
"""Exercise address selection and the diagnostic launcher with isolated inputs."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "onboard/autostart/src/fs150_onboard_autostart/scripts"
loader = importlib.machinery.SourceFileLoader("management", str(SCRIPTS / "management-identity"))
spec = importlib.util.spec_from_loader(loader.name, loader)
management = importlib.util.module_from_spec(spec)
loader.exec_module(management)


def rows(*addresses):
    return [{"addr_info": [{"family": "inet", "local": address, "prefixlen": 24, "scope": "global"}
                           for address in addresses]}]


class Management(unittest.TestCase):
    def test_entire_host_range(self):
        for host in range(11, 255):
            self.assertEqual(management.resolve(rows("192.0.2." + str(host))), host - 10)

    def test_ambiguous_missing_or_invalid(self):
        for addresses in ([], ["192.0.2.10"], ["192.0.2.255"], ["192.0.2.17", "198.51.100.17"],
                          ["169.254.0.17"], ["127.0.0.17"], ["224.0.0.17"], ["bad"]):
            with self.subTest(addresses=addresses), self.assertRaises(ValueError):
                management.resolve(rows(*addresses))
        for key, value in (("prefixlen", 16), ("tentative", True), ("scope", "link"), ("dadfailed", True)):
            data = rows("192.0.2.17")
            data[0]["addr_info"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                management.resolve(data)

    def test_explicit_address_must_be_active_and_consistent(self):
        data = rows("192.0.2.17", "198.51.100.44")
        self.assertEqual(management.resolve(data, "198.51.100.44", "34"), 34)
        for address, system in (("198.51.100.44", "7"), ("192.0.2.24", "14"), ("", "7")):
            with self.assertRaises(ValueError):
                management.resolve(data, address, system)

    def test_launcher_never_skips_expected_id(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for item in ("start-mavros", "management-identity"):
                shutil.copyfile(SCRIPTS / item, root / item)
            (root / "ip").write_text('#!/bin/sh\nprintf "%s" "$ADDR"\n')
            (root / "ip").chmod(0o755)
            (root / "roslaunch").write_text('#!/bin/sh\nprintf "%s\\n" "$@" >"$LOG"\n')
            (root / "roslaunch").chmod(0o755)
            (root / "read-fcu-identity").write_text(
                "import os, sys\nassert sys.argv[1:] == ['--expected', os.environ['ACTUAL']]\n"
                "print(os.environ['ACTUAL'])\n")
            log = root / "calls"
            for data, selected, actual, success in [
                (rows(), "", "7", False),
                (rows("192.0.2.17", "198.51.100.44"), "", "7", False),
                (rows("192.0.2.17"), "", "8", False),
                (rows("192.0.2.17", "198.51.100.44"), "198.51.100.44", "34", True),
                (rows("192.0.2.254"), "", "244", True),
            ]:
                if log.exists():
                    log.unlink()
                env = dict(PATH=str(root) + ":" + os.environ["PATH"], ROS_DISTRO="isolated-test",
                           ADDR=json.dumps(data), FS150_MANAGEMENT_IP=selected, ACTUAL=actual, LOG=str(log))
                result = subprocess.run(["bash", root / "start-mavros"], env=env,
                                        capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode == 0, success, result.stderr)
                self.assertEqual(log.exists(), success)
                if success:
                    self.assertIn("tgt_system:=" + actual, log.read_text().splitlines())


if __name__ == "__main__":
    unittest.main()
