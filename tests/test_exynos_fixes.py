"""Host verification for FHD+ fingerprint/DPI fixes and 5.10 refresh/flash fixes."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


class ExynosFixesTest(unittest.TestCase):
    def test_fod_patch_scales_to_native_resolution(self):
        patch = (ROOT / "project-patches/hardware-samsung-fod-native-rect.patch").read_text()
        self.assertIn("DisplayUtils.getMaximumResolutionDisplayMode", patch)
        self.assertIn("xdpi = xdpi * ((float) maxWidth / (float) width);", patch)
        # Verify S21 Ultra sensor math produces identical native rect in WQHD+, FHD+, HD+
        # Sensor mm values on p3s produce ~[570, 2282, 870, 2582] at native WQHD+ (xdpi ~515).
        native_xdpi = 515.0
        for active_w, active_h in ((1440, 3200), (1080, 2400), (720, 1600)):
            scaled_xdpi = native_xdpi * (active_w / 1440.0)
            w, h, xdpi = active_w, active_h, scaled_xdpi
            if 1440 > w or 3200 > h:
                xdpi = xdpi * (1440.0 / w)
                w, h = 1440, 3200
            self.assertEqual((w, h), (1440, 3200))
            self.assertAlmostEqual(xdpi, native_xdpi, places=4)

    def test_density_mapping_patch_maps_all_modes_to_411dp_without_default(self):
        patch = (ROOT / "project-patches/p3s-display-density-mapping.patch").read_text()
        added = "\n".join(line[1:] for line in patch.splitlines()
                          if line.startswith("+") and not line.startswith("+++"))
        xml_root = ET.fromstring(f"<displayConfiguration>{added}</displayConfiguration>")
        mapping = xml_root.find("densityMapping")
        self.assertIsNotNone(mapping)
        self.assertNotIn("default=", added)
        rows = {(int(d.findtext("width")), int(d.findtext("height"))): int(d.findtext("density"))
                for d in mapping.findall("density")}
        self.assertEqual(rows, {(720, 1600): 280, (1080, 2400): 420, (1440, 3200): 560})
        for (w, _), dpi in rows.items():
            self.assertEqual(round(w * 160 / dpi), 411)

    def test_settings_screen_resolution_patch_exposes_all_three_tiers(self):
        patch = (ROOT / "project-patches/settings-screen-resolution-tiers.patch").read_text()
        self.assertIn("fun Context.getAllSortedResolutionList()", patch)
        for label in ('"HD+"', '"FHD+"', '"WQHD+"'):
            self.assertIn(label, patch)
        self.assertIn("mSortedResolutions.size() > 2", patch)

    def test_510_seamless_modeset_excludes_vscan_from_mres_and_keeps_pelt_16ms(self):
        patch_path = ROOT / "tools/floppy-510/kernel.patch"
        if not patch_path.exists():
            self.skipTest("5.10 kernel.patch exists only on experimental/floppy-5.10")
        patch = patch_path.read_text()
        self.assertIn("+CONFIG_PELT_UTIL_HALFLIFE_16=y", patch)
        self.assertIn("+# CONFIG_PELT_UTIL_HALFLIFE_32 is not set", patch)
        hunk = patch.split("diff --git a/drivers/gpu/drm/samsung/dpu/panel/mcd-panel-samsung-drv.c")[1]
        hunk = hunk.split("\ndiff --git ")[0]
        new_code = "\n".join(line[1:] for line in hunk.splitlines()
                             if line.startswith(("+", " ")) and not line.startswith("+++"))
        m1 = re.search(r"static bool exynos_panel_mode_res_changed\(.*?\n\}", new_code, re.S)
        m2 = re.search(r"\{\n\tconst struct drm_display_mode \*new_mode;.*?SEAMLESS_MODESET_LP;", new_code, re.S)
        self.assertIsNotNone(m1, "Missing exynos_panel_mode_res_changed in kernel.patch")
        self.assertIsNotNone(m2, "Missing check_seamless_modeset body in kernel.patch")
        c_funcs = (
            m1.group(0) + "\n\n"
            "static void exynos_drm_connector_check_seamless_modeset("
            "struct exynos_drm_connector_state *exynos_conn_state, "
            "const struct exynos_panel_mode *new_pmode, "
            "const struct exynos_panel_mode *old_pmode)\n" + m2.group(0) + "\n}"
        )
        harness = f"""
