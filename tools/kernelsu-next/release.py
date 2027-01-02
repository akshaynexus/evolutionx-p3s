#!/usr/bin/env python3
"""Publish the reviewed optional BOOT files separately from OTA releases."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts import check_boot, ota

CATALOG = ROOT / "ota/kernelsu.json"
SIGNED_CATALOG = ROOT / "ota/kernelsu-signed.json"
DECEMBER = "20261229"
# Releases from this day ship the app-removal module beside the root files.
DEBLOAT_DAY = "20270103"
DEBLOAT = "debloat-module.zip"
# Releases from this day bundle the official v3.5.0-spoofed Manager APK (user app)
# and one-step ADB install scripts beside the BOOT-only recovery ZIP.
MANAGER_DAY = "20270104"
MANAGER_APK = "KernelSU_Next_v3.5.0-spoofed_33808-release.apk"
MANAGER_APK_SHA256 = "1685207fba72e510e3a319ad855a41d9ea2322552db3ee095709c9811b7e15ca"
MANAGER_APK_CERT_SIZE = 998
MANAGER_APK_CERT_SHA256 = "79e590113c4c4c0c222978e413a5faa801666957b1212a328e46c00c69821bf7"
MANAGER_APK_PACKAGE = "buyhri.zvhewl.nqjmpc"
INSTALL_SH = "install-kernelsu.sh"
INSTALL_PS1 = "install-kernelsu.ps1"
FIRMWARE = {"p3s": ("G998BXXSJHZC2", "G998BXXSJHZA6"), "p3sks": ("G998NKSSCHZA9", "G998NKOSCHZA5")}


def verify_manager_apk(path):
    """Confirm the bundled Manager APK matches official KernelSU Next v3.5.0-spoofed."""
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Missing official Manager APK: {path.name}")
    if ota.file_hash(path) != MANAGER_APK_SHA256:
        raise ValueError(f"Manager APK SHA-256 mismatch: {path.name}")
    data = path.read_bytes()
    eocd = data.rfind(b"PK\x05\x06")
    if eocd < 0 or eocd + 22 > len(data):
        raise ValueError("Invalid APK archive")
    _, cd_off = struct.unpack_from("<II", data, eocd + 12)
    if cd_off < 32 or data[cd_off - 16:cd_off] != b"APK Sig Block 42":
        raise ValueError("Missing APK v2 signing block")
    blk_size = struct.unpack_from("<Q", data, cd_off - 24)[0]
    pos = cd_off - blk_size
    end = cd_off - 24
    certs = []
    while pos < end:
        plen = struct.unpack_from("<Q", data, pos)[0]
        pos += 8
        pid = struct.unpack_from("<I", data, pos)[0]
        if pid == 0x7109871A:
            p = pos + 4
            p += 12  # signers_len, signer_len, signed_len
            digests_len = struct.unpack_from("<I", data, p)[0]
            p += 4 + digests_len
            p += 4  # certs_len
            cert_len = struct.unpack_from("<I", data, p)[0]
            p += 4
            certs.append(data[p:p + cert_len])
        pos += plen
    if len(certs) != 1 or len(certs[0]) != MANAGER_APK_CERT_SIZE:
        raise ValueError("Unexpected Manager APK v2 certificate size")
    if hashlib.sha256(certs[0]).hexdigest() != MANAGER_APK_CERT_SHA256:
        raise ValueError("Unexpected Manager APK v2 certificate SHA-256")


def catalog(day):
    return CATALOG if day == DECEMBER else SIGNED_CATALOG


def signed_day(variant):
    return json.loads((ROOT / "ota/signed.json").read_text())[variant]["ota"]["filename"].split("-")[2]


def layout(variant, day=DECEMBER, subdir="kernelsu-next"):
    tag = f"v12.5-{day}-{variant}"
    prefix = "" if day == DECEMBER else "signed/"
    return tag, f"{prefix}{variant}/{tag}/{subdir}"


def filenames(variant, day=DECEMBER):
    """Put the actual model in each public filename, including the rollback."""
    model = ota.MODELS[variant]
    stem = f"{model}-{day}-"
    local = f"{variant}-{day}-"
    extras = {}
    if day >= DEBLOAT_DAY:
        extras[DEBLOAT] = DEBLOAT
    if day >= MANAGER_DAY:
        extras[MANAGER_APK] = MANAGER_APK
    return extras | {
        stem + "restore-boot.zip": local + "restore.zip",
        stem + "restore-boot.tar": local + "restore-boot.tar",
        stem + "KernelSU-Next.zip": local + "kernelsu-next.zip",
        stem + "KernelSU-Next-boot.tar": local + "kernelsu-next-boot.tar",
        stem + "KernelSU-Next-boot.img": "boot.img",
    }


def install_sh(variant, day, subdir, zip_sha, apk_sha):
    model = ota.MODELS[variant]
    _, folder = layout(variant, day, subdir)
    base = f"{ota.BASE}/{folder}"
    zip_name = f"{model}-{day}-KernelSU-Next.zip"
    return f"""#!/usr/bin/env bash
