#!/usr/bin/env python3
"""Make recovery ZIPs that swap only the kernel on a matching p3s release.

The kernel package writes BOOT, vendor_boot, DTBO and vendor_dlkm from a verified
5.10 build. The restore package writes the same four from the release. Neither
touches vendor, recovery or user data: the 5.10 vendor image carries a script
that can rewrite recovery, and the release recovery is the way back.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/kernelsu-next"))
sys.path.insert(0, str(ROOT))
from package import MODELS, UPDATER, block_check, require  # noqa: E402
from scripts import ota  # noqa: E402

RAW = ("dtbo", "vendor_boot", "boot")  # write order, BOOT last
DLKM = ("vendor_dlkm.transfer.list", "vendor_dlkm.new.dat", "vendor_dlkm.patch.dat")
BLOCK = 4096


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def pinned(path, listing):
    pins = {name: value for value, name in (row.split() for row in listing.read_text().splitlines())}
    require(pins.get(path.name) == digest(path), f"{path.name} does not match {listing.name}")


def expand(transfer, data):
    """Rebuild a full image from a source-free block OTA transfer list."""
    spans, end = [], 0
    for line in transfer.decode().splitlines()[4:]:
        command, _, ranges = line.partition(" ")
        require(command in ("new", "erase", "zero"), "Expected a full image, not a patch")
        values = [int(x) for x in ranges.split(",")][1:]
        for start, stop in zip(values[::2], values[1::2]):
            end = max(end, stop)
            if command == "new":
                spans.append((start, stop))
    image, offset = bytearray(end * BLOCK), 0
    for start, stop in spans:
        size = (stop - start) * BLOCK
        image[start * BLOCK:stop * BLOCK] = data[offset:offset + size]
        offset += size
    require(offset == len(data), "Transfer list and data disagree")
    return bytes(image)


def load(path):
    with ZipFile(path) as ota:
        parts = {name: ota.read(name + ".img") for name in RAW}
        files = {name: ota.read(name) for name in DLKM}
        parts["vendor_dlkm"] = expand(files[DLKM[0]], files[DLKM[1]])
        return parts, files, ota.read(UPDATER + "update-binary")


def one_of(name, images):
    values = " || ".join(
        f'range_sha1("/dev/block/by-name/{name}", "2,0,{len(data) // BLOCK}") == '
        f'"{hashlib.sha1(data, usedforsecurity=False).hexdigest()}"' for data in images)
    return f"({values})"


def updater_script(variant, kind, target, other, day="20261229"):
    model, bootloader = MODELS[variant]
    check_model = f'getprop("ro.boot.em.model") == "{model}"'
    if variant == "p3s":
        check_model += ' || getprop("ro.boot.em.model") == "SM-G998B/DS"'
    lines = [
        'getprop("ro.product.device") == "p3s" || abort("E3004: Device mismatch");',
        f'({check_model}) || abort("E3004: Model mismatch");',
        f'getprop("ro.boot.bootloader") == "{bootloader}" || abort("E3003: Firmware mismatch");',
    ]
    known = {name: (target[name], other[name]) for name in RAW}
    if "recovery" in target:
        # The same 5.10 kernel also exists on the test-key ROM. A matching
        # kernel alone does not identify which restore package to use.
        lines.append(block_check("recovery", target["recovery"], "Signed recovery mismatch"))
    if kind == "kernel":
        # A KernelSU BOOT, another ROM date or another kernel all stop here.
        lines += [f'{one_of(name, known[name])} || abort("E3005: Needs the unmodified {day} ROM '
                  f'({name} differs)");' for name in RAW]
    else:
        # Recover from a half-written kernel package, but never onto another ROM.
        either = " || ".join(one_of(name, known[name]) for name in ("boot", "vendor_boot"))
        lines.append(f'{either} || abort("E3005: Not a {day} ROM. Flash the full ROM instead");')
    size = len(target["vendor_dlkm"])
    label = "experimental FloppyKernel 5.10" if kind == "kernel" else "release kernel 5.4"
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


def build(dest, scratch, script, ops, target, files, binary, args):
    unsigned = scratch / "unsigned.zip"
    contents = {UPDATER + "updater-script": script.encode(), UPDATER + "update-binary": binary,
                "dynamic_partitions_op_list": ops.encode(), **files,
                **{name + ".img": target[name] for name in RAW}}
    with ZipFile(unsigned, "w", ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr("META-INF/com/android/metadata",
                   "ota-type=BLOCK\npre-device=p3s\npost-security-patch-level=2026-12-01\n")
        for name, data in contents.items():
            z.writestr(name, data)
    cert, key = args.cert, args.key
    subprocess.run([args.tools / "signapk", "-J-Djava.library.path=" + str(args.tools.parent / "lib64"),
                    "-w", cert, key, unsigned, dest], check=True)
    subprocess.run([args.tools / "check_ota_package_signature", cert, dest], check=True)
    with ZipFile(dest) as z:
        require(all(z.read(name) == data for name, data in contents.items()), "Signed ZIP contents changed")
    unsigned.unlink()


def simulate(args, archive, variant, start, finish, *, label, phone=None, bootloader=None, error=""):
    """Run Android's updater on throwaway files. Never touches a connected device."""
    require(os.geteuid() != 0, "Use an unprivileged Linux build host")
    model, expected_bl = MODELS[variant]
    with tempfile.TemporaryDirectory(dir=args.output) as tmp:
        work = Path(tmp)
        with ZipFile(work / "source.zip", "w") as source:
            source.writestr("META/misc_info.txt", "ab_update=false\n")
            source.writestr("SYSTEM/build.prop", "ro.product.system.device=p3s\n"
                            f"ro.boot.em.model={model if phone is None else phone}\n"
                            f"ro.boot.bootloader={bootloader or expected_bl}\n")
            source.writestr("RECOVERY/RAMDISK/etc/recovery.fstab", "".join(
                # map_partition() hands block_image_update the bare partition name.
                f"{n if n == 'vendor_dlkm' else '/dev/block/by-name/' + n} /{n} emmc defaults defaults\n"
                for n in start))
            for name, data in start.items():
                source.writestr(f"IMAGES/{name}.img", data)
        command = ["bwrap", "--die-with-parent", "--unshare-all", "--ro-bind", "/usr", "/usr",
                   "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64",
                   "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--bind", work, "/test",
                   "--chdir", "/test", "--ro-bind", args.tools.parent, "/host",
                   "--ro-bind", archive, "/test-ota.zip", "/host/bin/update_host_simulator",
                   "--source", "/test/source.zip", "--ota_package", "/test-ota.zip",
                   "--work_dir", "/test", "--keep_images"]
        result = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                env={"PATH": "/usr/bin:/bin", "TMPDIR": "/tmp", "LC_ALL": "C"})
        require((result.returncode == 0) == (not error) and error in result.stdout,
                f"Simulator failed for {label}: {result.stdout[-2000:]}")
        for name in RAW:
            require((work / (name + ".img")).read_bytes() == finish[name], f"{label}: unexpected {name}")
        if "recovery" in start:
            require((work / "recovery.img").read_bytes() == start["recovery"], "Recovery changed")
        written = (work / "vendor_dlkm.img").read_bytes()
        # block_image_update leaves any tail of a larger old image in place.
        require(written[:len(finish["vendor_dlkm"])] == finish["vendor_dlkm"], f"{label}: unexpected vendor_dlkm")
        print(f"Simulator: {label} {'rejected, nothing changed' if error else 'passed'}", flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("variant", choices=MODELS)
    cli.add_argument("--experimental", type=Path, required=True, help="Verified 5.10 full ZIP with its .sha256")
    cli.add_argument("--kernel-build", type=Path, help="Verified 5.10 preflight build directory")
    cli.add_argument("--stable", type=Path, required=True, help="Privately signed full ROM or pinned December 29 ZIP")
    cli.add_argument("--keys", type=Path, help="Private signing directory for a signed-channel release")
    cli.add_argument("--android", type=Path, required=True)
    cli.add_argument("--tools", type=Path, required=True, help="Android host bin directory")
    cli.add_argument("--output", type=Path, required=True, help="New directory")
    args = cli.parse_args()
    for name in ("experimental", "stable", "android", "tools"):
        setattr(args, name, getattr(args, name).resolve(strict=True))
    model, _ = MODELS[args.variant]
    require(model in args.experimental.name and args.variant + "-12.5" in args.stable.name, "Model mismatch")
    catalog = json.loads((ROOT / "ota/experimental.json").read_text())
    require(digest(args.experimental) == catalog[args.variant]["ota"]["sha256"], "Unverified kernel source")
    if args.keys:
        prefix = args.keys.resolve(strict=True) / "releasekey"
        require(ota.variant_for(args.stable) == args.variant, "Wrong signed ROM")
        day = args.stable.name.split("-")[2]
        require(day > "20261231", "Test-key build date")
        label = "Alpha"
    else:
        day, label = "20261229", "Experimental"
        pinned(args.stable, ROOT / f"ota/checksums/v12.5-{day}-{args.variant}.sha256")
        prefix = args.android / "build/make/target/product/security/testkey"
    args.cert, args.key = prefix.with_suffix(".x509.pem"), prefix.with_suffix(".pk8")
    subprocess.run([args.tools / "check_ota_package_signature", args.cert, args.stable], check=True)
    args.output.mkdir(parents=True)
    args.output = args.output.resolve()

    new, new_files, _ = load(args.experimental)
    if args.keys and day >= "20270103":
        require(args.kernel_build, "Signed alphas need the updated 5.10 build")
    if args.kernel_build:
        from repack import repack
        repack(args, new, new_files)
        require(expand(new_files[DLKM[0]], new_files[DLKM[1]]) == new["vendor_dlkm"], "Bad block map")
    old, old_files, binary = load(args.stable)
    if args.keys:
        with ZipFile(args.stable) as rom:
            old["recovery"] = new["recovery"] = rom.read("recovery.img")
    packages = {
        "kernel": (f"{label}-FloppyKernel-5.10-{model}-for-{day}.zip", new, new_files, old),
        "restore": (f"Restore-Kernel-5.4-{model}-{day}.zip", old, old_files, new),
    }
    built = {}
    for kind, (name, target, files, other) in packages.items():
        script, ops = updater_script(args.variant, kind, target, other, day)
        built[kind] = args.output / name
        build(built[kind], args.output, script, ops, target, files, binary, args)

    other_model = "SM-G998N" if args.variant == "p3s" else "SM-G998B"
    foreign = {**old, "boot": bytes(len(old["boot"]))}
    v = args.variant
    simulate(args, built["kernel"], v, old, new, label="kernel over release")
    simulate(args, built["kernel"], v, new, new, label="kernel again")
    simulate(args, built["kernel"], v, old, old, label="wrong model", phone=other_model, error="Model mismatch")
    simulate(args, built["kernel"], v, old, old, label="wrong bootloader", bootloader="unexpected",
             error="Firmware mismatch")
    simulate(args, built["kernel"], v, foreign, foreign, label="modified BOOT", error="boot differs")
    simulate(args, built["restore"], v, new, old, label="restore from 5.10")
    simulate(args, built["restore"], v, {**new, "boot": foreign["boot"]}, old, label="restore half-written")
    unrelated = {**foreign, "vendor_boot": bytes(len(old["vendor_boot"]))}
    simulate(args, built["restore"], v, unrelated, unrelated, label="restore on another ROM",
             error="Flash the full ROM")
    if args.keys:
        wrong = {**new, "recovery": bytes(len(new["recovery"]))}
        for kind in packages:
            simulate(args, built[kind], v, wrong, wrong, label=kind + " with another recovery",
                     error="Signed recovery mismatch")
    (args.output / "SHA256SUMS").write_text("".join(
        f"{digest(path)}  {path.name}\n" for path in built.values()))
    print((args.output / "SHA256SUMS").read_text(), end="")


if __name__ == "__main__":
    main()
