"""Smoke-test an installed DoomGen wheel: build a WAD with bundled ZDBSP."""

from __future__ import annotations

import tempfile
from pathlib import Path

from doomgen import Area, Map, Thing, rect
from doomgen.tools.platforms import get_platform
from doomgen.tools.zdbsp import Zdbsp
from doomgen.wad.file import WadFile


def main() -> int:
    print(f"platform: {get_platform()}")
    print(f"zdbsp: {Zdbsp().find()}")

    with tempfile.TemporaryDirectory(prefix="doomgen-smoke-") as temp_dir:
        output = Path(temp_dir) / "smoke.wad"
        hall = Area("hall", rect(0, 0, 256, 256))
        Map((hall, Thing("PLAYER1_START", 0, 0))).build().save(output)

        if "NODES" not in WadFile.read(output).maps["MAP01"]:
            raise SystemExit("smoke WAD has no NODES lump")

        print(f"created {output.name} with NODES")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
