import numpy as np
import pytest
from fmvcore import colour

from smsggmedia import lattice, sight

CELL = 8


def checkerboard(phase: int) -> np.ndarray:
    rows, columns = np.mgrid[0:CELL, 0:CELL]
    lit = (rows + columns + phase) % 2 == 0
    return np.repeat(np.where(lit, 255, 0)[..., None], 3, axis=2).astype(np.uint8)


class TestOfFrame:
    def test_cells_are_read_left_to_right_then_down(self):
        # Arrange
        levels = np.array([[0, 60, 120], [180, 220, 255]], dtype=np.uint8)
        frame = np.repeat(np.kron(levels, np.ones((CELL, CELL), np.uint8))[..., None], 3, axis=2)

        # Act
        result = sight.of_frame(frame)

        # Assert
        wanted = colour.srgb_to_linear(levels.reshape(-1) / 255.0)
        assert result.light[:, 0, 0, 0] == pytest.approx(wanted)

    def test_two_phases_of_one_dither_look_alike(self):
        # Arrange
        frame = np.concatenate([checkerboard(0), checkerboard(1)], axis=1)

        # Act
        result = sight.of_frame(frame)

        # Assert
        assert float(sight.distance(result.seen[:1], result.seen[1:])[0]) < 0.12

    def test_a_dither_looks_as_bright_as_the_light_it_gives(self):
        # Arrange
        half = np.full((CELL, CELL, 3), 188, dtype=np.uint8)
        frame = np.concatenate([checkerboard(0), half], axis=1)

        # Act
        result = sight.of_frame(frame)

        # Assert
        middle = result.seen.reshape(2, CELL, CELL, 3)[:, 3:5, 3:5, 0].mean(axis=(1, 2))
        assert middle[0] == pytest.approx(middle[1], abs=0.01)


class TestAt:
    def test_it_keeps_only_the_cells_asked_for(self):
        # Arrange
        frame = np.random.default_rng(4).integers(0, 256, (CELL, 3 * CELL, 3), dtype=np.uint8)
        whole = sight.of_frame(frame)

        # Act
        result = whole.at(np.array([2, 0]))

        # Assert
        assert np.array_equal(result.seen, whole.seen[[2, 0]]) is True
        assert np.array_equal(result.light, whole.light[[2, 0]]) is True


class TestNear:
    def test_it_is_the_oklab_of_every_pixel_without_a_blur(self):
        # Arrange
        frame = np.random.default_rng(5).integers(0, 256, (CELL, CELL, 3), dtype=np.uint8)
        view = sight.of_frame(frame)

        # Act
        result = view.near()

        # Assert
        wanted = colour.srgb_to_oklab(frame.astype(np.float64) / 255.0).reshape(1, -1)
        assert result == pytest.approx(wanted, abs=1e-6)


class TestSeenTiles:
    def test_a_flat_tile_looks_like_its_own_colour(self):
        # Arrange
        space = lattice.MASTER_SYSTEM
        entries = np.arange(16, dtype=np.uint16)
        tiles = np.full((1, CELL, CELL), 3, dtype=np.uint8)

        # Act
        result = sight.seen_tiles(tiles, entries, space)

        # Assert
        assert result.reshape(-1, 3) == pytest.approx(
            np.repeat(space.oklab()[3][None], CELL * CELL, axis=0), abs=1e-5
        )


class TestDistance:
    def test_it_is_the_root_mean_square_oklab_gap_of_each_cell(self):
        # Arrange
        near = np.zeros((2, 6))
        far = np.array([[0.3, 0.0, 0.0, 0.3, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0, 0.4, 0.3]])

        # Act
        result = sight.distance(near, far)

        # Assert
        assert result == pytest.approx([0.3, 0.5 / np.sqrt(2.0)])
