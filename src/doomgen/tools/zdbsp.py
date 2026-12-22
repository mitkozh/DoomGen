"""ZDBSP, which adds nodes to the maps of a WAD."""

from __future__ import annotations

import os
import tempfile
import warnings
from collections.abc import Mapping
from contextlib import suppress
from pathlib import Path

from doomgen.tools.compilers import Compiler, CompilerError
from doomgen.tools.platforms import get_platform
from doomgen.wad.file import NODE_LUMPS, InvalidWad, WadFile

BUNDLED = Path(__file__).parents[1] / "bin" / "zdbsp"
BINARIES = {
    "windows-x86": "zdbsp-windows.exe",
    "windows-x86_64": "zdbsp-windows.exe",
    "windows-arm64": "zdbsp-windows.exe",
    "macos-x86_64": "zdbsp-macos",
    "macos-arm64": "zdbsp-macos",
    "linux-x86_64": "zdbsp-linux",
    "linux-arm64": "zdbsp-linux-arm64",
}


class Zdbsp(Compiler):
    """The node builder that comes with DoomGen."""

    name = "zdbsp"
    probe = ("--version",)
    greeting = "ZDBSP"
    advice = "Install it or pass its path."

    @property
    def own_copy(self) -> Path | None:
        binary = BINARIES.get(get_platform())
        if binary is None:
            return None
        path = BUNDLED / binary
        if path.is_file() and not os.access(path, os.X_OK):
            with suppress(OSError):
                path.chmod(path.stat().st_mode | 0o111)
        return path

    def build_nodes(self, wad_path: str | Path, timeout: float = 120) -> None:
        """Add nodes to every map, or leave the file as it is and raise."""
        wad_path = Path(wad_path).absolute()
        self.find()
        original = WadFile.read(wad_path)
        with tempfile.TemporaryDirectory(dir=wad_path.parent, prefix=".zdbsp-") as tmp:
            output = Path(tmp) / wad_path.name
            self.run("-o", output, wad_path, timeout=timeout)
            built = WadFile.read(output)
            incomplete = [
                name
                for name, lumps in original.maps.items()
                if not _is_complete(built.maps.get(name, {}), lumps)
            ]
            if incomplete:
                raise CompilerError(
                    f"zdbsp lost parts of {', '.join(incomplete)} or added no nodes"
                )
            output.replace(wad_path)


def run_zdbsp(
    wad_path: str | Path, zdbsp_path: str | None = None, timeout: float = 120
) -> bool:
    """Add nodes to every map of a WAD.

    If that fails, the file stays as it is, and there is a warning and False.
    """
    try:
        Zdbsp(zdbsp_path).build_nodes(wad_path, timeout)
    except (CompilerError, InvalidWad, OSError) as error:
        warnings.warn(
            f"{wad_path} is left without nodes, which ZDoom adds when it loads "
            f"the map: {error}",
            stacklevel=2,
        )
        return False
    return True


def _is_complete(built: Mapping[str, bytes], original: Mapping[str, bytes]) -> bool:
    """Whether a map has nodes and all that it had before."""
    has_nodes = "NODES" in built or "ZNODES" in built
    return has_nodes and all(
        name in built and (built[name] or not content)
        for name, content in original.items()
        if name not in NODE_LUMPS
    )