#include <assert.h>
#include <stdbool.h>
#include <string.h>
#define SEAMLESS_MODESET_MRES (1u << 0)
#define SEAMLESS_MODESET_VREF (1u << 1)
#define SEAMLESS_MODESET_LP   (1u << 2)
struct drm_display_mode {{
    int hdisplay, hsync_start, hsync_end, htotal, hskew;
    int vdisplay, vsync_start, vsync_end, vtotal, vscan;
    int vrefresh;
    char name[32];
}};
struct exynos_display_dsc {{ bool enabled; unsigned int dsc_count, slice_count, slice_height; }};
struct exynos_display_mode {{ struct exynos_display_dsc dsc; bool is_lp_mode; }};
struct exynos_panel_mode {{ struct drm_display_mode mode; struct exynos_display_mode exynos_mode; }};
struct exynos_drm_connector_state {{ unsigned int seamless_modeset; }};
static int drm_mode_vrefresh(const struct drm_display_mode *m) {{ return m->vrefresh; }}
{c_funcs}
int main(void) {{
    struct exynos_panel_mode q120 = {{
        .mode = {{1440, 1450, 1460, 1470, 0, 3200, 3210, 3220, 3230, 0, 120, "1440x3200@120hs"}},
        .exynos_mode = {{{{true, 2, 2, 40}}, false}}
    }};
    struct exynos_panel_mode q60hs = {{
        .mode = {{1440, 1450, 1460, 1470, 0, 3200, 3210, 3220, 3230, 2, 60, "1440x3200@60hs"}},
        .exynos_mode = {{{{true, 2, 2, 40}}, false}}
    }};
    struct exynos_panel_mode q60ns = {{
        .mode = {{1440, 1450, 1460, 1470, 0, 3200, 3210, 3220, 3230, 0, 60, "1440x3200@60ns"}},
        .exynos_mode = {{{{true, 2, 2, 40}}, false}}
    }};
    struct exynos_panel_mode f120 = {{
        .mode = {{1080, 1090, 1100, 1110, 0, 2400, 2410, 2420, 2430, 0, 120, "1080x2400@120hs"}},
        .exynos_mode = {{{{true, 2, 2, 40}}, false}}
    }};
    struct exynos_drm_connector_state st;

    st.seamless_modeset = 0;
    exynos_drm_connector_check_seamless_modeset(&st, &q60hs, &q120);
    assert(st.seamless_modeset == SEAMLESS_MODESET_VREF);

    st.seamless_modeset = 0;
    exynos_drm_connector_check_seamless_modeset(&st, &q120, &q60hs);
    assert(st.seamless_modeset == SEAMLESS_MODESET_VREF);

    st.seamless_modeset = 0;
    exynos_drm_connector_check_seamless_modeset(&st, &q60hs, &q60ns);
    assert(st.seamless_modeset == SEAMLESS_MODESET_VREF);

    st.seamless_modeset = 0;
    exynos_drm_connector_check_seamless_modeset(&st, &f120, &q120);
    assert(st.seamless_modeset == SEAMLESS_MODESET_MRES);
    return 0;
}}
"""
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "test.c"
            exe = Path(td) / "test"
            src.write_text(harness)
            subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", str(src), "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True)

    def test_510_flashable_omits_recovery_partition_guard(self):
        flashable_path = ROOT / "tools/floppy-510/flashable.py"
        if not flashable_path.exists():
            self.skipTest("flashable.py exists only on experimental/floppy-5.10")
        spec = spec_from_file_location("floppy_flashable", flashable_path)
        mod = module_from_spec(spec)
        spec.loader.exec_module(mod)
        dummy = {name: b"\x01" * 4096 for name in ("dtbo", "vendor_boot", "boot", "vendor_dlkm")}
        other = {name: b"\x02" * 4096 for name in ("dtbo", "vendor_boot", "boot", "vendor_dlkm")}
        for kind in ("kernel", "restore"):
            script, _ = mod.updater_script("p3sks", kind, dummy, other, "20270104")
            self.assertNotIn("/dev/block/by-name/recovery", script)
            self.assertIn("/dev/block/by-name/boot", script)
            self.assertIn("/dev/block/by-name/vendor_boot", script)
            self.assertIn("/dev/block/by-name/dtbo", script)


if __name__ == "__main__":
    unittest.main()
