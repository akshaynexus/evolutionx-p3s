#!/usr/bin/env python3
"""Create this project's private Android signing keys and re-sign target-files.

Keys live outside the checkout. Losing the release key prevents signing
updates that installed devices trust. Never overwrite an existing key.
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

SECURITY = 'build/make/target/product/security/'
# Test-only certificates. Nothing signed with them ships in the ROM.
TEST_CERT = re.compile(r'^(cts|development|platform_testing)/|/tests?/|/testdata/|test|Test')
RECOVERY_EXTRA = 'vendor/lineage/build/target/product/security/lineage'
CTS_SHIM = 'com.android.apex.cts.shim.apex'
SUBJECT = '/O=Evolution X p3s unofficial/CN='
# Builds signed with private keys read their own feed, never builds/ (test keys).
FEED = 'https://evolutionx.appaiproxy.com/signed/{device}.json'
ROM_NAME = re.compile(r'EvolutionX-17\.0-[0-9]{8}-p3s(ks)?-12\.5-Unofficial')
AVB = ('vbmeta', 'recovery')
REJECTION = b'Update signature verification failed. Installation stopped.'


def require_verifier(binary):
    if REJECTION not in binary:
        raise ValueError('Recovery lacks the mandatory ZIP signature check')


def parse_certs(apkcerts: str, apexkeys: str):
    """Return ({old certificate path}, {apex name: old container certificate path})."""
    certs = {m for m in re.findall(r'(?<![_\w])certificate="([^"]*)\.x509\.pem"', apkcerts)}
    apexes = {name: cert for name, cert in re.findall(
        r'name="([^"]+)".*?container_certificate="([^"]*)\.x509\.pem"', apexkeys)}
    # testkey-signed APEXes are real modules; other test certificates are not.
    certs = {c for c in certs if c.startswith(SECURITY) or not TEST_CERT.search(c)}
    certs.discard(SECURITY + 'cts_uicc_2021')
    # Unlike the Google prebuilts, this installed PRESIGNED compatibility
    # module has a public AOSP signer. Its two nested apps use testkey too.
    if re.search(r'^name="com\.android\.apex\.cts\.shim\.apex" ', apexkeys, re.M):
        apexes[CTS_SHIM] = SECURITY + 'testkey'
    return certs, apexes


def key_name(cert: str) -> str:
    return 'releasekey' if cert == SECURITY + 'testkey' else cert.rsplit('/', 1)[1]


def apex_key_name(apex: str) -> str:
    return apex.removesuffix('.apex')


def names_for(certs, apexes):
    """Key names to generate, refusing two different certificates with one name."""
    seen = {}
    for cert in certs:
        if seen.setdefault(key_name(cert), cert) != cert:
            raise SystemExit(f'Two certificates would share the key name {key_name(cert)}')
    containers = set(seen) | {'releasekey', 'platform', 'shared', 'media', 'networkstack',
                              'nfc', 'sdk_sandbox', 'bluetooth'}
    names = containers | {apex_key_name(n) for n in apexes}
    if any(not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', n) for n in names):
        raise SystemExit('Invalid key name in target files')
    return names


def read_meta(source: Path):
    """Read the certificate lists from a target-files zip or a product output directory."""
    if source.is_dir():
        inter = source / 'obj/PACKAGING'
        apk = next((inter / 'apkcerts_intermediates').glob('*-apkcerts.txt'))
        apex = inter / 'apexkeys_intermediates/apexkeys.txt'
        return apk.read_text(), apex.read_text()
    with zipfile.ZipFile(source) as z:
        return z.read('META/apkcerts.txt').decode(), z.read('META/apexkeys.txt').decode()


def openssl(*args):
    subprocess.run(['openssl', *map(str, args)], check=True, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)


def make_container(keys: Path, name: str):
    with tempfile.TemporaryDirectory(dir=keys) as tmp:
        pem = Path(tmp) / 'key.pem'
        cert, pk8 = Path(tmp) / 'cert', Path(tmp) / 'pk8'
        openssl('genrsa', '-f4', '-out', pem, '4096')
        openssl('req', '-new', '-x509', '-sha256', '-key', pem, '-out', cert,
                '-days', '10000', '-subj', SUBJECT + name)
        openssl('pkcs8', '-in', pem, '-topk8', '-outform', 'DER', '-out', pk8, '-nocrypt')
        os.link(pk8, keys / f'{name}.pk8')
        os.link(cert, keys / f'{name}.x509.pem')


def generate(source: Path, keys: Path):
    certs, apexes = parse_certs(*read_meta(source))
    os.umask(0o077)
    keys.mkdir(mode=0o700, parents=True, exist_ok=True)
    keys.chmod(0o700)
    made = 0
    for name in sorted(names_for(certs, apexes)):
        pair = [keys / f'{name}.pk8', keys / f'{name}.x509.pem']
        if not any(p.exists() for p in pair):
            make_container(keys, name)
            made += 1
        elif not all(p.exists() for p in pair):
            raise SystemExit(f'Half a key pair for {name}; restore it from the backup')
    for name in sorted({apex_key_name(n) for n in apexes} | {f'avb_{p}' for p in AVB}):
        payload = keys / f'{name}.pem'
        if not payload.exists():
            with tempfile.TemporaryDirectory(dir=keys) as tmp:
                partial = Path(tmp) / 'key.pem'
                openssl('genrsa', '-f4', '-out', partial, '4096')
                os.link(partial, payload)
            made += 1
    print(f'{made} new keys, {len(apexes)} APEX modules, stored in {keys}')


def sign_arguments(certs, apexes, keys: Path):
    args = ['-d', str(keys)]
    for cert in sorted(certs):
        args += ['-k', f'{cert}={keys / key_name(cert)}']
    for partition in AVB:
        args += [f'--avb_{partition}_key', str(keys / f'avb_{partition}.pem'),
                 f'--avb_{partition}_algorithm', 'SHA256_RSA4096']
    for apex in sorted(apexes):
        args += ['--extra_apks', f'{apex}={keys / apex_key_name(apex)}',
                 '--extra_apex_payload_key', f'{apex}={keys / (apex_key_name(apex) + ".pem")}']
    return args


def sign(source: Path, output: Path, keys: Path, tools: Path, android: Path):
    with zipfile.ZipFile(source) as z:
        require_verifier(z.read('RECOVERY/RAMDISK/system/bin/recovery'))
    certs, apexes = parse_certs(*read_meta(source))
    expected = {n + ext for n in names_for(certs, apexes) for ext in ('.pk8', '.x509.pem')}
    expected.update(apex_key_name(n) + '.pem' for n in apexes)
    expected.update(f'avb_{p}.pem' for p in AVB)
    missing = [n for n in sorted(expected) if not (keys / n).is_file()]
    if missing:
        raise SystemExit('Missing keys (run generate first): ' + ', '.join(missing))
    if output.exists():
        raise SystemExit(f'Refusing to overwrite {output}')
    if keys.stat().st_mode & 0o077 or any((keys / n).stat().st_mode & 0o077
                                         for n in expected if not n.endswith('.x509.pem')):
        raise SystemExit('Signing directory and private key files must be owner-only')
    # Releasetools reads the old certificates relative to its working directory
    # when rewriting SELinux policy. It also stores new certificate paths in
    # otacerts.zip, so give them a host-independent name.
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(tmp)
        for top in ('build', 'packages', 'vendor', 'external', 'system', 'frameworks', 'art', 'bionic', 'hardware'):
            (root / top).symlink_to(android / top)
        for old in certs:
            if not (root / (old + '.x509.pem')).is_file():
                raise SystemExit(f'Missing source certificate {old}')
        (root / 'release-keys').symlink_to(keys)
        subprocess.run([tools / 'sign_target_files_apks', '-o', '--threads', '3', '-p', tools.parent,
                        *sign_arguments(certs, apexes, Path('release-keys')),
                        source.resolve(), output.resolve()], cwd=root, check=True)


def set_feed(build_prop: str) -> str:
    kept = [l for l in build_prop.splitlines() if not l.startswith('evolution.updater.uri=')]
    return '\n'.join([*kept, f'evolution.updater.uri={FEED}']) + '\n'


def rom_name(build_prop: str) -> str:
    match = re.search(r'^ro\.evolution\.build\.version=(.*)$', build_prop, re.M)
    if not match or not ROM_NAME.fullmatch(match[1]):
        raise SystemExit('The product does not carry the expected Evolution X build version')
    return match[1]


def prepare(source: Path, prepared: Path):
    """Keep only the project's release key in both OTA trust stores."""
    with zipfile.ZipFile(source) as z:
        prop = set_feed(z.read('SYSTEM/build.prop').decode())
        misc = z.read('META/misc_info.txt').decode().splitlines()
        # When no OTA key is listed, releasetools maps the default system
        # certificate. Check that fallback as strictly as the explicit list.
        ota_keys = z.read('META/otakeys.txt').decode().split()
        if not ota_keys:
            defaults = [l.split('=', 1)[1] for l in misc if l.startswith('default_system_dev_certificate=')]
            ota_keys = [cert + '.x509.pem' for cert in defaults]
        if ota_keys != [SECURITY + 'testkey.x509.pem']:
            raise SystemExit('Unexpected OTA key list')
    for line in misc:
        if line.startswith(('extra_recovery_keys=', 'extra_ota_keys=')) and line != 'extra_recovery_keys=' + RECOVERY_EXTRA:
            raise SystemExit('Unexpected additional OTA or recovery key')
    # Mapping the extra recovery key to releasekey would create duplicate
    # names in recovery's ZIP. Drop the redundant trust anchor before -o.
    misc = [line for line in misc if not line.startswith('extra_recovery_keys=')]
    # Android target archives exceed 8 GiB. Reflink them on the build SSD
    # and update the temporary central directory.
    # The original stays intact and the signer sees each name exactly once.
    if prepared.exists() or prepared.is_symlink():
        raise SystemExit('Refusing to overwrite an existing signing input')
    subprocess.run(['cp', '--reflink=auto', source.resolve(), prepared], check=True)
    files = {'SYSTEM/build.prop': prop, 'META/misc_info.txt': '\n'.join(misc) + '\n'}
    with zipfile.ZipFile(prepared, 'a') as z:
        def remove_entry(filename):
            info = z.getinfo(filename)
            z.filelist.remove(info)
            del z.NameToInfo[filename]
            return info

        # GetBootableImage copies BOOTABLE_IMAGES verbatim, including the
        # old recovery trust store. Force a rebuild from the signed RAMDISK.
        if 'PREBUILT_IMAGES/recovery.img' in z.NameToInfo:
            raise SystemExit('Cannot sign a prebuilt recovery ramdisk')
        if 'BOOTABLE_IMAGES/recovery.img' in z.NameToInfo:
            z.getinfo('RECOVERY/RAMDISK/system/etc/security/otacerts.zip')
            z.getinfo('RECOVERY/kernel')
            remove_entry('BOOTABLE_IMAGES/recovery.img')
        # Keep the exact boot payload, but let releasetools regenerate its
        # AVB footer with the release fingerprint.
        if 'BOOTABLE_IMAGES/boot.img' in z.NameToInfo:
            if 'PREBUILT_IMAGES/boot.img' in z.NameToInfo:
                raise SystemExit('Ambiguous boot image')
            boot = z.read('BOOTABLE_IMAGES/boot.img')
            remove_entry('BOOTABLE_IMAGES/boot.img')
            z.writestr('PREBUILT_IMAGES/boot.img', boot)
        for filename, value in files.items():
            z.writestr(remove_entry(filename), value)


