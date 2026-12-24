# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The sun by its height above the horizon, as V-Ray 5.2 renders it (docs/FORMAT.md, "Daylight, measured").

    height = sun_height(world)                       # degrees, from the node's world matrix; None: no direction
    rgb = sun_irradiance(height, model, turbidity)   # W/m^2 per channel on a surface that faces the sun
    rgb = vray_sun(values, height, tint, issues)     # the same of a VRaySun's values: color mode, filter, issues
    strength, color = strength_and_color(rgb)        # Blender's: the brightest channel of color is 1
    by_height(rows, height)                          # the lookup itself, for a table of another sun
    air_mass(height)                                 # the air its light passes, 1 at the zenith
"""
import math

from .ids import (
    LUMENS_PER_WATT, LUX_PER_UNIT, SUN_DIRECT, SUN_DIRECT_SET, SUN_FILTER, SUN_LOW, SUN_NEAREST, SUN_NO_DIRECTION,
    SUN_OVERRIDE, SUN_OZONE, SUN_SET,
)

PIXEL_IRRADIANCE = LUX_PER_UNIT / LUMENS_PER_WATT  # W/m^2 that light a white surface to a pixel of 1
MODEL_PRG = 4  # PRG Clear Sky, the default; 0 Preetham, 1 CIE Clear, 2 CIE Overcast, 3 Hosek share one sun
MODELS = (0, 4)
TURBIDITY, OZONE = 2.5, 0.35  # what the tables were rendered at
TURBIDITIES = (2.0, 20.0)  # rendered
TURBIDITY_HEIGHT = 5.0  # degrees: the lowest height the turbidity's dimming was checked at

# (height in degrees, the pixel of a white surface facing a sun of multiplier 1: red, green, blue), from the zenith to
# the horizon, where the sun is black
PRG_FACING = (
    (90.0, (80.39, 66.54, 58.52)),
    (80.0, (80.57, 66.97, 58.4)),
    (70.0, (79.6, 65.58, 57.27)),
    (60.0, (79.06, 64.9, 55.5)),
    (50.0, (76.09, 62.39, 52.96)),
    (45.0, (75.19, 60.48, 50.67)),
    (40.0, (73.46, 58.64, 48.29)),
    (30.0, (68.06, 52.24, 40.96)),
    (25.0, (64.32, 48.49, 36.15)),
    (20.0, (58.71, 42.09, 29.67)),
    (15.0, (50.31, 33.85, 21.36)),
    (10.0, (36.59, 21.53, 11.0)),
    (7.0, (24.48, 12.16, 4.762)),
    (5.0, (14.69, 6.015, 1.609)),
    (3.0, (4.985, 1.386, 0.1417)),
    (2.0, (1.66, 0.315, 0.0)),
    (1.0, (0.1941, 0.01574, 0.0)),
    (0.0, (0.0, 0.0, 0.0)))
SKY_FACING = (
    (90.0, (77.07, 63.59, 51.33)),
    (80.0, (76.84, 63.33, 51.0)),
    (70.0, (76.1, 62.49, 49.94)),
    (60.0, (74.75, 60.97, 48.04)),
    (50.0, (72.54, 58.51, 45.04)),
    (45.0, (70.98, 56.79, 42.98)),
    (40.0, (69.0, 54.63, 40.44)),
    (30.0, (63.09, 48.33, 33.4)),
    (25.0, (58.58, 43.68, 28.53)),
    (20.0, (52.28, 37.42, 22.43)),
    (15.0, (43.11, 28.84, 14.96)),
    (10.0, (29.26, 17.16, 6.666)),
    (7.0, (17.99, 9.008, 2.4)),
    (5.0, (9.821, 4.072, 0.6337)),
    (3.0, (3.048, 0.8844, 0.01127)),
    (2.0, (1.074, 0.2249, 0.0)),
    (1.0, (0.212, 0.02503, 0.0)),
    (0.0, (0.0, 0.0, 0.0)))
_EXTINCTION = (0.083, 0.104, 0.137)  # per air mass and unit of turbidity over TURBIDITY


def sun_height(world):
    """The height in degrees above the horizon that a light of this world matrix (reader rows: the local axes in world
    space, Z up) shines from: its local +Z, since it shines along -Z, wherever it stands. Rounded to 3 decimals: a
    light's key holds it, and a file's float32 matrices of one height differ past the fifth. None when the axis has no
    length or is not finite."""
    x, y, z = world[2][:3]
    flat = math.hypot(x, y)
    if not math.isfinite(flat) or not math.isfinite(z) or (flat == 0 and z == 0):
        return None
    return round(math.degrees(math.atan2(z, flat)), 3) + 0.0  # not -0.0


def by_height(rows, height):
    """The RGB of rows ((height, RGB), the highest first) at a height, linear between two rows, the first and the last
    row's past them."""
    if height >= rows[0][0]:
        return rows[0][1]
    for (high, upper), (low, lower) in zip(rows, rows[1:]):
        if height >= low:
            f = (height - low) / (high - low)
            return tuple(b + f * (a - b) for a, b in zip(upper, lower))
    return rows[-1][1]


