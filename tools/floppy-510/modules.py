#!/usr/bin/env python3
"""Build the p3s module lists from the compiled 5.10 modules and depmod graph."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

# Same early providers as Floppy's gen_modules_load.sh, with their dependencies.
EARLY = """exynos-chipid_v2 exynos-reboot clk_exynos exynos_mct s3c2410_wdt i2c-exynos5
acpm-mfd-bus s2mps24_mfd s2mps23_mfd pmic_class s2mps23-regulator s2mps24-regulator""".split()
WIFI = {"dhd_bcm4389.ko", "bcmdhd4375.ko"}
LATE = {"input_booster_lkm.ko"}
REQUIRED = {"usb_notify_layer.ko", "usb_notifier.ko", "dwc3-exynos-usb.ko", "xhci-exynos.ko",
            "usb_typec_manager.ko", "vbus_notifier.ko", "pdic_notifier_module.ko", "pdic_max77705.ko",
            "mfd_max77705.ko", "max77705_charger.ko", "sec-battery.ko",
            "phy-exynos-usbdrd-super.ko", "tzdev.ko", "ion_compat.ko", "fp_qbt2000.ko",
            "fingerprint.ko", "fingerprint_sysfs.ko", "exynos-drm.ko", "mali_kbase_r38p1.ko"}
REQUIRED.update(name + ".ko" for name in EARLY)


def load_order(deps, order):
    missing = (REQUIRED | WIFI | LATE) - deps.keys()
    if missing:
        raise ValueError(f"Missing p3s drivers {sorted(missing)}")
    result = {}
    visiting = set()

    def load(name):
        if name in result:
            return
        if name in visiting:
            raise ValueError(f"Circular module dependency on {name}")
        visiting.add(name)
        # TEEGRIS and QBT also have runtime dependencies invisible to depmod.
        if name == "tzdev.ko":
            load("ion_compat.ko")
        if name == "fp_qbt2000.ko":
            load("tzdev.ko")
        for dep in deps[name]:
            load(dep)
        visiting.remove(name)
        result[name] = None

    for name in EARLY:
        load(name + ".ko")
    for name in order:
        if name not in LATE:
            load(name)
    if result.keys() != deps.keys() - LATE:
        raise ValueError("The vendor boot module set does not match the kernel")
    for name in result.keys() - WIFI:
        if WIFI.intersection(deps[name]):
            raise ValueError(f"Recovery would lack a dependency of {name}")
    return list(result)


def modules(obj, dest, depmod):
    release = (obj / "include/config/kernel.release").read_text().strip()
    paths = (obj / "modules.order").read_text().splitlines()
    order = [Path(path).name for path in paths]
    if len(order) != len(set(order)):
        raise ValueError("Duplicate kernel module basenames")
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as stage:
        lib = Path(stage) / "lib/modules" / release
        (lib / "kernel").mkdir(parents=True)
        for path in paths:
            source = obj / path
            shutil.copyfile(source, lib / "kernel" / source.name)
        for name in ("modules.builtin", "modules.builtin.modinfo"):
            shutil.copyfile(obj / name, lib / name)
        (lib / "modules.order").write_text("".join(f"kernel/{name}\n" for name in order))
        result = subprocess.run([depmod, "-ae", "-F", obj / "System.map", "-b", stage, release],
                                stderr=subprocess.PIPE, text=True, check=True)
        if result.stderr:
            raise ValueError(result.stderr)
        deps = {}
        for row in (lib / "modules.dep").read_text().splitlines():
            path, needs = row.split(":")
            deps[Path(path).name] = [Path(x).name for x in needs.split()]
        if deps.keys() != set(order):
            raise ValueError("depmod did not index every module")
    boot = load_order(deps, order)
    for suffix, omit in [("", set()), (".recovery", WIFI)]:
        entries = [name for name in boot if name not in omit]
        path = dest / ("modules.load" + suffix)
        text = "".join(name + "\n" for name in entries)
        if not path.exists() or path.read_text() != text:
            path.write_text(text)
        print(f"modules.load{suffix} has {len(entries)} modules")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("obj", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--depmod", default="depmod")
    args = cli.parse_args()
    modules(args.obj, args.output, args.depmod)
