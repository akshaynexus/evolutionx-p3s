#!/usr/bin/env python3
"""Check published p3s boot images offline. Never patch, flash or contact a device."""

import argparse
import gzip
import hashlib
import io
from pathlib import Path
import struct
import tarfile
import zlib

# Kept in this file so users can download the checker without cloning the repo.
# tests/test_boot.py compares the pins against the published release records.
PINS = {
    "p3s": "7a60004feeb9f0be5d956bbd4973c3235fa95df9372236cbaa14bb71469dd2e0",
    "p3sks": "35b4cdf43dc021ddfc3f3e36392421d753e431f962502a4c5062148a84e4a81c",
}
# The current privately signed release.
SIGNED_DAY = "20270103"
SIGNED_PINS = {
    "p3s": "5cb278042c2b6c680c5309e9352dcdc5e2812234abf4eae94fe18192ca4d601e",
    "p3sks": "96c040650408c02cfd88f5e39f3311e58125b50f4d4daf517ccf6aa3d6e86d3b",
}
BOOT_SIZE = 64 * 1024 * 1024
PAGE = 4096


def read_image(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != BOOT_SIZE:
        raise ValueError(f"{path} must be a regular, full 64 MiB boot image")
    with path.open("rb") as source:
        data = source.read(BOOT_SIZE + 1)
    if len(data) != BOOT_SIZE:
        raise ValueError("Unexpected boot partition length")
    return data


def ramdisk_files(compressed, limit=16 * 1024 * 1024):
    """Read a bounded gzip/newc ramdisk in memory. Never extract paths to disk."""
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Oversized ramdisk")
    pos = 0
    while raw[pos:pos + 6] in (b"070701", b"070702"):
        length = int(raw[pos + 54:pos + 62], 16)
        namesize = int(raw[pos + 94:pos + 102], 16)
        name_end = pos + 110 + namesize
        start = (name_end + 3) & ~3
        end = start + length
        if not 1 < namesize <= 4096 or length < 0 or end > len(raw) or raw[name_end - 1]:
            raise ValueError("Invalid ramdisk entry")
        name = raw[pos + 110:name_end - 1].decode().removeprefix("./")
        pos = (end + 3) & ~3
        if name == "TRAILER!!!":
            if any(raw[pos:]):
                raise ValueError("Unexpected data after ramdisk")
            return
        yield name, raw[start:end]
    raise ValueError("Incomplete newc ramdisk")


def boot_parts(image):
    if len(image) < PAGE or image[:8] != b"ANDROID!" or struct.unpack_from("<I", image, 40)[0] != 3:
        raise ValueError("Expected a raw Android boot image with header version 3")
    kernel, ramdisk, _, header = struct.unpack_from("<4I", image, 8)
    start = PAGE + ((kernel + PAGE - 1) // PAGE) * PAGE
    if header != 1580 or not kernel or not ramdisk or start + ramdisk > len(image):
        raise ValueError("Invalid boot header, kernel or ramdisk size")
    return image[PAGE:PAGE + kernel], image[start:start + ramdisk]


def check(variant, original, patched=None):
    """Return the release date of a recognised original."""
    digest = hashlib.sha256(original).hexdigest()
    day = next((day for day, pins in (("20261229", PINS), (SIGNED_DAY, SIGNED_PINS))
                if pins[variant] == digest), None)
    if not day:
        raise ValueError(f"Wrong original for {variant}. Check model, release and SHA-256")
    kernel, ramdisk = boot_parts(original)
    if not dict(ramdisk_files(ramdisk)).get("init"):
        raise ValueError("Missing boot ramdisk init")
    if patched is None:
        return day
    new_kernel, new_ramdisk = boot_parts(patched)
    if new_kernel != kernel or patched[16:PAGE] != original[16:PAGE]:
        raise ValueError("Unexpected kernel or boot parameters. Stop and recheck the source image")
    files = dict(ramdisk_files(new_ramdisk))
    config = files.get(".backup/.magisk", b"").splitlines()
    if (new_ramdisk == ramdisk or not files.get("init") or not files.get("overlay.d/sbin/magisk.xz")
            or b"RECOVERYMODE=false" not in config or b"VENDORBOOT=true" in config):
        raise ValueError("Missing or unexpected Magisk boot ramdisk. Check image and Recovery Mode")
    return day


def make_tar(path, image):
    """Produce an uncompressed Odin AP archive with one ordinary root-level member."""
    with path.open("x+b") as dest:
        with tarfile.open(fileobj=dest, mode="w", format=tarfile.USTAR_FORMAT) as archive:
            info = tarfile.TarInfo("boot.img")
            info.size = len(image)
            archive.addfile(info, io.BytesIO(image))
        dest.seek(0)
        with tarfile.open(fileobj=dest, mode="r:") as archive:
            if archive.getnames() != ["boot.img"] or archive.extractfile("boot.img").read() != image:
                raise ValueError("Archive verification failed. Do not flash this file")
        dest.seek(0)
        digest = hashlib.sha256()
        for block in iter(lambda: dest.read(1024 * 1024), b""):
            digest.update(block)
    print(f"{digest.hexdigest()}  {path} (one boot.img)")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("variant", choices=PINS)
    cli.add_argument("original", type=Path, help="Unmodified boot.img from this release")
    cli.add_argument("--patched", type=Path, help="Magisk v31.1 output from this same phone")
    cli.add_argument("--odin", action="store_true", help="Create a new single-image TAR here")
    args = cli.parse_args()
    try:
        original = read_image(args.original)
        patched = read_image(args.patched) if args.patched else None
        day = check(args.variant, original, patched)
        kind = "magisk" if args.patched else "original"
        image = patched if args.patched else original
        print(f"{hashlib.sha256(image).hexdigest()}  {args.patched or args.original}")
        print(f"{args.variant} {day} {kind} structure checked. This cannot prove authenticity or bootability.")
        if args.odin:
            make_tar(Path(f"{args.variant}-{day}-{kind}-boot.tar"), image)
    except (OSError, EOFError, ValueError, tarfile.TarError, zlib.error) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
