#!/usr/bin/env python3
"""Select one p3s DTBO set and verify a locally built recovery before packaging."""
import argparse
import gzip
import hashlib
import io
from pathlib import Path
import struct
import tarfile
import tempfile

ASSETS = Path(__file__).resolve().parents[1] / "recovery/ultrafox"
PARTITION = 64 * 1024 * 1024
KERNEL = "f1d46763cd43b0fc5547adcbb194d15b8596fb62e71b4b0cf8c8f2d03f36a4bf"
DTB = "1cfc38ff41669f09374388d2ed192c991ab672f8e7de109ab780e14c8951d26d"
DTBO = "242f0a0c0080c8eb62e1cffb3ed56a10b548f23ef73add19775fb6e9a991d76b"
# Exact table from korea/prepare.py, stripped of AP padding and AVB footer.
KOREAN_AP = "ef873956573f0955947c94bace23f55dc9149d0da247a5ffe07acfc7f84dfcac"
MODELS = {"p3s": "SM-G998B", "p3sks": "SM-G998N"}
REGIONS = {"p3s": b"EUR_OPENX", "p3sks": b"KOR_SINGLEX"}
TABLES = {
    "p3s": "f3310d9e92b6d8c0138b6ffd868b66168a4c922ea797e60544772f16c0887493",
    "p3sks": "9dd5e96992163cba9b0104bca56a09b51d137071f390868785bc4ca48c646d61",
}
LOGICAL = {"system": "erofs", "system_ext": "ext4", "vendor": "erofs",
           "product": "ext4", "odm": "ext4", "vendor_dlkm": "erofs"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def regional_dtbo(data, variant):
    """Keep the matching xfwdrev overlays, their order and all Samsung board fields."""
    require(digest(data) == DTBO, "Unexpected multi-model recovery DTBO")
    header = list(struct.unpack_from(">8I", data))
    rows, blobs = [], []
    compatible = b"SAMSUNG,P3S_" + REGIONS[variant] + b"\0"
    for i in range(header[4]):
        length, start, *board = struct.unpack_from(">8I", data, header[5] + i * header[3])
        blob = data[start:start + length]
        if compatible in blob:
            rows.append(board)
            blobs.append(blob)
    header[4] = len(rows)
    offset = header[5] + header[3] * len(rows)
    entries = bytearray()
    for board, blob in zip(rows, blobs):
        entries.extend(struct.pack(">8I", len(blob), offset, *board))
        offset += len(blob)
    header[1] = offset
    table = struct.pack(">8I", *header) + entries + b"".join(blobs)
    require(digest(table) == TABLES[variant], "Unexpected regional DTBO entries")
    return table


def credits(variant):
    title = f"Experimental {MODELS[variant]} ({variant}) only. Boot and decryption unverified.\n\n"
    return title.encode() + (ASSETS / "NOTICE.md").read_bytes()


def fox_variant(variant):
    return f"EvoX-{MODELS[variant]}"


def write_changed(path, data):
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)


def configure(dev, variant):
    prebuilt = dev / "p3s/prebuilt"
    for name, sha in (("Image", KERNEL), ("dtb", DTB)):
        require(digest((prebuilt / name).read_bytes()) == sha, f"Unexpected recovery {name}")
    table = regional_dtbo((prebuilt / "dtbo.img").read_bytes(), variant)
    name = f"ultrafox-{variant}.img"
    write_changed(prebuilt / name, table)
    makefile = (
        f"FOX_VARIANT := {fox_variant(variant)}\n"
        f"BOARD_PREBUILT_RECOVERY_DTBOIMAGE := $(DEVICE_PATH)/p3s/prebuilt/{name}\n"
        "RECOVERYIMAGE_EXTRA_DEPS += $(BOARD_PREBUILT_RECOVERY_DTBOIMAGE)\n")
    write_changed(dev / "p3s/ultrafox.mk", makefile.encode())
    write_changed(dev / "recovery/root/system/etc/ultrafox.txt", credits(variant))


def ramdisk_files(compressed):
    # Inspect only the required entries in memory. Never extract a path from an image.
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
        data = stream.read(2 * PARTITION + 1)
    require(len(data) <= 2 * PARTITION, "Unexpected ramdisk size")
    wanted = {"system/etc/ultrafox.txt", "system/etc/recovery.fstab",
              "system/etc/init/p3s-recovery-crypto.rc", "system/bin/recovery"}
    files = {}
    pos = 0
    while pos + 110 <= len(data) and data[pos:pos+6] in (b"070701", b"070702"):
        size = int(data[pos+54:pos+62], 16)
        namesize = int(data[pos+94:pos+102], 16)
        end = pos + 110 + namesize
        payload = (end + 3) & ~3
        require(namesize > 0 and payload + size <= len(data), "Truncated recovery ramdisk")
        name = data[pos+110:end-1].decode().removeprefix("./")
        if name == "TRAILER!!!":
            require(files.keys() == wanted, "Incomplete recovery ramdisk")
            return files
        if name in wanted:
            require(name not in files, "Duplicate recovery component")
            files[name] = data[payload:payload+size]
        pos = (payload + size + 3) & ~3
    raise ValueError("Invalid recovery CPIO")


