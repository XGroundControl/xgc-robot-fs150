#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-XGC-NonCommercial-1.0
"""Check the public FS150 package inputs before packaging."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ONBOARD = ROOT / "onboard"


class Delivery(unittest.TestCase):
    def test_endpoint_is_supplied_by_the_caller(self):
        doc = json.loads((ROOT / "process-definitions/mavros-px4-physical.json").read_text())
        definition, = doc["definitions"]
        self.assertEqual(definition["version"], "2.0.0")
        params = definition["parameters"]
        self.assertIn("fcuUrl", params["required"])
        self.assertNotIn("default", params["properties"]["fcuUrl"])
        self.assertIn("fcu_url:=${fcuUrl}", definition["command"]["args"])

    def test_source_terms(self):
        name = "LicenseRef-XGC-NonCommercial-1.0"
        terms = (ROOT / "LICENSES" / (name + ".txt")).read_bytes()
        self.assertEqual((ROOT / "LICENSE").read_bytes(), terms)
        notice = (ROOT / "NOTICE").read_text()
        self.assertIn("Proprietary.", notice)
        self.assertIn("LICENSES/catkin-BSD.txt", notice)
        for path in notice.splitlines():
            if path.startswith("  ") and "/" in path:
                self.assertTrue((ROOT / path.strip()).is_file(), path)
        for name in ("autostart", "sensors"):
            package = ONBOARD / name / "src" / ("fs150_onboard_" + name) / "package.xml"
            self.assertEqual(ET.parse(package).findtext("license"), "LicenseRef-XGC-NonCommercial-1.0")
        self.assertEqual((ONBOARD / "autostart/src/CMakeLists.txt").read_bytes(),
                         (ONBOARD / "sensors/src/CMakeLists.txt").read_bytes())

    def test_profile_inventory(self):
        inventory = (ROOT / ".xgc2/profile-files.txt").read_text().splitlines()
        self.assertEqual(inventory, sorted(set(inventory)))
        for name in inventory:
            path = ROOT / name
            self.assertTrue(path.is_file() and not path.is_symlink(), name)
            self.assertIn(ROOT, path.resolve().parents)
        self.assertFalse(any("onboard-telemetry" in name for name in inventory))

    def test_previous_packages_are_immutable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "xgc-fs150_0.1.0-1_all.deb"
            path.write_bytes(b"previous")
            result = subprocess.run([ROOT / ".xgc2/scripts/package_deb.sh", "--output-dir", tmp],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("fresh output directory", result.stderr)
            self.assertEqual(path.read_bytes(), b"previous")
            self.assertEqual(list(Path(tmp).iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
