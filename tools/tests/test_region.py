from __future__ import annotations

import pytest

from smsggmedia import region, target


class TestTiming:
    @pytest.mark.parametrize(
        ("timing", "cpu_hz", "lines"),
        [(region.NTSC, 3_579_545, 262), (region.PAL, 3_546_893, 313)],
    )
    def test_the_documented_clock_and_line_count_are_in_use(self, timing, cpu_hz, lines):
        # Arrange
        expected = (cpu_hz, lines, lines * 228)

        # Act
        used = (timing.cpu_hz, timing.lines, timing.field_cycles)

        # Assert
        assert used == expected

    @pytest.mark.parametrize(
        ("timing", "worked_example"), [(region.NTSC, 59.92274), (region.PAL, 49.70143)]
    )
    def test_the_field_rate_is_the_clock_over_a_whole_field(self, timing, worked_example):
        # Arrange
        tolerance = 1e-5

        # Act
        rate = timing.field_hz

        # Assert
        assert rate == pytest.approx(worked_example, abs=tolerance)
        assert float(timing.field_rate) == pytest.approx(rate)


class TestTheLineCounter:
    @pytest.mark.parametrize(
        ("timing", "line", "value"),
        [
            (region.NTSC, 0xDA, 0xDA),
            (region.NTSC, 0xDB, 0xD5),
            (region.NTSC, 261, 0xFF),
            (region.NTSC, 262, 0x00),
            (region.PAL, 0xF2, 0xF2),
            (region.PAL, 0xF3, 0xBA),
            (region.PAL, 312, 0xFF),
        ],
    )
    def test_it_steps_back_once_and_ends_at_255(self, timing, line, value):
        # Arrange
        asked = line

        # Act
        counted = timing.counter(asked)

        # Assert
        assert counted == value


class TestPixelAspect:
    @pytest.mark.parametrize(
        ("system", "expected"),
        [
            (target.MASTER_SYSTEM, 8 / 7),
            (target.in_region(target.MASTER_SYSTEM, "pal"), 1.3862),
            (target.GAME_GEAR, 1.0),
        ],
    )
    def test_each_console_has_its_own_pixel_shape(self, system, expected):
        # Arrange
        tolerance = 1e-4

        # Act
        aspect = system.pixel_aspect

        # Assert
        assert aspect == pytest.approx(expected, abs=tolerance)
