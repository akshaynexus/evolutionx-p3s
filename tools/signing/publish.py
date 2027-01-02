#!/usr/bin/env python3
"""Stage the private-key channel locally, then upload only its pinned objects."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
from urllib.request import Request, build_opener
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts import ota  # noqa: E402
from tools.signing.verify_release import standalone_vbmeta, verify_ota  # noqa: E402

CATALOG = ROOT / 'ota/signed.json'


def notes(variant, day, patch):
    return f"""Evolution X 12.5 · Android 17 · {ota.MODELS[variant]} · {day}
Google apps included · Android security patch {patch}

• Play Integrity: drops the local keystore ID-error patch so Evolution X's upstream TrickyStore fallback works on Samsung Keymaster, and stops forcing PIF/TrickyStore off by default.
• Calls & hotspot: includes LineageOS ImsStack VoLTE with Samsung radio fixes, plus WPA3 and 5 GHz channel 149 hotspot support.
• Root stays optional. The separate KernelSU Next folder includes the app-removal module; optional S21 Ultra Fox recovery is also available on the download page.

None of these changes has been tested on a phone, and the radio library change also affects ordinary calls, SMS and mobile data. If VoLTE does not appear, check the VoLTE switch in the SIM settings and reset the APNs to default. Previously saved PIF/TrickyStore settings take precedence after an upgrade. Reports on Play Integrity, calls, SMS and hotspot are welcome.

From a January 2 or January 3 private-key build, update in Settings → System → System updates (restore 5.4 / stock BOOT first if on 5.10 or KernelSU). The December Updater cannot verify this ZIP. For the recommended clean install from December, back up off the phone, flash this build's recovery and vbmeta, format data in recovery and sideload the signed ROM. Formatting erases your data.

