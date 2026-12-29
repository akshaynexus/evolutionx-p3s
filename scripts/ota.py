#!/usr/bin/env python3
"""Prepare or publish one full stable Evolution X OTA for p3s or p3sks."""

import argparse
import base64
import concurrent.futures
from datetime import date, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import ssl
import struct
import subprocess
import tempfile
from urllib.request import Request, urlopen
from zipfile import ZipFile

BASE = "https://evolutionx.appaiproxy.com"
AGENT = "EvolutionX-p3s-Release/1.0 (+https://github.com/akshaynexus/evolutionx-p3s)"
BUCKET = "evolutionx-p3s-cnb"
NAME = re.compile(r"EvolutionX-17\.0-([0-9]{8})-(p3s|p3sks)-12\.5-Unofficial\.zip")
LEGACY = "EvolutionX-17.0-20261226-p3s-12.5-Unofficial.zip"
LEGACY_SHA = "566d9a51ac47160010f144ed75d30577a2d3b2d6536272d0b35726f63540a578"
MODELS = {"p3s": "SM-G998B", "p3sks": "SM-G998N"}
PART = 32 * 1024 * 1024
ROOT = Path(__file__).resolve().parents[1]


def variant_for(path):
    match = NAME.fullmatch(path.name)
    if not match or os.environ.get("EVO_BRANCH", "cnb") != "cnb":
        raise ValueError("Only unofficial p3s and p3sks 12.5 full ZIPs from cnb can be published")
    datetime.strptime(match[1], "%Y%m%d")
    if os.environ.get("EVO_VARIANT", match[2]) != match[2]:
        raise ValueError("ZIP does not match EVO_VARIANT")
    return match[2]


def release(path):
    variant = variant_for(path)
    model = MODELS[variant]
    with ZipFile(path) as archive:
        props = dict(line.split("=", 1) for line in
                     archive.read("META-INF/com/android/metadata").decode().splitlines() if line)
        if (props.get("pre-device") != "p3s" or props.get("ota-type") != "BLOCK"
                or props.get("post-sdk-level") != "37" or "pre-build" in props
                or "pre-build-incremental" in props or props.get("ota-wipe") == "yes"
                or props.get("ota-downgrade") == "yes" or int(props["post-timestamp"]) <= 0):
            raise ValueError("Wrong device, platform or OTA type, incremental, wipe or downgrade")
        date.fromisoformat(props["post-security-patch-level"])
        for item in props["ota-property-files"].strip().split(","):
            if not re.fullmatch(r"[^:,]+:[0-9]+:[0-9]+", item):
                raise ValueError("Invalid OTA file offsets")
        for member in ("boot.img", "vendor_boot.img", "system.new.dat", "system_ext.new.dat",
                       "META-INF/com/android/otacert", "META-INF/com/google/android/updater-script"):
            if not archive.getinfo(member).file_size:
                raise ValueError(f"Empty OTA member {member}")
        # PRODUCT_DEVICE is p3s on both models. Check the actual recovery guard.
        script = archive.read("META-INF/com/google/android/updater-script").decode()
        before_writes = re.split(r"package_extract_file\(|block_image_update\(|format\(", script)[0]
        if path.name != LEGACY:
            checks = [f'getprop("ro.boot.em.model") == "{model}"']
            if variant == "p3sks":
                checks.append('getprop("ro.boot.bootloader") == "G998NKSSCHZA9"')
            if not all(check in before_writes for check in checks):
                raise ValueError(f"Missing early OTA assertions for {model}")
    tag = f"v12.5-{path.name.split('-')[2]}-{variant}"
    key = f"{variant}/{tag}/{path.name}"
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(data)
    if path.name == LEGACY:
        if digest.hexdigest() != LEGACY_SHA:
            raise ValueError("The legacy mirror must be the exact published December 26 ZIP")
        key = f"{tag}/{path.name}"
    return {
        "maintainer": "akshaynexus", "currently_maintained": True, "oem": "Samsung",
        "device": f"Galaxy S21 Ultra 5G (Exynos, {model})", "filename": path.name,
        "download": f"{BASE}/{key}", "timestamp": int(props["post-timestamp"]),
        "sha256": digest.hexdigest(), "size": path.stat().st_size, "version": "12.5",
        "buildtype": "userdebug", "os_sdk_level": int(props["post-sdk-level"]),
        "os_patch_level": props["post-security-patch-level"],
        "ota_property_files": props["ota-property-files"].strip(),
        "github": "https://github.com/akshaynexus/evolutionx-p3s",
        "mirrors": [f"https://downloads.sourceforge.net/project/evolutionx-p3s/{key}"],
    }


