"""Exercise OTA guards and kernel validation without hardware or test keys."""

import gzip
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import check_boot

ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("ksu_package", ROOT / "tools/kernelsu-next/package.py")
ksu = module_from_spec(spec)
spec.loader.exec_module(ksu)


def image(options=b"", release=ksu.RELEASE):
    return (bytes(56) + b"ARM\x64Linux version " + release.encode() + b" build\nIKCFG_ST"
            + gzip.compress(b"CONFIG_SECURITY_SELINUX=y\nCONFIG_MODVERSIONS=y\n" + options))


class KernelChecks(unittest.TestCase):
    def test_only_the_three_expected_options_are_added(self):
        options = b"CONFIG_KSU=y\nCONFIG_KSU_NEXT=y\nCONFIG_KSU_MANUAL_HOOK=y\n"
        with patch.object(check_boot, "boot_parts", return_value=(image(), b"original")):
            ksu.validate_kernel(b"", image(options))
            for candidate in (image(), image(options, "5.4.305"), image(options + b"CONFIG_KSU_DEBUG=y\n"),
                              image(options).replace(b"ARM\x64", b"bad!")):
                with self.assertRaises(ValueError):
                    ksu.validate_kernel(b"", candidate)

    def test_edify_checks_precede_the_only_write_and_rollback_is_exact(self):
        start, end = b"A" * 8192, b"B" * 8192
        others = {"vendor_boot": b"V" * 4096, "dtbo": b"D" * 4096}
        write = 'package_extract_file("boot.img", "/dev/block/by-name/boot")'
        for variant, (model, bl) in ksu.MODELS.items():
            for before, after in [(start, end), (end, start)]:
                script = ksu.updater_script(variant, before, after, others)
                self.assertEqual(script.count("package_extract_file"), 1)
                checks, readback = script.split(write)
                self.assertIn(f'getprop("ro.boot.em.model") == "{model}"', checks)
                self.assertIn(f'getprop("ro.boot.bootloader") == "{bl}"', checks)
                self.assertEqual("SM-G998B/DS" in checks, variant == "p3s")
                self.assertEqual("SM-G998N" in checks, variant == "p3sks")
                for name, data in {"boot": before, **others}.items():
                    self.assertIn(f'range_sha1("/dev/block/by-name/{name}", "2,0,{len(data)//4096}")', checks)
                    self.assertIn(hashlib.sha1(data, usedforsecurity=False).hexdigest(), checks)
                self.assertIn(hashlib.sha1(after, usedforsecurity=False).hexdigest(), readback)
                self.assertNotIn("vbmeta", script)
        with self.assertRaises(ValueError):
            ksu.block_check("boot", b"short", "Wrong length")

    def test_catalog_and_all_user_guides_select_the_same_model(self):
        catalog = json.loads((ROOT / "ota/kernelsu.json").read_text())
        post = (ROOT / "docs/XDA_POST_20261229.txt").read_text()
        guide = (ROOT / "docs/KERNELSU.md").read_text()
        self.assertEqual(set(catalog), set(ksu.MODELS))
        for v, (model, bl) in ksu.MODELS.items():
            tag = f"v12.5-20261229-{v}"
            pin = (ROOT / "ota/checksums" / (tag + ".sha256")).read_text().split()[0]
            record = catalog[v]
            self.assertEqual(pin, record["rom"])
            self.assertEqual(record["folder"], f"{v}/{tag}/kernelsu-next")
            for name, digest in record["files"].items():
                self.assertRegex(digest, r"^[a-f0-9]{64}$")
                if name == "README.txt":
                    continue
                url = f"https://evolutionx.appaiproxy.com/{record['folder']}/{name}"
                self.assertIn(url, guide)
                if name.endswith(".zip"):
                    self.assertTrue(name.startswith(model + "-"))
                    for text in (post, guide):
                        self.assertIn(url, text)
                        self.assertIn("adb sideload " + name, text)
                        self.assertIn(bl, text)


if __name__ == "__main__":
    unittest.main()
