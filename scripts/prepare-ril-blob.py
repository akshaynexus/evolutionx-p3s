#!/usr/bin/env python3
"""Rename the Samsung RIL blob so the libsec-ril wrapper can load it.

The common vendor tree ships the A55 libsec-ril.so with its SMS centre number
blanked. This restores that instruction, applies the One UI version fallback
that LineageOS uses on the same RIL (without it SIM application setup is
skipped) and renames the library to libsec-ril-impl.so.
"""

from pathlib import Path
import hashlib
import shutil
import subprocess
import sys

INPUT_SHA256 = "792622732a8bc7e1f91c08b24e1984e70b9a18915e4cdaa53815dade6d12a66b"

# (bytes in the shipped blob, replacement, expected matches)
EDITS = (
    (
        "80 0E 40 F9 E1 03 16 AA 82 0C 80 52 03 00 80 D2",
        "80 0E 40 F9 E1 03 16 AA 82 0C 80 52 E3 03 15 AA",
        1,
    ),
    ("00 E4 03 91 E1 03 1F 2A", "00 24 05 91 81 58 9D 52", 3),
)


def edit(data: bytes) -> bytes:
    for old_hex, new_hex, expected in EDITS:
        old, new = bytes.fromhex(old_hex), bytes.fromhex(new_hex)
        found = data.count(old)
        if found != expected:
            raise SystemExit(f"ERROR: expected {expected} matches for {old_hex}, found {found}")
        data = data.replace(old, new)
    return data


def rename(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    if old in text:
        path.write_text(text.replace(old, new))
    elif new not in text:
        raise SystemExit(f"ERROR: {path} no longer lists the RIL library as expected")


def main(root: Path) -> None:
    vendor = root / "vendor/samsung/universal2100-common"
    lib = vendor / "proprietary/vendor/lib64/libsec-ril.so"
    impl = lib.with_name("libsec-ril-impl.so")

    if impl.exists() and not lib.exists():
        print("SKIP (already applied): vendor RIL blob")
        return

    data = lib.read_bytes()
    if hashlib.sha256(data).hexdigest() != INPUT_SHA256:
        raise SystemExit(f"ERROR: {lib} is not the expected RIL blob")

    patchelf = root / "prebuilts/extract-tools/linux-x86/bin/patchelf-0_18"
    staged = lib.with_name("libsec-ril-impl.so.tmp")
    staged.write_bytes(edit(data))
    shutil.copymode(lib, staged)
    subprocess.run([patchelf, "--set-soname", impl.name, staged], check=True)
    staged.replace(impl)

    blueprint = vendor / "Android.bp"
    rename(blueprint, 'name: "libsec-ril",', 'name: "libsec-ril-impl",')
    rename(blueprint, "vendor/lib64/libsec-ril.so", "vendor/lib64/libsec-ril-impl.so")
    rename(vendor / "universal2100-common-vendor.mk",
           "    libsec-ril \\\n", "    libsec-ril-impl \\\n")
    lib.unlink()
    print("APPLIED: vendor RIL blob")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(f"usage: {sys.argv[0]} EVO_ROOT")
    main(Path(sys.argv[1]))
