#!/usr/bin/env python3
"""Prepare the public OTA certificate archive for Sleepyhead Recovery."""

import io
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

PROJECT = Path(__file__).resolve().parents[3]
TARGETS = ('c1s', 'c2s', 'r8s', 'x1s', 'y2s', 'z3s')
RECOVERY_TRUST = Path('res/sleepyhead/otacerts.zip')
CERT_NAME = 'sleepyhead-ota.x509.pem'


def certificate_path(target):
    if target not in TARGETS:
        raise RuntimeError(f'Unknown OTA target: {target}')
    path = PROJECT / 'QuantumROM/targets' / target / 'ota' / CERT_NAME
    if not path.is_file():
        raise RuntimeError(f'No OTA trust certificate provisioned for {target}')
    return path


def certificate_der(path):
    pem = path.read_bytes().strip()
    if not re.fullmatch(rb'-----BEGIN CERTIFICATE-----\r?\n[A-Za-z0-9+/=\r\n]+'
                        rb'-----END CERTIFICATE-----', pem):
        raise RuntimeError(f'Expected exactly one public PEM certificate: {path}')
    return subprocess.check_output(['openssl', 'x509', '-outform', 'DER'], input=pem)


def archive_bytes(target):
    certificate = certificate_der(certificate_path(target))
    canonical_pem = subprocess.check_output(['openssl', 'x509', '-inform', 'DER'], input=certificate)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        entry = zipfile.ZipInfo(CERT_NAME)
        entry.create_system = 3
        entry.external_attr = 0o100644 << 16
        archive.writestr(entry, canonical_pem)
    return buffer.getvalue()


def write_file(path, contents, mode=0o644):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise RuntimeError(f'Unexpected OTA trust path: {path}')
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as pending:
        staged = Path(pending.name)
        try:
            pending.write(contents)
            pending.close()
            staged.chmod(mode)
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)
