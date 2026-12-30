"""Offline guardrails for the opt-in 5.10 kernel and full ROM builds."""

import hashlib
import io
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/floppy-510"))
from boards import entries
from modules import LATE, REQUIRED, WIFI, load_order
from verify import export_package, verify_guard, verify_vendor_files
sys.path.pop(0)


class ModuleOrderTests(unittest.TestCase):
    def setUp(self):
        self.deps = {name: [] for name in REQUIRED | WIFI | LATE}
        self.deps["usb_notifier.ko"] = ["usb_notify_layer.ko", "usb_typec_manager.ko"]
        self.deps["fp_qbt2000.ko"] = ["fingerprint_sysfs.ko"]

    def order(self):
        return load_order(self.deps, sorted(self.deps, reverse=True))

    def test_dependencies_and_runtime_order(self):
        self.deps["usb_notifier.ko"].append("fp_qbt2000.ko")  # Exercise a transitive load.
        order = self.order()
        self.assertEqual(set(order), self.deps.keys() - LATE)
        self.assertEqual(len(order), len(set(order)))
        for chain in (("s2mps23-regulator", "ion_compat", "tzdev", "fp_qbt2000"),
                      ("fingerprint_sysfs", "fp_qbt2000", "usb_notifier"),
                      ("usb_notify_layer", "usb_notifier")):
            positions = [order.index(name + ".ko") for name in chain]
            self.assertEqual(positions, sorted(positions))

    def test_missing_controller_and_invalid_dependencies(self):
        self.deps["usb_notifier.ko"].append(next(iter(WIFI)))
        with self.assertRaisesRegex(ValueError, "Recovery"):
            self.order()
        self.deps["usb_notifier.ko"].pop()
        self.deps["tzdev.ko"].append("fp_qbt2000.ko")
        with self.assertRaisesRegex(ValueError, "Circular"):
            self.order()
        del self.deps["pdic_max77705.ko"]
        with self.assertRaisesRegex(ValueError, "Missing"):
            self.order()


class BootTableTests(unittest.TestCase):
    def test_reject_inconsistent_lengths_and_offsets(self):
        header = struct.pack(">8I", 0xD7B7AB1E, 104, 32, 32, 1, 32, 2048, 0)
        info = struct.pack(">6I", 0, 0, 2, 15, 0, 0)
        blob = struct.pack(">II", 0xD00DFEED, 40) + bytes(32)
        table = header + struct.pack(">II", 40, 64) + info + blob
        self.assertEqual(list(entries(table + bytes(4096))), [(info, blob)])
        for invalid in (b"", table[:-1], table[:36] + bytes(4) + table[40:],
                        table[:68] + bytes(4) + table[72:]):
            with self.assertRaises(ValueError):
                list(entries(invalid))


