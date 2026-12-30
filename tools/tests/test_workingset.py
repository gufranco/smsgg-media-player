import numpy as np
import pytest

from smsggmedia import pattern, workingset


def patterns(values: list[int]) -> np.ndarray:
    return np.array([[v] * 32 for v in values], dtype=np.uint8)


class TestAllocate:
    def test_the_first_frame_fills_from_the_bottom(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=8)

        # Act
        result = cache.allocate(patterns([1, 2, 3]), referenced=set())

        # Assert
        assert result.slots.tolist() == [0, 1, 2]

    def test_a_pattern_already_resident_is_not_uploaded_again(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=8)
        cache.allocate(patterns([1, 2, 3]), referenced=set())

        # Act
        result = cache.allocate(patterns([2, 3]), referenced=set())

        # Assert
        assert result.uploads == []
        assert result.slots.tolist() == [1, 2]

    def test_a_new_pattern_avoids_a_referenced_slot(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=3)
        cache.allocate(patterns([1, 2, 3]), referenced=set())

        # Act
        result = cache.allocate(patterns([9]), referenced={0, 2})

        # Assert
        assert result.slots.tolist() == [1]

    def test_a_referenced_slot_is_never_overwritten(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=3)
        cache.allocate(patterns([1, 2, 3]), referenced=set())

        # Act
        result = cache.allocate(patterns([7, 8]), referenced={0, 1, 2})

        # Assert
        assert result.slots.tolist() == [workingset.UNPLACED] * 2
        assert result.uploads == []

    def test_a_pattern_that_finds_no_slot_reports_unplaced(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=2)
        cache.allocate(patterns([1, 2]), referenced=set())

        # Act
        result = cache.allocate(patterns([5, 6, 7]), referenced={0})

        # Assert
        assert (result.slots == workingset.UNPLACED).sum() == 2

    def test_uploads_carry_the_bytes_for_each_new_slot(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=8)

        # Act
        result = cache.allocate(patterns([4]), referenced=set())

        # Assert
        assert result.uploads == [(0, bytes([4] * 32))]

    def test_consecutive_new_patterns_take_consecutive_slots(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=8)

        # Act
        result = cache.allocate(patterns([1, 2, 3, 4]), referenced=set())

        # Assert
        assert result.slots.tolist() == [0, 1, 2, 3]

    def test_capacity_is_never_exceeded(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=4)

        # Act
        result = cache.allocate(patterns(list(range(1, 10))), referenced=set())

        # Assert
        placed = [s for s in result.slots.tolist() if s != workingset.UNPLACED]
        assert len(placed) == 4
        assert max(placed) < 4

    def test_a_zero_capacity_set_is_refused(self):
        # Arrange
        capacity = 0

        # Act
        with pytest.raises(ValueError) as refused:
            workingset.WorkingSet(capacity=capacity)

        # Assert
        assert str(refused.value) == "a working set needs a capacity of at least one slot"

    def test_patterns_of_the_wrong_width_are_refused(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=4)
        narrow = np.zeros((2, 16), dtype=np.uint8)

        # Act
        with pytest.raises(ValueError) as refused:
            cache.allocate(narrow, referenced=set())

        # Assert
        assert str(refused.value) == "patterns must be rows of 32 bytes, got (2, 16)"


class TestRelabel:
    def test_a_relabelled_tile_is_found_by_the_pixels_it_draws(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=4)
        cache.allocate(patterns([1]), referenced=set())
        cache.redraw(0, bytes([7] * 32))

        # Act
        cache.relabel(np.array([0]))

        # Assert
        assert cache.slots_of(patterns([1, 7])).tolist() == [workingset.UNPLACED, 0]

    def test_two_slots_drawing_the_same_pixels_both_stay_usable(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=2)
        cache.allocate(patterns([1, 7]), referenced=set())
        cache.redraw(0, bytes([7] * 32))
        cache.relabel(np.array([0]))

        # Act
        result = cache.allocate(patterns([5]), referenced={1})

        # Assert
        assert result.slots.tolist() == [0]
        assert cache.slots_of(patterns([5, 7])).tolist() == [0, 1]


class TestResidents:
    def test_an_empty_set_has_no_residents(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=4)

        # Act
        slots, data = cache.residents()

        # Assert
        assert slots.size == 0
        assert data.shape == (0, workingset.PATTERN_BYTES)

    def test_it_reports_what_was_placed(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=4)
        cache.allocate(patterns([1, 2]), referenced=set())

        # Act
        slots, data = cache.residents()

        # Assert
        assert slots.tolist() == [0, 1]
        assert data[0].tolist() == [1] * 32

    def test_an_evicted_pattern_stops_being_resident(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=1)
        cache.allocate(patterns([1]), referenced=set())
        cache.allocate(patterns([2]), referenced=set())

        # Act
        _, data = cache.residents()

        # Assert
        assert data.shape[0] == 1
        assert data[0].tolist() == [2] * 32


