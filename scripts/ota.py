#!/usr/bin/env python3
"""Prepare or publish one full stable Evolution X OTA for p3s or p3sks."""

import argparse
import base64
import concurrent.futures
from collections import deque
from contextlib import closing
from datetime import date, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import struct
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen
from zipfile import ZipFile

if __package__:
    from .transfers import TransferMeter, UploadBody
else:
    from transfers import TransferMeter, UploadBody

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
    digest = file_hash(path)
    if path.name == LEGACY:
        if digest != LEGACY_SHA:
            raise ValueError("The legacy mirror must be the exact published December 26 ZIP")
        key = f"{tag}/{path.name}"
    return {
        "maintainer": "akshaynexus", "currently_maintained": True, "oem": "Samsung",
        "device": f"Galaxy S21 Ultra 5G (Exynos, {model})", "filename": path.name,
        "download": f"{BASE}/{key}", "timestamp": int(props["post-timestamp"]),
        "sha256": digest, "size": path.stat().st_size, "version": "12.5",
        "buildtype": "userdebug", "os_sdk_level": int(props["post-sdk-level"]),
        "os_patch_level": props["post-security-patch-level"],
        "ota_property_files": props["ota-property-files"].strip(),
        "github": "https://github.com/akshaynexus/evolutionx-p3s",
        "mirrors": [f"https://downloads.sourceforge.net/project/evolutionx-p3s/{variant}/{tag}/{path.name}"],
    }


def validate_successor(current, entry):
    if current and (entry["timestamp"] < current["timestamp"]
                    or entry["os_patch_level"] < current["os_patch_level"]
                    or (entry["sha256"] != current["sha256"]
                        and (entry["timestamp"] == current["timestamp"]
                             or entry["filename"] == current["filename"]))):
        raise ValueError("Refusing to roll back the feed or replace a published ZIP")


def sourceforge_host(url):
    parsed = urlsplit(url)
    return (parsed.scheme == "https" and parsed.hostname is not None
            and parsed.hostname.endswith(".sourceforge.net") and parsed.username is None
            and parsed.port in (None, 443))


class HeadOnly(HTTPRedirectHandler):
    # urllib changes a redirected HEAD into a GET by default. Only the mirror
    # may redirect, and only between HTTPS SourceForge hosts.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.get_method() != "HEAD" or not all(map(sourceforge_host, (req.full_url, newurl))):
            raise ValueError("Unexpected release redirect")
        return Request(newurl, method="HEAD", headers=dict(req.header_items()))


def check_remote(url, path):
    """Confirm availability without fetching artifact bytes. Verify digests at the origin."""
    cdn = url.startswith(BASE + "/")
    if not cdn and not sourceforge_host(url):
        raise ValueError("Unexpected release host")
    req = Request(url, method="HEAD", headers={"User-Agent": AGENT, "Accept-Encoding": "identity"})
    with build_opener(HeadOnly).open(req, timeout=45) as reply:
        if (reply.status != 200 or reply.headers.get("Content-Length") != str(path.stat().st_size)
                or (cdn and (reply.url != url or reply.headers.get("Accept-Ranges") != "bytes"))
                or (not cdn and not sourceforge_host(reply.url))):
            raise ValueError(f"Unexpected release headers for {path.name}")


def build_output(path, android):
    default = "out-p3sks" if variant_for(path) == "p3sks" else "out"
    return android / os.environ.get("OUT_DIR", default)


def check_module_set(path, android):
    # The relay does not carry the build-host ELF and ramdisk checkers.
    if __package__:
        from . import check_modules
    else:
        import check_modules
    out = build_output(path, android)
    check_modules.verify(path, out / "target/product/p3s/obj/KERNEL_OBJ/Module.symvers",
                         out / "host/linux-x86/bin/fsck.erofs")


def check_signature(path, android):
    """Use the system trust store that the on-device Updater checks."""
    out = build_output(path, android)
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


