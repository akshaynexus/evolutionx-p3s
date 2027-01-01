"""Exercise the private release path without using any real keys."""
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from tools.signing import keys, publish, verify_release


class SigningTests(unittest.TestCase):
    def test_standalone_vbmeta_matches_android_partition_size(self):
        data = b'AVB0' + b'v' * 8188
        padded = verify_release.standalone_vbmeta(data)
        self.assertEqual(padded, data + bytes(65536 - len(data)))
        self.assertEqual(verify_release.standalone_vbmeta(padded), padded)
        for bad in (b'AVB0', padded + b'x', bytes(8192)):
            with self.assertRaises(ValueError):
                verify_release.standalone_vbmeta(bad)

    def test_ota_transfers_all_signed_blocks_in_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / 'system.img'
            image.write_bytes(b'a' * 4096 + b'b' * 4096)
            for last, data, error in [
                ('new 2,1,2', image.read_bytes(), None),
                ('new 2,0,2', image.read_bytes(), 'block map'),
                ('new 2,1,3', image.read_bytes(), 'block count'),
                ('new 2,1,2', b'a' * 8192, 'partition data'),
                ('new 2,1,2', image.read_bytes() + b'x', 'Trailing'),
            ]:
                with ZipFile(Path(tmp) / 'rom.zip', 'w') as rom:
                    rom.writestr('system.transfer.list', f'4\n2\n0\n0\nnew 2,0,1\n{last}\n')
                    rom.writestr('system.new.dat', data)
                    if error:
                        with self.assertRaisesRegex(ValueError, error):
                            verify_release.check_partition(rom, 'system', image)
                    else:
                        verify_release.check_partition(rom, 'system', image)

    def test_recovery_requires_install_verification(self):
        with self.assertRaisesRegex(ValueError, 'mandatory ZIP signature check'):
            keys.require_verifier(b'Verifying update package...\x00Signature verification failed\x00')
        patch = (Path(__file__).resolve().parents[1] / 'project-patches/p3s-recovery-signature.patch').read_bytes()
        self.assertIn(keys.REJECTION, patch)
        keys.require_verifier(b'\x7fELF\x00' + keys.REJECTION + b'\x00')

    def test_evolution_product_name(self):
        for device in ('p3s', 'p3sks'):
            name = f'EvolutionX-17.0-20270101-{device}-12.5-Unofficial'
            self.assertEqual(keys.rom_name(f'ro.evolution.build.version={name}\nro.modversion=12.5\n'), name)
            with self.assertRaises(SystemExit):
                keys.rom_name(f'ro.modversion={name}')

    def test_only_release_trust_and_feed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, prepared = Path(tmp) / 'unsigned.zip', Path(tmp) / 'prepared.zip'
            with ZipFile(path, 'w') as z:
                z.writestr('SYSTEM/build.prop', 'ro.foo=1\nevolution.updater.uri=old\n')
                z.writestr('META/misc_info.txt', f'avb_enable=true\nextra_recovery_keys={keys.RECOVERY_EXTRA}\n')
                z.writestr('META/otakeys.txt', keys.SECURITY + 'testkey.x509.pem\n')
                z.writestr('VENDOR/foo', b'unchanged')
            before = path.read_bytes()
            keys.prepare(path, prepared)
            self.assertEqual(path.read_bytes(), before)
            with ZipFile(prepared) as z:
                self.assertEqual(len(z.namelist()), 4)
                self.assertEqual(z.read('VENDOR/foo'), b'unchanged')
                self.assertEqual(z.read('META/misc_info.txt'), b'avb_enable=true\n')
                self.assertEqual(z.read('SYSTEM/build.prop').decode(), f'ro.foo=1\nevolution.updater.uri={keys.FEED}\n')

    def test_rebuild_recovery_and_refresh_boot_footer(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, prepared = Path(tmp) / 'unsigned.zip', Path(tmp) / 'prepared.zip'
            with ZipFile(path, 'w') as z:
                z.writestr('SYSTEM/build.prop', '')
                z.writestr('META/misc_info.txt', '')
                z.writestr('META/otakeys.txt', keys.SECURITY + 'testkey.x509.pem')
                z.writestr('RECOVERY/kernel', b'kernel')
                z.writestr('RECOVERY/RAMDISK/system/etc/security/otacerts.zip', b'certificates')
                z.writestr('BOOTABLE_IMAGES/recovery.img', b'wrong trust')
                z.writestr('BOOTABLE_IMAGES/boot.img', b'boot payload')
            keys.prepare(path, prepared)
            with ZipFile(prepared) as z:
                self.assertNotIn('BOOTABLE_IMAGES/recovery.img', z.namelist())
                self.assertNotIn('BOOTABLE_IMAGES/boot.img', z.namelist())
                self.assertEqual(z.read('RECOVERY/kernel'), b'kernel')
                self.assertEqual(z.read('PREBUILT_IMAGES/boot.img'), b'boot payload')
                self.assertIsNone(z.testzip())

    def test_implicit_default_certificate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, prepared = Path(tmp) / 'unsigned.zip', Path(tmp) / 'prepared.zip'
            with ZipFile(path, 'w') as z:
                z.writestr('SYSTEM/build.prop', '')
                z.writestr('META/misc_info.txt', f'default_system_dev_certificate={keys.SECURITY}testkey\n')
                z.writestr('META/otakeys.txt', '\n')
            keys.prepare(path, prepared)
            with ZipFile(prepared) as z:
                self.assertIn(keys.FEED, z.read('SYSTEM/build.prop').decode())

    def test_no_unexpected_trust(self):
        for ota, extra in [('unknown.x509.pem', ''), ('', ''), ('', 'default_system_dev_certificate=unknown'),
                           (keys.SECURITY + 'testkey.x509.pem', 'extra_ota_keys=unknown')]:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'unsigned.zip'
                with ZipFile(path, 'w') as z:
                    z.writestr('SYSTEM/build.prop', '')
                    z.writestr('META/misc_info.txt', extra)
                    z.writestr('META/otakeys.txt', ota)
                with self.assertRaises(SystemExit):
                    keys.prepare(path, Path(tmp) / 'prepared.zip')

    def test_release_keys_cover_nfc_apex_and_avb(self):
        certs, apexes = keys.parse_certs(
            f'certificate="{keys.SECURITY}testkey.x509.pem"\ncertificate="{keys.SECURITY}nfc.x509.pem"',
            'name="com.android.art.apex" container_certificate="art/com.android.art.x509.pem"\n'
            'name="com.android.apex.cts.shim.apex" container_certificate="PRESIGNED"\n'
            'name="com.example.apex" container_certificate="PRESIGNED"')
        args = keys.sign_arguments(certs, apexes, Path('keys'))
        self.assertIn(keys.SECURITY + 'testkey=keys/releasekey', args)
        self.assertIn(keys.SECURITY + 'nfc=keys/nfc', args)
        self.assertIn('com.android.art.apex=keys/com.android.art', args)
        self.assertIn('com.android.art.apex=keys/com.android.art.pem', args)
        self.assertIn('com.android.apex.cts.shim.apex=keys/com.android.apex.cts.shim.pem', args)
        self.assertNotIn('com.example', ' '.join(args))
        for partition in ('recovery', 'vbmeta'):
            self.assertIn('keys/avb_' + partition + '.pem', args)
        with self.assertRaises(SystemExit):
            keys.names_for({'a/k', 'b/k'}, {})
        with self.assertRaises(SystemExit):
            keys.names_for(set(), {'../bad.apex': 'bad'})

    def test_publish_cannot_write_outside_signed_channel(self):
        for variant in publish.ota.MODELS:
            day = '20270101'
            name = f'EvolutionX-17.0-{day}-{variant}-12.5-Unofficial.zip'
            prefix = f'signed/{variant}/v12.5-{day}-{variant}/'
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                filenames = [name, *publish.ota.IMAGES, publish.ota.ODIN, f'{variant}.json',
                             'SHA256SUMS', *publish.kernel_names(variant, day)]
                for item in filenames:
                    (root / item).write_text(item)
                files = {item: publish.ota.file_hash(root / item) for item in filenames}
                entry = {'download': publish.ota.BASE + '/' + prefix + name, 'filename': name,
                         'sha256': files[name], 'mirrors': []}
                record = {'ota': entry, 'files': files, 'changelog': 'Private release'}
                dest, plan = publish.plan(root, variant, record)
                self.assertEqual(dest, prefix)
                self.assertEqual(len(plan), 11)
                for wrong in ('builds/', 'experimental/', prefix.removeprefix('signed/')):
                    with self.assertRaises(ValueError):
                        publish.plan(root, variant, {**record, 'ota': {
                            **entry, 'download': publish.ota.BASE + '/' + wrong + name}})
                with self.assertRaises(ValueError):
                    publish.plan(root, variant, {**record, 'files': {**files, '../private.pem': 'a'*64}})
                (root / 'recovery.img').write_text('wrong model')
                with self.assertRaises(ValueError):
                    publish.plan(root, variant, record)
