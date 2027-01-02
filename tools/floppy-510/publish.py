#!/usr/bin/env python3
"""Stage or upload the experimental 5.10 files. Stable feeds are never written.

`stage` checks the local ZIPs and writes ota/experimental.json, which the Worker
ships with. `upload` sends the same bytes to R2 and refuses to replace any
object. Nothing under builds/ is read for writing or changed.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts import ota  # noqa: E402
from scripts.transfers import TransferMeter  # noqa: E402

CATALOG = ROOT / "ota/experimental.json"


def one(directory, pattern):
    found = list(directory.glob(pattern))
    if len(found) != 1:
        raise ValueError(f"Expected one {pattern} in {directory}")
    return found[0]


def stage(args):
    catalog = {}
    for variant, model in ota.MODELS.items():
        full = one(args.roms / variant / "artifacts", "Experimental-*.zip")
        if ota.file_hash(full) != full.with_name(full.name + ".sha256").read_text().split()[0]:
            raise ValueError(f"{full.name} does not match its checksum")
        with ZipFile(full) as archive:
            metadata = archive.read("META-INF/com/android/metadata").decode()
        stamp = int(dict(line.split("=", 1) for line in metadata.splitlines() if line)["post-timestamp"])
        day = datetime.fromtimestamp(stamp, timezone.utc).strftime("%Y%m%d")
        # The installed Updater only accepts this name and path. Browsers are
        # given the Experimental- name by the Worker.
        name = f"EvolutionX-17.0-{day}-{variant}-12.5-Unofficial.zip"
        link = args.output / variant / name
        link.parent.mkdir(parents=True)
        link.symlink_to(full.resolve())
        entry = ota.release(link)
        entry["mirrors"] = []
        saved = f"Experimental-EvolutionX-17-{model}-5.10-{day}.zip"
        kernel = one(args.kernels / variant, "Experimental-FloppyKernel-*.zip")
        restore = one(args.kernels / variant, "Restore-Kernel-*.zip")
        files = {path.name: ota.file_hash(path) for path in (kernel, restore)}
        sums = link.parent / "SHA256SUMS"
        sums.write_text("".join(f"{sha}  {n}\n" for n, sha in {saved: entry["sha256"], **files}.items()))
        files["SHA256SUMS"] = ota.file_hash(sums)
        for path in (kernel, restore):
            (link.parent / path.name).symlink_to(path.resolve())
        stable = (ROOT / f"ota/checksums/v12.5-20261229-{variant}.sha256").read_text()
        base = next(row.split()[0] for row in stable.splitlines() if row.endswith("Unofficial.zip"))
        catalog[variant] = {"base": base, "folder": f"{variant}/experimental/{day}",
                            "saved": saved, "files": files, "ota": entry}
    CATALOG.write_text(json.dumps(catalog, indent=2) + "\n")
    print(f"Staged {args.output} and wrote {CATALOG}")


def upload(args):
    client = ota.r2()
    catalog = json.loads(CATALOG.read_text())
    plan = []
    for variant, record in catalog.items():
        directory = args.staging / variant
        entry = record["ota"]
        items = [(directory / entry["filename"], entry["download"].removeprefix(ota.BASE + "/"), entry["sha256"])]
        items += [(directory / name, f"{record['folder']}/{name}", sha) for name, sha in record["files"].items()]
        for path, key, sha in items:
            if key.startswith("builds/") or ota.file_hash(path) != sha:
                raise ValueError(f"Refusing {key}")
            plan.append((path, key, sha))
    # Check every destination before sending anything.
    missing = [(p, k, s) for p, k, s in plan if ota.needs_upload(client, k, p.stat().st_size, s)]
    meter = TransferMeter(sum(p.stat().st_size for p, _, _ in missing))
    print("=== Uploading to Cloudflare R2 ===", file=sys.stderr, flush=True)
    for path, key, sha in missing:
        print(f"Sending {path.name}", file=sys.stderr, flush=True)
        ota.upload_file(client, path, key, sha, meter)
    for path, key, sha in plan:
        if ota.needs_upload(client, key, path.stat().st_size, sha):
            raise ValueError(f"Not stored: {key}")
        print(f"Verified {key}")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(required=True)
    command = commands.add_parser("stage")
    command.add_argument("--roms", type=Path, required=True, help="Directory holding <variant>/artifacts")
    command.add_argument("--kernels", type=Path, required=True, help="Directory holding <variant> flashable ZIPs")
    command.add_argument("--output", type=Path, required=True, help="New staging directory")
    command.set_defaults(run=stage)
    command = commands.add_parser("upload")
    command.add_argument("staging", type=Path)
    command.set_defaults(run=upload)
    args = cli.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
