#!/usr/bin/env python3
"""Check the real FS150 .deb control records offline, without running package hooks."""

from pathlib import Path
import io
import re
import subprocess
import sys
import tarfile
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[1]
PROCESS = "xgc-fs150-process-definitions"
PROFILE = "xgc-fs150"
ROUTER = "xgc-fs150-mavlink-router"
TOOLS = {"htop", "i2c-tools", "iproute2", "net-tools", "python3-pip", "socat", "tmux", "usbutils"}
CAMERA = {"xgc-media-edge", "gstreamer1.0-tools", "gstreamer1.0-plugins-good", "gstreamer1.0-plugins-ugly"}


def field(deb, name):
    return subprocess.check_output(["dpkg-deb", "--field", deb, name], text=True).strip()


def relations(deb, name):
    value = field(deb, name)
    return sorted(item.strip() for item in value.split(",")) if value else []


def data_file(deb, path):
    archive = subprocess.check_output(["dpkg-deb", "--fsys-tarfile", deb])
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        member = tar.extractfile("./" + path.lstrip("./"))
        if member is None:
            raise ValueError(f"missing {path} in {deb}")
        return member.read().decode()


def check_control(deb, package, apt):
    if field(deb, "Package") != package or field(deb, "Architecture") != "all":
        raise ValueError("wrong package identity")
    if package == PROFILE:
        depends = apt["depends"] + [f"{PROCESS} (= {field(deb, 'Version')})"]
        recommends = apt["recommends"]
    elif package == PROCESS:
        depends, recommends = [], []
    else:
        router, = (dep for dep in apt["depends"] if dep.split()[0] == "xgc-mavlink-router")
        depends = [router, "bash"]
        recommends = []
    for name, expected in (
        ("Depends", depends), ("Recommends", recommends), ("Pre-Depends", []), ("Suggests", []),
    ):
        actual = relations(deb, name)
        if actual != sorted(expected):
            raise ValueError(f"{package} {name}: {actual} differs from {sorted(expected)}")


def changed_deb(source, folder, name, value):
    """Build a negative specimen from the real package. Extraction never runs maintainer scripts."""
    stage = folder / "root"
    subprocess.run(["dpkg-deb", "--raw-extract", source, stage], check=True)
    control = stage / "DEBIAN/control"
    lines = [line for line in control.read_text().splitlines() if not line.startswith(name + ":")]
    control.write_text(f"{name}: {value}\n" + "\n".join(lines) + "\n")
    target = folder / "modified.deb"
    subprocess.run(["dpkg-deb", "--build", "--root-owner-group", stage, target],
                   check=True, stdout=subprocess.DEVNULL)
    return target


