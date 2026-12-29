#!/usr/bin/env python3
"""Check the modules in a locally built p3s BLOCK OTA without loading any drivers."""

import argparse
from collections import Counter
from pathlib import Path
import re
import struct
import subprocess
import tempfile
from zipfile import ZipFile
import zlib

if __package__:
    from .check_boot import PAGE, boot_parts, ramdisk_files
else:
    from check_boot import PAGE, boot_parts, ramdisk_files


def kernel_release(image):
    match = re.search(rb"Linux version ([\w.+-]+) ", image)
    if not match:
        raise ValueError("Missing kernel release")
    return match[1].decode()


def kernel_config(image):
    """Inspect the p3s embedded kernel configuration without running the image."""
    start = image.index(b"IKCFG_ST") + 8
    raw = zlib.decompressobj(wbits=31)
    text = raw.decompress(image[start:], 1024 * 1024)
    if not raw.eof or not raw.unused_data.startswith(b"IKCFG_ED"):
        raise ValueError("Invalid or oversized embedded kernel configuration")
    return {line for line in text.splitlines() if line.startswith(b"CONFIG_")}


def check_public_boot(kernel, ramdisk):
    settings = kernel_config(kernel)
    if (not {b"CONFIG_MODVERSIONS=y", b"CONFIG_SECURITY_SELINUX=y"} <= settings
            or any(line.startswith(b"CONFIG_KSU") for line in settings)):
        raise ValueError("Unexpected public kernel configuration")
    for name, _ in ramdisk_files(ramdisk):
        if name in (".backup/.magisk", "overlay.d/sbin/magisk.xz"):
            raise ValueError("Patched BOOT cannot enter the normal OTA channel")


def module_versions(data):
    """Read arm64 ELF .modinfo and the 5.4 kernel's struct modversion_info array."""
    if (len(data) < 64 or data[:6] != b"\x7fELF\x02\x01"
            or struct.unpack_from("<H", data, 18)[0] != 183):
        raise ValueError("Expected an arm64 module")
    table, = struct.unpack_from("<Q", data, 40)
    size, count, strings = struct.unpack_from("<HHH", data, 58)
    if size != 64 or strings >= count or table + count * size > len(data):
        raise ValueError("Invalid ELF section table")

    def section(index):
        at = table + size * index
        start, length = struct.unpack_from("<QQ", data, at + 24)
        if start + length > len(data):
            raise ValueError("Truncated ELF section")
        return data[start:start + length]

    names = section(strings)
    info = versions = b""
    for index in range(count):
        offset, = struct.unpack_from("<I", data, table + size * index)
        name = names[offset:].partition(b"\0")[0]
        if name == b".modinfo":
            info = section(index)
        elif name == b"__versions":
            versions = section(index)
    magic = re.search(rb"(?:^|\x00)vermagic=([^\x00]+)\x00", info)
    if not magic or not versions or len(versions) % 64:
        raise ValueError("Missing vermagic or symbol versions")
    symbols = {name.rstrip(b"\0").decode(): crc for crc, name in struct.iter_unpack("<Q56s", versions)}
    if "module_layout" not in symbols:
        raise ValueError("Missing module_layout version")
    return magic[1].decode().strip(), symbols