def package(source: Path, work: Path, keys: Path, tools: Path, android: Path):
    """Point the Updater at the signed feed, re-sign, and make the full OTA ZIP."""
    with zipfile.ZipFile(source) as z:
        name = rom_name(z.read('PRODUCT/etc/build.prop').decode())
        model = 'SM-G998N' if '-p3sks-' in name else 'SM-G998B'
        if f'ro.product.system.model={model}' not in z.read('SYSTEM/build.prop').decode().splitlines():
            raise SystemExit('Product and system model disagree')
    work.mkdir(parents=True, exist_ok=True)
    signed = work / f'{name}-target_files.zip'
    ota = work / f'{name}.zip'
    if ota.exists() or signed.exists():
        raise SystemExit(f'Refusing to overwrite a previous package in {work}')
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        prepared = Path(tmp) / 'prepared.zip'
        prepare(source, prepared)
        result = Path(tmp) / 'signed.zip'
        sign(prepared, result, keys, tools, android)
        os.link(result, signed)
    make_ota(signed, ota, keys, tools)


def make_ota(signed: Path, ota: Path, keys: Path, tools: Path):
    if ota.exists():
        raise SystemExit(f'Refusing to overwrite {ota}')
    with zipfile.ZipFile(signed) as z:
        if (rom_name(z.read('PRODUCT/etc/build.prop').decode()) + '.zip' != ota.name or
                'ro.build.tags=release-keys' not in z.read('SYSTEM/build.prop').decode().splitlines()):
            raise SystemExit('Invalid signed input for OTA')
        require_verifier(z.read('RECOVERY/RAMDISK/system/bin/recovery'))
        if ('BOOTABLE_IMAGES/recovery.img' in z.namelist() or
                z.read('VENDOR/etc/recovery.img') != z.read('IMAGES/recovery.img')):
            raise SystemExit('Recovery must be rebuilt for both the OTA and vendor restore')
    with tempfile.TemporaryDirectory(dir=ota.parent) as tmp:
        output = Path(tmp) / ota.name
        (Path(tmp) / 'release-keys').symlink_to(keys)
        subprocess.run([tools / 'ota_from_target_files', '--verbose', '--path', tools.parent,
                        '--backup=true', '-k', keys / 'releasekey', signed, output], cwd=tmp, check=True)
        os.link(output, ota)
    print(ota)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--keys', type=Path, default=Path.home() / '.android-certs-evox-p3s')
    parser.add_argument('--android', type=Path, default=Path.home() / 'builds/evox-cnb')
    sub = parser.add_subparsers(dest='command', required=True)
    g = sub.add_parser('generate')
    g.add_argument('source', type=Path, help='product output directory or target-files zip')
    s = sub.add_parser('sign')
    s.add_argument('source', type=Path)
    s.add_argument('output', type=Path)
    s.add_argument('--tools', type=Path, required=True, help='host bin directory with releasetools')
    k = sub.add_parser('package')
    k.add_argument('source', type=Path, help='unsigned target-files zip')
    k.add_argument('work', type=Path, help='empty output directory on the SSD')
    k.add_argument('--tools', type=Path, required=True, help='host bin directory with releasetools')
    o = sub.add_parser('ota', help='Resume after successful target-files signing')
    o.add_argument('source', type=Path)
    o.add_argument('--tools', type=Path, required=True)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[2]
    keys = args.keys.resolve()
    if keys == repo or repo in keys.parents:
        raise SystemExit('Keep signing keys outside the repository')
    if args.command == 'generate':
        generate(args.source, keys)
    else:
        tools = args.tools.resolve()
        os.umask(0o077)
        os.environ['PATH'] = str(tools) + os.pathsep + os.environ['PATH']
        if args.command == 'package':
            package(args.source, args.work.resolve(), keys, tools, args.android.resolve())
        elif args.command == 'ota':
            signed = args.source.resolve()
            make_ota(signed, signed.with_name(signed.name.removesuffix('-target_files.zip') + '.zip'), keys, tools)
        else:
            with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
                prepared = Path(tmp) / 'prepared.zip'
                prepare(args.source, prepared)
                sign(prepared, args.output, keys, tools, args.android.resolve())


if __name__ == '__main__':
    sys.exit(main())
