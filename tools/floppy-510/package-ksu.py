#!/usr/bin/env python3
"""Package, simulate, and stage FloppyKernel 5.10 + official KernelSU Next v3.5.0.

Writes dtbo, vendor_boot, boot and vendor_dlkm (with freshly signed 5.10+KSU modules),
works from Evolution X Recovery or UltraFox/TWRP (no recovery hash guard), and bundles
the official v3.5.0-spoofed Manager APK (installed as a user app) plus one-step scripts.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/kernelsu-next"))
sys.path.insert(0, str(ROOT))

from boards import entries, require  # noqa: E402
from flashable import BLOCK, DLKM, RAW, build, digest, expand, load, one_of, simulate  # noqa: E402
from package import MODELS, UPDATER, block_check  # noqa: E402
from repack import boot_image, check_set  # noqa: E402
import release as ksu_release  # noqa: E402
from scripts import check_boot, check_modules as modules, ota  # noqa: E402
from verify import verify_usb_notify  # noqa: E402

PAGE = 4096
INSTALL_510_SH = "install-kernelsu-510.sh"
INSTALL_510_PS1 = "install-kernelsu-510.ps1"


def repack_ksu(args, parts, files):
    build_dir = args.kernel_build.resolve(strict=True)
    pin = re.search(r'^patched=([a-f0-9]{40})$', (HERE / "build.sh").read_text(), re.M)[1]
    require((build_dir / "verified-tree").read_text().strip() == f"{pin}-ksu-v3.5.0",
            "Repeat tools/floppy-510/build-ksu.sh first")
    obj = build_dir / "obj"
    image = obj / "arch/arm64/boot/Image"
    kernel = image.read_bytes()
    original, initrd = check_boot.boot_parts(parts["boot"])
    release = modules.kernel_release(kernel)
    require(release.startswith("5.10.") and release == modules.kernel_release(original),
            "Wrong 5.10 kernel release")
    base_cfg = modules.kernel_config(original)
    require(not any(line.startswith(b"CONFIG_KSU") for line in base_cfg), "Base 5.10 image already modified")
    expected_cfg = base_cfg | {b"CONFIG_KSU=y", b"CONFIG_KSU_NEXT=y"}
    require(modules.kernel_config(kernel) == expected_cfg, "Unexpected 5.10 KSU kernel config delta")
    overlays = (build_dir / "images" / f"{args.variant}-dtbo.img").read_bytes()
    require(parts["dtbo"].startswith(overlays), "Wrong model or changed DTBO")
    exports = {name: int(crc, 16) for crc, name, *_ in
               (line.split() for line in (obj / "Module.symvers").read_text().splitlines())}
    installed = build_dir / "installed/lib/modules" / release / "kernel"
    paths = (obj / "modules.order").read_text().splitlines()
    drivers = {Path(path).name: (installed / path).read_bytes() for path in paths}
    require(len(drivers) == len(paths) and all(data.endswith(b"~Module signature appended~\n")
            for data in drivers.values()), "Expected signed, uniquely named modules")
    verify_usb_notify(drivers["usb_notify_layer.ko"])
    require("fput" in modules.module_versions(drivers["exynos-ssp.ko"])[1], "Missing SSP fix")
    early = {name: drivers[name] for name in (build_dir / "modules.load").read_text().splitlines()}

    with tempfile.TemporaryDirectory(dir=args.output) as temp:
        work = Path(temp)
        for name in ("boot", "vendor_boot"):
            parts[name] = boot_image(name, parts[name], work, args.tools, image, early)
        require(check_boot.boot_parts(parts["boot"]) == (kernel, initrd), "BOOT content mismatch")
        vendor = parts["vendor_boot"]
        length, = struct.unpack_from("<I", vendor, 24)
        size, = struct.unpack_from("<I", vendor, 2100)
        start = PAGE + (length + PAGE - 1) // PAGE * PAGE
        [(_, base)] = entries(vendor[start:start + size])
        require(base == (obj / "arch/arm64/boot/dts/exynos/exynos2100.dtb").read_bytes(), "Wrong DTB")
        check_set(modules.ramdisk_modules(vendor, False), early, release, exports)

        dlkm = work / "vendor_dlkm"
        target = work / "vendor_dlkm.img"
        target.write_bytes(parts["vendor_dlkm"])
        extract = [args.tools / "fsck.erofs", "--no-preserve"]
        subprocess.run([*extract, "--extract=" + str(dlkm), target], check=True)
        old = dlkm / "lib/modules"
        require({p.name for p in old.glob("*.ko")} == drivers.keys(), "Module list changed")
        for name, data in drivers.items():
            path = old / name
            tags = rb"(?:^|\0)((?:depends|alias|softdep)=[^\0]*)"
            require(sorted(re.findall(tags, path.read_bytes())) == sorted(re.findall(tags, data)),
                    "Module metadata changed for " + name)
            path.write_bytes(data)
        product = args.product.resolve(strict=True)
        info = (product / "obj/PACKAGING/vendor_dlkm_intermediates/vendor_dlkm_image_info.txt").read_text()
        require(f"lineage_{args.variant}/" in info, "Wrong Android product directory")
        config = work / "image_info.txt"
        config.write_text(info.replace("out/target/product/p3s/", str(product) + "/"))
        target.unlink()
        build_env = {**os.environ, "PATH": f"{args.tools}:{os.environ.get('PATH', '')}"}
        subprocess.run([args.tools / "build_image", dlkm, config, target, product / "system"],
                       check=True, env=build_env)
        subprocess.run([args.tools / "avbtool", "verify_image", "--image", target], check=True)
        verify = work / "checked"
        subprocess.run([*extract, "--extract=" + str(verify), target], check=True)
        check_set({p.name: p.read_bytes() for p in (verify / "lib/modules").iterdir()},
                  drivers, release, exports)
        parts["vendor_dlkm"] = data = target.read_bytes()
        count, remainder = divmod(len(data), PAGE)
        require(not remainder and 0 < count <= 65536, "Invalid vendor_dlkm image size")
        files["vendor_dlkm.new.dat"] = data
        files["vendor_dlkm.transfer.list"] = (f"4\n{count}\n0\n0\n" + "".join(
            f"new 2,{i},{min(i + 1024, count)}\n" for i in range(0, count, 1024))).encode()
        files["vendor_dlkm.patch.dat"] = b""


def updater_script(variant, kind, target, allowed, day):
    model, bootloader = MODELS[variant]
    check_model = f'getprop("ro.boot.em.model") == "{model}"'
    if variant == "p3s":
        check_model += ' || getprop("ro.boot.em.model") == "SM-G998B/DS"'
    lines = [
        'getprop("ro.product.device") == "p3s" || abort("E3004: Device mismatch");',
        f'({check_model}) || abort("E3004: Model mismatch");',
        f'getprop("ro.boot.bootloader") == "{bootloader}" || abort("E3003: Firmware mismatch");',
    ]
    if kind == "kernel":
        for name in RAW:
            unique = list({hashlib.sha256(img).digest(): img for img in allowed[name]}.values())
            lines.append(f'{one_of(name, unique)} || abort("E3005: Needs {day} ROM or 5.10 alpha ({name} differs)");')
    else:
        either = " || ".join(
            one_of(name, list({hashlib.sha256(img).digest(): img for img in allowed[name]}.values()))
            for name in ("boot", "vendor_boot"))
        lines.append(f'{either} || abort("E3005: Not a {day} ROM. Flash the full ROM instead");')
    size = len(target["vendor_dlkm"])
    label = "experimental FloppyKernel 5.10 + KernelSU Next v3.5.0" if kind == "kernel" else "release kernel 5.4"
    lines += [
        f'ui_print("Installing {label} for {model}.");',
        'assert(update_dynamic_partitions(package_extract_file("dynamic_partitions_op_list")));',
        'block_image_update(map_partition("vendor_dlkm"), package_extract_file("vendor_dlkm.transfer.list"), '
        '"vendor_dlkm.new.dat", "vendor_dlkm.patch.dat") || abort("E2001: vendor_dlkm write failed");',
    ]
    for name in RAW:
        lines += [
            f'package_extract_file("{name}.img", "/dev/block/by-name/{name}") '
            f'|| abort("E3006: {name} write failed");',
            block_check(name, target[name], f"{name} read-back failed"),
        ]
    lines.append(f'ui_print("Done. {label} installed. Data was not changed.");')
    return "\n".join(lines) + "\n", f"resize vendor_dlkm {size}\n"


def install_510_sh(variant, day, subdir, zip_name, zip_sha, apk_sha):
    model = ota.MODELS[variant]
    _, folder = ksu_release.layout(variant, day, subdir)
    base = f"{ota.BASE}/{folder}"
    return f"""#!/usr/bin/env bash