def validate_successor(current, entry):
    if current and (entry["timestamp"] < current["timestamp"]
                    or entry["os_patch_level"] < current["os_patch_level"]
                    or (entry["sha256"] != current["sha256"]
                        and (entry["timestamp"] == current["timestamp"]
                             or entry["filename"] == current["filename"]))):
        raise ValueError("Refusing to roll back the feed or replace a published ZIP")


def check_remote(url, path):
    """Compare disjoint ranges, including bytes beyond the 2 GiB boundary."""
    size = path.stat().st_size
    for start in (0, size - min(65536, size)):
        end = min(start + 65536, size) - 1
        req = Request(url, headers={"User-Agent": AGENT, "Accept-Encoding": "identity",
                                    "Range": f"bytes={start}-{end}"})
        with urlopen(req, timeout=45) as reply, path.open("rb") as src:
            src.seek(start)
            if (not reply.url.startswith("https://") or reply.status != 206
                    or reply.headers.get("Content-Range") != f"bytes {start}-{end}/{size}"
                    or reply.read(end - start + 2) != src.read(end - start + 1)):
                raise ValueError(f"Incorrect range from {url}")


def check_signature(path, android):
    """Use the system trust store that the on-device Updater checks."""
    default = "out-p3sks" if variant_for(path) == "p3sks" else "out"
    out = android / os.environ.get("OUT_DIR", default)
    product = out / "target/product/p3s"
    with ZipFile(path) as ota:
        cert = ota.read("META-INF/com/android/otacert").decode()
    for image in (product / "system", product / "recovery/root/system"):
        with ZipFile(image / "etc/security/otacerts.zip") as certs:
            if not any(ssl.PEM_cert_to_DER_cert(certs.read(name).decode()) ==
                       ssl.PEM_cert_to_DER_cert(cert) for name in certs.namelist()):
                raise ValueError(f"OTA certificate missing in {image}")
    with tempfile.NamedTemporaryFile(mode="w", suffix=".x509.pem") as public:
        public.write(cert)
        public.flush()
        subprocess.run([out / "host/linux-x86/bin/check_ota_package_signature",
                        public.name, path], check=True)


def check_images(path):
    """Compare the actual image data before packaging the Odin/Heimdall files."""
    def payload(data):
        # The OTA builder regenerates some AVB footers with different salts.
        if data[-64:-60] == b"AVBf":
            length = struct.unpack_from(">Q", data, len(data) - 52)[0]
            if not 0 < length <= len(data) - 64:
                raise ValueError("Invalid AVB image length")
            return data[:length]
        return data

    with ZipFile(path) as archive:
        for name in ("recovery.img", "boot.img", "dtbo.img", "vendor_boot.img"):
            if payload(archive.read(name)) != payload((path.parent / name).read_bytes()):
                raise ValueError(f"{name} differs from the OTA payload")
        # Odin uses a separately assembled, padded vbmeta. Check product and
        # rollback index, while retaining the build's original standalone file.
        standalone = (path.parent / "vbmeta.img").read_bytes()
        ota = archive.read("vbmeta.img")
        marker = f"/lineage_{variant_for(path)}/p3s:".encode()
        if (not standalone.startswith(b"AVB0") or not ota.startswith(b"AVB0")
                or marker not in standalone or marker not in ota or standalone[112:124] != ota[112:124]):
            raise ValueError("Unexpected product, rollback index or flags in vbmeta")