The ROM includes Linux 5.4. The separate Linux 5.10 alpha and restore ZIPs are for this exact build and include WPA3 Wi-Fi (SAE offload) and SSP fixes ported from 5.4.
"""


def kernel_names(variant, day):
    model = ota.MODELS[variant]
    return (f'Alpha-FloppyKernel-5.10-{model}-for-{day}.zip', f'Restore-Kernel-5.4-{model}-{day}.zip')


def signed_entry(path):
    entry = ota.release(path)
    entry['download'] = entry['download'].replace(ota.BASE + '/', ota.BASE + '/signed/', 1)
    entry['mirrors'] = []
    return entry


def stage(args):
    path = args.rom.resolve()
    variant = ota.variant_for(path)
    day = path.name.split('-')[2]
    cert = args.keys / 'releasekey.x509.pem'
    for archive in [path, *(args.kernels / name for name in kernel_names(variant, day))]:
        verify_ota(archive, cert, args.tools)
    ota.check_images(path)
    with ZipFile(path) as rom:
        if standalone_vbmeta(rom.read('vbmeta.img')) != (path.parent / 'vbmeta.img').read_bytes():
            raise ValueError('Standalone vbmeta must be the padded signed OTA image')
    entry = signed_entry(path)
    dest = path.parent / 'staged'
    if dest.exists():
        raise ValueError(f'Refusing to overwrite {dest}')
    with tempfile.TemporaryDirectory(dir=path.parent) as td:
        tmp = Path(td)
        files = {path: entry['sha256'], **ota.cdn_files(path, entry, tmp)}
        sums = tmp / 'SHA256SUMS'
        for name in kernel_names(variant, day):
            item = args.kernels / name
            files[item] = ota.file_hash(item)
            with sums.open('a') as out:
                out.write(f'{files[item]}  {name}\n')
        files[sums] = ota.file_hash(sums)
        for source in files:
            if source.parent != tmp:
                os.link(source, tmp / source.name)
        record = {'ota': entry, 'files': {p.name: sha for p, sha in files.items()},
                  'changelog': notes(variant, day, entry['os_patch_level'])}
        (tmp / 'record.json').write_text(json.dumps(record, indent=2, ensure_ascii=False) + '\n')
        tmp.rename(dest)
    print(f'Staged {variant} at {dest}')


def plan(directory, variant, record):
    entry = record['ota']
    name = entry['filename']
    match = ota.NAME.fullmatch(name)
    if not match or match[2] != variant:
        raise ValueError('Wrong signed variant')
    day = match[1]
    prefix = f'signed/{variant}/v12.5-{day}-{variant}/'
    if (entry['download'] != ota.BASE + '/' + prefix + name or entry.get('mirrors') != []
            or entry['sha256'] != record['files'].get(name) or not record['changelog'].strip()):
        raise ValueError('Unexpected release path, checksum or notes')
    expected = {name, *ota.IMAGES, ota.ODIN, f'{variant}.json', 'SHA256SUMS', *kernel_names(variant, day)}
    if set(record['files']) != expected:
        raise ValueError('Missing or unexpected file in signed release')
    files = {}
    for item, sha in record['files'].items():
        path = directory / item
        if path.is_symlink() or ota.file_hash(path) != sha:
            raise ValueError(f'Unexpected file or hash for {item}')
        files[path] = sha
    return prefix, files


def check_public(records, plans):
    """Check the actual Updater endpoints and every immutable CDN URL."""
    opener = build_opener(ota.HeadOnly)

    def get(key):
        url = ota.BASE + '/' + key
        with opener.open(Request(url, headers={'User-Agent': ota.AGENT}), timeout=45) as response:
            if response.status != 200 or response.url != url:
                raise ValueError(f'Unexpected response from {key}')
            return response.read(1 << 20)

    for variant, (prefix, files) in zip(records, plans, strict=True):
        record = records[variant]
        entry = record['ota']
        if json.loads(get(f'signed/{variant}.json')) != {'response': [entry]}:
            raise ValueError(f'Wrong Updater feed for {variant}')
        if get(f'signed/changelogs/{variant}.txt').decode() != record['changelog']:
            raise ValueError(f'Wrong signed changelog for {variant}')
        current = get(variant).decode()
        if (f'href="{entry["download"]}" class="primary"' not in current
                or f'href="/archive/{variant}"' not in current):
            raise ValueError(f'Wrong default download or missing archive link for {variant}')
        if get(f'signed/{variant}').decode() != current or (variant == 'p3s' and get('').decode() != current):
            raise ValueError(f'Download pages disagree for {variant}')
        archive = get(f'archive/{variant}').decode()
        legacy = json.loads(get(f'builds/{variant}.json'))['response']
        if (f'href="/{variant}"' not in archive or entry['download'] in archive
                or not legacy or f'href="{legacy[0]["download"]}" class="primary"' not in archive):
            raise ValueError(f'Wrong archived download or missing return link for {variant}')
        for item in files:
            ota.check_remote(ota.BASE + '/' + prefix + item.name, item)
            if item.name in ('SHA256SUMS', variant + '.json') and get(prefix + item.name) != item.read_bytes():
                raise ValueError(f'Remote {item.name} differs from local release')
        request = Request(entry['download'], headers={'Range': 'bytes=0-0', 'User-Agent': ota.AGENT})
        with opener.open(request, timeout=45) as response:
            if (response.status != 206 or response.headers.get('Content-Range') != f"bytes 0-0/{entry['size']}"
                    or response.read(2) != b'P'):
                raise ValueError(f'Invalid range response for {variant}')
        print(f'Checked {variant} pages, feed, changelog, {len(files)} public files and ROM range')


def publish(args):
    records, plans = {}, []
    previous = json.loads(CATALOG.read_text())
    for variant in ota.MODELS:
        dest = args.root / variant / 'staged'
        record = json.loads((dest / 'record.json').read_text())
        plans.append(plan(dest, variant, record))
        if previous.get(variant):
            ota.validate_successor(previous[variant]['ota'], record['ota'])
        records[variant] = record
    if args.command == 'catalog':
        CATALOG.write_text(json.dumps(records, indent=2, ensure_ascii=False) + '\n')
        print('Checked both releases and wrote', CATALOG)
        return
    if records != previous:
        raise ValueError('Staged data differs from the signed catalog')
    if args.command == 'check':
        return check_public(records, plans)
    client = ota.r2()
    for prefix, files in plans:
        ota.upload_bundle(client, prefix, files)
        print(f'Verified {len(files)} signed objects under {prefix}')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='command', required=True)
    s = sub.add_parser('stage')
    s.add_argument('rom', type=Path)
    s.add_argument('kernels', type=Path)
    s.add_argument('--tools', type=Path, required=True)
    s.add_argument('--keys', type=Path, required=True)
    for action in ('catalog', 'upload', 'check'):
        sub.add_parser(action).add_argument('root', type=Path)
    args = cli.parse_args()
    stage(args) if args.command == 'stage' else publish(args)
