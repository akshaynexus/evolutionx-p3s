#!/usr/bin/env python3
"""Verify the actual packages and recovery trust before staging a signed ROM."""
import argparse
import hashlib
from io import BytesIO
import os
from pathlib import Path
import re
import shutil
import ssl
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts import ota, check_boot  # noqa: E402
from tools.signing import keys  # noqa: E402

# Public SHA-256 of the release certificate, independent of the signing host.
RELEASE_CERT = "574b85aca3b15cc261163f96e7bd065da0294e8be88b5d94b7d7d743f2a13665"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fingerprint(pem):
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem.decode())).hexdigest()


def trust(data):
    with ZipFile(BytesIO(data)) as store:
        certs = [fingerprint(store.read(n)) for n in store.infolist() if not n.is_dir()]
        require(certs == [RELEASE_CERT], 'Wrong or additional trusted OTA certificate')


def standalone_vbmeta(data):
    # Match build/make/core/Makefile's build-vbmetaimage-target. A full
    # VBMETA_MAX_SIZE read must work with the standalone Odin/Heimdall file.
    require(data.startswith(b'AVB0') and 256 <= len(data) <= 65536, 'Invalid standalone vbmeta size or header')
    return data.ljust(65536, b'\0')


def recovery_trust(image):
    require(image[:8] == b'ANDROID!' and struct.unpack_from('<I', image, 40)[0] == 2,
            'Expected p3s recovery v2')
    kernel, _, size = struct.unpack_from('<III', image, 8)
    start = 4096 + ((kernel + 4095) // 4096) * 4096
    files = dict(check_boot.ramdisk_files(image[start:start + size], 192 << 20))
    stores = [data for name, data in files.items() if name.endswith('/otacerts.zip')]
    require(len(stores) == 1, 'Missing or extra OTA store in recovery image')
    trust(stores[0])
    keys.require_verifier(files.get('system/bin/recovery', b''))


def verify_ota(path, cert, tools):
    require(fingerprint(cert.read_bytes()) == RELEASE_CERT, 'Unexpected OTA release key')
    with ZipFile(path) as z:
        require(fingerprint(z.read('META-INF/com/android/otacert')) == RELEASE_CERT, 'Unexpected OTA signer')
    subprocess.run([tools / 'check_ota_package_signature', cert, path], check=True)


def check_partition(rom, name, image):
    """Match every block of a full p3s OTA to the image checked by avbtool."""
    lines = rom.read(name + '.transfer.list').decode().splitlines()
    end = 0
    for command in lines[4:]:
        span = re.fullmatch(r'new 2,(\d+),(\d+)', command)
        require(span and int(span[1]) == end and int(span[2]) > end, 'Unexpected block map for ' + name)
        end = int(span[2])
    require(lines[:4] == ['4', str(end), '0', '0'] and end * 4096 == image.stat().st_size,
            'Wrong block count for ' + name)
    with rom.open(name + '.new.dat') as data, image.open('rb') as expected:
        for block in iter(lambda: expected.read(1024 * 1024), b''):
            require(data.read(len(block)) == block, 'Wrong OTA partition data for ' + name)
        require(not data.read(1), 'Trailing OTA partition data for ' + name)


def check_installed_updater(tmp, tools, updater):
    # Verify what phones will actually read, including the packed file systems.
    tree = tmp / 'system-root'
    subprocess.run([tools / 'fsck.erofs', '--no-preserve', '--extract=' + str(tree), tmp / 'system.img'],
                   check=True, stdout=subprocess.DEVNULL)
    stores = list(tree.rglob('otacerts.zip'))
    require(len(stores) == 1 and stores[0].relative_to(tree).as_posix() == 'system/etc/security/otacerts.zip',
            'Unexpected OTA trust store in system image')
    trust(stores[0].read_bytes())
    apk = subprocess.check_output(['debugfs', '-R', 'cat /priv-app/Updater/Updater.apk', tmp / 'system_ext.img'])
    require(apk == updater.read_bytes(), 'Wrong Updater installed in system_ext')


def check_installed_vendor(tmp, tools):
    """Check the display and fingerprint changes in the actual vendor filesystem."""
    tree = tmp / 'vendor-root'
    subprocess.run([tools / 'fsck.erofs', '--no-preserve', '--extract=' + str(tree), tmp / 'vendor.img'],
                   check=True, stdout=subprocess.DEVNULL)
    display = (tree / 'lib64/libexynosdisplay.so').read_bytes()
    require(b'DECON reports %ux%u after requesting %ux%u' in display and
            b'Could not restore %ux%u after failed mode change' in display,
            'Missing resolution change in installed Exynos composer')
    rules = (tree / 'etc/ueventd.rc').read_text()
    for node in ('fd', 'ipc'):
        require(re.search(rf'^/dev/qbt2000_{node}\s+0660\s+system\s+system$', rules, re.M),
                f'Missing fingerprint rule for {node}')
    print('Verified installed display library', hashlib.sha256(display).hexdigest(), flush=True)


def check_packages(z, unsigned, keydir, android, tools, tmp):
    apkcerts, apexkeys = keys.read_meta(unsigned)
    certs, apexes = keys.parse_certs(apkcerts, apexkeys)
    apkmap = dict(re.findall(r'name="([^"]+)" certificate="([^"]+)"', apkcerts))
    replacements = {
        fingerprint((android / (name + '.x509.pem')).read_bytes()):
        fingerprint((keydir / (keys.key_name(name) + '.x509.pem')).read_bytes())
        for name in certs
    }
    require(not set(replacements).intersection(replacements.values()), 'Reused public package certificate')
    # The platform signature selects SELinux domains. Verify each mapping
    # against the original policy, including unchanged vendor signers.
    def signers(xml):
        return [hashlib.sha256(bytes.fromhex(n.attrib['signature'])).hexdigest()
                for n in ET.fromstring(xml).iter('signer')]

    def installed(archive):
        return {p for p in archive.namelist()
                if p.startswith(('SYSTEM/', 'SYSTEM_EXT/', 'VENDOR/', 'PRODUCT/', 'ODM/'))
                and p.endswith(('.apk', '.apex', '.capex'))}

    packages = installed(z)
    with ZipFile(unsigned) as source:
        require(packages == installed(source), 'Installed package set changed during signing')
        policies = [p for p in source.namelist() if p.endswith('mac_permissions.xml')]
        require('SYSTEM/etc/selinux/plat_mac_permissions.xml' in policies, 'Missing platform SELinux policy')
        for policy in policies:
            expected = [replacements.get(old, old) for old in signers(source.read(policy))]
            require(signers(z.read(policy)) == expected, 'Wrong package signers in ' + policy)
    cmd = ['java', '-Xmx768m', '-cp', tools.parent / 'framework/apksigner.jar',
           Path(__file__).with_name('VerifyPackages.java').resolve()]
    counts = {'apk': 0, 'apex': 0, 'presigned': 0}
    with ZipFile(unsigned) as source, subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as java:
        def verify(data, name, expected):
            package = tmp / 'check.apk'
            package.write_bytes(data)
            print(package, file=java.stdin, flush=True)
            actual = java.stdout.readline().strip()
            require(re.fullmatch('[0-9a-f]{64}', actual) and actual not in replacements, f'Bad signature on {name}')
            if expected:
                require(actual == fingerprint((keydir / (expected + '.x509.pem')).read_bytes()),
                        f'Wrong signing certificate on {name}')

        try:
            for path in sorted(packages):
                data = z.read(path)
                original = data
                name = Path(path).name.replace('.capex', '.apex')
                if name.endswith('.apk'):
                    old = apkmap[name].removesuffix('.x509.pem')
                    require(old == 'PRESIGNED' or old in certs, f'Unmapped APK {name}')
                    expected = keys.key_name(old) if old in certs else None
                    counts['apk'] += 1
                else:
                    expected = keys.apex_key_name(name) if name in apexes else None
                    counts['apex'] += 1
                    if path.endswith('.capex'):
                        verify(data, path, expected)
                        with ZipFile(BytesIO(data)) as capex:
                            data = capex.read('original_apex')
                    if expected:
                        with ZipFile(BytesIO(data)) as apex:
                            payload = tmp / 'apex_payload.img'
                            payload.write_bytes(apex.read('apex_payload.img'))
                            key = keydir / (expected + '.pem')
                            public = tmp / 'apex_pubkey'
                            subprocess.run([tools / 'avbtool', 'extract_public_key', '--key', key,
                                            '--output', public], check=True)
                            require(apex.read('apex_pubkey') == public.read_bytes(), f'Wrong APEX public key on {name}')
                            subprocess.run([tools / 'avbtool', 'verify_image', '--image', payload, '--key', key],
                                           check=True, stdout=subprocess.DEVNULL)
                verify(data, name, expected)
                if expected is None:
                    with source.open(path) as src:
                        require(hashlib.file_digest(src, 'sha256').digest() == hashlib.sha256(original).digest(),
                                'Presigned package changed during signing: ' + path)
                    counts['presigned'] += 1
        finally:
            java.stdin.close()
        require(java.wait() == 0 and counts['apk'] and counts['apex'], 'Package checks failed')
    print('Verified package signatures', counts, flush=True)


def verify(path, signed, unsigned, keydir, android, tools):
    variant = ota.variant_for(path)
    with ZipFile(path) as archive:
        recovery_trust(archive.read('recovery.img'))
    verify_ota(path, keydir / 'releasekey.x509.pem', tools)
    entry = ota.release(path)
    with ZipFile(path) as rom, ZipFile(signed) as z, tempfile.TemporaryDirectory(dir=path.parent) as td:
        tmp = Path(td)
        require(keys.rom_name(z.read('PRODUCT/etc/build.prop').decode()) + '.zip' == path.name,
                'Wrong product build version')
        system = z.read('SYSTEM/build.prop').decode().splitlines()
        for prop in ('ro.build.tags=release-keys', 'ro.product.system.model=' + ota.MODELS[variant],
                     'evolution.updater.uri=' + keys.FEED, 'ro.build.date.utc=' + str(entry['timestamp'])):
            require(prop in system, 'Missing ' + prop)
        stores = [name for name in z.namelist() if name.endswith('/otacerts.zip')]
        require('SYSTEM/etc/security/otacerts.zip' in stores and any(n.startswith('RECOVERY/') for n in stores),
                'Missing system or recovery OTA certificates')
        for name in stores:
            trust(z.read(name))
        recovery_trust(z.read('OTA/recovery-two-step.img'))
        require(rom.read('recovery.img') == z.read('VENDOR/etc/recovery.img'),
                'Vendor recovery restore would install another recovery')
        updater = tmp / 'Updater.apk'
        updater.write_bytes(z.read('SYSTEM_EXT/priv-app/Updater/Updater.apk'))
        resources = subprocess.check_output([tools / 'aapt2', 'dump', 'resources', updater], text=True)
        require(keys.FEED in resources and 'appaiproxy.com/signed/changelogs/' in resources
                and 'appaiproxy.com/builds/' not in resources, 'Wrong Updater resources')
        with ZipFile(updater) as app:
            require(any(b'appaiproxy.com/signed/' in app.read(n) for n in app.namelist() if n.endswith('.dex')),
                    'Missing signed download path in Updater')
        for name in ota.IMAGES:
            target = tmp / name
            data = rom.read(name)
            require(data == z.read('IMAGES/' + name), 'Image mismatch for ' + name)
            target.write_bytes(standalone_vbmeta(data) if name == 'vbmeta.img' else data)
            cmd = [tools / 'avbtool', 'verify_image', '--image', target]
            if target.stem in keys.AVB:
                cmd += ['--key', keydir / ('avb_' + target.stem + '.pem')]
            if target.stem != 'vbmeta':
                subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
        # vbmeta includes descriptors for every dynamic partition.
        for name in ('system', 'system_ext', 'vendor', 'product', 'odm', 'vendor_dlkm'):
            with z.open('IMAGES/' + name + '.img') as source, (tmp / (name + '.img')).open('wb') as dest:
                shutil.copyfileobj(source, dest, 1024 * 1024)
            check_partition(rom, name, tmp / (name + '.img'))
        subprocess.run([tools / 'avbtool', 'verify_image', '--image', tmp / 'vbmeta.img',
                        '--key', keydir / 'avb_vbmeta.pem'], check=True)
        check_installed_updater(tmp, tools, updater)
        check_installed_vendor(tmp, tools)
        print('OTA signature, recovery, model, feed, AVB images and fingerprint rules verified', flush=True)
        check_packages(z, unsigned, keydir, android, tools, tmp)
        for name in ota.IMAGES:
            dest = path.parent / name
            if dest.exists():
                require(ota.file_hash(dest) == ota.file_hash(tmp / name), f'Existing {name} differs')
            else:
                os.link(tmp / name, dest)
    ota.check_images(path)
    print('Verified', entry['filename'], entry['sha256'])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('rom', type=Path)
    cli.add_argument('unsigned', type=Path)
    cli.add_argument('--keys', type=Path, default=Path.home() / '.android-certs-evox-p3s')
    cli.add_argument('--android', type=Path, default=Path.home() / 'builds/evox-cnb')
    cli.add_argument('--tools', type=Path, required=True)
    args = cli.parse_args()
    rom = args.rom.resolve()
    signed = rom.with_name(rom.stem + '-target_files.zip')
    verify(rom, signed, args.unsigned, args.keys, args.android, args.tools.resolve())
