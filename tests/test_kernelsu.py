"""Exercise OTA guards and kernel validation without hardware or test keys."""

import gzip
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import check_boot

ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location("ksu_package", ROOT / "tools/kernelsu-next/package.py")
ksu = module_from_spec(spec)
spec.loader.exec_module(ksu)
release_spec = spec_from_file_location("ksu_release", ROOT / "tools/kernelsu-next/release.py")
release = module_from_spec(release_spec)
release_spec.loader.exec_module(release)


def image(options=b"", release=ksu.RELEASE):
    return (bytes(56) + b"ARM\x64Linux version " + release.encode() + b" build\nIKCFG_ST"
            + gzip.compress(b"CONFIG_SECURITY_SELINUX=y\nCONFIG_MODVERSIONS=y\n" + options) + b"IKCFG_ED")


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
            files = record["files"]
            self.assertEqual(set(files), {"README.txt", "SHA256SUMS", *release.filenames(v)})
            self.assertEqual(hashlib.sha256(release.readme(v).encode()).hexdigest(), files["README.txt"])
            manifest = "".join(f"{digest}  {name}\n" for name, digest in files.items() if name != "SHA256SUMS")
            self.assertEqual(hashlib.sha256(manifest.encode()).hexdigest(), files["SHA256SUMS"])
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


class ReleaseChecks(unittest.TestCase):
    def test_separate_stages_reject_unreviewed_bytes_links_and_extra_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "catalog.json"
            for variant in ksu.MODELS:
                source = root / ("source-" + variant)
                source.mkdir()
                original = variant.encode()
                (source / "original-boot.img").write_bytes(original)
                with patch.object(release, "CATALOG", catalog), \
                        patch.dict(check_boot.PINS, {variant: hashlib.sha256(original).hexdigest()}):
                    for local in release.filenames(variant).values():
                        (source / local).write_text(variant + local)
                    record, _ = release.describe(variant, source)
                    catalog.write_text(json.dumps({variant: record}))
                    release.stage(root, variant, source)
                    self.assertEqual(len(release.staged_files(root, variant)), 7)
                    with self.assertRaises(FileExistsError):
                        release.stage(root, variant, source)
                    stage = root / record["folder"]
                    extra = stage / ".unreviewed"
                    extra.touch()
                    with self.assertRaises(ValueError):
                        release.staged_files(root, variant)
                    extra.unlink()
                    catalog.write_text(json.dumps({variant: dict(record, rom="0" * 64)}))
                    with self.assertRaises(ValueError):
                        release.staged_files(root, variant)
                    catalog.write_text(json.dumps({variant: record}))
                    name, local = next(iter(release.filenames(variant).items()))
                    file = stage / name
                    file.unlink()
                    file.symlink_to(source / local)
                    with self.assertRaises(ValueError):
                        release.staged_files(root, variant)
                    file.unlink()
                    file.write_text("different model")
                    with self.assertRaises(ValueError):
                        release.staged_files(root, variant)

    def test_v350_installer_scripts_install_spoofed_manager_as_user_app(self):
        import subprocess
        zip_sha = "11" * 32
        apk_sha = release.MANAGER_APK_SHA256
        for variant, (model, _) in ksu.MODELS.items():
            sh = release.install_sh(variant, "20270104", "kernelsu-next-r3", zip_sha, apk_sha)
            ps1 = release.install_ps1(variant, "20270104", "kernelsu-next-r3", zip_sha, apk_sha)
            proc = subprocess.run(["bash", "-n"], input=sh, text=True, capture_output=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            for script in (sh, ps1):
                self.assertIn(f"{model}-20270104-KernelSU-Next.zip", script)
                self.assertIn(release.MANAGER_APK, script)
                self.assertIn(zip_sha, script)
                self.assertIn(apk_sha, script)
                self.assertIn("adb install -r", script)
                self.assertIn("package:/data/app/", script)
            self.assertIn(release.MANAGER_APK, release.filenames(variant, "20270104"))
            self.assertNotIn(release.MANAGER_APK, release.filenames(variant, "20261229"))


if __name__ == "__main__":
    unittest.main()
