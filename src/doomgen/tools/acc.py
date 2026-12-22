"""ACC, which compiles scripts and is downloaded on demand."""

from __future__ import annotations

import hashlib
import io
import os
import re
import tempfile
import zipfile
from collections.abc import Mapping
from pathlib import Path
from urllib.request import urlopen

from doomgen.tools.compilers import Compiler, CompilerError, CompilerUnavailable
from doomgen.tools.platforms import get_platform, is_windows

VERSION = "1.60"
RELEASE = f"https://github.com/ZDoom/acc/releases/download/{VERSION}"
CHECKSUMS = {
    "win32": "d70c633fcf07da705562ce65104379e1c9ecaeaa159981acc5275840e606a15f",
    "mac": "2acd2e72e96feb4d5f541db833901b13928548a3183906be4f02521c3aac4796",
    "linux64": "107f36708480205a4a8d699127f13f34e2255c0f57e632f06671d694279da292",
    "linuxarm64": "58d520ffc2a5a9a47b524e366923b47bf6d50b94852bebc567bfea87f487eb4f",
}
"""SHA-256 of every archive."""
ARCHIVES = {
    "windows-x86": "win32",
    "windows-x86_64": "win32",
    "windows-arm64": "win32",
    "macos-x86_64": "mac",
    "macos-arm64": "mac",
    "linux-x86_64": "linux64",
    "linux-arm64": "linuxarm64",
}
LIBRARY = "zcommon.acs"
"""The include file that declares the engine's functions."""


class Acc(Compiler):
    """The script compiler."""

    name = "acc"
    greeting = "Usage: ACC"
    advice = "Run `python -m doomgen.tools install acc`, or pass its path."

    @property
    def own_copy(self) -> Path:
        return _cache_dir() / ("acc.exe" if is_windows() else "acc")

    def compile(
        self,
        source: str,
        include_dir: str | Path | None = None,
        files: Mapping[str, str] | None = None,
    ) -> bytes:
        """Bytecode of ACS code, which can include `files` by their name.

        It can also include those in `include_dir`, by default the ones next to ACC.
        """
        include = _library_dir(self.find()) if include_dir is None else include_dir
        includes = ("-i", str(Path(include).resolve())) if include else ()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            script, output = folder / "script.acs", folder / "script.o"
            for name, content in {**(files or {}), script.name: source}.items():
                (folder / name).write_text(content, encoding="utf-8")
            try:
                self.run(*includes, script.name, output.name, folder=folder)
            except CompilerError as error:
                raise _explain(folder / "acs.err", error) from error
            if not output.is_file() or not output.stat().st_size:
                raise CompilerError("acc did not write any bytecode")
            return output.read_bytes()

    def install(self, force: bool = False) -> Path:
        """Download ACC unless it is there already; `force` downloads it again."""
        target = self.own_copy
        if not force and target.is_file() and self.can_run(target):
            return target

        with zipfile.ZipFile(io.BytesIO(_download())) as archive:
            files = {
                name: archive.read(name)
                for name in archive.namelist()
                if name == target.name or re.fullmatch(r"\w+\.acs", name)
            }
        if target.name not in files:
            raise CompilerUnavailable(f"The archive of acc has no {target.name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        # The program comes last, so that it is only there once all files are.
        for name in sorted(files, key=lambda name: name == target.name):
            path = target.parent / f"{name}.new"
            path.write_bytes(files[name])
            path.chmod(path.stat().st_mode | 0o111)
            path.replace(target.parent / name)
        if not self.can_run(target):
            raise CompilerUnavailable(
                f"The downloaded acc does not run on {get_platform()}"
            )
        return target


def _download() -> bytes:
    """The archive for this platform."""
    platform = get_platform()
    if platform not in ARCHIVES:
        raise CompilerUnavailable(f"There is no acc {VERSION} for {platform}")
    system = ARCHIVES[platform]
    with urlopen(f"{RELEASE}/acc-{VERSION}-{system}.zip", timeout=60) as response:
        content: bytes = response.read()
    checksum = hashlib.sha256(content).hexdigest()
    if checksum != CHECKSUMS[system]:
        raise CompilerUnavailable(f"The archive of acc has a wrong checksum {checksum}")
    return content


def _cache_dir() -> Path:
    home = Path.home()
    system, _, _ = get_platform().partition("-")
    if system == "windows":
        base = Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
    elif system == "macos":
        base = home / "Library" / "Caches"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME") or home / ".cache")
    return base / "doomgen" / "tools" / "acc" / VERSION / get_platform()


def _library_dir(acc: Path) -> Path | None:
    """Folder with the include files, also if `acc` is a link to another place."""
    folders = (acc.parent, acc.resolve().parent)
    return next((path for path in folders if (path / LIBRARY).is_file()), None)


def _explain(log: Path, error: CompilerError) -> CompilerError:
    """The errors that ACC wrote to its log, or `error` if there are none."""
    if not log.is_file():
        return error
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    # Every error starts with its place twice.
    details = [line for line in lines if not line.startswith("Line ")]
    return CompilerError("acc failed: " + "\n".join(details))
