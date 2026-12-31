import argparse
import subprocess
from dataclasses import replace

import pytest
from filmcases import VERSION, film
from fmvcore.exits import Exit
from fmvcore.request import BadRequestError
from fmvcore.testing import seeded
from lavfi import bake_only_argv, lavfi_clip

from smsggmedia import (
    bake,
    bakereport,
    cartridge,
    dials,
    fitting,
    limits,
    output,
    stream,
    target,
)

FAKE = seeded()
FILM = FAKE.file_name(extension="mp4")

pytestmark = pytest.mark.ffmpeg


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    return lavfi_clip(tmp_path_factory.mktemp("clip") / "source.mp4", size="320x240", rate=30)


def test_the_name_table_base_is_where_smslib_puts_it():
    # Arrange
    expected = 0x3800

    # Act
    base = bake.NAME_TABLE_BASE

    # Assert
    assert base == expected


def attempt(*, banks: int = 1, collisions: int = 0) -> fitting.Attempt:
    baked = bakereport.Baked(
        encoded=bake.Encoded(collisions=collisions),
        fields=[],
        decoded=12,
        lags=[],
        lead=0,
        unshown_tail=0,
        dither=limits.DEFAULT_DITHER,
        sources=[],
    )
    settled = dials.Dials(fps=12.0, denoise=0.0, reuse=0.008)
    return settled, baked, stream.Packed(blob=b"", banks=banks, starts=())


class TestCapacity:
    @pytest.mark.parametrize(("banks", "expected"), [(40, True), (62, True), (200, False)])
    def test_a_stream_fits_up_to_the_ceiling(self, banks, expected):
        # Arrange
        baked = attempt(banks=banks)

        # Act
        result = fitting.fits(baked, max_banks=62)

        # Assert
        assert result is expected


def older_film(folder):
    where = folder / "film" / "sms"
    output.publish(folder=where, blob=b"old", film=film(), version=VERSION)
    return where


class TestARefusedFilm:
    def test_a_slot_collision_writes_no_film_and_leaves_no_older_one(self, tmp_path):
        # Arrange
        args = argparse.Namespace(max_banks=62, build_dir=tmp_path, target=target.MASTER_SYSTEM)
        where = older_film(tmp_path)

        # Act
        with pytest.raises(cartridge.LimitBrokenError) as refused:
            cartridge.refuse(args, attempt(collisions=3))

        # Assert
        assert str(refused.value).startswith("3 tiles landed in a slot the picture still shows")
        assert list(where.rglob("movie*")) == []

    def test_a_film_over_the_ceiling_leaves_no_older_one(self, tmp_path):
        # Arrange
        args = argparse.Namespace(max_banks=62, build_dir=tmp_path, target=target.MASTER_SYSTEM)
        where = older_film(tmp_path)

        # Act
        with pytest.raises(cartridge.DoesNotFitError) as refused:
            cartridge.refuse(args, attempt(banks=70))

        # Assert
        assert str(refused.value).startswith("the film needs 70 banks of 16 KB and 62 are free")
        assert list(where.rglob("movie*")) == []


class TestExitCodes:
    @pytest.mark.parametrize(
        ("failure", "code"),
        [
            (BadRequestError("no"), Exit.BAD_REQUEST),
            (cartridge.DoesNotFitError("no"), Exit.DOES_NOT_FIT),
            (cartridge.LimitBrokenError("no"), Exit.LIMIT_BROKEN),
            (subprocess.CalledProcessError(2, "make"), Exit.TOOL_FAILED),
            (OSError("no"), Exit.TOOL_FAILED),
        ],
    )
    def test_each_kind_of_failure_has_its_own_code(self, monkeypatch, capsys, failure, code):
        # Arrange
        def fail(_args):
            raise failure

        monkeypatch.setattr(cartridge, "run", fail)

        # Act
        result = cartridge.main([FILM])

        # Assert
        assert (result, capsys.readouterr().err) == (code, f"error: {failure}\n")


class TestTheLibraryBank:
    def test_a_first_bank_without_a_bundle_is_refused(self, clip, tmp_path, capsys):
        # Arrange
        argv = [*bake_only_argv(clip, tmp_path), "--base-bank", "4"]

        # Act
        code = cartridge.main(argv)

        # Assert
        assert (code, "so it needs --bundle" in capsys.readouterr().err) == (2, True)

    def test_the_bundle_takes_the_first_bank_it_was_given(self, clip, tmp_path):
        # Arrange
        where = tmp_path / "bundle"
        argv = [*bake_only_argv(clip, tmp_path), "--base-bank", "9", "--bundle", str(where)]

        # Act
        cartridge.main(argv)

        # Assert
        assert "FMV_FIRST_BANK ?= 9\n" in (where / "target.mk").read_text()


class TestKeyFields:
    def test_a_seek_point_sits_on_the_field_its_frame_starts(self):
        # Arrange
        _, baked, _ = attempt()
        keyed = replace(baked, fields=[[b"a", b"b"], [b"c"], [b"d", b"e", b"f"]], keys=(0, 2))

        # Act
        starts = fitting.key_fields(keyed)

        # Assert
        assert starts == [0, 3]
