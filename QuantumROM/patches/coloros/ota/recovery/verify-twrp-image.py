#!/usr/bin/env python3
"""Inspect the boot image and the exact OTA trust material packaged in its ramdisk."""

import argparse
import gzip
import hashlib
import io
import json
import lzma
from pathlib import Path, PurePosixPath
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import ota_trust

PARTITION_LIMIT = {'r8s': 67108864, **dict.fromkeys(('x1s', 'y2s', 'z3s', 'c1s', 'c2s'), 69009408)}
MAX_RAMDISK = 128 * 1024 * 1024
OTA_CERTIFICATE = ota_trust.RECOVERY_TRUST.as_posix()
RECOVERY_BINARY = 'system/bin/recovery'
THEME_FILES = {
    'twres/images/sleepyhead-splash.png': 'images/sleepyhead-splash.png',
    'twres/images/sleepyhead-mark.png': 'images/sleepyhead-mark.png',
    'twres/images/sleepyhead_install.png': 'images/sleepyhead_install.png',
    'twres/images/sleepyhead_wipe.png': 'images/sleepyhead_wipe.png',
    'twres/images/sleepyhead_open.png': 'images/sleepyhead_open.png',
    'twres/images/checkbox_false.png': 'images/checkbox_false.png',
    'twres/images/checkbox_true.png': 'images/checkbox_true.png',
    'twres/fonts/Manrope-Medium.ttf': 'Manrope-Medium.ttf',
}
NATIVE_THEME_FILES = {
    'res/sleepyhead/splash.png': 'images/sleepyhead-splash.png',
    'res/sleepyhead/Manrope-Medium.ttf': 'Manrope-Medium.ttf',
    'res/sleepyhead/manrope-license.txt': 'manrope-license.txt',
}
R8S_WLAN_FILES = {
    'init.recovery.r8s-wlan.rc': 'r8s-wlan.rc',
    'system/etc/aera/r8s-wlan-prepare.sh': 'r8s-wlan-prepare.sh',
    'system/etc/aera/r8s-wpa_supplicant.conf': 'r8s-wpa_supplicant.conf',
}
WLAN_TOOLS = ('wpa_supplicant', 'wpa_cli', 'dhcptool')
INIT_RC = 'system/etc/init/hw/init.rc'
REQUIRED = {OTA_CERTIFICATE, RECOVERY_BINARY, 'system/bin/busybox', 'prop.default', 'default.prop', 'system/etc/prop.default',
            *R8S_WLAN_FILES, INIT_RC, *(f'system/bin/{tool}' for tool in WLAN_TOOLS),
            'twres/splash.xml', 'twres/ui.xml', 'twres/portrait.xml',
            *THEME_FILES, *NATIVE_THEME_FILES}


