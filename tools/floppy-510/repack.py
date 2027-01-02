"""Rebuild a pinned alpha's boot images with a matched 5.10 kernel and module set."""

import gzip
from pathlib import Path
import re
import shlex
import struct
import subprocess
import tempfile

from boards import entries, require
from scripts import check_modules as modules
from scripts.check_boot import boot_parts, ramdisk_files
from verify import verify_usb_notify

HERE = Path(__file__).resolve().parent
PAGE = 4096


def replace_modules(compressed, replacements):
    """Preserve newc file modes, owner, order, firmware and first-stage fstab."""
    raw = gzip.decompress(compressed)
    result = bytearray()
    seen = set()
    pos = 0
    for name, data in ramdisk_files(compressed, limit=256 * 1024**2):
        header = bytearray(raw[pos:pos + 110])
        require(header[:6] == b'070701', 'Expected a newc ramdisk')
        start = (pos + 110 + int(header[94:102], 16) + 3) & ~3
        end = (start + len(data) + 3) & ~3
        if name.endswith('.ko'):
            short = Path(name).name
            require(name == 'lib/modules/' + short and short not in seen, 'Unexpected module path')
            seen.add(short)
            data = replacements[short]
            header[54:62] = f'{len(data):08x}'.encode()
        result.extend(header)
        result.extend(raw[pos + 110:start])
        result.extend(data)
        result.extend(bytes(-len(data) % 4))
        pos = end
    require(seen == replacements.keys(), 'Incomplete vendor ramdisk')
    result.extend(raw[pos:])
    result.extend(bytes(-len(result) % 512))
    return gzip.compress(result, compresslevel=9, mtime=0)


def boot_image(name, original, work, tools, image, early):
    path = work / (name + '.img')
    path.write_bytes(original)
    args = shlex.split(subprocess.check_output(
        [tools / 'unpack_bootimg', '--boot_img', path, '--out', work / name,
         '--format', 'mkbootimg'], text=True))
    info = subprocess.check_output([tools / 'avbtool', 'info_image', '--image', path], text=True)
    require(re.search(r'Algorithm:\s+NONE\n', info) and '--header_version' in args and
            args[args.index('--header_version') + 1] == '3', 'Unexpected boot image format')
    props = []
    for key, value in re.findall(r"Prop: (\S+) -> '([^']*)'", info):
        props += ['--prop', key + ':' + value]
    if name == 'boot':
        args[args.index('--kernel') + 1] = image
        output = '--output'
    else:
        ramdisk = Path(args[args.index('--vendor_ramdisk') + 1])
        ramdisk.write_bytes(replace_modules(ramdisk.read_bytes(), early))
        output = '--vendor_boot'
    path.unlink()
    subprocess.run([tools / 'mkbootimg', *args, output, path], check=True)
    subprocess.run([tools / 'avbtool', 'add_hash_footer', '--image', path, '--partition_name', name,
                    '--partition_size', str(len(original)), '--hash_algorithm', 'sha256', *props], check=True)
    subprocess.run([tools / 'avbtool', 'verify_image', '--image', path], check=True)
    return path.read_bytes()


