#!/usr/bin/env python3
"""Publish the reviewed optional December 29 BOOT files separately from OTA releases."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts import check_boot, ota

CATALOG = ROOT / "ota/kernelsu.json"
FIRMWARE = {"p3s": ("G998BXXSJHZC2", "G998BXXSJHZA6"), "p3sks": ("G998NKSSCHZA9", "G998NKOSCHZA5")}


def layout(variant):
    tag = f"v12.5-20261229-{variant}"
    return tag, f"{variant}/{tag}/kernelsu-next"


def filenames(variant):
    """Put the actual model in each public filename, including the rollback."""
    model = ota.MODELS[variant]
    stem = f"{model}-20261229-"
    local = f"{variant}-20261229-"
    return {
        stem + "restore-boot.zip": local + "restore.zip",
        stem + "restore-boot.tar": local + "restore-boot.tar",
        stem + "KernelSU-Next.zip": local + "kernelsu-next.zip",
        stem + "KernelSU-Next-boot.tar": local + "kernelsu-next-boot.tar",
        stem + "KernelSU-Next-boot.img": "boot.img",
    }


def readme(variant):
    model = ota.MODELS[variant]
    label = "SM-G998B and SM-G998B/DS" if variant == "p3s" else "SM-G998N (Korea, alpha)"
    ap, cp = FIRMWARE[variant]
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


def rom_hash(variant):
    tag, _ = layout(variant)
    pins = (ROOT / "ota/checksums" / (tag + ".sha256")).read_text().splitlines()
    rom_sha, rom = pins[0].split()
    if rom != f"EvolutionX-17.0-20261229-{variant}-12.5-Unofficial.zip":
        raise ValueError("Unexpected ROM")
    return rom_sha


def describe(variant, source):
    _, folder = layout(variant)
    rom_sha = rom_hash(variant)
    original = source / "original-boot.img"
    if original.is_symlink() or not original.is_file() or ota.file_hash(original) != check_boot.PINS[variant]:
        raise ValueError("Unexpected original BOOT")
    files = {"README.txt": hashlib.sha256(readme(variant).encode()).hexdigest()}
    for public, local in filenames(variant).items():
        path = source / local
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Unexpected file: {local}")
        files[public] = ota.file_hash(path)
    sums = "".join(f"{digest}  {name}\n" for name, digest in files.items())
    files["SHA256SUMS"] = hashlib.sha256(sums.encode()).hexdigest()
    return {"rom": rom_sha, "folder": folder, "files": files}, sums


def staged_files(root, variant):
    """Read back exactly the approved public files, never an entire build directory."""
    record = json.loads(CATALOG.read_bytes())[variant]
    _, folder = layout(variant)
    stage = root / folder
    names = {"README.txt", "SHA256SUMS", *filenames(variant)}
    if (record["rom"] != rom_hash(variant) or record["folder"] != folder or set(record["files"]) != names
            or stage.resolve() != root.resolve() / folder or {f.name for f in stage.iterdir()} != names):
        raise ValueError("Unexpected KernelSU release directory")
    files = {}
    for name, digest in record["files"].items():
        file = stage / name
        if file.is_symlink() or not file.is_file() or ota.file_hash(file) != digest:
            raise ValueError(f"KernelSU release differs from reviewed files: {name}")
        files[file] = digest
    return files


def stage(root, variant, source):
    record, sums = describe(variant, source)
    if record != json.loads(CATALOG.read_bytes())[variant]:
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
        (temp / "README.txt").write_text(readme(variant))
        for public, local in filenames(variant).items():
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
    args = cli.parse_args()
    v = args.variant
    _, folder = layout(v)
    if bool(args.source) != (args.action in ("review", "stage")):
        cli.error("Supply --source only for review and stage")
    if args.action == "review":
        print(json.dumps(describe(v, args.source)[0], indent=2))
        return
    if args.action == "stage":
        stage(args.root, v, args.source)
    files = staged_files(args.root, v)
    if args.action == "cdn":
        ota.upload_bundle(ota.r2(), folder + "/", files)
    elif args.action == "sourceforge":
        subprocess.run(["bash", ROOT / "scripts/sf-transfer.sh", args.root, folder], check=True)
    elif args.action == "headers":
        for base in (ota.BASE, "https://downloads.sourceforge.net/project/evolutionx-p3s"):
            for path in files:
                ota.check_remote(f"{base}/{folder}/{path.name}", path)
                print(f"HEAD confirmed {base}/{folder}/{path.name}", flush=True)
    print(f"{v} {args.action} complete, {len(files)} files. No OTA feed changes.")


if __name__ == "__main__":
    os.umask(0o077)
    main()
