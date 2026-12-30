import numpy as np
import pytest

from smsggmedia import fidelity, limits, palettes, pattern, placement, sight, workingset

CELL = 8
DISTINCT_TILES = 8
FREE_SLOTS = 3
RED, GREEN, DARK_GREEN, GREY, WHITE = 0x03, 0x0C, 0x08, 0x2A, 0x3F


def rules(**changed) -> placement.Rules:
    plain = {
        "cap": 64,
        "chroma_weight": 1.0,
        "reuse_threshold": 0.0,
        "upload_ceiling": None,
        "strength": 0.0,
    }
    return placement.Rules(**{**plain, **changed})


def fitted_frame(seed: int, *, columns: int = 4, rows: int = 2):
    rng = np.random.default_rng(seed)
    frame = rng.integers(0, 256, (rows * CELL, columns * CELL, 3), dtype=np.uint8)
    return palettes.fit_or_keep(frame, None, margin=0.0), frame


def place(fitted, frame, cache, committed_slot, **changed):
    scene = placement.Scene(fitted, sight.of_frame(frame), cache, rules(**changed))
    cells = fitted.choice.shape[0]
    features = fidelity.cell_colours(fitted.indices, fitted, 1.0).reshape(cells, -1)
    return placement.place(scene, features, committed_slot=committed_slot)


def nothing_shown(cells: int = 8) -> np.ndarray:
    return np.full(cells, -1, dtype=np.int64)


class TestFreeSlots:
    def test_every_allocatable_slot_is_free_when_nothing_is_protected(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=10, reserved=2)
        protected: set[int] = set()

        # Act
        result = placement.free_slots(cache, protected)

        # Assert
        assert result == 8

    def test_a_protected_reserved_slot_does_not_count_twice(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=10, reserved=2)
        protected = {0, 1, 5}

        # Act
        result = placement.free_slots(cache, protected)

        # Assert
        assert result == 7

    def test_no_slot_is_free_when_every_one_is_protected(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=10, reserved=2)
        protected = set(range(10))

        # Act
        result = placement.free_slots(cache, protected)

        # Assert
        assert result == 0


class TestPlace:
    def test_a_frame_that_fits_places_every_cell(self):
        # Arrange
        fitted, frame = fitted_frame(3)
        cache = workingset.WorkingSet(capacity=64, reserved=1)
        committed = nothing_shown()

        # Act
        result = place(fitted, frame, cache, committed)

        # Assert
        assert (int((result.cell_slot == workingset.UNPLACED).sum()), result.collisions) == (0, 0)

    def test_a_frame_short_of_slots_merges_rather_than_dropping(self):
        # Arrange
        fitted, frame = fitted_frame(4)
        cache = workingset.WorkingSet(capacity=4, reserved=1)
        committed = nothing_shown()

        # Act
        result = place(fitted, frame, cache, committed)

        # Assert
        assert (
            int((result.cell_slot == workingset.UNPLACED).sum()),
            len({int(slot) for slot in result.cell_slot}) <= 3,
        ) == (0, True)

    def test_no_free_slot_leaves_fresh_cells_unplaced_and_uploads_nothing(self):
        # Arrange
        fitted, frame = fitted_frame(5)
        cache = workingset.WorkingSet(capacity=4, reserved=1)
        committed = np.array([1, 2, 3, 1, 2, 3, 1, 2], dtype=np.int64)

        # Act
        result = place(fitted, frame, cache, committed)

        # Assert
        assert (int((result.cell_slot == workingset.UNPLACED).sum()), result.uploads) == (8, [])

    def test_an_upload_never_lands_on_a_slot_still_on_screen(self):
        # Arrange
        fitted, frame = fitted_frame(6)
        cache = workingset.WorkingSet(capacity=8, reserved=1)
        on_screen = np.array([1, 2, 1, 2, 1, 2, 1, 2], dtype=np.int64)

        # Act
        result = place(fitted, frame, cache, on_screen)

        # Assert
        assert {slot for slot, _ in result.uploads}.isdisjoint({1, 2})


