"""Builds ZDBSP for all platforms, so that it adds the same nodes on each.

It needs `pip install ziglang==0.17.1`. ZDBSP is free software under the GNU General
Public License, version 2 or later, and so are the changes in this file.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).parent
SOURCE = HERE / "zdbsp-1.19-src.zip"
SKIPPED = {
    "view.cpp",  # A window for Windows
    "nodebuild_classify_sse1.cpp",
    "nodebuild_classify_sse2.cpp",
    "nodebuild_classify_sse2_vect.cpp",
}
TARGETS = {
    "zdbsp-windows.exe": ("x86-windows-gnu", "-mcpu=pentium4"),
    "zdbsp-linux": ("x86_64-linux-musl",),
    "zdbsp-linux-arm64": ("aarch64-linux-musl",),
}
MAC_TARGETS = ("x86_64-macos.11.0", "aarch64-macos.11.0")
FLAGS = (
    "-O2",
    "-s",
    "-w",
    "-ffp-contract=off",  # ARM processors would round less often
    "-fsigned-char",
    "-DDISABLE_SSE",
    "-DNO_MAP_VIEWER",
)
UNIX_NAMES = "-Dstricmp=strcasecmp", "-Dstrnicmp=strncasecmp", "-Dfdopen=fdopen"

NOTICE = "// Changed for DoomGen in 2026"
STABLE_SORT = {
    "qsort (&SegList[sub.firstline], sub.numlines, sizeof(USegPtr), SortSegs);": f"""\
{NOTICE}: qsort puts equal segs in another order on each system.
		for (unsigned int end = sub.firstline + 1; end < SegList.Size(); ++end)
			for (unsigned int i = end; i > sub.firstline
				&& SortSegs (&SegList[i - 1], &SegList[i]) > 0; --i)
				swap (SegList[i - 1], SegList[i]);""",
}
SIGNED_ANGLE = {
    "return angle_t(dbam) << 1;": f"""\
{NOTICE}: ARM processors turn negative numbers into 0.
	return angle_t(int64_t(dbam)) << 1;""",
}
NEW_COMPILERS = {
    '"%cc"': f'"cc" {NOTICE.replace("//", "/*")} */',
    "#ifdef __APPLE__": f"{NOTICE}: this needs no Apple library.\n#if 0",
}


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        with zipfile.ZipFile(SOURCE) as archive:
            archive.extractall(folder)
        [source] = Path(folder).iterdir()
        change(source / "nodebuild.cpp", STABLE_SORT)
        change(source / "main.cpp", SIGNED_ANGLE)
        change(source / "zdbsp.h", NEW_COMPILERS)
        for name, (target, *flags) in TARGETS.items():
            compile_for(target, source, HERE / name, *flags)
        thin = [source / target for target in MAC_TARGETS]
        for target, output in zip(MAC_TARGETS, thin, strict=True):
            compile_for(target, source, output)
        join_mac_binaries(thin, HERE / "zdbsp-macos")


def change(path: Path, changes: dict[str, str]) -> None:
    code = path.read_text(encoding="latin-1")
    for old, new in changes.items():
        if old not in code:
            raise SystemExit(f"{path.name} has no {old!r}")
        code = code.replace(old, new)
    path.write_text(code, encoding="latin-1")


def compile_for(target: str, source: Path, output: Path, *flags: str) -> None:
    """Compile and link everything for a target of Zig."""
    if "windows" not in target:
        flags += UNIX_NAMES
    files = [path for path in source.glob("*.cpp") if path.name not in SKIPPED]
    files += [*source.glob("*.c"), *source.glob("zlib/*.c")]
    zig = sys.executable, "-m", "ziglang", "cc", "-target", target, "-lc++"
    paths = map(str, (source / "zlib", *sorted(files), "-o", output))
    subprocess.run([*zig, *FLAGS, *flags, "-I", *paths], check=True)
    print(output.name)


def join_mac_binaries(paths: list[Path], output: Path) -> None:
    """Put the binaries for both kinds of processors in one file."""
    alignment = 14  # Apple's processors use pages with 2 ** 14 bytes
    header = (0xCAFEBABE).to_bytes(4, "big") + len(paths).to_bytes(4, "big")
    body = b""
    start = 1 << alignment
    for path in paths:
        binary = path.read_bytes()
        kind = [int.from_bytes(binary[at : at + 4], "little") for at in (4, 8)]
        body += bytes(-len(body) % (1 << alignment))
        for value in (*kind, start + len(body), len(binary), alignment):
            header += value.to_bytes(4, "big")
        body += binary
    output.write_bytes(header.ljust(start, b"\0") + body)


if __name__ == "__main__":
    main()
