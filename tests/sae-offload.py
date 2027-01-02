#!/usr/bin/env python3
"""Exercise the pinned kernel's SAE attribute gate for both Broadcom drivers."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--floppy510", type=Path)
args = parser.parse_args()
kernel = args.floppy510 or Path(os.environ["EVO_ROOT"]) / "kernel/samsung/universal2100"
cfg = (kernel / "include/net/cfg80211.h").read_text()
nl = (kernel / "net/wireless/nl80211.c").read_text()
setup = cfg[cfg.index("static inline void wiphy_ext_feature_set("):cfg.index(
    "\n}", cfg.index("wiphy_ext_feature_isset(struct wiphy *")) + 2]
gate = nl[nl.index("\tif (info->attrs[NL80211_ATTR_SAE_PASSWORD])"):]
gate = gate[:gate.index("\n\t}") + 3]
source = r"""
#include <stdbool.h>
#include <stdint.h>
#include <errno.h>
#include <assert.h>
#include "nl80211.h"
#define BIT(n) (1u << (n))
#define KERNEL_VERSION(a,b,c) (((a)<<16) + ((b)<<8) + (c))
#define LINUX_VERSION_CODE KERNEL_VERSION(5, 4, 255)
typedef uint8_t u8;
struct wiphy { u8 ext_features[(NUM_NL80211_EXT_FEATURES + 7) / 8]; };
struct radio { struct wiphy wiphy; };
struct netdev { struct wiphy *wiphy; };
struct attributes { char *attrs[NL80211_ATTR_SAE_PASSWORD + 1]; };
struct crypto { char *sae_pwd; int sae_pwd_len; };
#define nla_data(value) (value)
#define nla_len(value) 8
""" + setup + r"""
int connect_check(struct radio *rdev, struct attributes *info, struct crypto *settings)
{
""" + gate + r"""
    return 0;
}
int main(void)
{
    struct radio dev = {0};
    struct netdev iface = {&dev.wiphy}, *wdev = &iface;
    struct attributes attrs = {0};
    struct crypto settings = {0};
    assert(connect_check(&dev, &attrs, &settings) == 0);
    attrs.attrs[NL80211_ATTR_SAE_PASSWORD] = "testpass";
    assert(connect_check(&dev, &attrs, &settings) == -EINVAL);
    (void)wdev;
    DRIVER_SETUP
#ifdef WL_CLIENT_SAE
    assert(connect_check(&dev, &attrs, &settings) == -EINVAL);
#else
    assert(connect_check(&dev, &attrs, &settings) == 0);
    assert(settings.sae_pwd == attrs.attrs[NL80211_ATTR_SAE_PASSWORD]);
    assert(settings.sae_pwd_len == 8);
#endif
}
"""
with tempfile.TemporaryDirectory() as tmp:
    if args.floppy510:
        source = source.replace("KERNEL_VERSION(5, 4, 255)", "KERNEL_VERSION(5, 10, 255)")
    drivers = ("bcm4389", "bcmdhd4375") if args.floppy510 else ("bcmdhd_101_16", "bcmdhd_101_18")
    for variant in drivers:
        root = kernel / "drivers/net/wireless/broadcom" / variant
        header = (root / "wl_cfg80211.h").read_text()
        define = header[header.index("#ifndef WL_CLIENT_SAE"):]
        define = define[:define.index("#endif /* !WL_CLIENT_SAE */")] + "#endif\n"
        driver = (root / "wl_cfg80211.c").read_text()
        feature = driver[driver.index("#if defined(WL_SAE) && (LINUX_VERSION_CODE >= KERNEL_VERSION(5, 3, 0))"):]
        feature = feature[:feature.index("#endif") + 6]
        assert driver.index(feature) < driver.index("wiphy_register(wdev->wiphy)")
        exe = Path(tmp) / variant
        for flags in ([], ["-DWL_CLIENT_SAE"]):
            subprocess.run(["cc", "-Wall", "-Werror", *flags, "-I", kernel / "include/uapi/linux",
                            "-x", "c", "-", "-o", exe], text=True, check=True,
                           input=source.replace("DRIVER_SETUP", "\n" + define + feature))
            subprocess.run([exe], check=True)
        print(f"{variant} passed the nl80211 SAE and non-offload checks")