# One-step KernelSU Next v3.5.0-legacy (UAPI 7) installer for {model} ({day}).
# Flashes BOOT only via adb sideload, then installs the official v3.5.0-spoofed
# Manager APK as a normal user app (/data/app) after Android boots.
set -euo pipefail

MODEL="{model}"
BASE_URL="{base}"
ZIP_NAME="{zip_name}"
ZIP_SHA="{zip_sha}"
APK_NAME="{MANAGER_APK}"
APK_SHA="{apk_sha}"
APK_PKG="{MANAGER_APK_PACKAGE}"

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
echo "  Manager APK : $apk_path (user app)"
echo "  SELinux     : $enforce"
echo "Open KernelSU-Next on your phone to finish setup."
"""


def install_ps1(variant, day, subdir, zip_sha, apk_sha):
    model = ota.MODELS[variant]
    _, folder = layout(variant, day, subdir)
    base = f"{ota.BASE}/{folder}"
    zip_name = f"{model}-{day}-KernelSU-Next.zip"
    return f"""# One-step KernelSU Next v3.5.0-legacy (UAPI 7) installer for {model} ({day}).
# Flashes BOOT only via adb sideload, then installs the official v3.5.0-spoofed
# Manager APK as a normal user app (/data/app) after Android boots.
param([switch]$SkipSideload)
$ErrorActionPreference = "Stop"

$Model   = "{model}"
$BaseUrl = "{base}"
$ZipName = "{zip_name}"
$ZipSha  = "{zip_sha}"
$ApkName = "{MANAGER_APK}"
$ApkSha  = "{apk_sha}"
$ApkPkg  = "{MANAGER_APK_PACKAGE}"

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
Write-Host ""
Write-Host "Done!"
Write-Host "  Manager APK : $ApkPath (user app)"
Write-Host "  SELinux     : $Enforce"
Write-Host "Open KernelSU-Next on your phone to finish setup."
"""


def readme(variant, day=DECEMBER):
    model = ota.MODELS[variant]
    label = "SM-G998B and SM-G998B/DS" if variant == "p3s" else "SM-G998N (Korea, alpha)"
    ap, cp = FIRMWARE[variant]
    if day != DECEMBER:
        date = f"{day[:4]}-{day[4:6]}-{day[6:]}"
        manager_line = (
            f"After a successful install check SELinux Enforcing and install the bundled\n"
            f"official KernelSU Next v3.5.0-spoofed Manager ({MANAGER_APK})\n"
            f"as a user app via adb install -r, or run {INSTALL_SH} / {INSTALL_PS1} to\n"
            f"verify, sideload BOOT and install the Manager automatically. Restore before a\n"
            f"system update. Never combine with Magisk."
            if day >= MANAGER_DAY
            else "After a successful install check SELinux Enforcing and the official KernelSU\n"
                 "Next v3.4.2 Manager. Restore before a system update. Never combine with Magisk."
        )
        ksu_ver = "v3.5.0-legacy (UAPI 7, build 33808)" if day >= MANAGER_DAY else "v3.4.2-legacy"
        return f"""OPTIONAL KernelSU Next {ksu_ver} for {model} only
Unofficial Evolution X 12.5, Android 17, privately signed release {date}
Experimental. Not tested on a phone.

This changes BOOT only. Skip this folder for normal installs and updates.
Use only the unmodified {day} private-key build. Works from Evolution X
Recovery or UltraFox/TWRP (checks model, bootloader, boot, vendor_boot and
dtbo). First confirm that the ROM boots. Restore 5.4 first if you installed
the 5.10 alpha. Check Download Mode, unlocked bootloader, AP/BL {ap} and CP {cp}.
Remove other root methods. Verify SHA256SUMS and keep an off-device backup,
the original ROM, recovery and restore files. Modifying the phone may wipe
data, permanently trip Knox, break payments or prevent boot.

One-step install (flashes BOOT + installs official spoofed Manager as user app):
Linux / macOS   bash {INSTALL_SH}
Windows         .\\{INSTALL_PS1}