def upload_zip(client, path, entry):
    """Upload four parts concurrently. A partial upload never becomes an OTA."""
    key = entry["download"].removeprefix(BASE + "/")
    target = dict(Bucket=BUCKET, Key=key)
    try:
        old = client.head_object(**target)
    except client.exceptions.ClientError as exc:
        if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
            raise
    else:
        if old["Metadata"].get("sha256") != entry["sha256"] or old["ContentLength"] != entry["size"]:
            raise ValueError(f"Refusing to replace {key}")
        return
    upload = client.create_multipart_upload(
        **target, ContentType="application/zip", Metadata={"sha256": entry["sha256"]},
        ContentDisposition=f'attachment; filename="{path.name}"',
        CacheControl="public, max-age=31536000, immutable")
    params = dict(**target, UploadId=upload["UploadId"])

    def send(number):
        with path.open("rb") as f:
            f.seek((number - 1) * PART)
            data = f.read(PART)
        checksum = base64.b64encode(hashlib.md5(data, usedforsecurity=False).digest()).decode()
        response = client.upload_part(**params, PartNumber=number, Body=data, ContentMD5=checksum)
        return dict(PartNumber=number, ETag=response["ETag"])

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            parts = list(pool.map(send, range(1, (entry["size"] + PART - 1) // PART + 1)))
        client.complete_multipart_upload(**params, MultipartUpload={"Parts": parts}, IfNoneMatch="*")
    except BaseException:
        client.abort_multipart_upload(**params)
        raise


def publication_target(client, path, entry, notes):
    if not notes or len(notes.encode()) > 256 * 1024:
        raise ValueError("Expected a non-empty changelog up to 256 KiB")
    if entry["filename"].split("-")[2] not in notes.splitlines()[0]:
        raise ValueError("Put the release date (YYYYMMDD) on the first changelog line")
    feed = f"builds/{variant_for(path)}.json"
    target = dict(Bucket=BUCKET, Key=feed)
    try:
        old = client.get_object(**target)
    except client.exceptions.NoSuchKey:
        condition = {"IfNoneMatch": "*"}
    else:
        validate_successor(json.load(old["Body"])["response"][0], entry)
        condition = {"IfMatch": old["ETag"]}
    return target, condition


def publish(client, path, entry, notes):
    target, condition = publication_target(client, path, entry, notes)
    check_remote(entry["mirrors"][0], path)
    upload_zip(client, path, entry)
    check_remote(entry["download"], path)
    # All public representations read this one object. Never advertise a partial upload.
    body = json.dumps({"response": [entry], "changelog": notes}, ensure_ascii=False).encode()
    client.put_object(**target, **condition, Body=body, ContentType="application/json",
                      CacheControl="no-store")
    feed = target["Key"]
    with urlopen(Request(f"{BASE}/{feed}", headers={"User-Agent": AGENT}), timeout=15) as reply:
        if reply.url != f"{BASE}/{feed}" or json.load(reply)["response"] != [entry]:
            raise ValueError("The published update feed did not match the ZIP")


def r2():
    import boto3
    from botocore.config import Config
    options = {}
    if os.environ.get("EVO_CDN_KEYRING") == "1":
        if __package__:
            from .cdn_access import credentials
        else:
            from cdn_access import credentials
        saved = credentials("r2")
        account = saved["CLOUDFLARE_ACCOUNT_ID"]
        options = {"aws_access_key_id": saved["AWS_ACCESS_KEY_ID"],
                   "aws_secret_access_key": saved["AWS_SECRET_ACCESS_KEY"]}
    else:
        account = os.environ["CLOUDFLARE_ACCOUNT_ID"]
    if not re.fullmatch("[0-9a-f]{32}", account):
        raise ValueError("Invalid Cloudflare account ID")
    return boto3.client("s3", region_name="auto", **options,
                        endpoint_url=f"https://{account}.r2.cloudflarestorage.com",
                        config=Config(request_checksum_calculation="when_required",
                                      retries={"mode": "standard", "max_attempts": 5}))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("zip", type=Path, help="ROM ZIP or Android product directory with p3s.json")
    cli.add_argument("--output", type=Path, help="Write Evolution X JSON locally")
    cli.add_argument("--changelog", type=Path, help="Defaults to ota/changelogs/<variant>.txt")
    cli.add_argument("--verify", action="store_true", help="Verify against built system and recovery")
    cli.add_argument("--check-images", action="store_true", help="Check the standalone release images")
    cli.add_argument("--preflight", action="store_true",
                     help="Check signing, changelog, R2 access and release order without publishing")
    cli.add_argument("--publish", action="store_true", help="Upload and promote this release on R2")
    args = cli.parse_args()
    if args.zip.is_dir():
        # Use the exact ZIP named by the Android build, never the newest mtime.
        filename = json.loads((args.zip / "p3s.json").read_text())["response"][0]["filename"]
        if not NAME.fullmatch(filename):
            cli.error("Unexpected stable ROM filename")
        args.zip = args.zip / filename
    entry = release(args.zip)
    if args.check_images:
        check_images(args.zip)
    if args.verify or args.preflight or args.publish:
        check_signature(args.zip, Path(os.environ["EVO_ROOT"]))
    feed = json.dumps({"response": [entry]}, indent=2) + "\n"
    if args.output:
        if args.output.resolve() == args.zip.resolve():
            cli.error("The JSON output must differ from the ZIP")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=args.output.parent, delete=False) as tmp:
            tmp.write(feed)
        Path(tmp.name).chmod(0o644)
        Path(tmp.name).replace(args.output)
    else:
        print(feed, end="")
    if args.publish or args.preflight:
        default = ROOT / f"ota/changelogs/{variant_for(args.zip)}.txt"
        notes = (args.changelog or default).read_text().strip()
        if args.publish:
            publish(r2(), args.zip, entry, notes)
        else:
            publication_target(r2(), args.zip, entry, notes)


if __name__ == "__main__":
    main()
