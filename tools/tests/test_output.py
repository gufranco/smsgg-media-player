from __future__ import annotations

import pytest
from filmcases import VERSION, film, header_of

from smsggmedia import output


class TestNearestRank:
    def test_it_returns_a_member_of_the_values(self):
        # Arrange
        values = [5, 1, 9, 3, 7, 2, 8, 4, 6, 10, 11]

        # Act
        result = output.nearest_rank(values, 0.9)

        # Assert
        assert result == 10

    def test_a_single_value_is_its_own_percentile(self):
        # Arrange
        values = [4]

        # Act
        result = output.nearest_rank(values, 0.9)

        # Assert
        assert result == 4

    def test_no_values_is_refused(self):
        # Arrange
        values: list[int] = []

        # Act
        with pytest.raises(ValueError) as refused:
            output.nearest_rank(values, 0.9)

        # Assert
        assert str(refused.value) == "a percentile needs at least one value"


class TestPublish:
    def test_it_writes_the_film(self, tmp_path):
        # Arrange
        folder = tmp_path / "film"

        # Act
        output.publish(
            folder=folder,
            blob=b"film",
            film=film(banks=1, frames=2, fields=9, hold_fields=6),
            version=VERSION,
        )

        # Assert
        assert (folder / output.ASSETS / output.FILM).read_bytes() == b"film"

    def test_it_writes_the_header(self, tmp_path):
        # Arrange
        folder = tmp_path / "film"

        # Act
        output.publish(
            folder=folder,
            blob=b"film",
            film=film(banks=3, frames=2, fields=9, hold_fields=6),
            version=VERSION,
        )

        # Assert
        assert "#define MOVIE_BANKS 3u" in (folder / output.HEADER).read_text()

    def test_the_header_says_how_long_to_hold_the_last_frame(self, tmp_path):
        # Arrange
        folder = tmp_path / "film"

        # Act
        output.publish(
            folder=folder,
            blob=b"film",
            film=film(banks=1, frames=2, fields=9, hold_fields=10),
            version=VERSION,
        )

        # Assert
        assert "#define MOVIE_HOLD_FIELDS 10u" in (folder / output.HEADER).read_text()

    def test_the_header_says_how_many_fields_the_film_lasts(self, tmp_path):
        # Arrange
        path = tmp_path / "movie.h"

        # Act
        output.write_header(
            path, film(banks=1, frames=2, fields=1234, hold_fields=6), version=VERSION
        )

        # Assert
        assert "#define MOVIE_FIELDS 1234ul" in path.read_text()

    def test_a_film_with_no_fields_is_refused(self, tmp_path):
        # Arrange
        path = tmp_path / "movie.h"

        # Act
        with pytest.raises(ValueError) as refused:
            output.write_header(
                path, film(banks=1, frames=1, fields=0, hold_fields=6), version=VERSION
            )

        # Assert
        assert str(refused.value) == "a film needs at least one field"

    def test_it_leaves_no_staged_file_behind(self, tmp_path):
        # Arrange
        folder = tmp_path / "film"

        # Act
        output.publish(
            folder=folder,
            blob=b"film",
            film=film(banks=1, frames=2, fields=9, hold_fields=6),
            version=VERSION,
        )

        # Assert
        left = [path.name for path in tmp_path.rglob("*") if path.name.endswith(output.STAGED)]
        assert left == []


class TestAnInterruptedPublish:
    def test_the_old_film_is_gone_before_the_new_header_lands(self, tmp_path, monkeypatch):
        # Arrange
        folder = tmp_path / "film"
        output.publish(
            folder=folder,
            blob=b"old",
            film=film(banks=1, frames=1, fields=9, hold_fields=6),
            version=VERSION,
        )
        real_replace = output.Path.replace

        def killed_before_the_film(self, target):
            if self.name == output.FILM + output.STAGED:
                raise KeyboardInterrupt
            return real_replace(self, target)

        monkeypatch.setattr(output.Path, "replace", killed_before_the_film)

        # Act
        with pytest.raises(KeyboardInterrupt):
            output.publish(
                folder=folder,
                blob=b"new",
                film=film(banks=2, frames=9, fields=9, hold_fields=6),
                version=VERSION,
            )

        # Assert
        assert (folder / output.ASSETS / output.FILM).exists() is False
        assert "#define MOVIE_BANKS 2u" in (folder / output.HEADER).read_text()


class TestClear:
    def test_it_removes_staged_leftovers(self, tmp_path):
        # Arrange
        folder = tmp_path / "film"
        (folder / output.ASSETS).mkdir(parents=True)
        (folder / output.ASSETS / (output.FILM + output.STAGED)).write_bytes(b"torn")
        (folder / (output.HEADER + output.STAGED)).write_text("torn")

        # Act
        output.clear(folder)

        # Assert
        assert sorted(path.name for path in tmp_path.rglob("*")) == ["assets", "film"]

    def test_it_removes_a_previous_film(self, tmp_path):
        # Arrange
        folder = tmp_path / "film"
        output.publish(
            folder=folder,
            blob=b"old",
            film=film(banks=1, frames=1, fields=9, hold_fields=6),
            version=VERSION,
        )

        # Act
        output.clear(folder)

        # Assert
        assert (folder / output.ASSETS / output.FILM).exists() is False
        assert (folder / output.HEADER).exists() is False

    def test_nothing_to_clear_is_not_an_error(self, tmp_path):
        # Arrange
        folder = tmp_path / "film"

        # Act
        output.clear(folder)

        # Assert
        assert list(tmp_path.iterdir()) == []