Manual recovery sideload (Apply update > Apply from ADB):
Install   adb sideload {model}-{day}-KernelSU-Next.zip
Restore   adb sideload {model}-{day}-restore-boot.zip

Choose only one operation. Wait for success in recovery before rebooting.
Stop on any model, firmware, partition or signature error. Do not bypass it.
{manager_line}

For advanced users, Odin AP takes one matching BOOT TAR. The raw
KernelSU boot image is for BOOT only. Direct writes skip the ZIP checks.
Never flash a raw kernel Image, change the PIT or replace vbmeta for root.

Modules that change system files need a metamodule such as meta-overlayfs.
Install it in the Manager and reboot before any other module. {DEBLOAT}
hides the system apps you list. It is not for recovery: see its README.

Guide and rollback   {ota.BASE}/{variant}#kernelsu
Kernel source        https://github.com/EvolutionXS21UE/kernel_samsung_universal2100/tree/3203d47eb2ff140d9e1ed2859c48bd86efcbba4e
Build instructions   https://github.com/akshaynexus/evolutionx-p3s/blob/main/docs/KERNELSU.md
"""
    return f"""OPTIONAL KernelSU Next for {label} only
Unofficial Evolution X 12.5, Android 17, December 29 2026
Experimental. No phone test yet. The Korean alpha has no confirmed first boot.

This changes BOOT only. Skip this folder for normal installs and updates.
Use only the unmodified matching December 29 build. First confirm that it boots.
Check Download Mode, unlocked bootloader, AP/BL {ap} and CP {cp}.
Remove other root methods. Verify SHA256SUMS and keep an off-device backup,
the original ROM, recovery and restore files. Test keys are public. Modifying
the phone may wipe data, permanently trip Knox, break payments or prevent boot.

Use matching Evolution X Recovery > Apply update > Apply from ADB.
Install   adb sideload {model}-20261229-KernelSU-Next.zip
Restore   adb sideload {model}-20261229-restore-boot.zip

Choose only one operation. Wait for success in recovery before rebooting.
Stop on any model, firmware, partition or signature error. Do not bypass it.
After a successful install check SELinux Enforcing and the official KernelSU
Next v3.4.2 Manager. Never combine with Magisk or reuse after a ROM update.

For advanced users, Odin AP takes one matching BOOT TAR. The raw
KernelSU boot image is for BOOT only. Direct writes skip the ZIP checks.
Never flash a raw kernel Image, change the PIT or replace vbmeta for root.

