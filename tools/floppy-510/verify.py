#!/usr/bin/env python3
"""Verify the local 5.10 OTA before offering it for a phone test. Does not flash."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from boards import entries, require, verify as verify_boards

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts import check_modules as modules
from scripts.check_boot import PAGE, boot_parts

MODELS = {"p3s": "SM-G998B", "p3sks": "SM-G998N"}
GUARDS = {
    "p3s": (
        'getprop("ro.boot.em.model") == "SM-G998B" || getprop("ro.boot.em.model") == "SM-G998B/DS" || '
        '(getprop("ro.boot.em.model") == "" && getprop("ro.boot.bootloader") == "G998BXXSJHZC2") || abort(',
    ),
    "p3sks": (
        'getprop("ro.boot.em.model") == "SM-G998N" || abort(',
        'getprop("ro.boot.bootloader") == "G998NKSSCHZA9" || abort(',
    ),
}


def verify_guard(archive, variant):
    metadata = dict(row.split("=", 1) for row in
                    archive.read("META-INF/com/android/metadata").decode().splitlines() if row)
    require(metadata.get("pre-device") == "p3s" and metadata.get("post-sdk-level") == "37" and
            metadata.get("ota-type") == "BLOCK" and "pre-build" not in metadata and
            metadata.get("ota-wipe") != "yes" and metadata.get("ota-downgrade") != "yes",
            "Expected a full Android 17 p3s OTA")
    script = archive.read("META-INF/com/google/android/updater-script").decode()
    before = re.split(r"(?:package_extract_file|block_image_update|format|write_raw_image)\s*\(", script)[0]
    guards = tuple(line for line in before.splitlines() if line.startswith('getprop("ro.boot.'))
    require(len(guards) == len(GUARDS[variant]) and
            all(line.startswith(prefix) and line.endswith('");') for line, prefix in zip(guards, GUARDS[variant])),
            f"Missing or unexpected early {MODELS[variant]} installation checks")
    return int(metadata["post-timestamp"])


def verify_boot(archive, variant, lib, build, obj):
    boot = archive.read("boot.img")
    kernel, ramdisk = boot_parts(boot)
    modules.check_public_boot(kernel, ramdisk)
    release = modules.kernel_release(kernel)
    require(release == (build / "release.txt").read_text().strip() and release.startswith("5.10."),
            f"Unexpected kernel {release}")
    config = modules.kernel_config(kernel)
    compiled = {line for line in (obj / ".config").read_bytes().splitlines() if line.startswith(b"CONFIG_")}
    reference = {line for line in (build / "embedded.config").read_bytes().splitlines() if line.startswith(b"CONFIG_")}
    require(config == compiled == reference, "BOOT, Android objects and preflight configurations differ")
    require(kernel == (obj / "arch/arm64/boot/Image").read_bytes(), "BOOT differs from the Android build")
    for setting in ("FINGERPRINT_SECURE", "DEFAULT_SUPPORT_AOSP", "FAKE_UNAME_NONE",
                    "DRM_SAMSUNG_DPU30_FBDEV", "USB_DWC3_DUAL_ROLE", "USB_OTG", "USB_HID",
                    "USB_STORAGE", "USB_UAS", "VFAT_FS", "SDFAT_USE_FOR_EXFAT", "USB_CONFIGFS_F_FS"):
        require(f"CONFIG_{setting}=y".encode() in config, f"Missing {setting}")
    require(b"CONFIG_TEEGRIS_VERSION=4" in config, "Expected the TEEGRIS v4 interface")
    for setting in ("TZDEV", "ION_COMPAT", "SENSORS_QBT2000", "SENSORS_FINGERPRINT", "USB_NOTIFY_LAYER",
                    "USB_NOTIFIER", "USB_XHCI_EXYNOS", "USB_TYPEC_MANAGER_NOTIFIER", "CCIC_MAX77705"):
        require(f"CONFIG_{setting}=m".encode() in config, f"Missing {setting} module")
    for setting in ("SEC_FACTORY", "DISABLE_LOCKSCREEN_USB_RESTRICTION", "SECURITY_SELINUX_ALWAYS_PERMISSIVE",
                    "FLOPPY_MASS_STORAGE_HACK"):
        require(f"CONFIG_{setting}=y".encode() not in config, f"Unsafe setting {setting}")
    vendor = archive.read("vendor_boot.img")
    recovery = archive.read("recovery.img")
    dtbo = archive.read("dtbo.img")
    require(len(boot) == len(vendor) == len(recovery) == 64 * 1024**2 and len(dtbo) == 8 * 1024**2,
            "Incorrect boot partition size")
    for data in (boot, vendor, recovery, dtbo):
        require(data[-64:-60] == b"AVBf", "Missing AVB footer")
    require(b"aosp_nodrm=1" in boot[44:1580].split(b"\0")[0].split(), "Missing fbdev composer option")
    require(recovery[PAGE:PAGE + len(kernel)] == kernel, "Recovery and BOOT kernels differ")

    # p3s uses vendor_boot v3 and recovery v2. Both carry the base DT table.
    ramdisk_size, = struct.unpack_from("<I", vendor, 24)
    start = PAGE + (ramdisk_size + PAGE - 1) // PAGE * PAGE
    dt_size, = struct.unpack_from("<I", vendor, 2100)
    dt = vendor[start:start + dt_size]
    [(info, base)] = list(entries(dt))
    require(info == struct.pack("<6I", 0, 0, 0, 255, 0, 0), "Unexpected base DTB selector")
    length, offset, _, base_length = struct.unpack_from("<IQII", recovery, 1632)
    rec_start = offset + (length + PAGE - 1) // PAGE * PAGE
    table_size, = struct.unpack_from(">I", dtbo, 4)
    require(base == (build / "obj/arch/arm64/boot/dts/exynos/exynos2100.dtb").read_bytes() and
            dtbo[:table_size] == (build / "images" / f"{variant}-dtbo.img").read_bytes(),
            "Packaged DTB or overlays differ from the verified preflight build")
    require(length >= table_size and recovery[offset:offset + table_size] == dtbo[:table_size],
            "Recovery and OTA contain different DTBO tables")
    require(base_length == len(dt) and recovery[rec_start:rec_start + base_length] == dt,
            "Recovery and vendor_boot contain different DTBs")
    verify_boards(lib, base, dtbo, variant)
    return release


def verify_usb_notify(data):
    # In the AOSP build is_aosp_mode() is a compile-time true value, so the
    # One UI lock check must be gone while Android's data control remains.
    _, imports = modules.module_versions(data)
    require("is_usb_sl_disabled" not in imports and b"usb_data_enabled\0" in data,
            "USB notify module still depends on One UI or lacks Android USB data control")


def verify_vendor_files(vendor, variant):
    # Both products use "p3s" in the OTA metadata. Check the actual vendor
    # partition independently of the installer and DTBO variant checks.
    identity = {"ro.product.vendor.model": MODELS[variant], "ro.product.vendor.device": "p3s",
                "ro.product.vendor.name": "p3sksx" if variant == "p3sks" else "p3sxxx"}
    props = (vendor / "build.prop").read_text().splitlines()
    for key, value in identity.items():
        require([line for line in props if line.startswith(key + "=")] == [f"{key}={value}"],
                f"Wrong or missing {key} for {variant}")
    rules = [line.split() for line in (vendor / "etc/ueventd.rc").read_text().splitlines()]
    nodes = ("/dev/qbt2000_ipc", "/dev/qbt2000_fd")
    for node in nodes:
        require([row for row in rules if row and row[0] == node] == [[node, "0660", "system", "system"]],
                f"Expected one system-only ueventd rule for {node}")
    usb = "/sys/devices/virtual/usb_notify/usb_control/usb_data_enabled"
    for service, interface, marker in (("fingerprint-default", "biometrics.fingerprint", "libbauthserver.so"),
                                       ("usb_default", "usb", usb)):
        binary = f"android.hardware.{interface}-service.samsung"
        rc = (vendor / f"etc/init/{binary}.rc").read_text().splitlines()
        require(f"service vendor.{service} /vendor/bin/hw/{binary}" in rc, f"Missing {service} service")
        require(marker.encode() in (vendor / "bin/hw" / binary).read_bytes(), f"Wrong {service} HAL")
    for library, paths in (("bauthserver", nodes), ("teecl", ("/dev/tzdev", "/dev/tziwsock", "/dev/tziwshmem"))):
        data = (vendor / f"lib64/lib{library}.so").read_bytes()
        require(all(node.encode() + b"\0" in data for node in paths), f"Unexpected {library} device interface")
    composer = (vendor / "lib64/libexynosdisplay.so").read_bytes()
    require(b"ExynosPrimaryDisplayFbInterfaceModule13setResolutionEjj" in composer,
            "Vendor image lacks the p3s framebuffer resolution fix")
    print(f"{MODELS[variant]} vendor identity, display composer, QBT, TEEGRIS, fingerprint and USB interfaces passed")


def verify_vendor(archive, fsck, tmp, variant):
    # Full p3s OTAs use contiguous new blocks. Check the actual packaged ueventd rules.
    version, count, a, b, *rows = archive.read("vendor.transfer.list").decode().splitlines()
    require((version, a, b) == ("4", "0", "0") and 0 < int(count) <= 262144 and
            archive.getinfo("vendor.new.dat").file_size == int(count) * PAGE, "Invalid vendor transfer")
    pos = 0
    for row in rows:
        match = re.fullmatch(r"new 2,(\d+),(\d+)", row)
        require(match and int(match[1]) == pos < int(match[2]), "Unexpected vendor block layout")
        pos = int(match[2])
    require(pos == int(count), "Missing vendor blocks")
    image = tmp / "vendor.img"
    with archive.open("vendor.new.dat") as source, image.open("wb") as target:
        shutil.copyfileobj(source, target, 1024 * 1024)
    vendor = tmp / "vendor"
    subprocess.run([fsck, "--no-preserve", f"--extract={vendor}", image], check=True, stdout=subprocess.DEVNULL)
    verify_vendor_files(vendor, variant)


def verify_footers(archive, avbtool, tmp):
    for name in ("boot", "vendor_boot", "recovery", "dtbo"):
        path = tmp / f"{name}.img"
        path.write_bytes(archive.read(path.name))
        subprocess.run([avbtool, "verify_image", "--image", path], check=True, stdout=subprocess.DEVNULL)
    print("Boot, vendor_boot, recovery and DTBO image hashes passed")


def export_package(ota, variant, release, timestamp, directory):
    """Keep an immutable-by-convention local copy away from the normal release and OTA staging paths."""
    directory.mkdir(parents=True, exist_ok=True)
    name = f"Experimental-EvolutionX-17-{MODELS[variant]}-{release}-{timestamp}.zip"
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        staged = Path(temp) / name
        digest = hashlib.sha256()
        with ota.open("rb") as source, staged.open("xb") as dest:
            while chunk := source.read(4 * 1024 * 1024):
                digest.update(chunk)
                dest.write(chunk)
        checksum = staged.with_suffix(".zip.sha256")
        checksum.write_text(f"{digest.hexdigest()}  {name}\n")
        for path in (staged, checksum):
            os.replace(path, directory / path.name)
        print(f"{directory / name}\nSHA-256 {digest.hexdigest()}", flush=True)


def verify(ota, variant, obj, host, android, build):
    cert = android / "build/make/target/product/security/testkey.x509.pem"
    subprocess.run([host / "check_ota_package_signature", cert, ota], check=True)
    symbols = {name: int(crc, 16) for crc, name, *_ in
               (line.split() for line in (obj / "Module.symvers").read_text().splitlines())}
    lib = android / "prebuilts/kernel-build-tools/linux-x86/lib64/libfdt.so"
    fsck = host / "fsck.erofs"
    with ZipFile(ota) as archive:
        require(len(set(archive.namelist())) == len(archive.namelist()), "Duplicate ZIP members")
        timestamp = verify_guard(archive, variant)
        release = verify_boot(archive, variant, lib, build, obj)
        require((obj / "include/config/kernel.release").read_text().strip() == release,
                "Wrong Android kernel object directory")
        compiled = {Path(row).name for row in (obj / "modules.order").read_text().splitlines()}
        for name in ("vendor_boot", "recovery", "vendor_dlkm"):
            if name == "vendor_dlkm":
                files = modules.dlkm_modules(archive, fsck)
                planned = ["input_booster_lkm"]
                expected = compiled
            else:
                files = modules.ramdisk_modules(archive.read(name + ".img"), name == "recovery")
                manifest = build / ("modules.load.recovery" if name == "recovery" else "modules.load")
                planned = [x.removesuffix(".ko") for x in manifest.read_text().splitlines()]
                expected = {x + ".ko" for x in planned}
            require({path for path in files if path.endswith(".ko")} == expected, f"Unexpected module set in {name}")
            require(b"QBT2000 ready, secure=" in files["fp_qbt2000.ko"] and
                    b"devm_regulator_get_optional" in files["fp_qbt2000.ko"] and
                    b"clk_set_rate" in files["fingerprint.ko"], f"Missing QBT or secure SPI changes in {name}")
            verify_usb_notify(files["usb_notify_layer.ko"])
            count, checked, _, _ = modules.audit(files, release, symbols)
            loaded = [x.removesuffix(".ko") for x in files["modules.load"].decode().split()]
            require(loaded == planned, f"Stale modules.load in {name}")
            print(f"{name} passed {count} modules and {checked} symbol checks", flush=True)
        with tempfile.TemporaryDirectory(dir=build) as temp:
            verify_footers(archive, host / "avbtool", Path(temp))
            verify_vendor(archive, fsck, Path(temp), variant)
    print(f"Verified experimental {variant} package with {release}")
    return release, timestamp


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("ota", type=Path)
    cli.add_argument("variant", choices=MODELS)
    cli.add_argument("obj", type=Path, help="Android KERNEL_OBJ for this package")
    cli.add_argument("host", type=Path, help="Android host/linux-x86/bin")
    cli.add_argument("android", type=Path)
    cli.add_argument("build", type=Path, help="Standalone 5.10 preflight directory")
    cli.add_argument("--export", type=Path, help="Copy the verified full ZIP and its SHA-256 into this directory")
    args = cli.parse_args()
    release, timestamp = verify(args.ota, args.variant, args.obj, args.host, args.android, args.build)
    if args.export:
        export_package(args.ota, args.variant, release, timestamp, args.export)
