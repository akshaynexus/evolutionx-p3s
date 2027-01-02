#!/usr/bin/env python3
"""Build BOOT-only KernelSU Next and restore files for an exact, published ROM.

Without --keys this packages the December 29 test-key ROM. With --keys it packages
the privately signed release recorded in ota/signed.json.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import ssl
import struct
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts import check_boot, check_modules

MODELS = {"p3s": ("SM-G998B", "G998BXXSJHZC2"), "p3sks": ("SM-G998N", "G998NKSSCHZA9")}
UPDATER = "META-INF/com/google/android/"
CERT = "META-INF/com/android/otacert"
RELEASE = "5.4.305-Floppy-V--g3203d47eb2ff"
PUBLIC_ABI = "e005857f12e5fb325aeb8806a59715d611434d5701c299b93eb065093f1129cc"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def validate_kernel(boot, candidate):
    stock, _ = check_boot.boot_parts(boot)
    require(check_modules.kernel_release(stock) == check_modules.kernel_release(candidate) == RELEASE,
            "Wrong kernel revision or module release suffix")
    base = check_modules.kernel_config(stock)
    require(not any(line.startswith(b"CONFIG_KSU") for line in base), "Original kernel already modified")
    expected = base | {b"CONFIG_KSU=y", b"CONFIG_KSU_NEXT=y", b"CONFIG_KSU_MANUAL_HOOK=y"}
    require(check_modules.kernel_config(candidate) == expected, "Unexpected changes in the private kernel configuration")
    require(candidate[56:60] == b"ARM\x64" and 0 < len(candidate) < check_boot.BOOT_SIZE,
            "Expected an uncompressed ARM64 Image")


def repack(original, kernel, variant, target, avb, tag="test-keys"):
    """Keep the release header, command line and compressed ramdisk. Recreate its native footer."""
    _, ramdisk = check_boot.boot_parts(original)
    header = bytearray(original[:check_boot.PAGE])
    struct.pack_into("<I", header, 8, len(kernel))
    with target.open("xb") as out:
        out.write(header)
        for payload in (kernel, ramdisk):
            out.write(payload)
            out.write(bytes(-len(payload) % check_boot.PAGE))
    # These ROMs use an unsigned BOOT hash footer and separate vbmeta.
    # Require byte-for-byte reproduction with the original kernel before using a different one.
    offset, length = struct.unpack_from(">QQ", original, len(original) - 44)
    require(original[-64:-60] == b"AVBf" and original[offset:offset + 4] == b"AVB0"
            and offset + length <= len(original) - 64, "Expected the release AVB footer")
    fingerprint = re.search(rb"samsung/lineage_" + variant.encode() + rb"/p3s:17/[\w./:-]+" + tag.encode(),
                            original[offset:offset + length])
    require(fingerprint, "Missing variant-specific boot fingerprint")
    subprocess.run([avb, "add_hash_footer", "--image", target, "--partition_name", "boot",
                    "--partition_size", str(len(original)), "--hash_algorithm", "sha256",
                    "--salt", sha(kernel), "--prop", "com.android.build.boot.os_version:17",
                    "--prop", "com.android.build.boot.fingerprint:" + fingerprint[0].decode()], check=True)
    subprocess.run([avb, "verify_image", "--image", target], check=True)
    result = check_boot.read_image(target)
    require(result[:check_boot.PAGE] == header and check_boot.boot_parts(result) == (kernel, ramdisk),
            "Repack changed the header, kernel or ramdisk")
    return result


def block_check(name, data, reason):
    # Edify's existing range_sha1 is a partition identity/read-back check.
    # Package authenticity is checked separately by recovery before this script.
    require(len(data) > 0 and len(data) % 4096 == 0, "Unexpected block alignment")
    value = hashlib.sha1(data, usedforsecurity=False).hexdigest()
    return (f'range_sha1("/dev/block/by-name/{name}", "2,0,{len(data) // 4096}") == "{value}"'
            f' || abort("E3005: {reason}");')


def updater_script(variant, source, target, companions, day="20261229"):
    model, bl = MODELS[variant]
    check_model = f'getprop("ro.boot.em.model") == "{model}"'
    if variant == "p3s":
        check_model += ' || getprop("ro.boot.em.model") == "SM-G998B/DS"'
    checks = [
        'getprop("ro.product.device") == "p3s" || abort("E3004: Device mismatch");',
        f'({check_model}) || abort("E3004: Model mismatch");',
        f'getprop("ro.boot.bootloader") == "{bl}" || abort("E3003: Firmware mismatch");',
        block_check("boot", source, "Wrong starting BOOT"),
        *(block_check(name, data, f"Unexpected {name}") for name, data in companions.items()),
        f'ui_print("Verified {model} {day}. Updating BOOT only.");',
        'package_extract_file("boot.img", "/dev/block/by-name/boot") || abort("E3006: BOOT write failed");',
        block_check("boot", target, "BOOT read-back failed"),
        'ui_print("BOOT read-back matched.");',
    ]
    return "\n".join(checks) + "\n"


def build_zip(dest, scratch, variant, binary, source, target, companions, tools, cert, key, day="20261229"):
    script = updater_script(variant, source, target, companions, day)
    unsigned = scratch / "unsigned.zip"
    with ZipFile(unsigned, "w", ZIP_DEFLATED, compresslevel=1) as z:
        z.writestr("META-INF/com/android/metadata",
                   "ota-type=BLOCK\npre-device=p3s\npost-security-patch-level=2026-12-01\n")
        z.writestr(UPDATER + "update-binary", binary)
        z.writestr(UPDATER + "updater-script", script)
        z.writestr("boot.img", target)
    subprocess.run([tools / "signapk", "-J-Djava.library.path=" + str(tools.parent / "lib64"),
                    "-w", cert, key, unsigned, dest], check=True)
    subprocess.run([tools / "check_ota_package_signature", cert, dest], check=True)
    with ZipFile(dest) as z:
        require(z.read(UPDATER + "updater-script").decode() == script
                and z.read(UPDATER + "update-binary") == binary and z.read("boot.img") == target
                and [n for n in z.namelist() if not n.startswith("META-INF/")] == ["boot.img"],
                "Signed ZIP contents changed")


def simulate(tools, archive, variant, before, after, companions, *, negative):
    """Run the tree's real Android updater with fake partitions, never a connected device."""
    require(os.geteuid() != 0, "Use an unprivileged Linux build host")
    model, bl = MODELS[variant]
    other = "SM-G998N" if variant == "p3s" else "SM-G998B"
    cases = [(model, bl, before, "", "accepted")]
    if negative:
        if model == "SM-G998B":
            cases.append((model + "/DS", bl, before, "", "dual SIM"))
        cases += [(other, bl, before, "Model mismatch", "cross-model"),
                  ("", bl, before, "Model mismatch", "missing model"),
                  (model, "unexpected", before, "Firmware mismatch", "wrong bootloader"),
                  (model, bl, after, "Wrong starting BOOT", "already changed"),
                  *((model, bl, before, f"Unexpected {name}", f"wrong {name}") for name in companions)]
    for phone, firmware, start, error, label in cases:
        with tempfile.TemporaryDirectory(prefix="p3s-zip-test-") as tmp:
            work = Path(tmp)
            parts = {"boot": start, **companions}
            if error.startswith("Unexpected "):
                name = error.split()[1]
                parts[name] = bytes(len(parts[name]))
            with ZipFile(work / "source.zip", "w") as source:
                source.writestr("META/misc_info.txt", "ab_update=false\n")
                source.writestr("SYSTEM/build.prop", "ro.product.system.device=p3s\n"
                                f"ro.boot.em.model={phone}\nro.boot.bootloader={firmware}\n")
                source.writestr("RECOVERY/RAMDISK/etc/recovery.fstab", "".join(
                    f"/dev/block/by-name/{name} /{name} emmc defaults defaults\n" for name in parts))
                for name, data in parts.items():
                    source.writestr("IMAGES/" + name + ".img", data)
            # Linux may expose real disks in /dev/block. Hide every host device,
            # isolate networking, and give the simulator just a writable test directory.
            cmd = ["bwrap", "--die-with-parent", "--unshare-all", "--ro-bind", "/usr", "/usr"]
            for directory in ("/lib", "/lib64"):
                if Path(directory).exists():
                    cmd.extend(["--ro-bind", directory, directory])
            cmd.extend(["--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
                        "--bind", work, "/test", "--chdir", "/test",
                        "--ro-bind", tools.parent, "/host", "--ro-bind", archive, "/test-ota.zip",
                        "/host/bin/update_host_simulator", "--source", "/test/source.zip",
                        "--ota_package", "/test-ota.zip", "--work_dir", "/test", "--keep_images"])
            result = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    env={"PATH": "/usr/bin:/bin", "TMPDIR": "/tmp", "LC_ALL": "C"})
            require((result.returncode == 0) == (not error) and error in result.stdout,
                    f"Simulator failed for {label}: {result.stdout[-1200:]}")
            if not error:
                parts["boot"] = after
            for name, data in parts.items():
                require(digest(work / (name + ".img")) == sha(data), f"Simulator changed {name} unexpectedly")
            print(f"Simulator: {label} {'rejected, no changes' if error else 'passed, BOOT only'}", flush=True)


