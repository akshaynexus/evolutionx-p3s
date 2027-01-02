#!/usr/bin/env python3
"""Exercise the patched framebuffer methods and the pinned DPU30 mode selectors on the host."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--floppy510", type=Path, help="Also decode the same mode requests with the 5.10 DRM bridge")
args = parser.parse_args()
root = Path(os.environ["EVO_ROOT"])
hwc = root / "hardware/samsung_slsi-linaro/graphics/base/libhwc2.1"
soc = hwc / "platform/exynos2100"
dpu = root / "kernel/samsung/universal2100/drivers/video/fbdev/exynos/dpu30"
base = (hwc / "display/ExynosDisplayFbInterface.cpp").read_text()
module = (soc / "primarydisplay/ExynosPrimaryDisplayFbInterfaceModule.cpp").read_text()
driver = (dpu / "decon_core.c").read_text()
update = (dpu / "win_update.c").read_text()


def function(text, signature):
    start = text.index(signature + "(")
    return text[start:text.index("\n}", start) + 2] + "\n"


# The C++ UAPI scopes the window states inside decon_win_config.
selectors = "".join(function(driver, name) for name in (
    "static int decon_get_active_win_count", "static int decon_set_vrr"))
selectors += "".join(function(update, name) for name in (
    "static int dpu_find_display_mode", "static unsigned int dpu_get_maximum_fps_by_mres",
    "static bool dpu_need_mres_config"))
selectors = re.sub(r"\bDECON_WIN_STATE_", "decon_win_config::DECON_WIN_STATE_", selectors)

methods = "".join(function(base, name) for name in (
    "void ExynosDisplayFbInterface::clearFbWinConfigData",
    "int32_t ExynosDisplayFbInterface::getDPUConfig",
    "int32_t ExynosDisplayFbInterface::setActiveConfig",
    "int32_t ExynosDisplayFbInterface::setActiveConfigWithConstraints"))
methods += "".join(function(module, name) for name in (
    "int32_t ExynosPrimaryDisplayFbInterfaceModule::setResolution",
    "int32_t ExynosPrimaryDisplayFbInterfaceModule::setActiveConfig"))

source = r"""
#include <algorithm>
#include <cassert>
#include <cerrno>
#include <cstdint>
#include <cstring>
#include <linux/types.h>
#include <sys/ioctl.h>
#define USES_ARCH_ARM64
#include "DeconHeader.h"
#include "DeconFbHeader.h"
#define USE_DPU_SET_CONFIG
#define CONFIG_MCD_PANEL 1
#define IS_ENABLED(x) x
#define decon_warn(...)
#define decon_err(...)
#define decon_info(...)
#define DPU_DEBUG_MRES(...)
#define DPU_ERR_MRES(...)
#define ALOGI(...)
#define ALOGE(...)
#define HDEBUGLOGD(...)
using std::min;
using std::max;
enum { DECON_OUT_DSI, WIN_VRR_NORMAL_MODE, WIN_VRR_HS_MODE, WIN_VRR_PASSIVE_MODE,
       VRR_UPDATE, FENCE_TYPE_PRESENT, FENCE_IP_DPP };
constexpr int NO_ERROR = 0, NUM_HW_WINDOWS = MAX_DECON_WIN;
struct exynos_display_mode_info { decon_display_mode mode; };
struct panel {
    int cur_mode_idx = 0, display_mode_count = 0;
    u32 xres, yres;
    struct { bool en = true; } mres;
    exynos_display_mode_info display_mode[12] = {};
    auto &current() { return display_mode[cur_mode_idx].mode; }
} lcd;
struct decon_device {
    struct { int max_win = MAX_DECON_WIN, out_type = DECON_OUT_DSI; } dt;
    bool mres_enabled = true;
    panel *lcd_info = &lcd;
} dev;
struct vrr_config_data { u32 fps, mode; };
struct decon_reg_data {
    vrr_config_data vrr_config;
    bool mode_update;
    int mode_idx;
    u32 lcd_width, lcd_height, fps, fps_update;
};
""" + selectors + r"""
enum Error { None, RejectFrame, IgnoreFrame, FailIndex, FailMode, FailRate };
#ifdef TEST_FLOPPY510
void checkBridge(const decon_win_config_data &request);
#endif
Error fault = None;
int submitted, outstanding, frames, rates;
bool fail(Error at) {
    if (fault != at) return false;
    fault = None;
    return true;
}