def repack(args, parts, files):
    build = args.kernel_build.resolve(strict=True)
    pin = re.search(r'^patched=([a-f0-9]{40})$', (HERE / 'build.sh').read_text(), re.M)[1]
    require((build / 'verified-tree').read_text().strip() == pin, 'Repeat the kernel preflight')
    obj = build / 'obj'
    image = obj / 'arch/arm64/boot/Image'
    kernel = image.read_bytes()
    original, initrd = boot_parts(parts['boot'])
    modules.check_public_boot(kernel, initrd)
    release = modules.kernel_release(kernel)
    require(release.startswith('5.10.') and release == modules.kernel_release(original)
            and modules.kernel_config(kernel) == modules.kernel_config(original), 'Wrong kernel configuration')
    overlays = (build / 'images' / f'{args.variant}-dtbo.img').read_bytes()
    require(parts['dtbo'].startswith(overlays), 'Wrong model or changed DTBO')
    exports = {name: int(crc, 16) for crc, name, *_ in
               (line.split() for line in (obj / 'Module.symvers').read_text().splitlines())}
    installed = build / 'installed/lib/modules' / release / 'kernel'
    paths = (obj / 'modules.order').read_text().splitlines()
    drivers = {Path(path).name: (installed / path).read_bytes() for path in paths}
    require(len(drivers) == len(paths) and all(data.endswith(b'~Module signature appended~\n')
            for data in drivers.values()), 'Expected signed, uniquely named modules')
    verify_usb_notify(drivers['usb_notify_layer.ko'])
    require('fput' in modules.module_versions(drivers['exynos-ssp.ko'])[1], 'Missing SSP fix')
    early = {name: drivers[name] for name in (build / 'modules.load').read_text().splitlines()}
    previous = modules.ramdisk_modules(parts['vendor_boot'], False)
    for name in ('dhd_bcm4389.ko', 'bcmdhd4375.ko', 'exynos-ssp.ko'):
        require(modules.module_versions(previous[name])[0] == modules.module_versions(early[name])[0]
                and previous[name] != early[name], 'Stale or incompatible ' + name)
    with tempfile.TemporaryDirectory(dir=args.output) as temp:
        work = Path(temp)
        for name in ('boot', 'vendor_boot'):
            parts[name] = boot_image(name, parts[name], work, args.tools, image, early)
        require(boot_parts(parts['boot']) == (kernel, initrd), 'BOOT content mismatch')
        vendor = parts['vendor_boot']
        length, = struct.unpack_from('<I', vendor, 24)
        size, = struct.unpack_from('<I', vendor, 2100)
        start = PAGE + (length + PAGE - 1) // PAGE * PAGE
        [(_, base)] = entries(vendor[start:start + size])
        require(base == (obj / 'arch/arm64/boot/dts/exynos/exynos2100.dtb').read_bytes(), 'Wrong DTB')
        check_set(modules.ramdisk_modules(vendor, False), early, release, exports)

        # Preserve the model-specific partition properties and module indexes.
        dlkm = work / 'vendor_dlkm'
        target = work / 'vendor_dlkm.img'
        target.write_bytes(parts['vendor_dlkm'])
        extract = [args.tools / 'fsck.erofs', '--no-preserve']
        subprocess.run([*extract, '--extract=' + str(dlkm), target], check=True)
        old = dlkm / 'lib/modules'
        require({p.name for p in old.glob('*.ko')} == drivers.keys(), 'Module list changed')
        for name, data in drivers.items():
            path = old / name
            # The old depmod indexes are reusable only for unchanged dependencies and aliases.
            tags = rb'(?:^|\0)((?:depends|alias|softdep)=[^\0]*)'
            require(sorted(re.findall(tags, path.read_bytes())) == sorted(re.findall(tags, data)),
                    'Rebuild the full Android module indexes for ' + name)
            path.write_bytes(data)
        product = args.tools.parents[2] / 'target/product/p3s'
        info = (product / 'obj/PACKAGING/vendor_dlkm_intermediates/vendor_dlkm_image_info.txt').read_text()
        require(f'lineage_{args.variant}/' in info, 'Wrong Android output')
        config = work / 'image_info.txt'
        config.write_text(info.replace('out/target/product/p3s/', str(product) + '/'))
        target.unlink()
        subprocess.run([args.tools / 'build_image', dlkm, config, target, product / 'system'], check=True)
        subprocess.run([args.tools / 'avbtool', 'verify_image', '--image', target], check=True)
        verify = work / 'checked'
        subprocess.run([*extract, '--extract=' + str(verify), target], check=True)
        check_set({p.name: p.read_bytes() for p in (verify / 'lib/modules').iterdir()},
                  drivers, release, exports)
        parts['vendor_dlkm'] = data = target.read_bytes()
        count, remainder = divmod(len(data), PAGE)
        require(not remainder and 0 < count <= 65536, 'Invalid vendor_dlkm image size')
        files['vendor_dlkm.new.dat'] = data
        files['vendor_dlkm.transfer.list'] = (f'4\n{count}\n0\n0\n' + ''.join(
            f'new 2,{i},{min(i + 1024, count)}\n' for i in range(0, count, 1024))).encode()
        files['vendor_dlkm.patch.dat'] = b''


def check_set(files, expected, release, exports):
    require({k: v for k, v in files.items() if k.endswith('.ko')} == expected, 'Wrong module payload')
    count, checks, _, _ = modules.audit(files, release, exports)
    print(f'Checked {count} signed modules and {checks} symbol versions')