Guide and rollback   {ota.BASE}/{variant}#kernelsu
Regular ROM          {ota.BASE}/{variant}
Kernel source        https://github.com/EvolutionXS21UE/kernel_samsung_universal2100/tree/3203d47eb2ff140d9e1ed2859c48bd86efcbba4e
Build instructions   https://github.com/akshaynexus/evolutionx-p3s/blob/main/docs/KERNELSU.md
"""


def rom_hash(variant, day=DECEMBER):
    rom = f"EvolutionX-17.0-{day}-{variant}-12.5-Unofficial.zip"
    if day != DECEMBER:
        record = json.loads((ROOT / "ota/signed.json").read_text())[variant]
        if record["ota"]["filename"] != rom:
            raise ValueError("Unexpected ROM")
        return record["ota"]["sha256"]
    tag, _ = layout(variant)
    pins = (ROOT / "ota/checksums" / (tag + ".sha256")).read_text().splitlines()
    rom_sha, name = pins[0].split()
    if name != rom:
        raise ValueError("Unexpected ROM")
    return rom_sha


def generated_texts(variant, day, subdir, file_hashes):
    texts = {"README.txt": readme(variant, day)}
    if day >= MANAGER_DAY:
        model = ota.MODELS[variant]
        zip_sha = file_hashes[f"{model}-{day}-KernelSU-Next.zip"]
        apk_sha = file_hashes[MANAGER_APK]
        texts[INSTALL_SH] = install_sh(variant, day, subdir, zip_sha, apk_sha)
        texts[INSTALL_PS1] = install_ps1(variant, day, subdir, zip_sha, apk_sha)
    return texts


def describe(variant, source, day=DECEMBER, subdir="kernelsu-next"):
    _, folder = layout(variant, day, subdir)
    rom_sha = rom_hash(variant, day)
    original = source / "original-boot.img"
    pins = check_boot.PINS if day == DECEMBER else check_boot.SIGNED_PINS
    if original.is_symlink() or not original.is_file() or ota.file_hash(original) != pins[variant]:
        raise ValueError("Unexpected original BOOT")
    raw_hashes = {}
    for public, local in filenames(variant, day).items():
        path = source / local
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Unexpected file: {local}")
        if public == MANAGER_APK:
            verify_manager_apk(path)
        raw_hashes[public] = ota.file_hash(path)
    texts = generated_texts(variant, day, subdir, raw_hashes)
    files = {"README.txt": hashlib.sha256(texts["README.txt"].encode()).hexdigest()}
    for name, body in texts.items():
        if name != "README.txt":
            files[name] = hashlib.sha256(body.encode()).hexdigest()
    files.update(raw_hashes)
    sums = "".join(f"{digest}  {name}\n" for name, digest in files.items())
    files["SHA256SUMS"] = hashlib.sha256(sums.encode()).hexdigest()
    return {"rom": rom_sha, "folder": folder, "files": files}, sums


def staged_files(root, variant, day=DECEMBER, subdir="kernelsu-next"):
    """Read back exactly the approved public files, never an entire build directory."""
    record = json.loads(catalog(day).read_bytes())[variant]
    _, folder = layout(variant, day, subdir)
    stage = root / folder
    scripts = {INSTALL_SH, INSTALL_PS1} if day >= MANAGER_DAY else set()
    names = {"README.txt", "SHA256SUMS", *scripts, *filenames(variant, day)}
    if (record["rom"] != rom_hash(variant, day) or record["folder"] != folder or set(record["files"]) != names
            or stage.resolve() != root.resolve() / folder or {f.name for f in stage.iterdir()} != names):
        raise ValueError("Unexpected KernelSU release directory")
    files = {}
    for name, digest in record["files"].items():
        file = stage / name
        if file.is_symlink() or not file.is_file() or ota.file_hash(file) != digest:
            raise ValueError(f"KernelSU release differs from reviewed files: {name}")
        files[file] = digest
    return files


def stage(root, variant, source, day=DECEMBER, subdir="kernelsu-next"):
    record, sums = describe(variant, source, day, subdir)
    if record != json.loads(catalog(day).read_bytes())[variant]:
        raise ValueError("Review the local files and update the catalog before staging")
    dest = root / record["folder"]
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.parent.resolve() != root.resolve() / Path(record["folder"]).parent:
        raise ValueError("Invalid staging path")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        temp = Path(tmp) / dest.name
        temp.mkdir()
        for name, body in generated_texts(variant, day, subdir, record["files"]).items():
            out = temp / name
            out.write_text(body)
            if name == INSTALL_SH:
                out.chmod(0o755)
        for public, local in filenames(variant, day).items():
            shutil.copyfile(source / local, temp / public)
        (temp / "SHA256SUMS").write_text(sums)
        for name, digest in record["files"].items():
            if ota.file_hash(temp / name) != digest:
                raise ValueError("Staged file changed while copying")
        temp.rename(dest)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["review", "stage", "check", "cdn", "sourceforge", "headers"])
    cli.add_argument("variant", choices=list(ota.MODELS))
    cli.add_argument("root", type=Path, help="Staging root, separate from ROM output")
    cli.add_argument("--source", type=Path, help="Output of package.py for review or stage only")
    cli.add_argument("--signed", action="store_true", help="The privately signed release in ota/signed.json")
    cli.add_argument("--subdir", default="kernelsu-next", help="Subdirectory under the release folder")
    args = cli.parse_args()
    v = args.variant
    day = signed_day(v) if args.signed else DECEMBER
    _, folder = layout(v, day, args.subdir)
    if bool(args.source) != (args.action in ("review", "stage")):
        cli.error("Supply --source only for review and stage")
    if args.signed and args.action == "sourceforge":
        cli.error("The signed channel is served from the CDN only")
    if args.action == "review":
        print(json.dumps(describe(v, args.source, day, args.subdir)[0], indent=2))
        return
    if args.action == "stage":
        stage(args.root, v, args.source, day, args.subdir)
    files = staged_files(args.root, v, day, args.subdir)
    if args.action == "cdn":
        ota.upload_bundle(ota.r2(), folder + "/", files)
    elif args.action == "sourceforge":
        subprocess.run(["bash", ROOT / "scripts/sf-transfer.sh", args.root, folder], check=True)
    elif args.action == "headers":
        hosts = [ota.BASE] if args.signed else [ota.BASE, "https://downloads.sourceforge.net/project/evolutionx-p3s"]
        for base in hosts:
            for path in files:
                ota.check_remote(f"{base}/{folder}/{path.name}", path)
                print(f"HEAD confirmed {base}/{folder}/{path.name}", flush=True)
    print(f"{v} {day} {args.action} complete, {len(files)} files. No OTA feed changes.")


if __name__ == "__main__":
    os.umask(0o077)
    main()
