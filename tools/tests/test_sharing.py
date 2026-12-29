import numpy as np
import pytest

from smsggmedia import limits, palettes, sharing, sight

CELL = 8
BLACK, RED, GREEN, WHITE = 0x00, 0x03, 0x0C, 0x3F


def tile(value: int) -> np.ndarray:
    return np.full((CELL, CELL), value, dtype=np.uint8)


def fitted_to(indices: np.ndarray, choice: list[int]) -> palettes.FramePalettes:
    cram = np.zeros(32, dtype=np.uint16)
    cram[1], cram[2], cram[3] = RED, GREEN, WHITE
    cram[17], cram[18], cram[19] = GREEN, WHITE, RED
    return palettes.FramePalettes(
        cram=cram,
        choice=np.array(choice, dtype=np.uint8),
        indices=indices,
        rows=1,
        columns=len(choice),
    )


def fresh_of(fitted: palettes.FramePalettes, frame: np.ndarray | None = None) -> sharing.Fresh:
    shown = fitted.render() if frame is None else frame
    return sharing.Fresh(fitted.indices, fitted.choice, sight.of_frame(shown))


def share(fitted, room, *, frame=None, strength=limits.DEFAULT_DITHER):
    return sharing.shared_tiles(fresh_of(fitted, frame), fitted, room=room, strength=strength)


def noise(seed: int, cells: int) -> tuple[palettes.FramePalettes, np.ndarray]:
    rng = np.random.default_rng(seed)
    frame = rng.integers(0, 256, (CELL, cells * CELL, 3), dtype=np.uint8)
    return palettes.fit_or_keep(frame, None, margin=0.0), frame


class TestRoomForEverything:
    def test_every_cell_keeps_its_own_tile(self):
        # Arrange
        fitted = fitted_to(np.stack([tile(1), tile(2), tile(3)]), [0, 0, 1])

        # Act
        keep, mapping = share(fitted, 3)

        # Assert
        assert np.array_equal(keep[mapping], fitted.indices) is True

    def test_equal_tiles_take_one_slot_whatever_their_palette(self):
        # Arrange
        fitted = fitted_to(np.stack([tile(1), tile(1), tile(2)]), [0, 1, 0])

        # Act
        keep, mapping = share(fitted, 2)

        # Assert
        assert (keep.shape[0], mapping.tolist()) == (2, [0, 0, 1])


class TestTooFewSlots:
    @pytest.mark.parametrize("room", [1, 4, 10, 39])
    def test_no_more_tiles_are_drawn_than_there_is_room_for(self, room):
        # Arrange
        fitted, frame = noise(3, 40)
        single = palettes.FramePalettes(
            cram=fitted.cram,
            choice=np.zeros(40, dtype=np.uint8),
            indices=fitted.indices,
            rows=1,
            columns=40,
        )

        # Act
        keep, mapping = share(single, room, frame=frame)

        # Assert
        assert keep.shape[0] <= room
        assert (mapping.size, int(mapping.min()) >= 0) == (40, True)
        assert int(mapping.max()) < keep.shape[0]

    def test_a_shared_tile_is_never_taken_across_palettes(self):
        # Arrange
        indices = np.stack([tile(1), tile(1), tile(2), tile(1), tile(1)])
        indices[1, 0, 0] = 2
        indices[4, 0, 0] = 2
        fitted = fitted_to(indices, [0, 0, 0, 1, 1])

        # Act
        keep, mapping = share(fitted, 3)

        # Assert
        drawn = [int(np.bincount(keep[mapping[cell]].reshape(-1)).argmax()) for cell in range(5)]
        assert drawn == [1, 1, 2, 1, 1]

    def test_the_cells_that_differ_most_get_the_slots(self):
        # Arrange
        reds = [tile(1), tile(1), tile(1)]
        reds[1][0, 0], reds[2][7, 7] = 2, 2
        fitted = fitted_to(np.stack([*reds, tile(3)]), [0, 0, 0, 0])

        # Act
        keep, mapping = share(fitted, 2)

        # Assert
        assert (mapping[0] == mapping[1] == mapping[2], int(keep[mapping[3]][4, 4])) == (True, 3)

    def test_a_shared_tile_is_drawn_from_the_light_of_all_its_cells(self):
        # Arrange
        frame = np.zeros((CELL, 2 * CELL, 3), dtype=np.uint8)
        frame[:, CELL:] = 255
        fitted = fitted_to(np.stack([tile(0), tile(3)]), [0, 0])

        # Act
        keep, _ = share(fitted, 1, frame=frame)

        # Assert
        assert float((keep[0] == 3).mean()) == pytest.approx(0.5, abs=0.13)

    def test_cells_that_look_the_same_need_one_slot(self):
        # Arrange
        indices = np.stack([tile(1), tile(1)])
        indices[1, 0, 0] = 2
        fitted = fitted_to(indices, [0, 0])
        frame = np.full((CELL, 2 * CELL, 3), 90, dtype=np.uint8)

        # Act
        keep, mapping = share(fitted, 1, frame=frame)

        # Assert
        assert (keep.shape[0], mapping.tolist()) == (1, [0, 0])

    def test_no_slot_is_spent_on_cells_that_already_look_alike(self):
        # Arrange
        indices = np.stack([tile(1), tile(1), tile(1)])
        indices[1, 0, 0], indices[2, 0, 0] = 2, 3
        fitted = fitted_to(indices, [0, 0, 0])
        frame = np.full((CELL, 3 * CELL, 3), 90, dtype=np.uint8)

        # Act
        keep, mapping = share(fitted, 2, frame=frame)

        # Assert
        assert (keep.shape[0], mapping.tolist()) == (1, [0, 0, 0])

    def test_a_crowded_frame_still_stays_inside_its_room(self):
        # Arrange
        colours = np.random.default_rng(11).integers(0, 256, (1, 900, 3), dtype=np.uint8)
        frame = np.kron(colours, np.ones((CELL, CELL, 1), dtype=np.uint8))
        fitted = palettes.fit_or_keep(frame, None, margin=0.0, ordered_dither=1.0)

        # Act
        keep, mapping = share(fitted, 60, frame=frame)

        # Assert
        assert keep.shape[0] <= 60
        assert int(mapping.min()) >= 0

    def test_the_same_cells_always_share_the_same_way(self):
        # Arrange
        fitted, frame = noise(9, 60)
        first = share(fitted, 12, frame=frame)

        # Act
        second = share(fitted, 12, frame=frame)

        # Assert
        assert np.array_equal(first[0], second[0]) is True
        assert first[1].tolist() == second[1].tolist()
