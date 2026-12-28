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