def needs_upload(client, key, size, sha256):
    target = dict(Bucket=BUCKET, Key=key)
    try:
        old = client.head_object(**target)
    except client.exceptions.ClientError as exc:
        if exc.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
            raise
        return True
    if old["Metadata"].get("sha256") != sha256 or old["ContentLength"] != size:
        raise ValueError(f"Refusing to replace {key}")
    return False


def upload_zip(client, path, entry):
    """Upload a single ROM as parallel parts. Never replace an existing release."""
    key = entry["download"].removeprefix(BASE + "/")
    if needs_upload(client, key, entry["size"], entry["sha256"]):
        print("=== Uploading to Cloudflare R2 ===", file=sys.stderr, flush=True)
        print(f"Sending {path.name}", file=sys.stderr, flush=True)
        upload_file(client, path, key, entry["sha256"], TransferMeter(entry["size"]))


def upload_file(client, path, key, sha256, meter):
    workers = int(os.environ.get("EVO_R2_WORKERS", "4"))
    if not 1 <= workers <= 16:
        raise ValueError("EVO_R2_WORKERS must be between 1 and 16")
    size = path.stat().st_size
    target = dict(Bucket=BUCKET, Key=key)
    content_type = {".zip": "application/zip", ".tar": "application/x-tar",
                    ".json": "application/json", "": "text/plain"}.get(path.suffix, "application/octet-stream")
    headers = dict(ContentType=content_type, Metadata={"sha256": sha256},
                   ContentDisposition=f'attachment; filename="{path.name}"',
                   CacheControl="public, max-age=31536000, immutable")
    if size < PART and path.suffix != ".zip":
        data = path.read_bytes()
        if len(data) != size or hashlib.sha256(data).hexdigest() != sha256:
            raise ValueError(f"Release file changed before upload: {path.name}")
        checksum = base64.b64encode(hashlib.md5(data, usedforsecurity=False).digest()).decode()
        with UploadBody(data, meter, (key, 1)) as body:
            client.put_object(**target, **headers, Body=body, ContentMD5=checksum, IfNoneMatch="*")
        return
    upload = client.create_multipart_upload(**target, **headers)
    params = dict(**target, UploadId=upload["UploadId"])

    def send(number, data):
        checksum = base64.b64encode(hashlib.md5(data, usedforsecurity=False).digest()).decode()
        with UploadBody(data, meter, (key, number)) as body:
            response = client.upload_part(**params, PartNumber=number, Body=body, ContentMD5=checksum)
        return dict(PartNumber=number, ETag=response["ETag"])

    try:
        # Stream the local file once, in disk order. Keep at most one part per
        # worker in flight and hash the exact bytes supplied to the SDK. A changed
        # source must never complete under a previously approved digest.
        parts, pending = [], deque()
        digest = hashlib.sha256()
        with path.open("rb") as source, concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            for number, start in enumerate(range(0, size, PART), 1):
                data = source.read(min(size - start, PART))
                if len(data) != min(size - start, PART):
                    raise ValueError(f"Truncated release file: {path.name}")
                digest.update(data)
                pending.append(pool.submit(send, number, data))
                if len(pending) == workers:
                    parts.append(pending.popleft().result())
            if source.read(1) or digest.hexdigest() != sha256:
                raise ValueError(f"Release file changed before upload: {path.name}")
            parts.extend(job.result() for job in pending)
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
        current = json.load(old["Body"])["response"][0]
        validate_successor(current, entry)
        # Retrying a CDN-only step must not remove an already verified mirror.
        if (current["sha256"] == entry["sha256"] and current["filename"] == entry["filename"]
                and current.get("cdn_files") and current.get("mirrors") and entry.get("mirrors") == []):
            mirror = entry["download"].replace(BASE + "/", "https://downloads.sourceforge.net/project/evolutionx-p3s/")
            if current["mirrors"] != [mirror]:
                raise ValueError("Unexpected existing mirror")
            entry.update(mirrors=[mirror], cdn_files=True)
        condition = {"IfMatch": old["ETag"]}
    return target, condition