# One-step FloppyKernel 5.10 + KernelSU Next v3.5.0 (UAPI 7) installer for {model} ({day}).
# Flashes matched 5.10 kernel + modules via adb sideload, then installs the official
# v3.5.0-spoofed Manager APK as a normal user app (/data/app) after Android boots.
set -euo pipefail

MODEL="{model}"
BASE_URL="{base}"
ZIP_NAME="{zip_name}"
ZIP_SHA="{zip_sha}"
APK_NAME="{ksu_release.MANAGER_APK}"
APK_SHA="{apk_sha}"
APK_PKG="{ksu_release.MANAGER_APK_PACKAGE}"

skip_sideload=0
for arg in "$@"; do
    case "$arg" in
        --skip-sideload) skip_sideload=1 ;;
        -h|--help)
            echo "Usage: bash $0 [--skip-sideload]"
            echo "Downloads missing verified files from $BASE_URL, sideloads $ZIP_NAME"
            echo "in recovery, waits for Android boot, and installs $APK_NAME as a user app."
            exit 0
            ;;
        *) echo "Unknown option: $arg" >&2; exit 2 ;;
    esac
done

command -v adb >/dev/null || {{ echo "Missing adb (install Android Platform Tools)." >&2; exit 1; }}
if command -v sha256sum >/dev/null; then
    hash_file() {{ sha256sum "$1" | awk '{{print $1}}'; }}
