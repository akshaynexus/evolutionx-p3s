"""Offline recovery layout and packaging regressions. No phone or downloaded image."""
import gzip
import hashlib
from pathlib import Path
import struct
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from scripts import ultrafox as fox


ROOT = Path(__file__).resolve().parents[1]
RECOVERY_MARKERS = b"Cannot unmount %s before installation /tmp/p3s-vintf\0"


def align(data, size=4):
    return data + bytes(-len(data) % size)


def cpio(files):
    parts = []
    for name, contents in [*files.items(), ("TRAILER!!!", b"")]:
        fields = [1, 0o100644, 0, 0, 1, 0, len(contents), 0, 0, 0, 0, len(name) + 1, 0]
        header = "070701" + "".join(f"{value:08x}" for value in fields)
        parts.extend([align((header + name + "\0").encode()), align(contents)])
    return gzip.compress(b"".join(parts))


def table(regions):
    blobs = [align(b"SAMSUNG,P3S_" + name + b"\0") for name in regions]
    offset = 32 + len(blobs) * 32
    total = offset + sum(map(len, blobs))
    result = struct.pack(">8I", 0xD7B7AB1E, total, 32, 32, len(blobs), 32, 2048, 0)
    for blob in blobs:
        result += struct.pack(">8I", len(blob), offset, 0, 0, 2, 15, 0, 0)
        offset += len(blob)
    return result + b"".join(blobs)


def image(dtbo, files):
    kernel, dtb = b"k", b"base"
    rd = cpio(files)
    header = bytearray(4096)
    header[:8] = b"ANDROID!"
    struct.pack_into("<5I", header, 8, len(kernel), 0, len(rd), 0, 0)
    struct.pack_into("<II", header, 36, 4096, 2)
    body = align(kernel, 4096) + align(rd, 4096)
    struct.pack_into("<IQII", header, 1632, len(dtbo), len(header) + len(body), 1660, len(dtb))
    return bytes(header) + body + align(dtbo, 4096) + align(dtb, 4096) + b"SEANDROIDENFORCE"


class UltraFoxTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / "work"
        self.work.mkdir()
        self.mixed = table(fox.REGIONS.values())
        self.tables = {key: table([region]) for key, region in fox.REGIONS.items()}
        replacements = patch.multiple(fox, DTBO=fox.digest(self.mixed), DTB=fox.digest(b"base"),
                                      KERNEL=fox.digest(b"k"),
                                      TABLES={k: fox.digest(v) for k, v in self.tables.items()})
        replacements.start()
        self.addCleanup(replacements.stop)
        self.files = {
            "system/etc/ultrafox.txt": fox.credits("p3s"),
            "system/bin/recovery": RECOVERY_MARKERS + b"EvoX-SM-G998B\0",
            "system/etc/init/p3s-recovery-crypto.rc": (
                b"service p3s-keymaster /vendor/bin/hw/android.hardware.keymaster@4.0-service.samsung"),
            "system/etc/recovery.fstab": b"".join(
                f"{part} /{part} {fs} ro wait,logical\n".encode() for part, fs in fox.LOGICAL.items()),
        }

    def test_single_region_with_original_board_fields(self):
        for variant, expected in self.tables.items():
            actual = fox.regional_dtbo(self.mixed, variant)
            self.assertEqual(actual, expected)
            self.files["system/etc/ultrafox.txt"] = fox.credits(variant)
            label = f"EvoX-{fox.MODELS[variant]}".encode()
            self.files["system/bin/recovery"] = RECOVERY_MARKERS + label + b"\0"
            fox.verify(image(actual, self.files), variant)
        with self.assertRaisesRegex(ValueError, "multi-model"):
            fox.regional_dtbo(self.mixed[:-1], "p3s")

    def test_orangefox_variant_follows_board_on_workspace_reuse(self):
        prebuilt = self.root / "p3s/prebuilt"
        prebuilt.mkdir(parents=True)
        (self.root / "recovery/root/system/etc").mkdir(parents=True)
        for name, data in (("Image", b"k"), ("dtb", b"base"), ("dtbo.img", self.mixed)):
            (prebuilt / name).write_bytes(data)
        for variant, model in (("p3s", "SM-G998B"), ("p3sks", "SM-G998N"), ("p3s", "SM-G998B")):
            fox.configure(self.root, variant)
            config = (self.root / "p3s/ultrafox.mk").read_text().splitlines()
            self.assertIn(f"FOX_VARIANT := EvoX-{model}", config)
            self.assertEqual((prebuilt / f"ultrafox-{variant}.img").read_bytes(), self.tables[variant])
            self.assertEqual((self.root / "recovery/root/system/etc/ultrafox.txt").read_bytes(),
                             fox.credits(variant))

    def test_reject_default_mixed_or_wrong_compiled_variant(self):
        for label in (b"default", b"EvoX-SM-G998N", b"EvoX-SM-G998B\0EvoX-SM-G998N"):
            bad = RECOVERY_MARKERS + label + b"\0"
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "OrangeFox variant"):
                fox.verify(image(self.tables["p3s"], {**self.files, "system/bin/recovery": bad}), "p3s")

    def test_reject_wrong_model_incomplete_or_foreign_image(self):
        valid = image(self.tables["p3s"], self.files)
        for bad in [valid[:-1], b"broken", valid[:4096] + b"x" + valid[4097:],
                    image(self.mixed, self.files), image(self.tables["p3sks"], self.files)]:
            with self.assertRaises(ValueError):
                fox.verify(bad, "p3s")
        with self.assertRaisesRegex(ValueError, "model DTBO"):
            fox.verify(valid, "p3sks")
        for key in self.files:
            with self.subTest(key=key), self.assertRaises(ValueError):
                fox.verify(image(self.tables["p3s"], {**self.files, key: b""}), "p3s")

    def test_decline_unprepared_korean_inputs_and_qpr2(self):
        script = ROOT / "scripts/ultrafox.py"
        run = subprocess.run(["python3", script, "configure", self.work, "p3sks",
                              "--evo-root", self.root], text=True, capture_output=True)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("G998NKSSCHZA9", run.stderr)
        result = subprocess.run([ROOT / "scripts/ultrafox.sh", "build", self.root],
                                env={"EVO_VARIANT": "p3sks", "EVO_BRANCH": "cnb-q2",
                                     "PATH": "/usr/bin:/bin", "HOME": str(self.root)},
                                capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / "artifacts").exists())

    def test_recovery_only_and_no_overwrite(self):
        valid = image(self.tables["p3s"], self.files)
        for path, data in {
            "work/fox_12.1/out-p3s/target/product/p3s/recovery.img": valid,
            "work/inputs/recipe/NOTICE.md": b"original attribution\n",
            "recipe/sources.env": b"RECIPE_REV=test\n",
        }.items():
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        fox.package(self.work, "p3s")
        [folder] = (self.root / "artifacts").iterdir()
        with tarfile.open(next(folder.glob("*.tar")), "r:") as tar:
            self.assertEqual(tar.getnames(), ["recovery.img"])
            self.assertEqual(tar.extractfile("recovery.img").read(), valid)
        self.assertEqual(next(folder.glob("*.img")).read_bytes(), valid)
        self.assertIn("malick186", (folder / "NOTICE.md").read_text())
        self.assertIn("Czekoloczek", (folder / "NOTICE.md").read_text())
        self.assertEqual((folder / "R13-NOTICE.md").read_bytes(), b"original attribution\n")
        for line in (folder / "SHA256SUMS").read_text().splitlines():
            sha, name = line.split("  ")
            self.assertEqual(sha, hashlib.sha256((folder / name).read_bytes()).hexdigest())
        with self.assertRaisesRegex(ValueError, "already exists"):
            fox.package(self.work, "p3s")
