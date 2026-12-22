"""Finding, running and installing the compilers."""

from __future__ import annotations

import io
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from doomgen.tools import acc, compilers
from doomgen.tools.acc import Acc
from doomgen.tools.compilers import Compiler, CompilerError, CompilerUnavailable
from doomgen.tools.platforms import get_platform
from doomgen.tools.zdbsp import BINARIES, Zdbsp
from tests.helpers import zdbsp_runs


class Tool(Compiler):
    """Runs any file that contains its greeting."""

    name = "tool"
    greeting = "I am the tool"
    advice = "Build it."
    shipped: Path | None = None

    @property
    def own_copy(self) -> Path | None:
        return self.shipped


def make_tool(folder: Path, text: str = Tool.greeting) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ("tool.exe" if sys.platform == "win32" else "tool")
    path.write_text(text)
    path.chmod(0o755)
    return path


@pytest.fixture(autouse=True)
def programs(monkeypatch):
    """Lets files print their own text instead of running them."""
    start = compilers._start

    def fake_start(command, timeout, folder=None):
        program = Path(command[0])
        if program.stem != "tool":
            return start(command, timeout, folder)
        return subprocess.CompletedProcess(command, 0, program.read_text())

    monkeypatch.setattr(compilers, "_start", fake_start)


class TestPlatform:
    @pytest.mark.parametrize(
        "system, machine, python, expected",
        [
            ("win32", "AMD64", "win-arm64", "windows-arm64"),
            ("win32", "AMD64", "win32", "windows-x86"),
            ("linux", "aarch64", "linux-aarch64", "linux-arm64"),
            ("darwin", "arm64", "macosx-11.0-universal2", "macos-arm64"),
            ("linux", "ppc64le", "linux-ppc64le", "linux-ppc64le"),
        ],
    )
    def test_names(self, monkeypatch, system, machine, python, expected):
        monkeypatch.setattr("sys.platform", system)
        monkeypatch.setattr("platform.machine", lambda: machine)
        monkeypatch.setattr("sysconfig.get_platform", lambda: python)

        assert get_platform() == expected

    def test_compilers_support_the_same_platforms(self):
        assert BINARIES.keys() == acc.ARCHIVES.keys()
        assert set(acc.ARCHIVES.values()) == acc.CHECKSUMS.keys()

    @pytest.mark.parametrize("binary", sorted(set(BINARIES.values())))
    def test_binaries_exist(self, binary):
        assert (Path(compilers.__file__).parents[1] / "bin/zdbsp" / binary).is_file()

    def test_other_platforms_have_no_own_copy(self, monkeypatch):
        monkeypatch.setattr("doomgen.tools.zdbsp.get_platform", lambda: "linux-ppc64le")

        assert Zdbsp().own_copy is None


class TestFind:
    def test_given_path_comes_first(self, tmp_path, monkeypatch):
        monkeypatch.setattr(Tool, "shipped", make_tool(tmp_path / "own"))
        given = make_tool(tmp_path / "given")

        assert Tool(given).find() == given

    def test_own_copy_comes_before_path(self, tmp_path, monkeypatch):
        own = make_tool(tmp_path / "own")
        monkeypatch.setattr(Tool, "shipped", own)
        monkeypatch.setenv("PATH", str(make_tool(tmp_path / "bin").parent))

        assert Tool().find() == own

    def test_broken_own_copy_is_skipped(self, tmp_path, monkeypatch):
        monkeypatch.setattr(Tool, "shipped", make_tool(tmp_path / "own", "broken"))
        good = make_tool(tmp_path / "bin")
        monkeypatch.setenv("PATH", str(good.parent))

        assert Tool().find().samefile(good)

    def test_the_current_folder_is_not_searched(self, tmp_path, monkeypatch):
        make_tool(tmp_path)
        monkeypatch.setattr(Tool, "shipped", None)
        monkeypatch.setenv("PATH", "")
        monkeypatch.chdir(tmp_path)

        assert not Tool().is_available

    def test_relative_paths_become_absolute(self, tmp_path, monkeypatch):
        path = make_tool(tmp_path)
        monkeypatch.chdir(tmp_path)

        found = Tool(f"./{path.name}").find()

        assert found.is_absolute() and found.samefile(path)

    def test_nothing_replaces_a_given_path(self, tmp_path, monkeypatch):
        monkeypatch.setattr(Tool, "shipped", make_tool(tmp_path / "own"))
        impostor = make_tool(tmp_path / "given", "something else")

        for path in (impostor, tmp_path / "missing", ""):
            with pytest.raises(CompilerUnavailable, match="at '.*'. Build it."):
                Tool(path).find()
            assert not Tool(path).is_available

    def test_changed_files_are_looked_at_again(self, tmp_path):
        path = make_tool(tmp_path, "broken")
        assert not Tool(path).is_available

        make_tool(tmp_path)

        assert Tool(path).is_available

    @pytest.mark.skipif(not zdbsp_runs(), reason="bundled ZDBSP cannot run here")
    def test_bundled_zdbsp_is_used(self):
        assert Zdbsp().find() == Zdbsp().own_copy


