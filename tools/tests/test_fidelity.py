import numpy as np
import pytest
from fmvcore import colour

from smsggmedia import fidelity, lattice, palettes, pattern, sight, workingset

CELL = pattern.TILE_PX


class TestSourceCells:
    def test_each_cell_holds_its_own_pixels_in_oklab(self):
        # Arrange
        frame = np.random.default_rng(2).integers(0, 256, (CELL, 2 * CELL, 3), dtype=np.uint8)

        # Act
        result = fidelity.source_cells(frame, 1.0)

        # Assert
        wanted = colour.srgb_to_oklab(frame[:, CELL:].astype(np.float32) / 255.0)
        assert np.array_equal(result[1], wanted) is True

    def test_the_chroma_weight_scales_colour_and_leaves_lightness(self):
        # Arrange
        frame = np.random.default_rng(2).integers(0, 256, (CELL, CELL, 3), dtype=np.uint8)
        plain = fidelity.source_cells(frame, 1.0)

        # Act
        result = fidelity.source_cells(frame, 2.0)

        # Assert
        assert result == pytest.approx(plain * np.array([1.0, 2.0, 2.0]))


RED, WHITE = 0x03, 0x3F


def scene(own: tuple[int, int], resident: tuple[int, int]):
    cram = np.zeros(32, dtype=np.uint16)
    cram[1], cram[2] = RED, WHITE
    tiles = np.stack([np.full((CELL, CELL), index, dtype=np.uint8) for index in own])
    fitted = palettes.FramePalettes(
        cram=cram, choice=np.zeros(2, dtype=np.uint8), indices=tiles, rows=1, columns=2
    )
    cache = workingset.WorkingSet(capacity=8, reserved=1)
    held = np.stack([np.full((CELL, CELL), index, dtype=np.uint8) for index in resident])
    slots = cache.allocate(pattern.pack_patterns(held), referenced=set()).slots
    return fitted, cache, slots


def measured(fitted, cache, slots) -> tuple[float, float]:
    frame = fitted.render()
    return fidelity.displayed_error(
        fidelity.source_cells(frame, 1.0),
        sight.of_frame(frame),
        fitted,
        shown_slot=slots,
        cache=cache,
        chroma_weight=1.0,
    )


class TestDisplayedError:
    def test_a_frame_showing_its_own_tiles_has_no_error(self):
        # Arrange
        fitted, cache, slots = scene((1, 2), (1, 2))

        # Act
        result = measured(fitted, cache, slots)

        # Assert
        assert result == pytest.approx((0.0, 0.0), abs=1e-9)

    def test_a_wrong_tile_costs_the_distance_between_the_two_colours(self):
        # Arrange
        fitted, cache, slots = scene((1, 2), (1, 2))
        wrong = slots[[0, 0]]

        # Act
        result = measured(fitted, cache, wrong)

        # Assert
        lab = lattice.MASTER_SYSTEM.oklab().astype(np.float64)
        gap = float(((lab[RED] - lab[WHITE]) ** 2).sum()) / 2.0
        assert result == pytest.approx((gap, gap), rel=1e-5)

    def test_it_scores_the_tile_a_slot_draws_not_the_one_it_was_made_from(self):
        # Arrange
        fitted, cache, slots = scene((1, 2), (1, 2))
        cache.redraw(int(slots[1]), cache.payload_of(int(slots[0])))

        # Act
        result = measured(fitted, cache, slots)

        # Assert
        assert result[1] > 0.0

    def test_a_cell_nothing_was_placed_in_counts_as_black(self):
        # Arrange
        fitted, cache, slots = scene((0, 2), (1, 2))
        unplaced = np.array([workingset.UNPLACED, slots[1]], dtype=np.int32)

        # Act
        result = measured(fitted, cache, unplaced)

        # Assert
        assert result == pytest.approx((0.0, 0.0), abs=1e-9)

    @pytest.mark.parametrize("slot", [5, 9])
    def test_a_slot_with_no_resident_pattern_is_refused(self, slot):
        # Arrange
        fitted, cache, slots = scene((1, 2), (1, 2))
        shown = np.array([slots[0], slot], dtype=np.int32)

        # Act
        with pytest.raises(ValueError) as refused:
            measured(fitted, cache, shown)

        # Assert
        assert str(refused.value) == f"cell 1 shows slot {slot}, which holds no resident pattern"