class PackageControl(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.apt = yaml.safe_load((ROOT / ".xgc2/product.yml").read_text())["apt"]
        cls.files = {}
        version = yaml.safe_load((ROOT / ".xgc2/product.yml").read_text())["version"]
        expected = {PROFILE, ROUTER, PROCESS}
        if set(cls.apt["packages"]) != expected:
            raise ValueError("FS150 inventory is incomplete")
        for package in sorted(expected):
            deb, = cls.directory.glob(package + "_*_all.deb")
            if field(deb, "Version") != version:
                raise ValueError("package version differs from the release")
            cls.files[package] = deb

    def test_profile(self):
        check_control(self.files[PROFILE], PROFILE, self.apt)
        recs = self.apt["recommends"]
        self.assertTrue(TOOLS | CAMERA <= {item.split()[0] for item in recs})
        self.assertTrue(any(item.startswith("xgc-media-edge (>= ") for item in recs))
        self.assertTrue(CAMERA.isdisjoint(dep.split()[0] for dep in self.apt["depends"]))

    def test_onboard_source_is_not_part_of_the_base_install(self):
        # A source checkout in this repository is selected by the station.
        # Check the real packages even when both metadata and packaging drift.
        onboard = re.compile(r"(?<![a-z0-9.+-])xgc2?-(?:agent|onboard-telemetry|zenoh-runtime)(?![a-z0-9.+-])")
        for package, deb in self.files.items():
            with self.subTest(package=package):
                for key in ("Pre-Depends", "Depends", "Recommends", "Suggests", "Provides"):
                    self.assertNotRegex(field(deb, key), onboard)
                files = subprocess.check_output(["dpkg-deb", "-c", deb], text=True)
                for path in ("./usr/bin/onboard-telemetry", "./usr/lib/onboard-telemetry/",
                             "./usr/lib/xgc2/xgc-agent", "/process-definitions/xgc2-onboard-telemetry.json"):
                    self.assertNotIn(path, files)

    def test_station_payload(self):
        deb = self.files[PROCESS]
        check_control(deb, PROCESS, self.apt)
        files = subprocess.check_output(["dpkg-deb", "-c", deb], text=True).splitlines()
        payload = [line.split()[-1] for line in files if not line.startswith("d")]
        definition = "./usr/share/xgc2/process-definitions/mavros-px4-physical.json"
        self.assertEqual(sorted(payload), sorted([
            definition,
            f"./usr/share/doc/{PROCESS}/README",
            f"./usr/share/doc/{PROCESS}/copyright",
        ]))
        for other in (PROFILE, ROUTER):
            self.assertNotIn(definition, subprocess.check_output(["dpkg-deb", "-c", self.files[other]], text=True))

    def test_router(self):
        check_control(self.files[ROUTER], ROUTER, self.apt)

    def test_copyright_notices(self):
        for package in sorted(self.files):
            with self.subTest(package=package):
                notice = data_file(self.files[package], f"usr/share/doc/{package}/copyright")
                self.assertIn("Copyright (c) 2026 XGC2 contributors", notice)
                self.assertEqual(notice, (ROOT / ".xgc2/copyright" / package).read_text())
                self.assertIn((ROOT / "LICENSE").read_text(), notice)
                self.assertEqual(notice.count((ROOT / "LICENSE").read_text()), 1)
        profile = data_file(self.files[PROFILE], f"usr/share/doc/{PROFILE}/copyright")
        self.assertIn("/opt/xgc2/robots/fs150/onboard/autostart/src/CMakeLists.txt", profile)
        self.assertIn("/opt/xgc2/robots/fs150/onboard/sensors/src/CMakeLists.txt", profile)
        self.assertIn("catkin/cmake/toplevel.cmake", profile)
        self.assertIn("Redistribution and use in source and binary forms", profile)
        self.assertIn((ROOT / "LICENSES/catkin-BSD.txt").read_text(), profile)
        self.assertIn("Troy Straszheim", profile)
        terms = (ROOT / "LICENSES/LicenseRef-XGC-NonCommercial-1.0.txt").read_text()
        self.assertIn(terms, profile)
        self.assertEqual(data_file(self.files[PROFILE], "usr/lib/xgc2/fs150/autostart/management-identity"),
                         (ROOT / "onboard/autostart/src/fs150_onboard_autostart/scripts/management-identity").read_text())
        for package in (ROUTER, PROCESS):
            notice = data_file(self.files[package], f"usr/share/doc/{package}/copyright")
            self.assertNotIn("catkin/cmake/toplevel.cmake", notice)
            self.assertIn(terms, notice)

    def test_reject_modified_control(self):
        recs = self.apt["recommends"]
        for package, name, value in (
            (PROCESS, "Depends", "xgc-mavlink-router"),
            (PROFILE, "Depends", ", ".join(self.apt["depends"])),
            (PROFILE, "Recommends", ", ".join(sorted(TOOLS))),
            (PROFILE, "Recommends", ", ".join(item for item in recs if item != "tmux")),
            (PROFILE, "Recommends", ", ".join(item for item in recs if item != "gstreamer1.0-tools")),
            (PROFILE, "Recommends", ", ".join(item.split()[0] for item in recs)),
            (PROFILE, "Depends", field(self.files[PROFILE], "Depends") + ", xgc-media-edge"),
            (ROUTER, "Recommends", "xgc-media-edge, gstreamer1.0-tools"),
            (ROUTER, "Suggests", "gstreamer1.0-plugins-ugly"),
            (ROUTER, "Depends", field(self.files[ROUTER], "Depends") + ", gstreamer1.0-plugins-good"),
        ):
            with self.subTest(package=package, field=name, value=value), tempfile.TemporaryDirectory() as tmp:
                deb = changed_deb(self.files[package], Path(tmp), name, value)
                with self.assertRaisesRegex(ValueError, package + " " + name):
                    check_control(deb, package, self.apt)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: check_package_control.py DEB_DIR")
    PackageControl.directory = Path(sys.argv.pop(1))
    unittest.main(verbosity=2)