class TestHoldLimits:
    def test_a_hold_past_one_byte_is_written_whole(self, tmp_path):
        # Arrange
        path = tmp_path / "movie.h"

        # Act
        output.write_header(
            path, film(banks=1, frames=2, fields=9, hold_fields=599), version=VERSION
        )

        # Assert
        assert "#define MOVIE_HOLD_FIELDS 599u\n" in path.read_text()

    @pytest.mark.parametrize("fields", [0, 0x10000])
    def test_a_hold_the_player_cannot_count_is_refused(self, tmp_path, fields):
        # Arrange
        path = tmp_path / "movie.h"

        # Act
        with pytest.raises(ValueError) as refused:
            output.write_header(
                path, film(banks=1, frames=2, fields=9, hold_fields=fields), version=VERSION
            )

        # Assert
        assert str(refused.value) == (
            f"the player counts the hold in 16 bits, so {fields} fields cannot be held"
        )


class TestARefusedPublish:
    def test_a_header_the_player_cannot_read_leaves_no_earlier_film(self, tmp_path):
        # Arrange
        folder = tmp_path / "film"
        output.publish(
            folder=folder,
            blob=b"old",
            film=film(banks=1, frames=1, fields=9, hold_fields=6),
            version=VERSION,
        )
        keys = tuple(output.Key(bank=0, offset=0, frame=0, field=0) for _ in range(255))

        # Act
        with pytest.raises(ValueError) as refused:
            output.publish(
                folder=folder,
                blob=b"new",
                film=film(banks=1, frames=1, fields=9, hold_fields=6, keys=keys),
                version=VERSION,
            )

        # Assert
        assert str(refused.value) == (
            "the player indexes seek points in one byte, so 255 is more than 254"
        )
        assert list(folder.rglob("movie*")) == []


class TestFrameLimits:
    @pytest.mark.parametrize("frames", [0, 0x10000])
    def test_a_frame_count_the_player_cannot_count_is_refused(self, tmp_path, frames):
        # Arrange
        path = tmp_path / "movie.h"

        # Act
        with pytest.raises(ValueError) as refused:
            output.write_header(
                path, film(banks=1, frames=frames, fields=9, hold_fields=6), version=VERSION
            )

        # Assert
        assert str(refused.value) == (
            f"the player counts frames in 16 bits, so a film of {frames} cannot play"
        )

    def test_the_largest_count_the_player_holds_is_written(self, tmp_path):
        # Arrange
        path = tmp_path / "movie.h"

        # Act
        output.write_header(
            path, film(banks=1, frames=0xFFFF, fields=9, hold_fields=6), version=VERSION
        )

        # Assert
        assert "#define MOVIE_FRAMES 65535u\n" in path.read_text()


class TestTheMenuSwitch:
    @pytest.mark.parametrize(("menu", "line"), [(False, "0u"), (True, "1u")], ids=["off", "on"])
    def test_the_header_tells_the_player_whether_to_draw_the_menu(self, tmp_path, menu, line):
        # Arrange
        path = tmp_path / "movie.h"

        # Act
        output.write_header(
            path, film(banks=1, frames=2, fields=9, hold_fields=6, menu=menu), version=VERSION
        )

        # Assert
        assert f"#define MOVIE_MENU {line}\n" in path.read_text()


class TestTheVersionCheck:
    def test_a_player_of_another_minor_version_refuses_to_build_the_film(self, tmp_path):
        # Arrange
        path = tmp_path / "movie.h"

        # Act
        text = header_of(path)

        # Assert
        assert (
            "#if FMV_VERSION_MAJOR != 1 || FMV_VERSION_MINOR != 3\n"
            "#error this film was baked by smsggmedia 1.3 " in text
        )


class TestTheMovieTheLibraryPlays:
    def test_the_header_holds_one_movie_with_its_figures_and_facts(self, tmp_path):
        # Arrange
        path = tmp_path / "movie.h"

        # Act
        text = header_of(path, seconds=7, field_milli=49702)

        # Assert
        assert (
            "static const fmv_movie movie = {\n"
            "    movie_keys, MOVIE_FIELDS, MOVIE_FRAMES, MOVIE_HOLD_FIELDS,\n"
            "    7u, 49702u, MOVIE_KEYS, MOVIE_FIRST_BANK,\n"
            "    MOVIE_BANKS, MOVIE_MENU,\n"
            "    {256u, 192u, 12u, 5u, 4u, 2u, 5u, 6700u, 511u},\n"
            "};\n" in text
        )
