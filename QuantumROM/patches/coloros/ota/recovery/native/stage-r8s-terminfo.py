#!/usr/bin/env python3
"""Stage the terminal types used by the recovery console and common tools."""

from pathlib import Path
import shutil
import sys

COMMON = {
    "ansi", "dumb", "linux", "vt100", "vt220", "screen", "screen-256color",
    "tmux", "tmux-256color", "rxvt", "rxvt-unicode", "rxvt-unicode-256color",
}


def stage(source, destination):
    xterm = source / "x/xterm-256color"
    if not xterm.is_file():
        raise RuntimeError(f"Required terminal definition missing: {xterm}")
    for entry in sorted(source.glob("*/*")):
        if (entry.name.startswith("xterm") or entry.name in COMMON) and entry.is_file():
            target = destination / entry.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(entry, target)


if __name__ == "__main__":
    stage(Path(sys.argv[1]), Path(sys.argv[2]))
