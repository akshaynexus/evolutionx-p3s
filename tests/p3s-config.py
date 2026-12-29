#!/usr/bin/env python3
"""Check the p3s resources in a synced Android source tree."""

import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(os.environ["EVO_ROOT"])
DEVICE = ROOT / "device/samsung/p3s"
COMMON = ROOT / "device/samsung/universal2100-common"
PANEL = ROOT / "kernel/samsung/universal2100/drivers/video/fbdev/exynos/panel/s6e3had"
RES = "overlay/frameworks/base/core/res/res/values/config.xml"


def props(directory):
    return dict(line.split("=", 1) for line in (directory / "vendor.prop").read_text().splitlines()
                if "=" in line and not line.startswith("#"))


class P3sConfig(unittest.TestCase):
    def test_one_sn100u_installer_for_both_products(self):
        vendor = ROOT / "vendor/samsung/universal2100-common"
        template = (DEVICE / "korea/Android.bp.in").read_text()
        shared = (COMMON / "Android.bp").read_text()
        default = (vendor / "Android.bp").read_text()
        self.assertEqual(shared.count('name: "libsn100u_fw"'), 1)
        self.assertIn('soong_config_variable("universal2100", "sn100u_firmware")', shared)
        self.assertRegex((COMMON / "common.mk").read_text(), r"(?m)^\s+libsn100u_fw$")
        self.assertNotIn("libsn100u_fw", (vendor / "universal2100-common-vendor.mk").read_text())
        self.assertIn(";EXTRACT_ONLY;FILEGROUP=sn100u_fw_default",
                      (COMMON / "proprietary-files.txt").read_text())
        # Soong's SrcIsModuleWithTag treats ://namespace:name as a literal
        # filename. Check the namespace syntax and which product selects it.
        for bp, product, namespace, name, path in (
            (default, "default", "universal2100-common", "sn100u_fw_default",
             "proprietary/vendor/lib64/libsn100u_fw.so"),
            (template, '"p3sks"', "p3sks", "sn100u_fw_p3sks", "firmware/nfc/libsn100u_fw.so"),
        ):
            with self.subTest(name=name):
                self.assertIn(f'{product}: ["//vendor/samsung/{namespace}:{name}"]', shared)
                self.assertRegex(bp, rf'filegroup\s*\{{\s*name: "{name}",[^}}]*"{re.escape(path)}"')
                self.assertNotRegex(bp, r'(?:name|stem): "libsn100u_fw"')

    def test_camera_targets(self):
        overlays = ROOT / "vendor/pixel-style/rro_overlays"
        camera = "com.google.android.GoogleCamera"
        warming = ET.parse(overlays / "Pixelframework-res/res/values/arrays.xml")
        for item in warming.findall("string-array[@name='config_keep_warming_services']/item"):
            self.assertFalse(item.text.startswith(camera + "/"))
        gesture = overlays / "SystemUIGXOverlay/res"
        values = [node.text or "" for path in gesture.glob("values*/strings.xml")
                  for node in ET.parse(path).findall("string[@name='config_cameraGesturePackage']")]
        self.assertEqual(values, [""], "let the system resolve the user's camera in every locale")
        mobile = (ROOT / "vendor/lineage/config/common_mobile_full.mk").read_text()
        self.assertRegex(mobile, r"(?m)^\s*Aperture\s*$")
        self.assertNotRegex(mobile, r"\bGoogleCamera\b")
        aperture = ET.parse(COMMON / "overlay/packages/apps/Aperture/app/src/main/res/values/config.xml")
        self.assertEqual(aperture.findtext("bool[@name='config_enableAuxCameras']"), "true")
        self.assertIn("P3S_CAMERA_EXTRA_IDS := 50,52", (DEVICE / "device.mk").read_text())
        common = (COMMON / "common.mk").read_text()
        for feature in ("raw", "full", "concurrent"):
            self.assertIn(f"android.hardware.camera.{feature}.prebuilt.xml", common)

    def test_health_current_units(self):
        # The Samsung battery driver's standard nodes return mA. The gauge
        # exposes a separate signed microamp value for each Android property.
        sysfs = ROOT / "kernel/samsung/universal2100/drivers/battery/common/sec_battery_sysfs.c"
        driver = sysfs.read_text()
        for suffix in ("now", "avg"):
            self.assertIn(f"SEC_BATTERY_ATTR(batt_current_ua_{suffix})", driver)
            case = driver.split(f"case BATT_CURRENT_UA_{suffix.upper()}:", 1)[1].split("break;", 1)[0]
            self.assertIn("SEC_BATTERY_CURRENT_UA", case)
            self.assertIn(f"POWER_SUPPLY_PROP_CURRENT_{suffix.upper()}", case)

        service = (ROOT / "hardware/samsung/aidl/health/Health.cpp").read_text()
        self.assertIn("configureBatteryCurrentPaths(*config);", service)
        self.assertLess(service.index("InitHealthdConfig(config.get())"),
                        service.index("configureBatteryCurrentPaths(*config);"))
        self.assertLess(service.index("configureBatteryCurrentPaths(*config);"),
                        service.index("SharedRefBase::make<Health>"))
        pos = service.index("static void configureBatteryCurrentPaths(")
        selector = service[pos:service.index("\n}", pos) + 2]
        # Exercise the service's actual selector with no Android runtime or
        # real sysfs writes. Empty paths request BatteryMonitor autodetection.
        fixture = r"""
#include <cassert>
#include <string>
#include <unistd.h>
struct healthd_config { std::string batteryCurrentNowPath, batteryCurrentAvgPath; };
const std::string now = "/sys/class/power_supply/battery/batt_current_ua_now";
const std::string avg = "/sys/class/power_supply/battery/batt_current_ua_avg";
int available;
int probe(const char *path, int mode) {
    assert(mode == R_OK);
    assert(path == now || path == avg);
    return (available & (path == now ? 1 : 2)) ? 0 : -1;
}
#define access probe
""" + selector + r"""
int main() {
    for (available = 0; available < 4; ++available) {
        healthd_config config;
        configureBatteryCurrentPaths(config);
        assert(config.batteryCurrentNowPath == (available & 1 ? now : ""));
        assert(config.batteryCurrentAvgPath == (available & 2 ? avg : ""));
        healthd_config explicitPaths{"board-now", "board-avg"};
        configureBatteryCurrentPaths(explicitPaths);
        assert(explicitPaths.batteryCurrentNowPath == "board-now");
        assert(explicitPaths.batteryCurrentAvgPath == "board-avg");
    }
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "health-paths"
            subprocess.run(["c++", "-std=c++17", "-Wall", "-Werror", "-x", "c++",
                            "-", "-o", binary], input=fixture, text=True, check=True)
            subprocess.run([binary], check=True)

    def test_keymaster_contract(self):
        manifest = ET.parse(COMMON / "manifest.xml")
        hal = manifest.find("hal[name='android.hardware.keymaster']")
        self.assertEqual(hal.findtext("version"), "4.0")
        instances = hal.findall("interface[name='IKeymasterDevice']/instance")
        self.assertEqual({x.text for x in instances}, {"default", "strongbox"})
        service = "android.hardware.keymaster@4.0-service.samsung"
        self.assertIn(service, (COMMON / "common.mk").read_text())
        rc = (ROOT / f"hardware/samsung/hidl/keymaster/{service}.rc").read_text()
        self.assertIn("interface android.hardware.keymaster@4.0::IKeymasterDevice default", rc)
        blobs = (COMMON / "proprietary-files.txt").read_text()
        for blob in ("lib64/libskeymaster4device.so",
                     "bin/hw/android.hardware.keymaster@4.0_strongbox-service",
                     "etc/init/android.hardware.keymaster@4.0_strongbox-service.rc"):
            self.assertIn("vendor/" + blob, blobs)
        self.assertIn("$(TARGET_COPY_OUT_VENDOR)/etc/permissions/p3s-keystore.xml",
                      (DEVICE / "device.mk").read_text())
        capabilities = ET.parse(DEVICE / "configs/permissions/p3s-keystore.xml")
        self.assertEqual({item.get("name"): item.get("version")
                          for item in capabilities.findall("feature")},
                         {"android.hardware.hardware_keystore": None,
                          "android.hardware.strongbox_keystore": None})

    def test_hardware_identity_defaults(self):
        # Expand both product definitions with their real shared include.
        # No proprietary firmware or Android build environment is needed.
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            device = tree / "device/samsung/p3s"
            device.parent.mkdir(parents=True)
            device.symlink_to(DEVICE.resolve(), target_is_directory=True)
            firmware = tree / "vendor/samsung/p3sks/variant.mk"
            firmware.parent.mkdir(parents=True)
            firmware.touch()
            for product, model in (("p3s", "SM-G998B"), ("p3sks", "SM-G998N")):
                with self.subTest(product=product):
                    makefile = (
                        f"include device/samsung/p3s/lineage_{product}.mk\n"
                        "$(info $(PRODUCT_MODEL) $(PRODUCT_SYSTEM_PROPERTIES))\n"
                        "all: ; @:\n"
                    )
                    values = subprocess.check_output(
                        ["make", "-srR", "-f", "-"], input=makefile, text=True,
                        cwd=tree, env={"PATH": os.environ["PATH"]},
                    ).split()
                    self.assertEqual(values[0], model)
                    for feature in ("pif", "trickystore"):
                        prop = f"ro.evolution.spoof.{feature}="
                        self.assertEqual([v for v in values if v.startswith(prop)], [prop + "false"])
                    for name in ("p3s_common.mk", f"lineage_{product}.mk"):
                        self.assertNotIn("_FOR_ATTESTATION", (DEVICE / name).read_text())

    def test_brightness(self):
        # default.xml is only a secondary config on Android 17.
        for port in (0, 129):
            self.assertIn(f"etc/displayconfig/display_port_{port}.xml",
                          (DEVICE / "device.mk").read_text())
        common = ET.parse(COMMON / RES)
        self.assertEqual(common.findtext("bool[@name='config_automatic_brightness_available']"),
                         "true")
        panel = ET.parse(DEVICE / "configs/display/displayconfig.xml")
        self.assertEqual(panel.find("screenBrightnessMap").get("interpolation"), "linear")
        points = [(float(p.findtext("value")), float(p.findtext("nits")))
                  for p in panel.findall("screenBrightnessMap/point")]
        self.assertEqual((points[0][0], points[-1][0]), (0, 1))
        source = (PANEL / "s6e3had_unbound3_a3_s0_panel_dimming.h").read_text()
        table = source.split("int unbound3_a3_s0_lum_tbl[", 1)[1].split("{", 1)[1].split("}")[0]
        steps = [int(n) for n in re.findall(r"\d+", re.sub(r"/\*.*?\*/", "", table, flags=re.S))]
        last = len(steps) - 1
        for (x, a), (y, b) in zip(points, points[1:]):
            self.assertTrue(x < y and a < b)
            start, end = round(x * last), round(y * last)
            self.assertLess(start, end)
            for i in range(start, end + 1):
                estimate = a + (b - a) * (i - start) / (end - start)
                self.assertLessEqual(abs(steps[i] - estimate), 2, f"panel step {i}")
        hbm = panel.find("highBrightnessMode")
        self.assertEqual(hbm.get("enabled"), "true")
        transition = float(hbm.findtext("transitionPoint"))
        self.assertEqual(round(transition * last), 255)
        self.assertLess(float(panel.findtext("screenBrightnessDefault")), transition)
        self.assertEqual(int(hbm.findtext("timing/timeMaxSecs")), 300)
        self.assertEqual(int(hbm.findtext("timing/timeWindowSecs")), 1800)

        res = ET.parse(DEVICE / RES)

        def values(name):
            return [float(item.text) for item in res.findall(f"*[@name='{name}']/item")]

        lux = [0] + values("config_autoBrightnessLevels")
        nits = values("config_autoBrightnessDisplayValuesNits")
        self.assertEqual(len(lux), len(nits))
        self.assertEqual(sorted(set(lux)), lux)
        self.assertEqual(sorted(nits), nits)
        self.assertTrue(steps[0] <= nits[0] < nits[-1] <= steps[-1])
        self.assertTrue(any(x >= float(hbm.findtext("minimumLux")) and y > steps[255]
                            for x, y in zip(lux, nits)))
        self.assertEqual(values("config_screenBrightnessNits"), [n for _, n in points])
        self.assertEqual(values("config_screenBrightnessBacklight"),
                         [1 + round(x * 254) for x, _ in points])

        # BrightnessMappingStrategy uses cubic interpolation on the same samples
        # even when DisplayDeviceConfig uses a linear screenBrightnessMap.
        source = (ROOT / "frameworks/base/core/java/android/util/Spline.java").read_text()
        with tempfile.TemporaryDirectory() as work:
            # Exclude QPR2's platform-only class annotations and imports.
            spline = Path(work) / "Spline.java"
            body = source[source.index("public abstract class Spline"):]
            spline.write_text("package android.util;\n" + body)
            test = Path(__file__).with_name("PanelSplineTest.java")
            subprocess.run(["javac", "-d", work, spline, test], check=True)
            arrays = (lux, nits, [n for _, n in points], [x for x, _ in points],
                      [(i - 1) / 254 for i in values("config_screenBrightnessBacklight")])
            subprocess.run(["java", "-ea", "-cp", work, "PanelSplineTest", str(last),
                            *(",".join(map(str, a)) for a in arrays)], check=True)

    def test_call_receiver(self):
        self.assertEqual(props(DEVICE)["ro.config.vc_call_vol_steps"], "8")
        mixer = ET.parse(DEVICE / "configs/audio/mixer_gains.xml")
        paths = ET.parse(DEVICE / "configs/audio/mixer_paths.xml")

        def gain(route, name):
            return mixer.find(f"path[@name='gain-{route}']/ctl[@name='{name}']").get("value")

        for call in ("communication", "samsung_voip_fmc", "voip", "wificall_nb", "wificall_wb",
                     "wificall_evs", "incall_nb", "incall_wb", "volte_cp_nb", "volte_cp_wb",
                     "volte_cp_evs"):
            route = call + "-handset"
            self.assertIsNotNone(paths.find(f"path[@name='{route}']"), route)
            self.assertEqual(gain(route, "Left AMP PCM Gain"), "4")
            self.assertEqual(gain(route, "Left Digital PCM Volume"), "817")
        self.assertEqual(gain("media-handset", "Left Digital PCM Volume"), "761")
        self.assertEqual(gain("incall_wb-speaker", "Right AMP PCM Gain"), "18")

    def test_power_hints(self):
        profile = json.loads((COMMON / "configs/power/powerhint.json").read_text())
        nodes = {node["Name"]: node for node in profile["Nodes"]}
        seen = set()
        for action in profile["Actions"]:
            hint, name = action["PowerHint"], action["Node"]
            self.assertIn(action["Value"], nodes[name]["Values"])
            self.assertNotIn((hint, name), seen)
            seen.add((hint, name))
            if hint in ("LAUNCH", "CAMERA_LAUNCH"):
                self.assertGreater(action["Duration"], 0)
        for name in ("UclampTAMin", "UclampFgMin", "EMSTUNELevel"):
            node = nodes[name]
            self.assertEqual(node["Values"][node["DefaultIndex"]], "0")
            self.assertNotIn(("INTERACTIVE", name), seen)
            self.assertIn(("LAUNCH", name), seen)
        self.assertIn(("INTERACTION", "EMSTUNELevel"), seen)
        power = props(COMMON)
        self.assertEqual(power["vendor.powerhal.disp.idle_support"], "false")
        self.assertEqual(power["vendor.powerhal.interaction.offset"], "0")
        self.assertEqual(power["vendor.powerhal.interaction.min"], "300")


if __name__ == "__main__":
    unittest.main()