elif command -v shasum >/dev/null; then
    hash_file() {{ shasum -a 256 "$1" | awk '{{print $1}}'; }}
else
    echo "Missing sha256sum or shasum." >&2; exit 1
fi

fetch_and_verify() {{
    local name="$1" expected="$2"
    if [[ ! -f "$name" ]]; then
        command -v curl >/dev/null || {{ echo "Missing curl to download $name" >&2; exit 1; }}
        echo "Downloading $name..."
        curl -fSL -o "$name.part" "$BASE_URL/$name"
        mv "$name.part" "$name"
    fi
    local actual
    actual="$(hash_file "$name")"
    if [[ "$actual" != "$expected" ]]; then
        echo "SHA-256 mismatch for $name!" >&2
        echo "  expected: $expected" >&2
        echo "  actual:   $actual" >&2
        exit 1
    fi
    echo "Verified $name ($actual)"
}}

if [[ $skip_sideload -eq 0 ]]; then
    fetch_and_verify "$ZIP_NAME" "$ZIP_SHA"
fi
fetch_and_verify "$APK_NAME" "$APK_SHA"

if [[ $skip_sideload -eq 0 ]]; then
    echo ""
    echo "Put your $MODEL into Recovery -> Apply update -> Apply from ADB (or UltraFox ADB Sideload)."
    echo "Waiting for a device in sideload mode..."
    while ! adb devices | awk 'NR>1 && $2=="sideload" {{found=1}} END {{exit !found}}'; do
        sleep 2
    done
    echo "Sideloading $ZIP_NAME..."
    adb sideload "$ZIP_NAME"
    echo ""
    echo "Check recovery on your phone: stop if there was any E300x or signature error."
    echo "Otherwise select 'Reboot system now' and unlock Android once it boots."
fi

echo "Waiting for Android (USB debugging enabled and authorized)..."
adb wait-for-device
while [[ "$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\\r')" != "1" ]]; do
    sleep 2
done