class TestMatchResidents:
    def test_an_exact_match_is_found(self):
        # Arrange
        cells = np.zeros((2, 4), dtype=np.float64)
        residents = np.zeros((3, 4), dtype=np.float64)
        residents[1] = 5.0

        # Act
        result = workingset.match_residents(cells, residents, threshold=0.1)

        # Assert
        assert result.tolist() == [0, 0]

    def test_a_flat_resident_cannot_stand_for_a_textured_cell(self):
        # Arrange
        cells = np.array([[0.20, 0.0, 0.0, 0.24, 0.0, 0.0]], dtype=np.float32)
        residents = np.array([[0.22, 0.0, 0.0, 0.22, 0.0, 0.0]], dtype=np.float32)

        # Act
        result = workingset.match_residents(cells, residents, threshold=0.1, contrast=0.5)

        # Assert
        assert result.tolist() == [workingset.UNPLACED]

    def test_without_the_guard_the_flat_resident_stands_in(self):
        # Arrange
        cells = np.array([[0.20, 0.0, 0.0, 0.24, 0.0, 0.0]], dtype=np.float32)
        residents = np.array([[0.22, 0.0, 0.0, 0.22, 0.0, 0.0]], dtype=np.float32)

        # Act
        result = workingset.match_residents(cells, residents, threshold=0.1)

        # Assert
        assert result.tolist() == [0]

    def test_a_resident_keeping_the_texture_still_stands_in(self):
        # Arrange
        cells = np.array([[0.20, 0.0, 0.0, 0.24, 0.0, 0.0]], dtype=np.float32)
        residents = np.array([[0.21, 0.0, 0.0, 0.24, 0.0, 0.0]], dtype=np.float32)

        # Act
        result = workingset.match_residents(cells, residents, threshold=0.1, contrast=0.5)

        # Assert
        assert result.tolist() == [0]

    def test_a_distant_cell_matches_nothing(self):
        # Arrange
        cells = np.full((1, 4), 9.0, dtype=np.float64)
        residents = np.zeros((2, 4), dtype=np.float64)

        # Act
        result = workingset.match_residents(cells, residents, threshold=0.1)

        # Assert
        assert result.tolist() == [workingset.UNPLACED]

    def test_the_nearest_resident_wins(self):
        # Arrange
        cells = np.full((1, 2), 1.0, dtype=np.float64)
        residents = np.array([[0.0, 0.0], [1.1, 1.1]], dtype=np.float64)

        # Act
        result = workingset.match_residents(cells, residents, threshold=1.0)

        # Assert
        assert result.tolist() == [1]

    def test_no_residents_matches_nothing(self):
        # Arrange
        cells = np.zeros((3, 4), dtype=np.float64)
        residents = np.zeros((0, 4), dtype=np.float64)

        # Act
        result = workingset.match_residents(cells, residents, threshold=1.0)

        # Assert
        assert result.tolist() == [workingset.UNPLACED] * 3

    def test_a_negative_threshold_is_refused(self):
        # Arrange
        cells = np.zeros((1, 2))
        residents = np.zeros((1, 2))

        # Act
        with pytest.raises(ValueError) as refused:
            workingset.match_residents(cells, residents, threshold=-1.0)

        # Assert
        assert str(refused.value) == "a reuse threshold must not be negative"


class TestBookkeeping:
    def test_a_fresh_set_holds_nothing(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=8)

        # Act
        result = cache.resident()

        # Assert
        assert result == 0

    def test_it_reports_how_many_slots_are_taken(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=8)
        cache.allocate(
            np.zeros((2, 32), dtype=np.uint8) + np.arange(2, dtype=np.uint8)[:, None],
            referenced=set(),
        )

        # Act
        result = cache.resident()

        # Assert
        assert result == 2


