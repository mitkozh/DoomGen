"""Build one DoomGen wheel per supported platform.

Each wheel contains only the compiler binaries for its target platform.
The sdist remains universal and is built separately with ``uv build --sdist``.
"""

from __future__ import annotations

import argparse
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "doomgen"
BIN = SRC / "bin"
DIST = ROOT / "dist"

TARGETS = {
    "win_amd64": "zdbsp-windows.exe",
    "win_arm64": "zdbsp-windows.exe",
    "manylinux_2_28_x86_64": "zdbsp-linux",
    "manylinux_2_28_aarch64": "zdbsp-linux-arm64",
    "macosx_11_0_universal2": "zdbsp-macos",
}
"""ZDBSP binary for each platform tag.

There is no `win32` wheel, because SciPy has no wheels for 32-bit Windows.
"""
ZDBSP_DOCS = ("zdbsp.html", "zdbsp-1.19-src.zip", "build.py")

_MACHO_CPUS = {
    7: "x86",
    12: "arm",
    0x01000007: "x86_64",
    0x0100000C: "arm64",
}


def _select_files(platform_tag: str) -> list[Path]:
    return [BIN / "zdbsp" / name for name in (TARGETS[platform_tag], *ZDBSP_DOCS)]


def _macho_arches(path: Path) -> set[str]:
    data = path.read_bytes()[:65536]
    thin = {
        b"\xcf\xfa\xed\xfe": "<",
        b"\xce\xfa\xed\xfe": "<",
        b"\xfe\xed\xfa\xcf": ">",
        b"\xfe\xed\xfa\xce": ">",
    }
    endian = thin.get(data[:4])
    if endian is not None and len(data) >= 8:
        cputype = struct.unpack_from(f"{endian}I", data, 4)[0]
        arch = _MACHO_CPUS.get(cputype)
        return {arch} if arch else set()

    fat = {
        b"\xca\xfe\xba\xbe": (">", 20),
        b"\xca\xfe\xba\xbf": (">", 32),
        b"\xbe\xba\xfe\xca": ("<", 20),
        b"\xbf\xba\xfe\xca": ("<", 32),
    }
    fat_info = fat.get(data[:4])
    if fat_info is None or len(data) < 8:
        return set()
    endian, entry_size = fat_info
    count = struct.unpack_from(f"{endian}I", data, 4)[0]
    arches: set[str] = set()
    for index in range(min(count, 32)):
        offset = 8 + index * entry_size
        if offset + 4 > len(data):
            break
        cputype = struct.unpack_from(f"{endian}I", data, offset)[0]
        arch = _MACHO_CPUS.get(cputype)
        if arch is not None:
            arches.add(arch)
    return arches


def _validate_target(platform_tag: str) -> None:
    if missing := [path for path in _select_files(platform_tag) if not path.is_file()]:
        raise SystemExit(f"files are missing: {missing}")
    if platform_tag != "macosx_11_0_universal2":
        return

    binary = TARGETS[platform_tag]
    arches = _macho_arches(BIN / "zdbsp" / binary)
    if arches != {"x86_64", "arm64"}:
        raise SystemExit(
            f"{binary} must be a universal2 binary, "
            f"found: {sorted(arches) or 'unknown'}"
        )


def _copy_project(project_dir: Path, platform_tag: str) -> None:
    for name in ("pyproject.toml", "setup.py", "README.md", "LICENSE"):
        source = ROOT / name
        if source.is_file():
            shutil.copy2(source, project_dir / name)

    shutil.copytree(
        SRC,
        project_dir / "src" / "doomgen",
        ignore=shutil.ignore_patterns("bin", "__pycache__"),
    )

    destination = project_dir / "src" / "doomgen" / "bin" / "zdbsp"
    destination.mkdir(parents=True, exist_ok=True)
    for source in _select_files(platform_tag):
        shutil.copy2(source, destination / source.name)


def _build_wheel(project_dir: Path, platform_tag: str) -> Path:
    DIST.mkdir(exist_ok=True)
    for stale in DIST.glob(f"doomgen-*-py3-none-{platform_tag}.whl"):
        stale.unlink()
    subprocess.run(
        [
            sys.executable,
            "setup.py",
            "bdist_wheel",
            "--plat-name",
            platform_tag,
            "--dist-dir",
            str(DIST),
        ],
        cwd=project_dir,
        check=True,
        env={**os.environ, "DOOMGEN_PLATFORM_WHEEL": "1"},
    )
    wheels = sorted(DIST.glob(f"doomgen-*-py3-none-{platform_tag}.whl"))
    if not wheels:
        raise SystemExit(f"wheel for {platform_tag} was not created")
    return wheels[-1]


def _validate_wheel(wheel: Path, platform_tag: str) -> None:
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
        wheel_metadata = next(
            name for name in names if name.endswith(".dist-info/WHEEL")
        )
        metadata = archive.read(wheel_metadata).decode()
        if f"Tag: py3-none-{platform_tag}" not in metadata:
            raise SystemExit(f"{wheel.name} has the wrong wheel tag")

        expected = {
            f"doomgen/bin/zdbsp/{path.name}" for path in _select_files(platform_tag)
        }
        actual = {name for name in names if name.startswith("doomgen/bin/")}
        if actual != expected:
            missing = sorted(expected - actual)
            extra = sorted(actual - expected)
            raise SystemExit(f"{wheel.name} contents mismatch: {missing=} {extra=}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target",
        action="append",
        choices=sorted(TARGETS),
        help="target platform tag; may be repeated (default: all)",
    )
    args = parser.parse_args()

    selected = args.target or sorted(TARGETS)
    for platform_tag in selected:
        _validate_target(platform_tag)
        with tempfile.TemporaryDirectory(prefix="doomgen-wheel-") as temp_dir:
            project_dir = Path(temp_dir)
            _copy_project(project_dir, platform_tag)
            wheel = _build_wheel(project_dir, platform_tag)
            _validate_wheel(wheel, platform_tag)
            print(wheel.name)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
