from textcaption import srt
from textcaption.words import Line


def test_timestamp_formats_hours_minutes_seconds_millis():
    assert srt.timestamp(0) == "00:00:00,000"
    assert srt.timestamp(3725.4567) == "01:02:05,457"
    assert srt.timestamp(-0.2) == "00:00:00,000"


def test_render_numbers_blocks_and_keeps_arabic():
    text = srt.render([Line(0.0, 1.5, "مرحبا يا جماعة"), Line(1.5, 3.0, "this is a test")])
    assert text == ("1\n00:00:00,000 --> 00:00:01,500\nمرحبا يا جماعة\n\n"
                    "2\n00:00:01,500 --> 00:00:03,000\nthis is a test\n")


def test_render_bom_and_empty():
    assert srt.render([], bom=True) == "﻿"
    assert srt.render([]) == ""
    assert srt.render([Line(0, 1, "x")], bom=True).startswith("﻿1\n")