class TestMergedCells:
    def test_a_frame_that_fits_merges_nothing(self):
        # Arrange
        fitted, frame = fitted_frame(3)
        cache = workingset.WorkingSet(capacity=64, reserved=1)

        # Act
        result = place(fitted, frame, cache, nothing_shown())

        # Assert
        assert result.merged == 0

    def test_a_frame_short_of_slots_counts_the_cells_it_merged(self):
        # Arrange
        fitted, frame = fitted_frame(4)
        cache = workingset.WorkingSet(capacity=4, reserved=1)

        # Act
        result = place(fitted, frame, cache, nothing_shown())

        # Assert
        assert result.merged >= DISTINCT_TILES - FREE_SLOTS

    def test_no_free_slot_merges_nothing(self):
        # Arrange
        fitted, frame = fitted_frame(4)
        cache = workingset.WorkingSet(capacity=4, reserved=1)
        on_screen = np.array([1, 2, 3, 1, 2, 3, 1, 2], dtype=np.int64)

        # Act
        result = place(fitted, frame, cache, on_screen)

        # Assert
        assert result.merged == 0


class TestWithinCeiling:
    def test_the_most_demanded_patterns_survive(self):
        # Arrange
        keep = np.arange(3 * CELL * CELL, dtype=np.uint8).reshape(3, CELL, CELL)
        mapping = np.array([0, 2, 2, 2, 1, 2], dtype=np.intp)

        # Act
        result, remapped = placement.within_ceiling(keep, mapping, 1)

        # Assert
        assert (result.shape[0], remapped.tolist()) == (1, [-1, 0, 0, 0, -1, 0])


def tile(value: int) -> np.ndarray:
    return np.full((CELL, CELL), value, dtype=np.uint8)


def checker(first: int, second: int) -> np.ndarray:
    rows, columns = np.mgrid[0:CELL, 0:CELL]
    return np.where((rows + columns) % 2 == 0, first, second).astype(np.uint8)


def one_cell(own: np.ndarray, *, choice: int = 0) -> palettes.FramePalettes:
    cram = np.zeros(32, dtype=np.uint16)
    cram[1:6] = RED, GREEN, DARK_GREEN, GREY, WHITE
    cram[17:22] = WHITE, GREY, DARK_GREEN, GREEN, RED
    return palettes.FramePalettes(
        cram=cram,
        choice=np.full(1, choice, dtype=np.uint8),
        indices=own[None],
        rows=1,
        columns=1,
    )


def resident(*tiles: np.ndarray) -> tuple[workingset.WorkingSet, list[int]]:
    cache = workingset.WorkingSet(capacity=8, reserved=1)
    allocation = cache.allocate(pattern.pack_patterns(np.stack(tiles)), referenced=set())
    return cache, [int(slot) for slot in allocation.slots]


def scene_of(fitted, cache, **changed) -> placement.Scene:
    return placement.Scene(fitted, sight.of_frame(fitted.render()), cache, rules(**changed))


class TestReusingATile:
    def test_a_cell_already_on_the_console_is_not_sent_again(self):
        # Arrange
        fitted = one_cell(tile(2))
        cache, (_, green) = resident(tile(1), tile(2))

        # Act
        result = place(fitted, fitted.render(), cache, nothing_shown(1))

        # Assert
        assert (result.cell_slot.tolist(), result.uploads) == ([green], [])

    def test_a_tile_redrawn_for_another_cell_is_refused_where_it_looks_worse(self):
        # Arrange
        fitted = one_cell(tile(2))
        cache, (green,) = resident(tile(2))
        cache.redraw(green, pattern.pack_patterns(tile(1)[None])[0].tobytes())
        scene = scene_of(fitted, cache)

        # Act
        result = placement._still_good(scene, np.array([green], dtype=np.int32))

        # Assert
        assert result.tolist() == [workingset.UNPLACED]

    def test_a_tile_drawn_as_it_was_made_is_kept(self):
        # Arrange
        fitted = one_cell(tile(2))
        cache, (green,) = resident(tile(2))
        scene = scene_of(fitted, cache)

        # Act
        result = placement._still_good(scene, np.array([green], dtype=np.int32))

        # Assert
        assert result.tolist() == [green]

    def test_a_tile_refused_for_its_redrawn_dots_is_sent_again(self):
        # Arrange
        fitted = one_cell(tile(2))
        cache, (green,) = resident(tile(2))
        cache.redraw(green, pattern.pack_patterns(tile(1)[None])[0].tobytes())

        # Act
        result = place(fitted, fitted.render(), cache, nothing_shown(1))

        # Assert
        assert cache.drawn(result.cell_slot).tolist() == [tile(2).tolist()]
        assert len(result.uploads) == 1


