import shutil
import subprocess
from pathlib import Path

import pytest
from fmvcore.exits import Exit
from fmvcore.testing import seeded

from smsggmedia import bundle, cartridge

ROOT = Path(__file__).resolve().parents[2]
FAKE = seeded()
DOCKER_LOG = "docker.log"
MEDIA_TOOLS = ("ffmpeg", "ffprobe")
SYSTEM_PATH = ("/usr/bin", "/bin")

pytestmark = pytest.mark.ffmpeg


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    path = tmp_path_factory.mktemp("clip") / "source.mp4"
    lavfi = "testsrc2=size=320x240:rate=30:duration=2"
    command = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        lavfi,
        str(path),
    ]
    subprocess.run(command, check=True)
    return path


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    shutil.copyfile(ROOT / "Makefile", tmp_path / "Makefile")
    monkeypatch.setattr(bundle, "ROOT", tmp_path)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def fake_docker(monkeypatch: pytest.MonkeyPatch, directory: Path, *, status: int = 0) -> Path:
    shim = directory / "shim"
    shim.mkdir()
    log = directory / DOCKER_LOG
    script = shim / "docker"
    script.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> '{log}'\nexit {status}\n")
    script.chmod(0o755)
    for tool in MEDIA_TOOLS:
        (shim / tool).symlink_to(str(shutil.which(tool)))
    monkeypatch.setenv("PATH", ":".join([str(shim), *SYSTEM_PATH]))
    monkeypatch.delenv("DEVKITSMS", raising=False)
    return log


@pytest.fixture
def docker(checkout, monkeypatch) -> Path:
    return fake_docker(monkeypatch, checkout)


def baking(clip: Path, directory: Path, *extra: str) -> list[str]:
    return [
        str(clip),
        "--fps",
        "4",
        "--duration",
        "1",
        "--columns",
        "8",
        "--rows",
        "6",
        "--cap",
        "60",
        "--build-dir",
        str(directory / "out"),
        "--report",
        str(directory / "report.json"),
        *extra,
    ]


def built(directory: Path, *, extension: str) -> bytes:
    rom = directory / "build" / f"smsggmedia{extension}"
    rom.parent.mkdir(parents=True)
    rom.write_bytes(FAKE.binary(length=FAKE.random_int(1, 64)))
    return rom.read_bytes()


class TestTheRomBuild:
    @pytest.mark.parametrize("system", ["sms", "gg"])
    def test_each_console_builds_its_own_film_and_names_it_after_the_source(
        self, clip, checkout, docker, system
    ):
        # Arrange
        rom = built(checkout, extension=f".{system}")
        wanted = checkout / "out" / f"{clip.stem}.{system}"

        # Act
        code = cartridge.main(baking(clip, checkout, "--target", system))

        # Assert
        asked = docker.read_text()
        assert (code, wanted.read_bytes()) == (Exit.DONE, rom)
        assert f"make --no-print-directory rom TARGET={system}" in asked
        assert f"{checkout.resolve() / 'out' / 'film' / system}:/film:ro" in asked

    def test_the_cartridge_goes_where_output_says(self, clip, checkout, monkeypatch):
        # Arrange
        fake_docker(monkeypatch, checkout)
        rom = built(checkout, extension=".sms")
        wanted = checkout / FAKE.word() / f"{FAKE.word()}.sms"

        # Act
        code = cartridge.main(baking(clip, checkout, "--output", str(wanted)))

        # Assert
        assert (code, wanted.read_bytes()) == (Exit.DONE, rom)

    def test_a_failed_build_is_a_failed_tool(self, clip, checkout, monkeypatch, capsys):
        # Arrange
        fake_docker(monkeypatch, checkout, status=FAKE.random_int(1, 100))
        argv = baking(clip, checkout)

        # Act
        code = cartridge.main(argv)

        # Assert
        assert code == Exit.TOOL_FAILED
        assert ".sms" not in capsys.readouterr().out

    def test_bake_only_stops_before_the_build(self, clip, checkout, monkeypatch):
        # Arrange
        log = fake_docker(monkeypatch, checkout)
        argv = baking(clip, checkout, "--bake-only")

        # Act
        code = cartridge.main(argv)

        # Assert
        assert (code, log.exists()) == (Exit.DONE, False)
        assert (checkout / "out" / "film" / "sms" / "movie.h").is_file() is True

    def test_a_film_that_does_not_fit_skips_the_build(self, clip, checkout, monkeypatch):
        # Arrange
        log = fake_docker(monkeypatch, checkout)
        argv = baking(clip, checkout, "--max-banks", "1", "--cap", "220", "--fps", "12")
        whole = ["--columns", "32", "--rows", "18", "--reuse", "0.0"]

        # Act
        code = cartridge.main([*argv, *whole])

        # Assert
        assert (code, log.exists()) == (Exit.DOES_NOT_FIT, False)

    def test_the_rom_is_named_after_the_package(self):
        # Arrange
        makefile = (ROOT / "Makefile").read_text()

        # Act
        named = "ROM_NAME     := smsggmedia\n" in makefile

        # Assert
        assert named is True