class PackageTests(unittest.TestCase):
    korean = ('getprop("ro.boot.em.model") == "SM-G998N" || abort("Wrong model");\n'
              'getprop("ro.boot.bootloader") == "G998NKSSCHZA9" || abort("Wrong firmware");\n')
    global_model = ('getprop("ro.boot.em.model") == "SM-G998B" || '
                    'getprop("ro.boot.em.model") == "SM-G998B/DS" || '
                    '(getprop("ro.boot.em.model") == "" && getprop("ro.boot.bootloader") == "G998BXXSJHZC2") '
                    '|| abort("Wrong model");\n')
    write = 'package_extract_file("boot.img", "/dev/block/by-name/boot");\n'

    def check(self, variant, script, extra=""):
        with ZipFile(io.BytesIO(), "w") as archive:
            archive.writestr("META-INF/com/android/metadata",
                             "ota-type=BLOCK\npre-device=p3s\npost-sdk-level=37\npost-timestamp=42\n" + extra)
            archive.writestr("META-INF/com/google/android/updater-script", script)
            return verify_guard(archive, variant)

    def test_model_and_firmware_before_writes(self):
        self.assertEqual(self.check("p3sks", self.korean + self.write), 42)
        self.assertEqual(self.check("p3s", self.global_model + self.write), 42)
        for variant, script in (("p3sks", self.global_model), ("p3s", self.korean),
                                ("p3sks", self.write + self.korean), ("p3sks", self.korean.splitlines()[0]),
                                ("p3sks", self.korean.replace("G998NKSSCHZA9", "G998BXXSJHZC2")),
                                ("p3s", self.global_model.replace("abort", "ui_print"))):
            with self.subTest(script=script), self.assertRaises(ValueError):
                self.check(variant, script)
        for unsafe in ("pre-build=older", "ota-downgrade=yes", "ota-wipe=yes"):
            with self.assertRaises(ValueError):
                self.check("p3sks", self.korean + self.write, unsafe)

    def test_output_is_separate_from_build(self):
        with tempfile.TemporaryDirectory() as temp:
            ota = Path(temp) / "original.zip"
            dest = Path(temp) / "artifacts"
            ota.write_bytes(b"trial")
            export_package(ota, "p3sks", "5.10.276", 42, dest)
            ota.write_bytes(b"next build")
            output, = dest.glob("*.zip")
            self.assertIn("SM-G998N", output.name)
            self.assertEqual(output.read_bytes(), b"trial")
            self.assertEqual(output.with_suffix(".zip.sha256").read_text(),
                             f"{hashlib.sha256(b'trial').hexdigest()}  {output.name}\n")

    def test_vendor_identity_and_interfaces(self):
        with tempfile.TemporaryDirectory() as temp:
            vendor = Path(temp)
            for name in ("bin/hw", "lib64", "etc/init"):
                (vendor / name).mkdir(parents=True)
            (vendor / "build.prop").write_text(
                "ro.product.vendor.model=SM-G998N\nro.product.vendor.device=p3s\nro.product.vendor.name=p3sksx\n")
            nodes = ("/dev/qbt2000_fd", "/dev/qbt2000_ipc")
            rules = vendor / "etc/ueventd.rc"
            rules.write_text("".join(f"{node} 0660 system system\n" for node in nodes))
            (vendor / "lib64/libbauthserver.so").write_bytes(("\0".join(nodes) + "\0").encode())
            (vendor / "lib64/libteecl.so").write_bytes(b"/dev/tzdev\0/dev/tziwsock\0/dev/tziwshmem\0")
            for service, interface, marker in (
                ("fingerprint-default", "biometrics.fingerprint", "libbauthserver.so"),
                ("usb_default", "usb", "/sys/devices/virtual/usb_notify/usb_control/usb_data_enabled"),
            ):
                binary = f"android.hardware.{interface}-service.samsung"
                (vendor / f"etc/init/{binary}.rc").write_text(f"service vendor.{service} /vendor/bin/hw/{binary}\n")
                (vendor / "bin/hw" / binary).write_text(marker)
            verify_vendor_files(vendor, "p3sks")
            with self.assertRaisesRegex(ValueError, "vendor.model"):
                verify_vendor_files(vendor, "p3s")
            for path, replacement, error in (
                (rules, rules.read_bytes() + b"/dev/qbt2000_fd 0666 root root\n", "ueventd"),
                (vendor / "lib64/libbauthserver.so", b"/dev/qbt2000_fd\0", "bauthserver"),
                (vendor / "lib64/libteecl.so", b"/dev/tzdev\0", "teecl"),
                (vendor / "bin/hw/android.hardware.usb-service.samsung", b"usb_sl", "usb_default"),
            ):
                original = path.read_bytes()
                path.write_bytes(replacement)
                with self.subTest(path=path), self.assertRaisesRegex(ValueError, error):
                    verify_vendor_files(vendor, "p3sks")
                path.write_bytes(original)


if __name__ == "__main__":
    unittest.main()