class TestClosestStandIns:
    def _stand_in(self, fitted, cache, slot, candidates):
        return placement.closest_standins(
            scene_of(fitted, cache),
            np.array([slot], dtype=np.int32),
            np.array([0], dtype=np.intp),
            candidates,
        )

    def test_a_stand_in_gives_way_to_a_closer_tile_already_on_screen(self):
        # Arrange
        fitted = one_cell(tile(3))
        cache, (red, green) = resident(tile(1), tile(2))

        # Act
        result = self._stand_in(fitted, cache, red, {red, green})

        # Assert
        assert result.tolist() == [green]

    def test_a_stand_in_is_drawn_through_the_cell_s_own_palette(self):
        # Arrange
        fitted = one_cell(tile(3), choice=1)
        cache, (red, light_green) = resident(tile(5), tile(4))

        # Act
        result = self._stand_in(fitted, cache, red, {red, light_green})

        # Assert
        assert result.tolist() == [light_green]

    def test_the_tile_a_slot_draws_is_what_counts(self):
        # Arrange
        fitted = one_cell(tile(2))
        cache, (first, second) = resident(tile(1), tile(4))
        cache.redraw(second, pattern.pack_patterns(tile(2)[None])[0].tobytes())

        # Act
        result = self._stand_in(fitted, cache, first, {first, second})

        # Assert
        assert result.tolist() == [second]

    def test_a_flat_cell_takes_a_flat_tile_over_a_dither_of_the_same_light(self):
        # Arrange
        fitted = one_cell(tile(4))
        cache, (dots, flat) = resident(checker(0, 5), tile(4))

        # Act
        result = self._stand_in(fitted, cache, dots, {dots, flat})

        # Assert
        assert result.tolist() == [flat]


class TestRefined:
    def _uploaded(self, strength):
        frame = np.full((CELL, CELL, 3), 128, dtype=np.uint8)
        fitted = one_cell(tile(4))
        cache = workingset.WorkingSet(capacity=8, reserved=1)
        uploads = cache.allocate(pattern.pack_patterns(tile(4)[None]), referenced=set()).uploads
        scene = placement.Scene(fitted, sight.of_frame(frame), cache, rules(strength=strength))
        slots = np.array([uploads[0][0]], dtype=np.int32)
        return scene, slots, uploads

    def test_a_sent_tile_is_redrawn_to_look_closer_to_the_film(self):
        # Arrange
        scene, slots, uploads = self._uploaded(limits.DEFAULT_DITHER)
        before = placement._looks(scene, scene.cache.drawn(slots), scene.fitted.choice)

        # Act
        placement.refined(scene, slots, uploads)

        # Assert
        after = placement._looks(scene, scene.cache.drawn(slots), scene.fitted.choice)
        source = scene.view.seen
        assert float(sight.distance(after, source)[0]) < float(sight.distance(before, source)[0])

    def test_what_is_sent_is_what_the_slot_draws(self):
        # Arrange
        scene, slots, uploads = self._uploaded(limits.DEFAULT_DITHER)

        # Act
        result = placement.refined(scene, slots, uploads)

        # Assert
        slot = int(slots[0])
        assert result == [(slot, scene.cache.payload_of(slot))]
        assert result != uploads

    def test_without_a_dither_the_tiles_are_left_as_they_were(self):
        # Arrange
        scene, slots, uploads = self._uploaded(0.0)

        # Act
        result = placement.refined(scene, slots, uploads)

        # Assert
        assert result == uploads

    def test_nothing_sent_is_nothing_redrawn(self):
        # Arrange
        scene, slots, _ = self._uploaded(limits.DEFAULT_DITHER)

        # Act
        result = placement.refined(scene, slots, [])

        # Assert
        assert result == []


class TestDotWeight:
    @pytest.mark.parametrize(("strength", "wanted"), [(1.0, 0.01), (0.5, 0.02)])
    def test_a_weaker_dither_asks_for_calmer_dots(self, strength, wanted):
        # Arrange
        asked = rules(strength=strength)

        # Act
        result = asked.dot_weight(one_cell(tile(1)))

        # Assert
        assert result == pytest.approx(wanted)