IMAGES = ("boot.img", "dtbo.img", "recovery.img", "vbmeta.img", "vendor_boot.img")
ODIN = "recovery-vbmeta-odin.tar"


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def cdn_files(path, entry, scratch):
    """Produce the ancillary files for one release without changing the product directory."""
    variant = variant_for(path)
    # The immutable JSON in each release folder describes the CDN. Only the
    # live, conditional feed is changed when the SourceForge copy is verified.
    snapshot = dict(entry)
    if path.name != LEGACY:
        snapshot["mirrors"] = []
        snapshot.pop("cdn_files", None)
    metadata = scratch / f"{variant}.json"
    metadata.write_text(json.dumps({"response": [snapshot]}, indent=2) + "\n")
    tag = entry["download"].split("/")[-2]
    pin = ROOT / "ota/checksums" / f"{tag}.sha256"
    odin = scratch / ODIN
    original = path.parent / ODIN
    if (pin.is_file() and original.is_file() and not original.is_symlink()
            and file_hash(original) + "  " + ODIN in pin.read_text().splitlines()):
        shutil.copyfile(original, odin)
    else:
        # Stable bytes across staging hosts even when ownership or mtimes differ.
        subprocess.run(["tar", "-H", "ustar", "--numeric-owner", "--owner=0", "--group=0", "--mtime=@0",
                        "--mode=0644", "-h", "-C", path.parent, "-cf", odin,
                        "recovery.img", "vbmeta.img"], check=True)
    files = [odin, *(path.parent / image for image in IMAGES), metadata]
    hashes = {item: file_hash(item) for item in files}
    sums = scratch / "SHA256SUMS"
    sums.write_text(f"{entry['sha256']}  {path.name}\n" +
                    "".join(f"{digest}  {item.name}\n" for item, digest in hashes.items()))
    if pin.exists() and pin.read_bytes() != sums.read_bytes():
        raise ValueError(f"Files differ from the reviewed checksums for {tag}")
    hashes[sums] = file_hash(sums)
    return hashes


def upload_bundle(client, prefix, files):
    """Check every destination first. Send one file at a time and verify at R2."""
    missing = [p for p, digest in files.items()
               if needs_upload(client, prefix + p.name, p.stat().st_size, digest)]
    if missing:
        meter = TransferMeter(sum(p.stat().st_size for p in missing))
        print("=== Uploading to Cloudflare R2 ===", file=sys.stderr, flush=True)
        for item in missing:
            print(f"Sending {item.name}", file=sys.stderr, flush=True)
            upload_file(client, item, prefix + item.name, files[item], meter)
    print("=== Verifying Cloudflare R2 ===", file=sys.stderr, flush=True)
    for item, digest in files.items():
        if needs_upload(client, prefix + item.name, item.stat().st_size, digest):
            raise ValueError(f"Missing R2 object after upload: {item.name}")
        print(f"Verified {item.name} at R2", file=sys.stderr, flush=True)


def bundle_files(path, entry, scratch):
    return {path: entry["sha256"], **cdn_files(path, entry, scratch)}


def stage_files(path, entry, dest):
    """Stage the exact CDN snapshot with local references to large existing images."""
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "files"
        stage.mkdir()
        for item in bundle_files(path, entry, stage):
            if item.parent != stage:
                (stage / item.name).symlink_to(item.resolve(strict=True))
        stage.rename(dest)


