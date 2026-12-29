#!/usr/bin/env python3
"""Stage a verified CDN release in a new directory on an authorized relay.

The normal publisher uses local files. This command explicitly downloads
the full bundle, one file at a time, using the repository's trusted hashes.
"""

import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
from http.client import HTTPException
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request, build_opener

if __package__:
    from . import ota
    from .transfers import TransferMeter
else:
    import ota
    from transfers import TransferMeter

BLOCK = 8 * 1024 * 1024  # Same cacheable ranges as the on-device Updater.
WORKERS = 4


def manifest(tag):
    match = re.fullmatch(r"v12\.5-([0-9]{8})-(p3s|p3sks)", tag)
    if not match:
        raise ValueError("Expected v12.5-YYYYMMDD-p3s or v12.5-YYYYMMDD-p3sks")
    day, variant = match.groups()
    datetime.strptime(day, "%Y%m%d")
    zip_name = f"EvolutionX-17.0-{day}-{variant}-12.5-Unofficial.zip"
    expected = {zip_name, ota.ODIN, *ota.IMAGES, f"{variant}.json"}
    pin = (ota.ROOT / "ota/checksums" / f"{tag}.sha256").read_bytes()
    files = {}
    for line in pin.decode("ascii").splitlines():
        digest, _, name = line.partition("  ")
        if name not in expected or name in files or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError(f"Unexpected entry in {tag} checksum list")
        files[name] = digest
    if files.keys() != expected:
        raise ValueError(f"Incomplete checksum list for {tag}")
    return variant, {"SHA256SUMS": hashlib.sha256(pin).hexdigest(), **files}


def request(url, method, headers, check):
    for attempt in range(5):
        req = Request(url, method=method, headers={
            "User-Agent": ota.AGENT, "Accept-Encoding": "identity", **headers,
        })
        try:
            with build_opener(ota.HeadOnly).open(req, timeout=60) as reply:
                if reply.url != url or reply.headers.get("Content-Encoding", "identity") != "identity":
                    raise ValueError("Unexpected redirect or encoding from CDN")
                return check(reply)
        except (OSError, HTTPException) as exc:
            if isinstance(exc, HTTPError) and exc.code not in (408, 429, 500, 502, 503, 504):
                raise
            if attempt == 4:
                raise
            time.sleep(2 ** attempt)


def metadata(url):
    def check(reply):
        size = int(reply.headers.get("Content-Length", "0"))
        etag = reply.headers.get("ETag")
        name = url.rsplit("/", 1)[1]
        if (reply.status != 200 or size < 1 or not etag
                or reply.headers.get("Content-Disposition") != f'attachment; filename="{name}"'):
            raise ValueError(f"Invalid CDN metadata for {name}")
        return size, etag

    return request(url, "HEAD", {}, check)


def read_block(url, size, etag, start, meter):
    end = min(start + BLOCK, size) - 1
    length = end + 1 - start

    def check(reply):
        if (reply.status != 206 or reply.headers.get("ETag") != etag
                or reply.headers.get("Content-Range") != f"bytes {start}-{end}/{size}"
                or int(reply.headers.get("Content-Length", "-1")) != length):
            raise ValueError(f"Unexpected byte range for {url}")
        data = bytearray()
        while len(data) < length:
            chunk = reply.read(min(length - len(data), 256 * 1024))
            if not chunk:
                raise OSError("Truncated CDN response")
            data.extend(chunk)
            meter.update((url, start), len(data))
        return data

    return request(url, "GET", {"Range": f"bytes={start}-{end}", "If-Range": etag}, check)


def download(tag, directory):
    variant, hashes = manifest(tag)
    base = f"{ota.BASE}/{variant}/{tag}/"
    print("=== Checking Cloudflare release ===", file=sys.stderr, flush=True)
    info = {name: metadata(base + name) for name in hashes}
    meter = TransferMeter(sum(size for size, _ in info.values()))
    print("=== Downloading from Cloudflare R2 ===", file=sys.stderr, flush=True)
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for name, digest in hashes.items():
            print(f"Receiving {name}", file=sys.stderr, flush=True)
            size, etag = info[name]
            verified = hashlib.sha256()
            pending = deque()
            # Bounded read-ahead for one file. Hash in order even if ranges
            # finish out of order, then start the next artifact.
            with (directory / name).open("xb") as output:
                for start in range(0, size, BLOCK):
                    pending.append(pool.submit(read_block, base + name, size, etag, start, meter))
                    if len(pending) == WORKERS:
                        data = pending.popleft().result()
                        verified.update(data)
                        output.write(data)
                for future in pending:
                    data = future.result()
                    verified.update(data)
                    output.write(data)
            if verified.hexdigest() != digest:
                raise ValueError(f"SHA-256 mismatch for {name}")
            print(f"Verified {name} ({size} bytes)", file=sys.stderr, flush=True)
    if meter.done != meter.total:
        raise ValueError("Incomplete CDN download")
    print("=== Checking download checksum ===", file=sys.stderr, flush=True)
    print(f"Verified {len(hashes)} files for {tag}, {meter.done} bytes", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("--output", type=Path, required=True, help="New directory for the complete verified bundle")
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("The output directory already exists")
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        staging = Path(tmp) / "bundle"
        staging.mkdir(mode=0o700)
        download(args.tag, staging)
        staging.rename(args.output)


if __name__ == "__main__":
    main()