def ramdisk_modules(image, recovery):
    if recovery:
        if image[:8] != b"ANDROID!" or struct.unpack_from("<II", image, 36) != (PAGE, 2):
            raise ValueError("Expected p3s recovery v2")
        size, _, length = struct.unpack_from("<3I", image, 8)
        start = PAGE + ((size + PAGE - 1) // PAGE) * PAGE
    else:
        if image[:8] != b"VNDRBOOT" or struct.unpack_from("<II", image, 8) != (3, PAGE):
            raise ValueError("Expected p3s vendor_boot v3")
        length, = struct.unpack_from("<I", image, 24)
        start = PAGE
    files = {}
    for path, data in ramdisk_files(image[start:start + length], limit=256 * 1024 * 1024):
        if not path.endswith(".ko") and not path.endswith(("/modules.dep", "/modules.load")):
            continue
        name = Path(path).name
        if name in files:
            raise ValueError(f"Duplicate ramdisk module entry: {name}")
        files[name] = data
    return files


def dlkm_modules(archive, fsck):
    # Only accept the contiguous, uncompressed full BLOCK format the build emits.
    version, count, stash, slots, *commands = archive.read("vendor_dlkm.transfer.list").decode().splitlines()
    if ((version, stash, slots) != ("4", "0", "0") or archive.getinfo("vendor_dlkm.patch.dat").file_size
            or not 0 < int(count) <= 65536 or archive.getinfo("vendor_dlkm.new.dat").file_size != int(count) * PAGE):
        raise ValueError("Expected a full vendor_dlkm image")
    position = 0
    for command in commands:
        match = re.fullmatch(r"new 2,(\d+),(\d+)", command)
        if not match or int(match[1]) != position or int(match[2]) <= position:
            raise ValueError("Review changed vendor_dlkm block layout")
        position = int(match[2])
    if position != int(count):
        raise ValueError("Incomplete vendor_dlkm")
    with tempfile.TemporaryDirectory(prefix="p3s-dlkm-") as tmp:
        image = Path(tmp) / "vendor_dlkm.img"
        root = Path(tmp) / "unpacked"
        image.write_bytes(archive.read("vendor_dlkm.new.dat"))
        subprocess.run([fsck, "--no-preserve", f"--extract={root}", image], check=True)
        modules = root / "lib/modules"
        if modules.resolve() != root.resolve() / "lib/modules":
            raise ValueError("Unexpected module directory")
        return {p.name: p.read_bytes() for p in modules.iterdir()
                if (p.suffix == ".ko" or p.name in ("modules.dep", "modules.load"))
                and not p.is_symlink() and p.is_file()}


def audit(files, release, exports, *, allow_unindexed=False):
    index = files["modules.dep"].decode().splitlines()
    wanted = {Path(line.split(":", 1)[0]).name for line in index}
    depends = {Path(name).name for line in index for name in line.partition(":")[2].split()}
    load = {name.removesuffix(".ko") + ".ko" for name in files["modules.load"].decode().split()}
    actual = {name for name in files if name.endswith(".ko")}
    if (not wanted or not load or len(wanted) != len(index) or any(":" not in line for line in index)
            or (load | depends) - wanted or wanted - actual):
        raise ValueError("Missing, duplicated or unindexed load dependency")
    extra = actual - wanted
    if extra and not allow_unindexed:
        raise ValueError(f"{len(extra)} unindexed modules, including {min(extra)}. Rebuild clean staging")
    versions = Counter()
    for name in sorted(wanted):
        magic, symbols = module_versions(files[name])
        if magic != f"{release} SMP preempt mod_unload modversions aarch64":
            raise ValueError(f"{name} has unexpected vermagic: {magic}")
        for symbol, crc in symbols.items():
            if exports.get(symbol) != crc:
                raise ValueError(f"{name} references missing or incompatible {symbol}")
        versions.update(symbols.keys())
    return len(wanted), sum(versions.values()), len(versions), len(extra)


def verify(path, symvers, fsck, *, candidate=None, historical=False):
    exports = {name: int(crc, 16) for crc, name, *_ in
               (line.split() for line in symvers.read_text().splitlines())}
    with ZipFile(path) as archive:
        kernel, ramdisk = boot_parts(archive.read("boot.img"))
        check_public_boot(kernel, ramdisk)
        release = kernel_release(kernel)
        if candidate is not None and kernel_release(candidate) != release:
            raise ValueError("Candidate kernel release does not match the ROM")
        for partition in ("vendor_boot", "recovery", "vendor_dlkm"):
            files = (dlkm_modules(archive, fsck) if partition == "vendor_dlkm"
                     else ramdisk_modules(archive.read(partition + ".img"), partition == "recovery"))
            count, checks, symbols, extras = audit(files, release, exports, allow_unindexed=historical)
            print(f"{partition}: {count} indexed modules, {checks} version checks, "
                  f"{symbols} symbols, {extras} unindexed files", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("rom", type=Path)
    cli.add_argument("symvers", type=Path)
    cli.add_argument("fsck", type=Path, help="Android host fsck.erofs")
    args = cli.parse_args()
    verify(args.rom, args.symvers, args.fsck)
