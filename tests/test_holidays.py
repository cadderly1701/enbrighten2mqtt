"""Built-in holiday looks: a static and a lightly animated look per holiday."""

from collections import Counter

from enbrighten2mqtt import holidays as H
from enbrighten2mqtt.codec import eternity as codec

SPEEDLESS = {"solid", "blocking", "drift", "shimmer"}   # speed has no visible effect


def test_every_holiday_has_static_and_animated():
    kinds = Counter((look["holiday"], look["kind"]) for look in H.HOLIDAY_LOOKS.values())
    holidays = {h for h, _ in kinds}
    assert len(holidays) >= 8
    for h in holidays:
        assert kinds[(h, "static")] >= 1, h
        assert kinds[(h, "animated")] >= 1, h


def test_halloween_has_several_of_each():
    kinds = Counter(look["kind"] for look in H.HOLIDAY_LOOKS.values()
                    if look["holiday"] == "halloween")
    assert kinds["static"] >= 3 and kinds["animated"] >= 3


def test_static_looks_are_solid_colour_patterns():
    for name, look in H.HOLIDAY_LOOKS.items():
        st = codec.decode_state(look["dp106"])
        assert st.mode == "color", name
        if look["kind"] == "static":
            assert st.effect == "solid", name
        else:
            assert st.effect != "solid", name


def test_animations_are_gentle():
    for name, look in H.HOLIDAY_LOOKS.items():
        st = codec.decode_state(look["dp106"])
        if look["kind"] == "animated" and st.effect not in SPEEDLESS:
            assert st.speed <= 300, name
        assert st.effect not in {"strobe", "lightning", "thunderstorm"}, name


def test_payloads_round_trip_and_fit_the_firmware():
    for name, look in H.HOLIDAY_LOOKS.items():
        st = codec.decode_state(look["dp106"])
        assert 1 <= len(st.colors) <= 6, name        # the firmware rejects more
        assert codec.encode_state(st) == look["dp106"], name
        assert look["mask"] and set(look["mask"]) <= {"0", "1"}, name
        assert "1" in look["mask"], name


def test_names_are_unique_and_clear_of_builtin_scenes():
    assert not set(H.HOLIDAY_LOOKS) & set(codec.SCENE_PAYLOADS)
    payloads = [look["dp106"] + look["mask"] for look in H.HOLIDAY_LOOKS.values()]
    assert len(set(payloads)) == len(payloads)


def test_tile_mask():
    assert codec.tile_mask("10", 5) == "10101"
    assert codec.tile_mask("1", 3) == "111"
    assert codec.tile_mask("110100", 4) == "1101"
