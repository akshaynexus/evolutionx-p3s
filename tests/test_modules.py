"""Offline checks for the p3s module and stock BOOT release gate."""

import gzip
import struct
import unittest
from unittest.mock import patch

from scripts import check_modules as modules


RELEASE = "5.4.305-Floppy-V--g3203d47eb2ff"
MAGIC = RELEASE + " SMP preempt mod_unload modversions aarch64"


def module(magic=MAGIC, symbol=b"module_layout"):
    names = b"\0.shstrtab\0.modinfo\0__versions\0"
    sections = [(b".shstrtab", names),
                (b".modinfo", b"vermagic=" + magic.encode() + b"\0"),
                (b"__versions", struct.pack("<Q56s", 0x123, symbol))]
    data = bytearray(64 * 5)
    data[:6] = b"\x7fELF\x02\x01"
    struct.pack_into("<H", data, 18, 183)
    struct.pack_into("<Q", data, 40, 64)
    struct.pack_into("<HHH", data, 58, 64, 4, 1)
    for i, (name, content) in enumerate(sections, 2):
        struct.pack_into("<I", data, i * 64, names.index(name))
        struct.pack_into("<QQ", data, i * 64 + 24, len(data), len(content))
        data.extend(content)
    return bytes(data)


class ModuleTests(unittest.TestCase):
    def setUp(self):
        self.files = {"a.ko": module(), "b.ko": module(), "modules.load": b"a\nb.ko\n",
                      "modules.dep": b"/lib/modules/a.ko: /lib/modules/b.ko\n/lib/modules/b.ko:\n"}
        self.exports = {"module_layout": 0x123}

    def test_obj_versions_and_dependencies(self):
        self.assertEqual(modules.audit(self.files, RELEASE, self.exports), (2, 2, 1, 0))
        for name, value in [("modules.load", b"unlisted"), ("modules.dep", b"a.ko: missing.ko\nb.ko:\n"),
                            ("modules.dep", b"a.ko:\na.ko:\n"), ("modules.dep", b"a.ko\nb.ko\n"),
                            ("a.ko", module("5.4.302")), ("b.ko", module(symbol=b"another")),
                            ("a.ko", module()[:-1]), ("a.ko", b"bad ELF")]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                modules.audit({**self.files, name: value}, RELEASE, self.exports)
        with self.assertRaisesRegex(ValueError, "incompatible"):
            modules.audit(self.files, RELEASE, {"module_layout": 0x124})

    def test_historical_exceptions_do_not_relax_indexed_checks(self):
        self.files["obsolete.ko"] = module("5.4.302")
        with self.assertRaisesRegex(ValueError, "unindexed modules"):
            modules.audit(self.files, RELEASE, self.exports)
        self.assertEqual(modules.audit(self.files, RELEASE, self.exports, allow_unindexed=True), (2, 2, 1, 1))
        del self.files["b.ko"]
        with self.assertRaises(ValueError):
            modules.audit(self.files, RELEASE, self.exports, allow_unindexed=True)

    def test_regular_rom_must_use_stock_kernel_and_ramdisk(self):
        def kernel(extra):
            raw = b"CONFIG_SECURITY_SELINUX=y\nCONFIG_MODVERSIONS=y\n" + extra
            return b"IKCFG_ST" + gzip.compress(raw) + b"IKCFG_ED"

        with patch.object(modules, "ramdisk_files", return_value=[("init", b"init")]):
            modules.check_public_boot(kernel(b"# CONFIG_KSU is not set\n"), b"")
            for altered in (kernel(b"CONFIG_KSU=y\n"), kernel(b"CONFIG_KSU_NEXT=m\n"), kernel(b"")[:-1]):
                with self.assertRaises(ValueError):
                    modules.check_public_boot(altered, b"")
        for name in (".backup/.magisk", "overlay.d/sbin/magisk.xz"):
            with patch.object(modules, "ramdisk_files", return_value=[(name, b"test")]):
                with self.assertRaisesRegex(ValueError, "Patched BOOT"):
                    modules.check_public_boot(kernel(b""), b"")


if __name__ == "__main__":
    unittest.main()