def read_ramdisk(image, target):
    if not image.is_file() or image.stat().st_size > PARTITION_LIMIT[target]:
        raise RuntimeError('Image exceeds the target recovery partition')
    with image.open('rb') as source:
        header = source.read(2048)
        if len(header) < 48 or header[:8] != b'ANDROID!':
            raise RuntimeError('Expected an Android boot image')
        kernel, _, ramdisk, _, _, _, _, page, version, _ = struct.unpack_from('<10I', header, 8)
        if version != 2 or page not in (2048, 4096) or not kernel or not ramdisk:
            raise RuntimeError('Unexpected recovery header or empty kernel or ramdisk')
        source.seek(page + ((kernel + page - 1) // page) * page)
        compressed = source.read(ramdisk)
    if len(compressed) != ramdisk:
        raise RuntimeError('Truncated recovery ramdisk')
    if compressed.startswith(b'\x1f\x8b'):
        with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as archive:
            contents = archive.read(MAX_RAMDISK + 1)
    elif compressed.startswith(b'\xfd7zXZ\x00'):
        archive = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=96 * 1024 * 1024)
        contents = archive.decompress(compressed, max_length=MAX_RAMDISK + 1)
        if len(contents) <= MAX_RAMDISK and (not archive.eof or archive.unused_data):
            raise RuntimeError('Expected one complete XZ recovery ramdisk')
    elif compressed.startswith((b'\x02\x21\x4c\x18', b'\x04\x22\x4d\x18')):
        with tempfile.TemporaryFile() as output:
            subprocess.run(['lz4', '-q', '-d', '-c'], input=compressed, stdout=output, check=True)
            output.seek(0)
            contents = output.read(MAX_RAMDISK + 1)
    else:
        raise RuntimeError('Unknown recovery ramdisk compression')
    if len(contents) > MAX_RAMDISK:
        raise RuntimeError('Recovery ramdisk exceeds the inspection limit')
    return contents


def ramdisk_files(archive):
    files = {}
    offset = 0
    while offset + 110 <= len(archive):
        header = archive[offset:offset + 110]
        if header[:6] != b'070701':
            raise RuntimeError('Expected a newc recovery ramdisk')
        mode, size, namesize = (int(header[i:i + 8], 16) for i in (14, 54, 94))
        start = offset + 110
        raw_name = archive[start:start + namesize]
        if not raw_name.endswith(b'\0') or b'\0' in raw_name[:-1]:
            raise RuntimeError('Invalid recovery ramdisk entry name')
        name = raw_name[:-1].decode().removeprefix('./')
        offset = (start + namesize + 3) & ~3
        end = offset + size
        if end > len(archive):
            raise RuntimeError('Truncated recovery ramdisk entry')
        if name == 'TRAILER!!!':
            return files
        if PurePosixPath(name).as_posix() in REQUIRED:
            normalized = PurePosixPath(name).as_posix()
            if normalized in files:
                raise RuntimeError('Duplicate verification file in the recovery ramdisk')
            files[normalized] = (mode, archive[offset:end])
        offset = (end + 3) & ~3
    raise RuntimeError('Recovery ramdisk trailer is missing')


def verify(image, target, require_theme=False, require_native_theme=False):
    files = ramdisk_files(read_ramdisk(image, target))
    if files.get(OTA_CERTIFICATE) != (0o100644, ota_trust.archive_bytes(target)):
        raise RuntimeError('Recovery does not contain the expected target OTA certificate')
    mode, executable = files.get(RECOVERY_BINARY, (0, b''))
    if mode & 0o170111 != 0o100111 or not executable.startswith(b'\x7fELF\x02\x01') or executable[18:20] != b'\xb7\x00':
        raise RuntimeError('Missing executable Android arm64 recovery binary')
    if b'/res/sleepyhead/otacerts.zip\0' not in executable:
        raise RuntimeError('Recovery binary does not reference the independent OTA trust archive')
    identities = set()
    for prop in ('prop.default', 'default.prop', 'system/etc/prop.default'):
        for line in files.get(prop, (0, b''))[1].splitlines():
            key, sep, value = line.partition(b'=')
            if sep and key in (b'ro.product.device', b'ro.product.system.device', b'ro.build.product'):
                identities.add(value.decode())
    if identities != {target}:
        raise RuntimeError(f'Recovery target differs from {target}: {sorted(identities)}')
    theme = Path(__file__).resolve().parent / 'theme'
    if require_theme:
        for name, source in THEME_FILES.items():
            if files.get(name, (0, None))[1] != (theme / source).read_bytes():
                raise RuntimeError(f'Recovery theme asset is missing or differs: {name}')
        for name, mark in (('splash', b'sleepyhead-splash'), ('ui', b'Manrope-Medium.ttf'),
                           ('portrait', b'sleepyhead_settings_more')):
            if mark not in files.get(f'twres/{name}.xml', (0, b''))[1]:
                raise RuntimeError(f'Recovery theme definition is missing or differs: {name}')
    if require_native_theme:
        if b'Sleepyhead OTA starting signed installation at boot\n\0' not in executable:
            raise RuntimeError('Native Recovery does not contain the managed OTA startup installer')
        for name, source in NATIVE_THEME_FILES.items():
            if files.get(name, (0, None))[1] != (theme / source).read_bytes():
                raise RuntimeError(f'Native recovery theme asset is missing or differs: {name}')
        busybox_mode, busybox = files.get('system/bin/busybox', (0, b''))
        if busybox_mode & 0o170111 != 0o100111 or busybox[:6] != b'\x7fELF\x02\x01' or busybox[18:20] != b'\xb7\x00':
            raise RuntimeError('Missing the executable arm64 BusyBox required by the plugin downloader')
    if target == 'r8s' and require_native_theme:
        for installed, source in R8S_WLAN_FILES.items():
            expected = Path(__file__).resolve().parent / 'native' / source
            if files.get(installed, (0, None))[1] != expected.read_bytes():
                raise RuntimeError(f'r8s WLAN startup file is missing or differs: {installed}')
        if b'import /init.recovery.r8s-wlan.rc' not in files.get(INIT_RC, (0, b''))[1]:
            raise RuntimeError('r8s WLAN startup is not imported by init')
        for tool in WLAN_TOOLS:
            if not files.get(f'system/bin/{tool}', (0, b''))[0] & 0o111:
                raise RuntimeError(f'r8s WLAN utility is missing: {tool}')
    with image.open('rb') as source:
        image_hash = hashlib.file_digest(source, 'sha256').hexdigest()
    certificate = ota_trust.certificate_der(ota_trust.certificate_path(target))
    return {'target': target, 'imageBytes': image.stat().st_size, 'imageSha256': image_hash,
            'certificateSha256': hashlib.sha256(certificate).hexdigest(),
            'recoveryBinarySha256': hashlib.sha256(executable).hexdigest(),
            'sleepyheadThemeVerified': require_theme or require_native_theme, 'hardwareQualified': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', choices=ota_trust.TARGETS)
    parser.add_argument('image', type=Path)
    parser.add_argument('--require-theme', action='store_true')
    parser.add_argument('--require-native-theme', action='store_true')
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.image, args.target, args.require_theme, args.require_native_theme), indent=2))
    except (RuntimeError, OSError, ValueError, lzma.LZMAError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'Recovery verification: {error}\n')
