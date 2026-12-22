"""The platforms that compilers are made for."""

from __future__ import annotations

import platform
import sys
import sysconfig

_SYSTEMS = {"win32": "windows", "darwin": "macos"}
_MACHINES = {
    "amd64": "x86_64",
    "x86_64": "x86_64",
    "arm64": "arm64",
    "aarch64": "arm64",
    "x86": "x86",
    "i386": "x86",
    "i686": "x86",
}
_WINDOWS_PYTHONS = {"win32": "x86", "win-amd64": "x86_64", "win-arm64": "arm64"}


def get_platform() -> str:
    """The current platform as `<system>-<machine>`, such as `linux-x86_64`."""
    machine = platform.machine().lower()
    machine = _MACHINES.get(machine, machine)
    if is_windows():
        # Under emulation, `platform.machine` differs from what Python and its
        # wheels are made for.
        machine = _WINDOWS_PYTHONS.get(sysconfig.get_platform().lower(), machine)
    return f"{_SYSTEMS.get(sys.platform, sys.platform)}-{machine}"


def is_windows() -> bool:
    return sys.platform == "win32"