echo "Installing official KernelSU Next v3.5.0-spoofed Manager as a user app..."
adb install -r "$APK_NAME"
apk_path="$(adb shell pm path "$APK_PKG" | tr -d '\\r' | head -n 1)"
if [[ "$apk_path" != package:/data/app/* ]]; then
    echo "Warning: unexpected install path: $apk_path" >&2
    exit 1
fi
enforce="$(adb shell getenforce | tr -d '\\r')"
echo ""
echo "Done!"
echo "  Kernel      : $(adb shell uname -r | tr -d '\\r')"
echo "  Manager APK : $apk_path (user app)"
echo "  SELinux     : $enforce"
echo "Open KernelSU-Next on your phone to finish setup."
"""


def install_510_ps1(variant, day, subdir, zip_name, zip_sha, apk_sha):
    model = ota.MODELS[variant]
    _, folder = ksu_release.layout(variant, day, subdir)
    base = f"{ota.BASE}/{folder}"
    return f"""# One-step FloppyKernel 5.10 + KernelSU Next v3.5.0 (UAPI 7) installer for {model} ({day}).
# Flashes matched 5.10 kernel + modules via adb sideload, then installs the official
# v3.5.0-spoofed Manager APK as a normal user app (/data/app) after Android boots.
param([switch]$SkipSideload)
$ErrorActionPreference = "Stop"

$Model   = "{model}"
$BaseUrl = "{base}"
$ZipName = "{zip_name}"
$ZipSha  = "{zip_sha}"
$ApkName = "{ksu_release.MANAGER_APK}"
$ApkSha  = "{apk_sha}"
$ApkPkg  = "{ksu_release.MANAGER_APK_PACKAGE}"

if (-not (Get-Command adb -ErrorAction SilentlyContinue)) {{
    throw "Missing adb (install Android Platform Tools and add it to PATH)."
}}

function Get-VerifiedFile($Name, $Expected) {{
    if (-not (Test-Path $Name)) {{
        Write-Host "Downloading $Name..."
        Invoke-WebRequest -Uri "$BaseUrl/$Name" -OutFile "$Name.part"
        Move-Item -Force "$Name.part" $Name
    }}
    $Actual = (Get-FileHash -Algorithm SHA256 $Name).Hash.ToLowerInvariant()
    if ($Actual -ne $Expected) {{
        throw "SHA-256 mismatch for $Name! Expected $Expected, got $Actual"
    }}
    Write-Host "Verified $Name ($Actual)"
}}

if (-not $SkipSideload) {{
    Get-VerifiedFile $ZipName $ZipSha
}}
Get-VerifiedFile $ApkName $ApkSha

if (-not $SkipSideload) {{
    Write-Host ""
    Write-Host "Put your $Model into Recovery -> Apply update -> Apply from ADB (or UltraFox ADB Sideload)."
    Write-Host "Waiting for a device in sideload mode..."
    while ($true) {{
        $lines = & adb devices
        if ($lines | Where-Object {{ $_ -match "\\ssideload$" }}) {{ break }}
        Start-Sleep -Seconds 2
    }}
    Write-Host "Sideloading $ZipName..."
    & adb sideload $ZipName
    if ($LASTEXITCODE -ne 0) {{ throw "adb sideload failed with exit code $LASTEXITCODE" }}
    Write-Host ""
    Write-Host "Check recovery on your phone: stop if there was any E300x or signature error."
    Write-Host "Otherwise select 'Reboot system now' and unlock Android once it boots."
}}

Write-Host "Waiting for Android (USB debugging enabled and authorized)..."
& adb wait-for-device
while (((& adb shell getprop sys.boot_completed) -join "").Trim() -ne "1") {{
    Start-Sleep -Seconds 2
}}

Write-Host "Installing official KernelSU Next v3.5.0-spoofed Manager as a user app..."
& adb install -r $ApkName
if ($LASTEXITCODE -ne 0) {{ throw "adb install failed with exit code $LASTEXITCODE" }}
$ApkPath = ((& adb shell pm path $ApkPkg) -join "").Trim()
if (-not $ApkPath.StartsWith("package:/data/app/")) {{
    throw "Unexpected install path: $ApkPath"
}}
$Enforce = ((& adb shell getenforce) -join "").Trim()
$Uname = ((& adb shell uname -r) -join "").Trim()
Write-Host ""
Write-Host "Done!"
Write-Host "  Kernel      : $Uname"
Write-Host "  Manager APK : $ApkPath (user app)"
Write-Host "  SELinux     : $Enforce"
Write-Host "Open KernelSU-Next on your phone to finish setup."
"""


def readme_510(variant, day, zip_name, restore_name):
    model = ota.MODELS[variant]
    ap, cp = ksu_release.FIRMWARE[variant]
    date = f"{day[:4]}-{day[4:6]}-{day[6:]}"
    return f"""OPTIONAL FloppyKernel 5.10 + KernelSU Next v3.5.0 (UAPI 7) for {model} only
Unofficial Evolution X 12.5, Android 17, privately signed release {date}
Experimental. Not tested on a phone.

This replaces dtbo, vendor_boot, boot and vendor_dlkm with FloppyKernel 5.10.276
built with official non-legacy KernelSU Next v3.5.0 (build 33808, UAPI 7, kprobes
and syscall hooks) plus all 292 matching signed modules. Works from Evolution X
Recovery or UltraFox/TWRP. Accepts either the unmodified {day} 5.4 ROM or the
{day} 5.10 alpha. Restore Linux 5.4 with {restore_name} before any OTA update.

Check Download Mode, unlocked bootloader, AP/BL {ap} and CP {cp}.
Remove other root methods. Verify SHA256SUMS and keep an off-device backup.

One-step install (flashes 5.10 + KernelSU Next + installs official spoofed Manager as user app):
Linux / macOS   bash {INSTALL_510_SH}
Windows         .\\{INSTALL_510_PS1}

Manual recovery sideload (Apply update > Apply from ADB):
Install   adb sideload {zip_name}
Restore   adb sideload {restore_name}

After reboot, install the bundled official KernelSU Next v3.5.0-spoofed Manager
({ksu_release.MANAGER_APK}) as a normal user app via adb install -r (or let the
one-step script install it automatically). Check SELinux Enforcing.

Modules that change system files need a metamodule such as meta-overlayfs.
Install it in the Manager and reboot before {ksu_release.DEBLOAT}.

Guide and rollback   {ota.BASE}/{variant}#kernelsu
"""


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("variant", choices=MODELS)
    cli.add_argument("--alpha", type=Path, required=True, help="Published 20270104 5.10 alpha ZIP")
    cli.add_argument("--kernel-build", type=Path, required=True, help="Output of build-ksu.sh (build dir)")
    cli.add_argument("--stable", type=Path, required=True, help="Published 20270104 signed ROM ZIP")
    cli.add_argument("--keys", type=Path, required=True, help="Private signing key directory")
    cli.add_argument("--product", type=Path, required=True, help="Android target/product/p3s directory")
    cli.add_argument("--tools", type=Path, required=True, help="Android host/linux-x86/bin")
    cli.add_argument("--manager-apk", type=Path, required=True, help="Official v3.5.0-spoofed Manager APK")
    cli.add_argument("--debloat", type=Path, required=True, help="Built debloat-module.zip")
    cli.add_argument("--output", type=Path, required=True, help="Fresh output directory")
    cli.add_argument("--subdir", default="kernelsu-next-510-r1")
    args = cli.parse_args()
    os.umask(0o077)

    v = args.variant
    model, _ = MODELS[v]
    signed_rec = json.loads((ROOT / "ota/signed.json").read_text())[v]
    rom_name = signed_rec["ota"]["filename"]
    day = rom_name.split("-")[2]
    require(args.stable.name == rom_name and digest(args.stable) == signed_rec["ota"]["sha256"],
            "Unexpected signed ROM ZIP")
    alpha_name = f"Alpha-FloppyKernel-5.10-{model}-for-{day}.zip"
    require(args.alpha.name == alpha_name and digest(args.alpha) == signed_rec["files"][alpha_name],
            "Unexpected 5.10 alpha ZIP")
    ksu_release.verify_manager_apk(args.manager_apk)
    prefix = args.keys.resolve(strict=True) / "releasekey"
    args.cert, args.key = prefix.with_suffix(".x509.pem"), prefix.with_suffix(".pk8")
    args.tools = args.tools.resolve(strict=True)
    subprocess.run([args.tools / "check_ota_package_signature", args.cert, args.stable], check=True)
    subprocess.run([args.tools / "check_ota_package_signature", args.cert, args.alpha], check=True)

    require(not args.output.exists() and not args.output.is_symlink(), "Choose a fresh output directory")
    args.output.mkdir(parents=True)
    args.output = args.output.resolve()

    alpha_parts, _, _ = load(args.alpha)
    new, new_files, _ = load(args.alpha)
    repack_ksu(args, new, new_files)
    require(expand(new_files[DLKM[0]], new_files[DLKM[1]]) == new["vendor_dlkm"], "Bad block map")
    old, old_files, binary = load(args.stable)

    allowed = {name: [old[name], alpha_parts[name], new[name]] for name in RAW}
    zip_name = f"{model}-{day}-Floppy510-KernelSU-Next.zip"
    restore_name = f"{model}-{day}-Floppy510-restore-54.zip"
    packages = {
        "kernel": (zip_name, new, new_files),
        "restore": (restore_name, old, old_files),
    }
    built = {}
    for kind, (name, target, files) in packages.items():
        script, ops = updater_script(v, kind, target, allowed, day)
        built[kind] = args.output / name
        build(built[kind], args.output, script, ops, target, files, binary, args)

    other_model = "SM-G998N" if v == "p3s" else "SM-G998B"
    foreign = {**old, "boot": bytes(len(old["boot"]))}
    simulate(args, built["kernel"], v, old, new, label="5.10 KSU over 5.4 release")
    simulate(args, built["kernel"], v, alpha_parts, new, label="5.10 KSU over 5.10 alpha")
    simulate(args, built["kernel"], v, new, new, label="5.10 KSU again")
    simulate(args, built["kernel"], v, old, old, label="wrong model", phone=other_model, error="Model mismatch")
    simulate(args, built["kernel"], v, old, old, label="wrong bootloader", bootloader="unexpected",
             error="Firmware mismatch")
    simulate(args, built["kernel"], v, foreign, foreign, label="foreign BOOT", error="boot differs")
    simulate(args, built["restore"], v, new, old, label="restore 5.4 from 5.10 KSU")
    simulate(args, built["restore"], v, {**new, "boot": foreign["boot"]}, old, label="restore half-written")
    unrelated = {**foreign, "vendor_boot": bytes(len(old["vendor_boot"]))}
    simulate(args, built["restore"], v, unrelated, unrelated, label="restore on unrelated ROM",
             error="Flash the full ROM")

    # Stage public folder directly under output/stage/signed/...
    _, folder = ksu_release.layout(v, day, args.subdir)
    stage_dir = args.output / "stage" / folder
    stage_dir.mkdir(parents=True)
    shutil.copyfile(built["kernel"], stage_dir / zip_name)
    shutil.copyfile(built["restore"], stage_dir / restore_name)
    shutil.copyfile(args.manager_apk, stage_dir / ksu_release.MANAGER_APK)
    shutil.copyfile(args.debloat, stage_dir / ksu_release.DEBLOAT)

    zip_sha = digest(stage_dir / zip_name)
    apk_sha = digest(stage_dir / ksu_release.MANAGER_APK)
    (stage_dir / "README.txt").write_text(readme_510(v, day, zip_name, restore_name))
    sh_path = stage_dir / INSTALL_510_SH
    sh_path.write_text(install_510_sh(v, day, args.subdir, zip_name, zip_sha, apk_sha))
    sh_path.chmod(0o755)
    (stage_dir / INSTALL_510_PS1).write_text(install_510_ps1(v, day, args.subdir, zip_name, zip_sha, apk_sha))

    order = ["README.txt", INSTALL_510_SH, INSTALL_510_PS1, ksu_release.DEBLOAT,
             ksu_release.MANAGER_APK, restore_name, zip_name]
    file_hashes = {name: digest(stage_dir / name) for name in order}
    sums = "".join(f"{h}  {name}\n" for name, h in file_hashes.items())
    (stage_dir / "SHA256SUMS").write_text(sums)
    file_hashes["SHA256SUMS"] = digest(stage_dir / "SHA256SUMS")

    record = {"rom": signed_rec["ota"]["sha256"], "folder": folder, "files": file_hashes}
    (args.output / "record.json").write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