def air_mass(height):
    """The air the sun's light passes at a height in degrees above the horizon, 1 at the zenith (Kasten and Young)."""
    return 1.0 / (math.sin(math.radians(height)) + 0.50572 * (height + 6.07995) ** -1.6364)


def sun_irradiance(height, model=MODEL_PRG, turbidity=TURBIDITY):
    """W/m^2 per channel that a VRaySun of multiplier 1 with a white filter gives a surface facing it, black at and
    below the horizon. The turbidity dims the sun of every model but PRG Clear Sky, below TURBIDITY_HEIGHT as it does
    there."""
    if model == MODEL_PRG:
        return tuple(PIXEL_IRRADIANCE * c for c in by_height(PRG_FACING, height))
    mass = air_mass(max(height, TURBIDITY_HEIGHT))
    return tuple(PIXEL_IRRADIANCE * c * math.exp(-k * mass * (turbidity - TURBIDITY))
                 for c, k in zip(by_height(SKY_FACING, height), _EXTINCTION))


def vray_sun(v, height, tint, issues):
    """W/m^2 per channel that a VRaySun of the values v (read_params) and the linear filter color tint gives a surface
    facing it, per unit of its multiplier, at a height in degrees (None: not known)."""
    if v["color_mode"] == SUN_DIRECT:  # the same at every height
        if height is not None and height < 0:
            issues.append(SUN_DIRECT_SET % height)
        return tuple(PIXEL_IRRADIANCE * c for c in tint)
    if height is None:
        issues.append(SUN_NO_DIRECTION)
        height = 90.0
    if height <= 0:
        issues.append(SUN_SET % height)
        return 0.0, 0.0, 0.0
    mode = SUN_OVERRIDE if v["color_mode"] == SUN_OVERRIDE else SUN_FILTER
    model = min(max(v["sky_model"], MODELS[0]), MODELS[1])
    turbidity = min(max(v["turbidity"], TURBIDITIES[0]), TURBIDITIES[1])
    pairs = [("color mode %d", v["color_mode"], mode), ("sky model %d", v["sky_model"], model)]
    if model != MODEL_PRG:  # which has the same sun at every turbidity and ozone
        pairs.append(("turbidity %g", v["turbidity"], turbidity))
        if abs(v["ozone"] - OZONE) > 0.001:
            issues.append(SUN_OZONE % (v["ozone"], OZONE))
        if turbidity != TURBIDITY and height < TURBIDITY_HEIGHT:
            issues.append(SUN_LOW % (height, TURBIDITY_HEIGHT))
    pairs = [(text % asked, text % used) for text, asked, used in pairs if asked != used]
    if pairs:
        issues.append(SUN_NEAREST % tuple(", ".join(texts) for texts in zip(*pairs)))
    rgb = sun_irradiance(height, model, turbidity)
    if mode == SUN_OVERRIDE:
        rgb = (sum(rgb) / 3.0,) * 3
    return tuple(a * b for a, b in zip(rgb, tint))


def strength_and_color(rgb):
    """(W/m^2, linear RGB) of a Blender sun that gives a surface facing it rgb W/m^2 per channel: the color's brightest
    channel is 1; white for a black sun."""
    peak = max(rgb)
    return (peak, tuple(c / peak for c in rgb)) if peak > 0 else (0.0, (1.0, 1.0, 1.0))
