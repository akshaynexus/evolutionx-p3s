"""Host-only boot packaging. Fixtures contain marker strings, never usable root images."""

import gzip
import hashlib
import json
from pathlib import Path
import struct
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from scripts import check_boot as boot


def cpio(items):
    buf = bytearray()

    def pad():
        buf.extend(bytes(-len(buf) % 4))

    for name, data in [*items, ("TRAILER!!!", b"")]:
        raw = name.encode() + b"\0"
        fields = [1, 0o100644, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(raw), 0]
        buf.extend(b"070701" + "".join(f"{n:08x}" for n in fields).encode() + raw)
        pad()
        buf.extend(data)
        pad()
    return bytes(buf)


def image(kernel=b"example", extra=()):
    disk = gzip.compress(cpio([("init", b"init"), *extra]))
    header = struct.pack("<8s4I16xI", b"ANDROID!", len(kernel), len(disk), 0, 1580, 3)
    return header.ljust(4096, b"\0") + kernel.ljust(4096, b"\0") + disk


class BootTests(unittest.TestCase):
    markers = [(".backup/.magisk", b"RECOVERYMODE=false\nVENDORBOOT=false\n"),
               ("overlay.d/sbin/magisk.xz", b"sample")]

    def test_pins_match_published_lists(self):
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(set(boot.PINS), {"p3s", "p3sks"})
        self.assertEqual(len(set(boot.PINS.values())), 2)
        for variant, digest in boot.PINS.items():
            pin = root / "ota/checksums" / f"v12.5-20261229-{variant}.sha256"
            self.assertIn(digest + "  boot.img", pin.read_text().splitlines())
        signed = json.loads((root / "ota/signed.json").read_text())
        self.assertEqual({r["ota"]["filename"].split("-")[2] for r in signed.values()}, {boot.SIGNED_DAY})
        self.assertEqual(boot.SIGNED_PINS, {v: r["files"]["boot.img"] for v, r in signed.items()})

    def test_same_build_and_matching_ramdisk(self):
        original = image()
        with patch.dict(boot.PINS, p3s=hashlib.sha256(original).hexdigest()):
            self.assertEqual(boot.check("p3s", original), "20261229")
            boot.check("p3s", original, image(extra=self.markers))
            with patch.dict(boot.SIGNED_PINS, p3s=hashlib.sha256(original).hexdigest()), \
                    patch.dict(boot.PINS, p3s="0" * 64):
                self.assertEqual(boot.check("p3s", original, image(extra=self.markers)), boot.SIGNED_DAY)
            with self.assertRaisesRegex(ValueError, "Wrong original"):
                boot.check("p3sks", original)
            modified = image(extra=self.markers)
            for bad in (original, b"VNDRBOOT" + modified[8:], modified[:8192], modified[:-6],
                        modified[:16] + b"\1" + modified[17:], image(kernel=b"changed", extra=self.markers),
                        image(extra=[(".backup/.magisk", b"RECOVERYMODE=true\n"), self.markers[1]])):
                with self.subTest(length=len(bad)), self.assertRaises((ValueError, EOFError)):
                    boot.check("p3s", original, bad)

    def test_odin_tar_has_only_boot_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "original.tar"
            data = image()
            boot.make_tar(out, data)
            with tarfile.open(out, "r:") as archive:
                self.assertEqual(archive.getnames(), ["boot.img"])
                self.assertTrue(archive.getmember("boot.img").isfile())
                self.assertEqual(archive.extractfile("boot.img").read(), data)
            with self.assertRaises(FileExistsError):
                boot.make_tar(out, b"different")
            with self.assertRaises(ValueError):
                boot.read_image(out)

    def test_ramdisk_bounds(self):
        with self.assertRaisesRegex(ValueError, "Oversized"):
            list(boot.ramdisk_files(gzip.compress(bytes(100)), limit=50))
        with self.assertRaises(ValueError):
            list(boot.ramdisk_files(gzip.compress(cpio([]) + b"more")))
