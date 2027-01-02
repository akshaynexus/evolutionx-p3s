"""Offline checks for the two p3s profiles. No Android sync or build required."""
import os
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = ROOT / "manifests"


def projects(name, *tags):
    manifest = ET.parse(MANIFESTS / name)
    entries = [p for tag in tags or ("project",) for p in manifest.findall(tag)]
    result = {p.get("path", p.get("name")): p for p in entries}
    if len(result) != len(entries):
        raise AssertionError(f"Duplicate project path in {name}")
    return result


class BranchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.env = dict(HOME=tmp.name, BASE_DIR=tmp.name, PATH=os.defpath,
                        CCACHE_EXEC="/bin/true", CCACHE_DIR=f"{tmp.name}/cache",
                        EVOX_DISABLE_MEM_SCOPE="1", JOBS="2")
        repo = self.base / ".local/bin/repo"
        repo.parent.mkdir(parents=True)
        repo.write_text("""#!/bin/bash
set -eu
echo "$@" >> repo.calls
case "$1" in
  init) mkdir -p .repo/manifests ;;
  sync) git init -q packages/apps/PhhIms ;;
  *) exit 1 ;;
esac
""")
        repo.chmod(0o755)

    def script(self, name, *args, **env):
        return subprocess.run([ROOT / "scripts" / name, *args], cwd=self.base,
                              env={**self.env, **env}, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def output_paths(self, variant, **env):
        script = ('set -eu; source "$1"; '
                  'printf "%s\\n" "$OUT_DIR" "$OUT_PROD" "$CCACHE_DISK"')
        return subprocess.check_output(
            ["bash", "-c", script, "test", ROOT / "scripts/branch-config.sh"],
            cwd=self.base, env={**self.env, "EVO_VARIANT": variant, **env},
            stderr=subprocess.PIPE, text=True).splitlines()

    def test_linked_output_uses_sibling_on_same_disk(self):
        tree = self.base / "evox-cnb"
        tree.mkdir()
        fast = self.base / "nvme"
        (fast / "evox-out").mkdir(parents=True)
        (fast / "evox-ccache").mkdir()
        (tree / "out").symlink_to("../nvme/evox-out")
        self.assertEqual(self.output_paths("p3s")[0], "out")
        sibling = fast / "evox-out-p3sks"
        self.assertEqual(self.output_paths("p3sks"), [
            str(sibling), str(sibling / "target/product/p3s"), str(fast / "evox-ccache")])
        self.assertFalse(sibling.exists())
        self.assertEqual(self.output_paths("p3sks", OUT_DIR="custom", CCACHE_DISK="/cache"),
                         ["custom", str(tree / "custom/target/product/p3s"), "/cache"])
        with self.assertRaises(subprocess.CalledProcessError):
            self.output_paths("p3s", OUT_DIR=str(sibling))
        sibling.symlink_to(fast / "evox-out")
        with self.assertRaises(subprocess.CalledProcessError):
            self.output_paths("p3sks")
        (tree / "out-p3sks").symlink_to("../korean-disk")
        self.assertEqual(self.output_paths("p3sks")[0], "out-p3sks")
        (self.base / "korean-disk").mkdir()
        self.assertEqual(self.output_paths("p3sks")[0], "out-p3sks")

    def test_shared_output_base_separates_models_and_branches(self):
        fast = self.base / "ssd"
        env = {"OUT_DIR_COMMON_BASE": str(fast)}
        for variant, branch, name in (("p3s", "cnb", "evox-cnb"),
                                      ("p3sks", "cnb", "evox-cnb-p3sks"),
                                      ("p3s", "cnb-q2", "evox-cnb-q2")):
            with self.subTest(variant=variant, branch=branch):
                out, prod, _ = self.output_paths(variant, EVO_BRANCH=branch, **env)
                self.assertEqual(out, str(fast / name))
                self.assertEqual(prod, str(fast / name / "target/product/p3s"))
        with self.assertRaises(subprocess.CalledProcessError):
            self.output_paths("p3sks", OUT_DIR=str(fast / "evox-cnb"), **env)
        with self.assertRaises(subprocess.CalledProcessError):
            self.output_paths("p3s", OUT_DIR_COMMON_BASE=str(self.base))
        common = fast / "evox-cnb/target/product/p3s"
        other = fast / "evox-cnb-p3sks/target/product/p3s"
        other.parent.mkdir(parents=True)
        other.symlink_to(common)
        with self.assertRaises(subprocess.CalledProcessError):
            self.output_paths("p3sks", **env)
        common.mkdir(parents=True)
        with self.assertRaises(subprocess.CalledProcessError):
            self.output_paths("p3s", **env)

    def test_manifest_consistency(self):
        cnb = projects("roomservice.xml")
        q2 = projects("roomservice-cnb-q2.xml")
        snapshot = projects("p3s-evox-cnb-pinned.xml")
        self.assertEqual(cnb.keys(), q2.keys())
        remotes = {r.get("name"): r.get("fetch") for r in
                   ET.parse(MANIFESTS / "p3s-evox-cnb-pinned.xml").findall("remote")}
        for path, project in cnb.items():
            for key, value in project.attrib.items():
                self.assertEqual(snapshot[path].get(key), value, path)
            self.assertEqual(project.get("name"), q2[path].get("name"))
            self.assertRegex(q2[path].get("revision"), "^[a-f0-9]{40}$")
            if project.get("remote") == "evox-p3s":
                self.assertEqual(q2[path].get("upstream"), "refs/heads/cnb-q2", path)
        self.assertEqual(remotes["evox-p3s"], "https://github.com/EvolutionXS21UE/")
        pins = projects("cnb-q2-pins.xml", "extend-project", "project")
        self.assertEqual(len(pins), 308)
        self.assertTrue(pins.keys().isdisjoint(q2))
        for pin in pins.values():
            self.assertRegex(pin.get("revision"), "^[a-f0-9]{40}$")
            self.assertFalse(pin.get("upstream", "").startswith("refs/heads/cnb-q2"))
        removed = projects("cnb-q2-pins.xml", "remove-project")
        replacements = projects("cnb-q2-pins.xml")
        self.assertEqual(removed.keys(), replacements.keys())
        for path, drop in removed.items():
            self.assertEqual(replacements[path].get("name"),
                             "LineageOS/android_" + drop.get("name"), path)
            self.assertEqual(replacements[path].get("remote"), "github", path)
        self.assertEqual(pins["build/blueprint"].get("remote"), "q2-synkaeon")
        self.assertEqual(pins["hardware/qcom-caf/sm8450-6.6/data-ipa-cfg-mgr"].get("remote"),
                         "q2-legacy")
        for path in ("build/make", "build/soong", "vendor/lineage", "vendor/gms",
                     "frameworks/base", "frameworks/opt/telephony", "hardware/interfaces",
                     "vendor/pixel-style", "evolution/manifest"):
            self.assertIsNone(pins[path].get("upstream"), path)

    def test_default_and_qpr2(self):
        pins = projects("cnb-q2-pins.xml", "extend-project")
        for branch, config, suffix in (("cnb", "cp2a", ""), ("cnb-q2", "cp4a", "-q2")):
            env = {"EVO_BRANCH": branch} if suffix else {}
            tree = self.base / f"evox-{branch}"
            local = tree / ".repo/local_manifests"
            result = self.script("sync.sh", **env)
            self.assertEqual(result.returncode, 0, result.stdout)
            calls = (tree / "repo.calls").read_text()
            revision = pins["evolution/manifest"].get("revision") if suffix else "cnb"
            self.assertIn(f"-b {revision} ", calls)
            self.assertEqual("--no-manifest-update" in calls, bool(suffix))
            self.assertNotIn("--manifest-upstream-branch", calls)
            self.assertEqual((local / "cnb-q2-pins.xml").exists(), bool(suffix))
            room = "roomservice-cnb-q2.xml" if suffix else "roomservice.xml"
            self.assertEqual((local / "roomservice.xml").read_bytes(), (MANIFESTS / room).read_bytes())
            (tree / "build").mkdir()
            (tree / "build/envsetup.sh").write_text(
                'lunch() { echo "$1" > lunch.target; }\nm() { echo "$@" > goals; }\n')
            result = self.script("build.sh", "all", **env)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual((tree / "lunch.target").read_text().strip(), f"lineage_p3s-{config}-userdebug")
            self.assertIn("evolution recoveryimage bootimage vendorbootimage dtboimage vbmetaimage",
                          (tree / "goals").read_text())
            for directory in ("evox-p3s-artifacts", "evox-ccache"):
                self.assertTrue((self.base / (directory + suffix)).is_dir())

    def test_reject_mixed_trees_before_sync(self):
        tree = self.base / "existing"
        release = tree / "vendor/lineage/vars/aosp_target_release"
        release.parent.mkdir(parents=True)
        release.write_text("aosp_target_release=cp2a\n")
        for branch in ("cnb-q2", "unknown"):
            result = self.script("sync.sh", EVO_ROOT=str(tree), EVO_BRANCH=branch)
            self.assertNotEqual(result.returncode, 0)
        self.assertFalse((tree / "repo.calls").exists())
        self.assertFalse((tree / ".repo").exists())

    def test_korean_product_has_its_own_output_and_firmware(self):
        tree = self.base / "evox-cnb"
        (tree / "build").mkdir(parents=True)
        (tree / "build/envsetup.sh").write_text(
            'lunch() { echo "$1 $OUT_DIR" > lunch.target; }\nm() { true; }\n')
        result = self.script("build.sh", "all", EVO_VARIANT="p3sks")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((tree / "lunch.target").exists())
        firmware = tree / "vendor/samsung/p3sks/variant.mk"
        firmware.parent.mkdir(parents=True)
        firmware.write_text("# Korean test fixture\n")
        result = self.script("build.sh", "all", EVO_VARIANT="p3sks")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual((tree / "lunch.target").read_text().strip(),
                         "lineage_p3sks-cp2a-userdebug out-p3sks")
        self.assertTrue((self.base / "evox-p3s-artifacts-p3sks").is_dir())
        for invalid in ({"OUT_DIR": "out"}, {"LUNCH_TARGET": "lineage_p3s-cp2a-userdebug"},
                        {"EVO_BRANCH": "cnb-q2"}):
            result = self.script("build.sh", "all", EVO_VARIANT="p3sks", **invalid)
            self.assertNotEqual(result.returncode, 0)

    def test_kernel_output_paths_from_sandbox(self):
        # The two pinned vendor_evolution revisions share this Make fragment.
        config = self.base / "config/BoardConfigKernel.mk"
        config.parent.mkdir()
        config.with_name("BoardConfigSoong.mk").write_text(
            "EXPORT_TO_SOONG := \\\n    KERNEL_ARCH \\\n    KERNEL_BUILD_OUT_PREFIX\n")
        config.write_text("""BUILD_TOP := $(abspath .)
# Set the out dir for the kernel's O= arg
# This needs to be an absolute path, so only set this if the standard out dir isn't used
OUT_DIR_PREFIX := $(shell echo $(OUT_DIR) | sed -e 's|/target/.*$$||g')
KERNEL_BUILD_OUT_PREFIX :=
ifeq ($(OUT_DIR_PREFIX),out)
    KERNEL_BUILD_OUT_PREFIX := $(BUILD_TOP)/
endif
include config/BoardConfigSoong.mk
all:
\t@echo $(if $(filter BUILD_TOP,$(EXPORT_TO_SOONG)),$(BUILD_TOP))
\t@echo $(KERNEL_BUILD_OUT_PREFIX)$(OUT_DIR)/soong/gen
""")
        patch = ROOT / "project-patches/kernel-out-dir.patch"
        subprocess.run(["git", "apply", "--include=config/*.mk", patch], cwd=self.base,
                       env={**self.env, "GIT_CEILING_DIRECTORIES": str(self.base.parent)}, check=True)
        for out in ("out", "out-p3sks", "custom/nested", "/mnt/work/out-p3sks"):
            with self.subTest(out=out):
                paths = subprocess.check_output(["make", "-sf", config, f"OUT_DIR={out}"],
                                                cwd=self.base, env=self.env, text=True)
                self.assertEqual(paths.splitlines(), [str(self.base), str(self.base / out / "soong/gen")])
        # sbox starts both header generators outside the Android source tree.
        additions = [line[1:].strip() for line in patch.read_text().splitlines()
                     if line.startswith("+")]
        self.assertEqual(additions.count('"(cd $(BUILD_TOP); " +'), 2)

    def test_module_cleanup_keeps_fresh_modules_and_sibling_outputs(self):
        # Expand the real Make recipe, including Make's escaping of shell variables.
        config = self.base / "build/tasks/kernel.mk"
        config.parent.mkdir(parents=True)
        config.write_text(""".ONESHELL:
DEPMOD := true
PRODUCT_OUT := product
define build-image-kernel-modules-lineage
    mkdir -p $(2)/lib/modules$(6)
    cp $(1) $(2)/lib/modules$(6)
    rm -rf $(4)
    mkdir -p $(4)/lib/modules/0.0/$(3)lib/modules$(6)
    cp $(1) $(4)/lib/modules/0.0/$(3)lib/modules$(6)
    if [ -n "$(8)" ]; then cp -r $(8) $(4)/lib/modules/0.0/; fi
    $(DEPMOD) -ae -F $(KERNEL_OUT)/System.map -b $(4) 0.0 2>$(4)/depmod_stderr
    cat $(4)/depmod_stderr >&2
endef
all:
\t$(call build-image-kernel-modules-lineage,src/live.ko,$(DEST),$(MOUNT),obj)
""")
        patch = ROOT / "project-patches/kernel-stale-modules.patch"
        subprocess.run(["git", "apply", patch], cwd=self.base, check=True,
                       env={**self.env, "GIT_CEILING_DIRECTORIES": str(self.base.parent)})
        (self.base / "src").mkdir()
        (self.base / "src/live.ko").write_bytes(b"live")
        for device, dest, mount, success in [
                ("p3s", "product/vendor_dlkm", "vendor_dlkm/", True),
                ("p3s", "product/recovery/root", "", True),
                ("p3s", "product/vendor_ramdisk", "", True),
                ("other", "product/other", "", True),
                ("p3s", "outside", "", False)]:
            with self.subTest(dest=dest):
                modules = self.base / dest / "lib/modules"
                modules.mkdir(parents=True)
                (modules / "old.ko").write_bytes(b"old")
                (modules / "modules.load").write_bytes(b"other")
                for _ in range(2):
                    result = subprocess.run(["make", "-sf", config, f"TARGET_DEVICE={device}",
                                             f"DEST={dest}", f"MOUNT={mount}"],
                                            cwd=self.base, env=self.env, capture_output=True)
                    self.assertEqual(result.returncode == 0, success, result.stderr)
                    self.assertEqual((modules / "old.ko").exists(), device != "p3s" or not success)
                    self.assertEqual((modules / "modules.load").read_bytes(), b"other")
                    self.assertEqual((modules / "live.ko").read_bytes(), b"live")

    def test_korean_nfc_cache_migrates_only_the_known_prebuilt(self):
        tree = self.base / "evox-cnb"
        korea = tree / "device/samsung/p3s/korea"
        korea.mkdir(parents=True)
        (korea / "prepare.py").touch()
        template = korea / "Android.bp.in"
        template.write_text('filegroup { name: "sn100u_fw_p3sks" }\n')
        stage = tree / "vendor/samsung/p3sks"
        fw = stage / "firmware/nfc/libsn100u_fw.so"
        fw.parent.mkdir(parents=True)
        fw.write_bytes(b"regional")
        for name in ("variant.mk", "dtbo.img", "releasetools.py"):
            (stage / name).write_bytes(b"prepared")
        bp = stage / "Android.bp"
        old = """// SPDX-License-Identifier: Apache-2.0

soong_namespace {
    imports: ["vendor/samsung/universal2100-common"],
}

cc_prebuilt_library_shared {
    name: "libsn100u_fw_p3sks",
    stem: "libsn100u_fw",
    overrides: ["libsn100u_fw"],
    srcs: ["firmware/nfc/libsn100u_fw.so"],
    compile_multilib: "64",
    strip: {
        none: true,
    },
    soc_specific: true,
}
"""
        bp.write_text(old)
        for _ in range(2):
            result = self.script("fetch-and-extract-blobs.sh", EVO_VARIANT="p3sks")
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual(bp.read_bytes(), template.read_bytes())
            self.assertEqual(fw.read_bytes(), b"regional")
            self.assertEqual([p.read_text() for p in stage.glob("Android.bp.~*~")], [old])
        bp.write_text(old + "// local edits\n")
        self.assertNotEqual(self.script("fetch-and-extract-blobs.sh", EVO_VARIANT="p3sks").returncode, 0)
        self.assertEqual(bp.read_text(), old + "// local edits\n")
        bp.write_text(template.read_text())
        fw.unlink()
        self.assertNotEqual(self.script("fetch-and-extract-blobs.sh", EVO_VARIANT="p3sks").returncode, 0)

    def test_stable_patches_do_not_leak_into_qpr2(self):
        git = self.base / "git"
        git.write_text('#!/bin/sh\necho "$@" >> "$BASE_DIR/git.calls"\n')
        git.chmod(0o755)
        for branch in ("cnb", "cnb-q2"):
            tree = self.base / f"evox-{branch}"
            for project in (".repo", "frameworks/base", "frameworks/opt/telephony", "vendor/pixel-style",
                            "packages/apps/Evolver", "packages/apps/Settings", "packages/apps/Updater",
                            "packages/services/Telephony", "external/wpa_supplicant_8", "vendor/lineage",
                            "hardware/samsung", "hardware/samsung_slsi-linaro/graphics",
                            "kernel/samsung/universal2100", "device/samsung/p3s",
                            "device/samsung/universal2100-common"):
                (tree / project).mkdir(parents=True)
            # An already renamed RIL blob, so the vendor step has nothing to do.
            blobs = tree / "vendor/samsung/universal2100-common/proprietary/vendor/lib64"
            blobs.mkdir(parents=True)
            (blobs / "libsec-ril-impl.so").write_bytes(b"")
            calls = self.base / "git.calls"
            calls.write_text("")
            result = self.script("apply-patches.sh", EVO_BRANCH=branch,
                                 PATH=f"{self.base}:{os.defpath}")
            self.assertEqual(result.returncode, 0, result.stdout)
            for name in ("frameworks_opt_telephony", "phoneswitcher-no-sim-retry",
                         "exynos2100-fb-resolution", "pixel-camera-targets", "kernel-out-dir", "kernel-stale-modules"):
                self.assertIn(f"{name}.patch", calls.read_text())
            for profile in ("cnb", "cnb-q2"):
                self.assertNotIn(f"keystore-id-error-{profile}.patch", calls.read_text())
            self.assertNotIn("bcmdhd-sae-offload", calls.read_text())
            for name in ("updater-cnb", "p3s-model-assert", "p3s-fingerprint-nodes",
                         "p3s-hotspot", "p3s-volte",
                         "telephony-voip-mode", "hostapd-bcmdhd-sae",
                         "pasty-url-cnb", "evolver-about-p3s",
                         "settings-maintainer-p3s", "updater-report-issue-cnb",
                         "hardware-samsung-fod-native-rect", "p3s-display-density-mapping",
                         "settings-screen-resolution-tiers"):
                self.assertEqual(name in calls.read_text(), branch == "cnb")


if __name__ == "__main__":
    unittest.main()