// Model DECON's zero-window dispatch and blocking MRES completion. Keep all
// mode decisions in the real driver code above. No panel or ADB is required.
int testIoctl(int, unsigned long cmd, void *arg) {
    if (cmd == EXYNOS_GET_DISPLAY_CURRENT_MODE) {
        if (fail(FailIndex)) return -1;
        *static_cast<int *>(arg) = lcd.cur_mode_idx;
        return 0;
    }
    if (cmd == EXYNOS_GET_DISPLAY_MODE) {
        if (fail(FailMode)) return -1;
        auto *mode = static_cast<decon_display_mode *>(arg);
        assert(mode->index < 12);
        *mode = lcd.display_mode[mode->index].mode;
        return 0;
    }
    assert(cmd == S3CFB_WIN_CONFIG);
    submitted++;
    auto *data = static_cast<decon_win_config_data *>(arg);
#ifdef TEST_FLOPPY510
    checkBridge(*data);
#endif
    decon_reg_data regs = {};
    bool readback;
    int count = decon_get_active_win_count(&dev, data, &readback);
    if (!count) {
        assert(decon_set_vrr(&dev, data, &regs) == 0);
        if (fail(FailRate)) return -1;
        rates++;
        auto &mode = lcd.current();
        assert(regs.vrr_config.mode == (data->fps > 60 ? WIN_VRR_HS_MODE : WIN_VRR_PASSIVE_MODE));
        lcd.cur_mode_idx = dpu_find_display_mode(&dev, mode.width, mode.height, regs.vrr_config.fps);
        assert(lcd.cur_mode_idx >= 0);
        return 0;
    }
    assert(count == 1 && !readback && data->present_fence == -1);
    const auto &win = data->config[3];
    const auto &dst = data->config[DECON_WIN_UPDATE_IDX].dst;
    assert(win.state == decon_win_config::DECON_WIN_STATE_COLOR && win.color == 0);
    assert(win.acq_fence == -1 && win.rel_fence == -1 && win.idma_type == IDMA_G0);
    assert(win.plane_alpha == 255);
    assert(!win.dst.x && !win.dst.y && win.dst.w == dst.f_w && win.dst.h == dst.f_h);
    assert(win.dst.w == win.dst.f_w && win.dst.h == win.dst.f_h);
    if (fail(RejectFrame)) return -1;
    assert(!outstanding++);
    data->present_fence = frames++ ? 9 : 0;
    lcd.xres = lcd.current().width;
    lcd.yres = lcd.current().height;
    if (!fail(IgnoreFrame) && dpu_need_mres_config(&dev, data->config, &regs))
        lcd.cur_mode_idx = regs.mode_idx;
    return 0;
}
#define ioctl testIoctl
using hwc2_config_t = uint32_t;
struct displayConfigs_t { uint32_t vsyncPeriod, width, height; };
struct ExynosDisplay { int redraws = 0; void invalidate() { redraws++; } };
struct ExynosDisplayFbInterface {
    int mDisplayFd = 1, mDisplayIdentifier = 0, dscUpdates = 0;
    u32 mXres = 1440, mYres = 3200;
    struct { unsigned baseWindowIndex = 3; decon_idma_type defaultDMA = MAX_DECON_DMA_TYPE; } mDisplayInfo;
    struct { void fence_close(int fd, int, int, int, const char *) {
        assert((fd == 0 || fd == 9) && outstanding-- == 1);
    }} mFenceTracer;
    static void setFdLut(decon_win_config *win, int fd) { win->fd_lut = fd; }
    static void clearFbWinConfigData(decon_win_config_data &);
    void updateDSCBlockSize() {
        dscUpdates++;
    }
    int32_t getDPUConfig(hwc2_config_t *);
    virtual int32_t setActiveConfig(ExynosDisplay &, hwc2_config_t, displayConfigs_t &);
    int32_t setActiveConfigWithConstraints(ExynosDisplay &, hwc2_config_t, displayConfigs_t &, bool);
};
struct ExynosPrimaryDisplayFbInterfaceModule : ExynosDisplayFbInterface {
    int32_t setResolution(uint32_t, uint32_t);
    int32_t setActiveConfig(ExynosDisplay &, hwc2_config_t, displayConfigs_t &) override;
};
""" + methods + r"""
int main() {
    for (u32 w : {1440, 1080, 720})
        for (u32 fps : {120, 96, 60, 48}) {
            u32 i = lcd.display_mode_count++;
            lcd.display_mode[i].mode = {i, w, w * 20 / 9, 0, 0, fps, i / 4};
        }
    // With the original VRR-only path Android thinks it changed size.
    ExynosDisplay display;
    ExynosDisplayFbInterface old;
    displayConfigs_t fhd = {1000000000/120, 1080, 2400};
    assert(old.setActiveConfig(display, 4, fhd) == 0);
    assert(old.mXres == 1080 && lcd.current().width == 1440);

    for (int from = 0; from < 12; ++from) for (int to = 0; to < 12; ++to) {
        ExynosPrimaryDisplayFbInterfaceModule fb;
        lcd.cur_mode_idx = from;
        fb.mXres = lcd.current().width;
        fb.mYres = lcd.current().height;
        auto &mode = lcd.display_mode[to].mode;
        displayConfigs_t target = {1000000000/mode.fps, mode.width, mode.height};
        bool resize = fb.mXres != mode.width;
        int prev = frames, vrr = rates, before = submitted;
        assert(fb.setActiveConfigWithConstraints(display, to, target, true) == 0);
        assert(submitted == before);
        assert(fb.setActiveConfigWithConstraints(display, to, target, false) == 0);
        assert(lcd.cur_mode_idx == to && fb.mXres == mode.width && fb.mYres == mode.height);
        assert(frames == prev + resize && fb.dscUpdates == resize && rates == vrr + 1);
        assert(!outstanding);
    }
    for (Error e : {RejectFrame, IgnoreFrame, FailIndex, FailMode, FailRate}) {
        ExynosPrimaryDisplayFbInterfaceModule fb;
        lcd.cur_mode_idx = 0;
        fault = e;
        assert(fb.setActiveConfig(display, 4, fhd) < 0 && fault == None);
        assert(!outstanding && !fb.dscUpdates && lcd.cur_mode_idx == 0);
        assert(fb.mXres == 1440 && fb.mYres == 3200);
        assert(fb.setActiveConfig(display, 4, fhd) == 0 && lcd.cur_mode_idx == 4);
        assert(!outstanding);
    }
    ExynosPrimaryDisplayFbInterfaceModule fb;
    lcd.cur_mode_idx = 0;
    dev.mres_enabled = false;
    assert(fb.setActiveConfig(display, 4, fhd) < 0 && !fb.dscUpdates && !outstanding);
    dev.mres_enabled = true;
    fb.mDisplayInfo.baseWindowIndex = MAX_DECON_WIN;
    int before = submitted;
    assert(fb.setActiveConfig(display, 4, fhd) == -EINVAL && submitted == before);
}
"""
extra = []
if args.floppy510:
    drm = args.floppy510 / "drivers/gpu/drm/samsung/dpu"
    fb = (drm / "exynos_drm_fb_hwc.c").read_text()
    uapi = (drm / "exynos_drm_dpu30_uapi.h").read_text()
    if not re.search(r"case S3CFB_WIN_CONFIG_OLD:\s+ret = hwc_handle_win_config\(hdev, arg, true\);", fb):
        raise RuntimeError("The bridge no longer accepts the Android composer ioctl")
    # Preserve Android's ioctl values before importing the driver's own macros.
    names = re.findall(r"^#define\s+((?:S3CFB_|EXYNOS_|FBIO_)\w+)", uapi, re.M)
    start = fb.index("for (i = 0; i <= DPU30_WIN_UPDATE_IDX; i++)")
    end = fb.index("for (i = 0; i < DPU30_MAX_DECON_WIN;", start)
    match = fb[fb.index("static int hwc_vrr_mode_rank("):]
    bridge = Path(__file__).with_name("dpu510.cpp.in").read_text()
    source += (bridge.replace("@UNDEF@", "\n".join("#undef " + name for name in names))
               .replace("@DECODE@", fb[start:end])
               .replace("@MATCH@", function(match, "static int hwc_vrr_mode_rank") +
                        function(match, "static struct drm_display_mode *hwc_match_mode")))
    extra = ["-DTEST_FLOPPY510", "-I", drm]

with tempfile.TemporaryDirectory() as temp:
    binary = Path(temp) / "resolution"
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-I", soc, "-I", hwc / "driver_header",
                    *extra, "-x", "c++", "-", "-o", binary], input=source, text=True, check=True)
    subprocess.run([binary], check=True)
print("DPU30: reproduced VRR-only mismatch, passed 144 mode pairs and five failure/retry paths")
if args.floppy510:
    print("5.10 DRM bridge: composer ioctl layout, mode decoding, matching and fingerprint flag passed")