class TestRun:
    @pytest.mark.parametrize(
        "outcome, message",
        [
            (subprocess.TimeoutExpired("tool", 5), "tool timed out after 5 s"),
            (OSError(8, "Exec format error"), "tool cannot run: .*Exec format error"),
            (3, "tool failed with exit code 3: bad map"),
        ],
    )
    def test_failures_are_errors(self, tmp_path, monkeypatch, outcome, message):
        tool = Tool(make_tool(tmp_path))
        monkeypatch.setattr(Tool, "can_run", lambda self, path: True)

        def fail(command, timeout, folder=None):
            if isinstance(outcome, Exception):
                raise outcome
            return subprocess.CompletedProcess(command, outcome, "bad map\n")

        monkeypatch.setattr(compilers, "_start", fail)

        with pytest.raises(CompilerError, match=message):
            tool.run("map.wad", timeout=5)

    def test_output_does_not_need_to_be_text(self):
        code = "import sys; sys.stderr.buffer.write(b'bad \\xff map')"

        result = compilers._start((sys.executable, "-c", code), timeout=30)

        assert re.fullmatch("bad . map", result.stdout)


class TestInstallAcc:
    @pytest.fixture
    def cache(self, tmp_path, monkeypatch) -> Path:
        monkeypatch.setattr(acc, "_cache_dir", lambda: tmp_path / "cache")
        monkeypatch.setattr(
            Acc, "can_run", lambda self, path: path.read_bytes() == b"program"
        )
        return tmp_path / "cache"

    @staticmethod
    def archive(**files: bytes) -> bytes:
        content = io.BytesIO()
        with zipfile.ZipFile(content, "w") as archive:
            for name, data in files.items():
                archive.writestr(name.replace("__", "/").replace("_", "."), data)
        return content.getvalue()

    def test_only_the_program_and_its_library_are_kept(self, cache, monkeypatch):
        name = Acc().own_copy.name.replace(".", "_")
        content = self.archive(
            **{name: b"program"}, zcommon_acs=b"", readme_txt=b"", x__evil_acs=b""
        )
        monkeypatch.setattr(acc, "_download", lambda: content)

        assert Acc().install() == Acc().own_copy
        assert {path.name for path in cache.iterdir()} == {
            Acc().own_copy.name,
            "zcommon.acs",
        }

    def test_it_is_downloaded_once(self, cache, monkeypatch):
        cache.mkdir()
        Acc().own_copy.write_bytes(b"program")
        monkeypatch.setattr(acc, "_download", lambda: self.archive())

        assert Acc().install() == Acc().own_copy
        with pytest.raises(CompilerUnavailable, match="archive of acc has no"):
            Acc().install(force=True)

    def test_checksum_must_match(self, monkeypatch):
        monkeypatch.setattr(acc, "urlopen", lambda url, timeout: io.BytesIO(b"bad"))

        with pytest.raises(CompilerUnavailable, match="wrong checksum"):
            Acc().install(force=True)