def release_inputs(variant, keys, android):
    """Pinned ROM name, its hashes and the signing identity for one release."""
    if keys:
        record = json.loads((ROOT / "ota/signed.json").read_text())[variant]
        name = record["ota"]["filename"]
        return name.split("-")[2], name, record["files"], keys.resolve() / "releasekey", "release-keys"
    day = "20261229"
    rows = (ROOT / "ota/checksums" / f"v12.5-{day}-{variant}.sha256").read_text().splitlines()
    pins = {name: checksum for checksum, name in (row.split() for row in rows)}
    name = f"EvolutionX-17.0-{day}-{variant}-12.5-Unofficial.zip"
    prefix = android.resolve() / "build/make/target/product/security/testkey"
    return day, name, pins, prefix, "test-keys"


def package(args):
    v = args.variant
    day, expected, pins, prefix, tag = release_inputs(v, args.keys, args.android)
    path = args.rom.resolve()
    tools = args.tools.resolve()
    cert, key = prefix.with_suffix(".x509.pem"), prefix.with_suffix(".pk8")
    require(path.name == expected and digest(path) == pins[expected], "Use the approved ROM for this variant")
    require(not args.output.exists() and not args.output.is_symlink(), "Choose a fresh output folder")
    symvers = args.kernel / "Module.symvers"
    require(digest(symvers) == PUBLIC_ABI, "Kernel export checksums differ")
    candidate = (args.kernel / "Image").read_bytes()
    with ZipFile(path) as ota:
        boot = ota.read("boot.img")
        require(check_boot.check(v, boot) == day, "BOOT belongs to another release")
        # boot, vendor_boot and dtbo already identify the exact release-key 5.4
        # kernel, ramdisk, modules and DTBO; checking recovery breaks sideloading
        # after an OTA (when Update recovery is off) or from UltraFox/TWRP.
        companions = {name: ota.read(name + ".img") for name in ("vendor_boot", "dtbo")}
        binary = ota.read(UPDATER + "update-binary")
        require(ssl.PEM_cert_to_DER_cert(ota.read(CERT).decode()) == ssl.PEM_cert_to_DER_cert(cert.read_text()),
                "Release does not use the expected certificate")
    subprocess.run([tools / "check_ota_package_signature", cert, path], check=True)
    validate_kernel(boot, candidate)
    # These exact historical ZIPs were hash-pinned above. The December international
    # set has old unindexed files. Never allow those in a newer release.
    check_modules.verify(path, symvers, tools / "fsck.erofs", candidate=candidate,
                         historical=(v == "p3s" and day == "20261229"))
    with tempfile.TemporaryDirectory(dir=args.output.parent.resolve()) as tmp:
        scratch = Path(tmp)
        output = scratch / "result"
        output.mkdir(mode=0o700)
        stock, _ = check_boot.boot_parts(boot)
        require(repack(boot, stock, v, scratch / "boot.img", tools / "avbtool", tag) == boot,
                "Original BOOT was not reproduced exactly")
        new = repack(boot, candidate, v, output / "boot.img", tools / "avbtool", tag)
        require(new != boot, "No change to BOOT")
        (output / "original-boot.img").write_bytes(boot)
        for purpose, before, after in (("kernelsu-next", boot, new), ("restore", new, boot)):
            stem = f"{v}-{day}-{purpose}"
            check_boot.make_tar(output / (stem + "-boot.tar"), after)
            archive = output / (stem + ".zip")
            build_zip(archive, scratch, v, binary, before, after, companions, tools, cert, key, day)
            simulate(tools, archive, v, before, after, companions, negative=purpose == "kernelsu-next")
        sums = "".join(f"{digest(p)}  {p.name}\n" for p in sorted(output.iterdir()))
        (output / "SHA256SUMS").write_text(sums)
        output.rename(args.output)
    print(f"{v} {day} files created. No hardware test, flash or upload.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("variant", choices=MODELS)
    cli.add_argument("rom", type=Path, help="Local published ROM ZIP")
    cli.add_argument("kernel", type=Path, help="Private output of check.sh kernel")
    cli.add_argument("output", type=Path, help="New private directory outside release staging")
    cli.add_argument("--android", type=Path, required=True, help="Synced cnb tree")
    cli.add_argument("--tools", type=Path, required=True, help="Android host/linux-x86/bin")
    cli.add_argument("--keys", type=Path, help="Private signing directory, for the signed release")
    os.umask(0o077)
    package(cli.parse_args())


if __name__ == "__main__":
    main()
