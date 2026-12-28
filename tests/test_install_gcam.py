"""Run the optional installer against a mock ADB transport and SDK inspector."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile

INSTALLER = Path(__file__).resolve().parents[1] / "scripts/install-gcam.sh"
PIXEL = "com.google.android.GoogleCamera"
BAD_VERSION = "11.3.038.1034874806.21"


class CameraInstaller(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.calls = self.base / "calls"
        self.apk = self.base / "arbitrary name.apk"
        with zipfile.ZipFile(self.apk, "w") as archive:
            archive.writestr("AndroidManifest.xml", "test")
        self.tool("adb", """echo "$@" >> "$CALLS"
case "$3" in
  shell) echo p3s ;;
  install|push) exit 0 ;;
  *) exit 1 ;;
esac""")
        self.tool("aapt2", """test "$1 $2" = "dump badging"
test -f "$3"
printf '%s\\n' "$BADGING" """)

    def tool(self, name, contents):
        tool = self.base / name
        tool.write_text("#!/bin/sh\nset -eu\n" + contents + "\n")
        tool.chmod(0o755)

    def install(self, package, version):
        result = subprocess.run(
            [INSTALLER, "-s", "test-serial", "--apk", self.apk],
            env={"HOME": str(self.base), "PATH": f"{self.base}:{os.defpath}",
                 "CALLS": str(self.calls),
                 "BADGING": f"package: name='{package}' versionCode='37' versionName='{version}'"},
            capture_output=True, text=True)
        self.assertNotIn("test-serial", result.stdout + result.stderr)
        return result

    def test_reject_known_provider_crash_before_install(self):
        result = self.install(PIXEL, BAD_VERSION)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("CameraContentProvider", result.stderr)
        self.assertEqual(self.calls.read_text().splitlines(),
                         ["-s test-serial shell getprop ro.product.device"])

    def test_do_not_block_other_ports_by_name_or_version_alone(self):
        for package, version in ((PIXEL, "9.6"), ("com.samsung.android.scan3d", BAD_VERSION)):
            with self.subTest(package=package):
                result = self.install(package, version)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(self.calls.read_text().endswith(f" install -r -g {self.apk}\n"))

    def test_refuse_unreadable_metadata(self):
        result = self.install("", "")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(" install ", self.calls.read_text())


if __name__ == "__main__":
    unittest.main()
