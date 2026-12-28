#!/usr/bin/env python3
"""Apply every p3s recovery overlay to a fresh copy of the pinned base DTB."""
import argparse
import ctypes as ct
import ctypes.util
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import ultrafox as fox


def entries(table):
    magic, total, _, stride, count, offset, _, _ = struct.unpack_from(">8I", table)
    fox.require(magic == 0xD7B7AB1E and total == len(table), "Unexpected DT table")
    for i in range(count):
        size, start = struct.unpack_from(">II", table, offset + i * stride)
        yield table[start:start + size]


def apply_all(lib, base, variant, table):
    compatible = b"SAMSUNG,P3S_" + fox.REGIONS[variant]
    revisions = []
    for blob in entries(table):
        overlay = ct.create_string_buffer(blob)
        result = ct.create_string_buffer(4 * 1024 * 1024)
        for data in (base, overlay):
            fox.require(lib.fdt_check_header(data) == 0, "Invalid device tree header")

        def prop(name):
            size = ct.c_int()
            value = lib.fdt_getprop(overlay, 0, name, ct.byref(size))
            fox.require(value and size.value > 0, f"Missing {name!r}")
            return ct.string_at(value, size.value)

        fox.require(prop(b"compatible").split(b"\0")[0] == compatible, "Mixed board families")
        first = int.from_bytes(prop(b"dtbo-hw_rev"), "big")
        last = int.from_bytes(prop(b"dtbo-hw_rev_end"), "big")
        revisions.extend(range(first, last + 1))
        fox.require(lib.fdt_open_into(base, result, len(result)) == 0, "Cannot expand base DTB")
        code = lib.fdt_overlay_apply(result, overlay)
        fox.require(code == 0, f"{variant} revisions {first}-{last} failed with libfdt error {code}")
    fox.require(revisions == list(range(2, 33)), f"Gaps or overlaps in {variant} board revisions")
    print(f"{variant} revisions 2–32 applied without gaps or overlaps.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("workspace", type=Path)
    p.add_argument("--libfdt", default=ctypes.util.find_library("fdt"))
    p.add_argument("--korean-dtbo", type=Path)
    args = p.parse_args()
    if not args.libfdt:
        p.error("Install libfdt or pass --libfdt /path/to/libfdt.so")
    lib = ct.CDLL(args.libfdt)
    lib.fdt_getprop.restype = ct.c_void_p
    dev = args.workspace / "work/fox_12.1/device/samsung/exynos2100/p3s/prebuilt"
    dtb = (dev / "dtb").read_bytes()
    fox.require(fox.digest(dtb) == fox.DTB, "Unrecognized recovery base DTB")
    [tree] = entries(dtb)
    base = ct.create_string_buffer(tree)
    mixed = (dev / "dtbo.img").read_bytes()
    for variant in fox.MODELS:
        apply_all(lib, base, variant, fox.regional_dtbo(mixed, variant))
    if args.korean_dtbo:
        korean = args.korean_dtbo.read_bytes()
        fox.require(fox.digest(korean) == fox.KOREAN_AP, "Unexpected Korean AP")
        apply_all(lib, base, "p3sks", korean)
        print("The SM-G998N stock table applies to the recovery base as well.")


if __name__ == "__main__":
    main()
