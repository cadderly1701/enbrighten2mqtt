"""Built-in holiday looks: one static and one lightly animated per holiday.

A look is what a saved preset is: a dp106 state plus a per-bulb mask. Here the
mask is a pattern, repeated over however many bulbs the strand has.

Static looks use Solid with several colors, which the lights lay out bulb by
bulb: bulb n shows colors[(n-1) % len(colors)]. Up to 6 colors, as the firmware
rejects more. Animated looks use slow speeds and effects without flashes.

Colors are hand-picked for these LEDs rather than true to a color chart:
orange needs far less green than on a screen, and the whites use the lights'
own warm-white channel or the app's 6000K preset.
"""

from __future__ import annotations

from .codec import eternity as codec
from .codec.eternity import Color, LightState


def _c(w: int, r: int, g: int, b: int) -> Color:
    return Color(r=r, g=g, b=b, w=w)


RED = _c(0, 255, 0, 0)
BLOOD = _c(0, 255, 0, 8)
EMBER = _c(0, 255, 24, 0)
ORANGE = _c(0, 255, 48, 0)
AMBER = _c(0, 255, 96, 0)
YELLOW = _c(0, 255, 160, 0)
GOLD = _c(48, 255, 128, 0)
GREEN = _c(0, 0, 255, 0)
LIME = _c(0, 96, 255, 0)
TEAL = _c(0, 0, 255, 128)
BLUE = _c(0, 0, 0, 255)
ICE_BLUE = _c(0, 64, 160, 255)
PURPLE = _c(0, 128, 0, 255)
PINK = _c(0, 255, 16, 96)
WARM_WHITE = _c(255, 0, 0, 0)
COOL_WHITE = codec.white_to_color(6000)
PASTEL_PINK = _c(96, 255, 64, 128)
PASTEL_YELLOW = _c(96, 255, 192, 32)
PASTEL_GREEN = _c(96, 64, 255, 96)
PASTEL_BLUE = _c(96, 64, 160, 255)
LAVENDER = _c(96, 160, 80, 255)

PASTELS = [PASTEL_PINK, PASTEL_YELLOW, PASTEL_BLUE, PASTEL_GREEN, LAVENDER]
CLASSIC_C9 = [RED, GREEN, YELLOW, BLUE, ORANGE]


def _look(holiday: str, kind: str, effect: str, colors: list[Color],
          speed: int = 100, mask: str = "1") -> dict:
    dp106 = codec.encode_state(LightState(
        mode="color", effect=effect, effect_id=codec.EFFECTS[effect],
        speed=speed, brightness=codec.SCALE_MAX, colors=colors))
    return {"holiday": holiday, "kind": kind, "dp106": dp106, "mask": mask}


def _static(holiday, colors, mask="1"):
    return _look(holiday, "static", "solid", colors, speed=0, mask=mask)


def _animated(holiday, effect, colors, speed=150, mask="1"):
    return _look(holiday, "animated", effect, colors, speed=speed, mask=mask)


# Name -> look, grouped by holiday through the year. Names must not clash with
# the built-in scene names in the codec.
HOLIDAY_LOOKS: dict[str, dict] = {
    "new_years_gold_and_silver": _static("new_years", [GOLD, COOL_WHITE]),
    "new_years_sparkle": _animated("new_years", "twinkle", [GOLD, COOL_WHITE, WARM_WHITE]),

    "valentines_hearts": _static("valentines", [RED, PINK, RED, WARM_WHITE]),
    "valentines_heartbeat": _animated("valentines", "pulse", [RED, PINK], speed=120),

    "mardi_gras_beads": _static("mardi_gras", [PURPLE, GREEN, GOLD]),
    "mardi_gras_shimmer": _animated("mardi_gras", "shimmer", [PURPLE, GREEN, GOLD]),

    "st_patricks_pot_of_gold": _static("st_patricks", [GREEN, GREEN, GOLD]),
    "st_patricks_shamrock_twinkle": _animated("st_patricks", "twinkle", [GREEN, LIME]),

    "easter_pastels": _static("easter", PASTELS),
    "easter_pastel_drift": _animated("easter", "drift", PASTELS),

    "independence_day_flag": _static("independence_day", [RED, COOL_WHITE, BLUE]),
    "independence_day_sparkle": _animated("independence_day", "twinkle",
                                          [RED, COOL_WHITE, BLUE], speed=180),

    "halloween_pumpkin_and_potion": _static("halloween", [ORANGE, PURPLE]),
    "halloween_candy_corn": _static("halloween", [YELLOW, ORANGE, WARM_WHITE]),
    "halloween_slime": _static("halloween", [LIME, PURPLE]),
    "halloween_blood_moon": _static("halloween", [BLOOD, BLOOD, EMBER], mask="110"),
    "halloween_jack_o_lantern": _animated("halloween", "flame", [ORANGE, EMBER], speed=200),
    "halloween_haunted": _animated("halloween", "pulse", [PURPLE, LIME], speed=100),
    "halloween_witching_hour": _animated("halloween", "twinkle", [PURPLE, ORANGE, LIME]),
    "halloween_graveyard_fog": _animated("halloween", "drift", [PURPLE, TEAL, LAVENDER]),

    "thanksgiving_harvest": _static("thanksgiving", [AMBER, ORANGE, GOLD, BLOOD]),
    "thanksgiving_hearth": _animated("thanksgiving", "flame", [AMBER, GOLD], speed=150),

    "hanukkah_blue_and_white": _static("hanukkah", [BLUE, BLUE, COOL_WHITE]),
    "hanukkah_shimmer": _animated("hanukkah", "shimmer", [BLUE, COOL_WHITE]),

    "christmas_classic_c9": _static("christmas", CLASSIC_C9),
    "christmas_classic_twinkle": _animated("christmas", "twinkle", CLASSIC_C9),
    "christmas_red_and_green": _static("christmas", [RED, GREEN]),
    "christmas_candy_cane_chase": _animated("christmas", "chase", [RED, COOL_WHITE], speed=80),
    "christmas_warm_white": _static("christmas", [WARM_WHITE]),
    "christmas_snowfall": _animated("christmas", "twinkle", [COOL_WHITE, ICE_BLUE], speed=120),
}