def publish(client, path, entry, notes, *, stage_only=False, cdn_only=False):
    entry = dict(entry)
    target, condition = publication_target(client, path, entry, notes)
    if path.name == LEGACY or (stage_only and not cdn_only):
        if not stage_only:
            check_remote(entry["mirrors"][0], path)
        upload_zip(client, path, entry)
        key = entry["download"].removeprefix(BASE + "/")
        if needs_upload(client, key, entry["size"], entry["sha256"]):
            raise ValueError("The CDN ZIP was not stored")
        check_remote(entry["download"], path)
    else:
        prefix = entry["download"].removeprefix(BASE + "/").removesuffix(path.name)
        # Finish all local validation (including any pinned manifest) before writing to R2.
        with tempfile.TemporaryDirectory() as directory:
            files = bundle_files(path, entry, Path(directory))
            if not cdn_only:
                print("=== Verifying SourceForge files ===", file=sys.stderr, flush=True)
                mirror = entry["mirrors"][0].removesuffix(path.name)
                for item in files:
                    check_remote(mirror + item.name, item)
                entry["cdn_files"] = True
            upload_bundle(client, prefix, files)
            for item in files:
                check_remote(BASE + "/" + prefix + item.name, item)
    if not stage_only:
        promote_feed(client, target, condition, entry, notes)


def promote_feed(client, target, condition, entry, notes):
    """Publish the verified release record with a conditional R2 write."""
    print("=== Publishing update feed ===", file=sys.stderr, flush=True)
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
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--stage-files", type=Path, help="Stage the exact file set locally without publishing")
    action.add_argument("--stage-zip", action="store_true",
                        help="Upload and check only the immutable CDN ZIP, leaving the feed unchanged")
    action.add_argument("--stage-cdn", action="store_true",
                        help="Check and upload a full CDN bundle without promoting its feed")
    action.add_argument("--publish-cdn", action="store_true",
                        help="Publish a full CDN bundle without advertising an unverified mirror")
    action.add_argument("--preflight", action="store_true",
                        help="Check signing, changelog, R2 access and release order without publishing")
    action.add_argument("--publish", action="store_true", help="Upload and promote this release on R2")
    args = cli.parse_args()
    if args.zip.is_dir():
        # Use the exact ZIP named by the Android build, never the newest mtime.
        filename = json.loads((args.zip / "p3s.json").read_text())["response"][0]["filename"]
        if not NAME.fullmatch(filename):
            cli.error("Unexpected stable ROM filename")
        args.zip = args.zip / filename
    cdn_only = args.stage_cdn or args.publish_cdn
    cloud = args.publish or args.stage_zip or args.preflight or cdn_only
    if cloud:
        print("=== Checking Cloudflare release ===", file=sys.stderr, flush=True)
    entry = release(args.zip)
    if cdn_only:
        if args.zip.name == LEGACY:
            cli.error("The legacy release must keep its original path and mirror")
        entry["mirrors"] = []
    if args.check_images or cdn_only or args.stage_files or args.publish or args.preflight:
        check_images(args.zip)
    if args.verify or cloud:
        android = Path(os.environ["EVO_ROOT"])
        check_signature(args.zip, android)
        if args.zip.name != LEGACY:
            check_module_set(args.zip, android)
    if args.stage_files:
        if args.output:
            cli.error("--stage-files already writes its own JSON")
        stage_files(args.zip, entry, args.stage_files)
        return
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
    if cloud:
        default = ROOT / f"ota/changelogs/{variant_for(args.zip)}.txt"
        notes = (args.changelog or default).read_text().strip()
        with closing(r2()) as client:
            if args.preflight:
                publication_target(client, args.zip, entry, notes)
                if args.zip.name != LEGACY:
                    prefix = entry["download"].removeprefix(BASE + "/").removesuffix(args.zip.name)
                    with tempfile.TemporaryDirectory() as tmpdir:
                        files = bundle_files(args.zip, entry, Path(tmpdir))
                        for item, digest in files.items():
                            needs_upload(client, prefix + item.name, item.stat().st_size, digest)
            else:
                publish(client, args.zip, entry, notes,
                        stage_only=args.stage_zip or args.stage_cdn, cdn_only=cdn_only)


if __name__ == "__main__":
    main()
