#!/usr/bin/env python3
"""Keep ELF debug symbols in the build tree and omit them from the r8s ramdisk."""

from pathlib import Path
import stat
import subprocess
import sys
import tempfile


def strip_ramdisk(root, objcopy):
    # Files with this name are embedded symbol tables for offline diagnostics.
    # The end of the ELF permits a cheap check before launching objcopy.
    directories = (root / name for name in ("system/bin", "system/lib", "system/lib64", "sbin"))
    for directory in directories:
        for binary in sorted(directory.rglob("*")):
            if binary.is_symlink() or not binary.is_file():
                continue
            with binary.open("rb") as source:
                if source.read(4) != b"\x7fELF":
                    continue
                if b"\x00.gnu_debugdata\x00" not in source.read():
                    continue
            with tempfile.TemporaryDirectory(prefix=".sleepyhead-strip-", dir=binary.parent) as temp:
                output = Path(temp) / binary.name
                subprocess.run([str(objcopy), "--remove-section=.gnu_debugdata", binary, output],
                               check=True)
                output.chmod(stat.S_IMODE(binary.stat().st_mode))
                output.replace(binary)


if __name__ == "__main__":
    strip_ramdisk(Path(sys.argv[1]), Path(sys.argv[2]))