def check_ramdisk(files, variant):
    require(files["system/etc/ultrafox.txt"] == credits(variant), "Wrong model or missing credits")
    rc = files["system/etc/init/p3s-recovery-crypto.rc"]
    require(b"service p3s-keymaster /vendor/bin/hw/android.hardware.keymaster@4.0-service.samsung"
            in rc.splitlines(), "Missing Samsung Keymaster service")
    recovery = files["system/bin/recovery"]
    # Both products use p3s. OrangeFox uses this label for its UI and ro.orangefox.variant.
    labels = [key for key in MODELS if fox_variant(key).encode() + b"\0" in recovery]
    require(labels == [variant], "Wrong or missing OrangeFox variant in recovery executable")
    for marker in (b"Cannot unmount %s before installation", b"/tmp/p3s-vintf"):
        require(marker in recovery, "Missing Android 17 vendor compatibility changes")
    lines = [line.split() for line in files["system/etc/recovery.fstab"].decode().splitlines()]
    for part, fs in LOGICAL.items():
        require(any(row[:4] == [part, "/" + part, fs, "ro"] and len(row) >= 5
                    and "logical" in row[4].split(",") for row in lines),
                f"Missing read-only logical {part} ({fs})")


def verify(image, variant):
    require(1660 <= len(image) <= PARTITION and image.startswith(b"ANDROID!")
            and image.endswith(b"SEANDROIDENFORCE"), "Invalid recovery size or signature markers")
    kernel, _, ramdisk, _, second = struct.unpack_from("<5I", image, 8)
    page, version = struct.unpack_from("<II", image, 36)
    dtbo, offset, header, dtb = struct.unpack_from("<IQII", image, 1632)
    require((page, version, header, second) == (4096, 2, 1660, 0), "Unexpected boot header")
    align = lambda size: (size + page - 1) // page * page
    rd_start = page + align(kernel)
    dt_start = offset + align(dtbo)
    require(offset == rd_start + align(ramdisk) and dt_start + align(dtb) + 16 == len(image),
            "Recovery component offsets or lengths do not match")
    for start, length, sha, name in ((page, kernel, KERNEL, "kernel"),
                                      (dt_start, dtb, DTB, "DTB"),
                                      (offset, dtbo, TABLES[variant], "model DTBO")):
        require(digest(image[start:start+length]) == sha, f"Unexpected recovery {name}")
    check_ramdisk(ramdisk_files(image[rd_start:rd_start+ramdisk]), variant)


def package(work, variant):
    path = work / f"fox_12.1/out-{variant}/target/product/p3s/recovery.img"
    require(path.stat().st_size <= PARTITION, "Image exceeds the 64 MiB recovery partition")
    image = path.read_bytes()
    verify(image, variant)
    base = f"UltraFox-EvoX-{MODELS[variant]}-experimental-{digest(image)[:12]}"
    dest = work.parent / "artifacts" / base
    require(not dest.exists(), f"Output already exists at {dest}")
    dest.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)
        (folder / f"{base}.img").write_bytes(image)
        archive = folder / f"{base}.tar"
        with tarfile.open(archive, "w", format=tarfile.USTAR_FORMAT) as tar:
            member = tarfile.TarInfo("recovery.img")
            member.size = len(image)
            member.mode = 0o644
            tar.addfile(member, io.BytesIO(image))
        with tarfile.open(archive, "r:") as tar:
            require(tar.getnames() == ["recovery.img"]
                    and tar.extractfile("recovery.img").read() == image, "Invalid recovery archive")
        (folder / "NOTICE.md").write_bytes(credits(variant))
        (folder / "R13-NOTICE.md").write_bytes((work / "inputs/recipe/NOTICE.md").read_bytes())
        record = (work.parent / "recipe/sources.env").read_text()
        record += f"\nMODEL={MODELS[variant]}\nRECOVERY_DTBO_SHA256={TABLES[variant]}\n"
        for src in (ASSETS / "device.patch", ASSETS / "crypto.patch", Path(__file__),
                    Path(__file__).with_suffix(".sh")):
            record += f"{digest(src.read_bytes())}  {src.name}\n"
        (folder / "sources.txt").write_text(record)
        sums = "".join(f"{digest(p.read_bytes())}  {p.name}\n" for p in sorted(folder.iterdir()))
        (folder / "SHA256SUMS").write_text(sums)
        folder.rename(dest)
    print(f"Verified {len(image):,} bytes for {MODELS[variant]}. Local files in {dest}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("configure", "package"))
    parser.add_argument("work", type=Path)
    parser.add_argument("variant", choices=MODELS)
    parser.add_argument("--evo-root", type=Path, required=True)
    args = parser.parse_args()
    if args.variant == "p3sks":
        ap = args.evo_root / "vendor/samsung/p3sks/dtbo.img"
        require(ap.is_file() and digest(ap.read_bytes()) == KOREAN_AP,
                "Prepare SM-G998N stock G998NKSSCHZA9 inputs with korea/prepare.py first")
    if args.action == "configure":
        configure(args.work / "fox_12.1/device/samsung/exynos2100", args.variant)
    else:
        package(args.work, args.variant)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, EOFError) as error:
        raise SystemExit(f"Ultra Fox: {error}") from error