class TestReservation:
    def test_a_reservation_larger_than_the_set_is_refused(self):
        # Arrange
        reserved = 4

        # Act
        with pytest.raises(ValueError) as refused:
            workingset.WorkingSet(capacity=4, reserved=reserved)

        # Assert
        assert str(refused.value) == "reserving 4 of 4 slots leaves nothing to allocate"

    def test_a_negative_reservation_is_refused(self):
        # Arrange
        reserved = -1

        # Act
        with pytest.raises(ValueError) as refused:
            workingset.WorkingSet(capacity=4, reserved=reserved)

        # Assert
        assert str(refused.value) == "a reservation cannot be negative"

    def test_no_reservation_is_the_default(self):
        # Arrange
        capacity = 4

        # Act
        result = workingset.WorkingSet(capacity=capacity)

        # Assert
        assert result.reserved == 0

    def test_no_pattern_lands_in_a_reserved_slot(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=8, reserved=2)

        # Act
        result = cache.allocate(patterns([1, 2, 3, 4]), referenced=set())

        # Assert
        assert result.slots.tolist() == [2, 3, 4, 5]

    def test_a_reserved_slot_never_holds_a_resident(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=8, reserved=3)
        cache.allocate(patterns([1, 2]), referenced=set())

        # Act
        slots, _ = cache.residents()

        # Assert
        assert int(slots.min()) >= 3

    def test_the_reservation_shrinks_what_can_be_placed(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=4, reserved=3)

        # Act
        result = cache.allocate(patterns([1, 2, 3]), referenced=set())

        # Assert
        assert result.slots.tolist() == [3, workingset.UNPLACED, workingset.UNPLACED]

    def test_a_reserved_slot_is_not_freed_by_an_empty_reference_set(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=4, reserved=1)
        cache.allocate(patterns([1, 2, 3]), referenced=set())

        # Act
        result = cache.allocate(patterns([9]), referenced=set())

        # Assert
        assert int(result.slots[0]) != 0


class TestAFrameNeverEvictsItsOwnPattern:
    def test_a_pattern_this_frame_reuses_keeps_its_slot(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=3)
        kept = np.full((1, workingset.PATTERN_BYTES), 7, dtype=np.uint8)
        cache.allocate(kept, referenced=set())
        fresh = np.full((1, workingset.PATTERN_BYTES), 9, dtype=np.uint8)

        # Act
        result = cache.allocate(np.concatenate([kept, fresh]), referenced=set())

        # Assert
        assert result.slots.tolist() == [0, 1]
        assert result.uploads == [(1, fresh.tobytes())]


class TestDrawnTiles:
    def test_a_slot_draws_what_was_uploaded_until_it_is_redrawn(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=4)
        slot = int(cache.allocate(patterns([5]), referenced=set()).slots[0])

        # Act
        result = cache.payload_of(slot)

        # Assert
        assert result == patterns([5])[0].tobytes()

    def test_a_redrawn_slot_shows_the_new_tile_and_is_still_found_by_the_plain_one(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=4)
        slot = int(cache.allocate(patterns([5]), referenced=set()).slots[0])
        better = patterns([9])[0].tobytes()

        # Act
        cache.redraw(slot, better)

        # Assert
        again = cache.allocate(patterns([5]), referenced=set())
        assert (cache.payload_of(slot), again.slots.tolist(), again.uploads) == (better, [slot], [])

    def test_the_drawn_and_the_plain_tile_are_both_kept(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=4)
        slots = cache.allocate(patterns([5]), referenced=set()).slots
        cache.redraw(int(slots[0]), patterns([9])[0].tobytes())

        # Act
        drawn, plain = cache.drawn(slots), cache.plain(slots)

        # Assert
        assert np.array_equal(drawn, pattern.unpack_patterns(patterns([9]))) is True
        assert np.array_equal(plain, pattern.unpack_patterns(patterns([5]))) is True

    def test_a_new_tile_in_a_redrawn_slot_starts_from_itself(self):
        # Arrange
        cache = workingset.WorkingSet(capacity=1)
        cache.allocate(patterns([5]), referenced=set())
        cache.redraw(0, patterns([9])[0].tobytes())

        # Act
        cache.allocate(patterns([7]), referenced=set())

        # Assert
        assert cache.payload_of(0) == patterns([7])[0].tobytes()

    @pytest.mark.parametrize(("slot", "size"), [(1, 32), (0, 31)])
    def test_an_empty_slot_or_a_short_tile_cannot_be_redrawn(self, slot, size):
        # Arrange
        cache = workingset.WorkingSet(capacity=4)
        cache.allocate(patterns([5]), referenced=set())

        # Act
        with pytest.raises(ValueError) as refused:
            cache.redraw(slot, bytes(size))

        # Assert
        assert str(refused.value) == f"slot {slot} cannot be redrawn with {size} bytes"

    @pytest.mark.parametrize(("slot", "held"), [(0, True), (1, False), (4, False)])
    def test_it_knows_which_slots_hold_a_tile(self, slot, held):
        # Arrange
        cache = workingset.WorkingSet(capacity=4)
        cache.allocate(patterns([5]), referenced=set())

        # Act
        result = cache.holds(slot)

        # Assert
        assert result is held
