# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Corona's lights as Corona 12 renders them (docs/FORMAT.md, "Corona lights, measured").

    ld = corona_light(key, name, values, meters, swatches, scale, issues)   # LightDescription of a CoronaLight
    side_flux(units, intensity, area)       # W that one side of it emits
    ld = corona_sun(key, name, values, height, sky, swatches, issues)   # of a CoronaSun at a height in degrees
    rgb = realistic_irradiance(height, turbidity)    # W/m^2 per channel on a surface that faces the sun
"""
import math

from .. import texmaps
from .description import LightDescription, _nonnegative
from .ids import (
    AREA, CRN_BOTH_SIDES, CRN_CAUSTICS, CRN_CD, CRN_COLOR, CRN_DEFAULT, CRN_DIRECTIONALITY, CRN_DISK, CRN_IES,
    CRN_KELVIN, CRN_LIST, CRN_LM, CRN_LX, CRN_NO_MAP, CRN_OCCLUDE, CRN_REALISTIC, CRN_RECTANGLE, CRN_SPHERE,
    CRN_SUN_DIRECT_SET, CRN_SUN_LOW, CRN_SUN_SET, CRN_SUN_TURBIDITY, CRN_TEXMAP, CRN_UNKNOWN, DISK, LUMENS_PER_WATT,
    MAX_FLOAT, NO_FILE, POINT, RECTANGLE, SUN_ANGLE, SUN_LIGHT, SUN_NO_DIRECTION, TEXMAP,
)
from .sun import air_mass, strength_and_color

DIRECT_IRRADIANCE = 39.577 * math.pi  # W/m^2 of a white sun of intensity 1 in the modes direct and Kelvin, any height
SKY_TURBIDITY = 2.5  # of the CoronaSky the second table was rendered under
TURBIDITIES = (1.7, 5.0)  # rendered, 45 degrees high
LOWEST = 5.0  # degrees, rendered
# (height in degrees, W/m^2 on a surface facing a realistic sun of intensity 1: red, green, blue): without a sky, and
# under a CoronaSky of turbidity 2.5
NO_SKY_FACING = ((90.0, (165.4, 140.8, 123.9)), (45.0, (156.5, 130.7, 109.4)), (20.0, (128.3, 99.31, 69.99)),
                 (LOWEST, (49.91, 25.52, 7.364)))
SKY_FACING = ((90.0, (158.2, 133.1, 114.9)), (45.0, (146.7, 120.4, 98.21)), (20.0, (112.1, 83.78, 55.99)),
              (LOWEST, (29.38, 13.09, 2.906)))
_EXTINCTION = (0.0757, 0.0966, 0.129)  # per air mass and unit of turbidity over SKY_TURBIDITY, from 45 degrees


def side_flux(units, intensity, area):
    """The flux in W that one side (a sphere's whole surface) of the emitting area in m^2 gives in Corona's intensity
    units: pi times the radiance times the area."""
    if units == CRN_LM:
        return intensity / LUMENS_PER_WATT
    if units == CRN_CD:
        return math.pi * intensity / LUMENS_PER_WATT
    if units == CRN_LX:
        return intensity * area / LUMENS_PER_WATT
    return math.pi * intensity * area


def _area(shape, width, height, segments):
    """The emitting area in m^2 of one side: width the radius of a sphere and a disk, which Corona makes a polygon of
    that many corners."""
    if shape == CRN_RECTANGLE:
        return width * height
    if shape == CRN_DISK:
        return width ** 2 * (segments / 2.0 * math.sin(2.0 * math.pi / segments) if segments >= 3 else math.pi)
    return 4.0 * math.pi * width ** 2


def _known(v, name, label, known, default, issues):
    if v[name] in known:
        return v[name]
    issues.append(CRN_UNKNOWN % (label, v[name], default))
    return default


def _switches(ld, v, issues):
    """What sees the light, and the lines of what Blender has no switch for."""
    ld.invisible = not v["visible"]
    ld.glossy_rays, ld.transmission_rays = bool(v["reflections"]), bool(v["refractions"])
    ld.specular = float(ld.glossy_rays)
    if not v["caustics"]:
        issues.append(CRN_CAUSTICS)
    if v["listed"] or v["include"]:
        issues.append(CRN_LIST % ("include" if v["include"] else "exclude", v["listed"],
                                  "" if v["listed"] == 1 else "s"))


def corona_light(key, name, v, meters, swatches, scale, issues):
    """The LightDescription of a CoronaLight's values v (read_params) but for a cylinder (not_built); scale: area_scale
    of its nodes."""
    shape = v["shape"]
    width, height = abs(v["width"]) * meters, abs(v["height"]) * meters
    units = _known(v, "units", "intensity unit", (CRN_DEFAULT, CRN_LM, CRN_CD, CRN_LX), CRN_DEFAULT, issues)
    mode = _known(v, "color_mode", "color mode", (CRN_COLOR, CRN_KELVIN, CRN_TEXMAP), CRN_COLOR, issues)
    flux = side_flux(units, _nonnegative("intensity", v["intensity"], issues),
                     _area(shape, width, height, v["segments"]) * scale)
    both = bool(v["two_sided"]) and shape != CRN_SPHERE
    color = texmaps.corona_kelvin(v["kelvin"]) if mode == CRN_KELVIN else swatches.color(v["color"])
    ld = LightDescription(key, name, POINT if shape == CRN_SPHERE else AREA, watts=2.0 * flux if both else flux,
                          power=flux, color=color, on=bool(v["on"]))
    if shape == CRN_RECTANGLE:
        ld.shape, ld.size, ld.size_y = RECTANGLE, width, height
    elif shape == CRN_DISK:
        ld.shape, ld.size, ld.size_y = DISK, 2.0 * width, 2.0 * width
    else:
        ld.radius = width * math.sqrt(scale)
        if not ld.radius <= MAX_FLOAT:  # past the float32 range a Blender light's radius holds
            ld.radius = 0.0
    if both:
        issues.append(CRN_BOTH_SIDES)
    if mode == CRN_TEXMAP:
        issues.append(CRN_NO_MAP if v["map"] is None else TEXMAP)
    if v["ies"]:
        issues.append(CRN_IES % (v["file"] or NO_FILE))
    if v["directionality"]:
        issues.append(CRN_DIRECTIONALITY % v["directionality"])
    _switches(ld, v, issues)
    if not v["occlude"]:
        issues.append(CRN_OCCLUDE)
    return ld


def realistic_irradiance(height, turbidity=None):
    """W/m^2 per channel that a CoronaSun of intensity 1 in color mode realistic gives a surface facing it, at a height
    above the horizon; turbidity: that of the CoronaSky in use, which dims it, None without one. Between two rows, and
    below the lowest, the logarithm is linear in the air mass, as the four rows are within 3 %."""
    rows = NO_SKY_FACING if turbidity is None else SKY_FACING
    mass = air_mass(height)
    upper, lower = next(((a, b) for a, b in zip(rows, rows[1:]) if height >= b[0]), rows[-2:])
    start, end = air_mass(upper[0]), air_mass(lower[0])
    f = (mass - start) / (end - start)
    over = 0.0 if turbidity is None else turbidity - SKY_TURBIDITY
    return tuple(a * (b / a) ** f * math.exp(-k * mass * over) for a, b, k in zip(upper[1], lower[1], _EXTINCTION))


def _facing(v, height, sky, swatches, issues):
    """W/m^2 per channel of a CoronaSun of intensity 1 and the values v on a surface facing it."""
    mode = _known(v, "color_mode", "color mode", (CRN_COLOR, CRN_KELVIN, CRN_REALISTIC), CRN_REALISTIC, issues)
    if mode != CRN_REALISTIC:
        if height is not None and height < 0:
            issues.append(CRN_SUN_DIRECT_SET % height)
        color = texmaps.corona_kelvin(v["kelvin"]) if mode == CRN_KELVIN else swatches.color(v["color"])
        return tuple(DIRECT_IRRADIANCE * c for c in color)
    if height is None:
        issues.append(SUN_NO_DIRECTION)
        height = 90.0
    if height <= 0:
        issues.append(CRN_SUN_SET % height)
        return 0.0, 0.0, 0.0
    if height < LOWEST:
        issues.append(CRN_SUN_LOW % (height, LOWEST))
    if sky is None:
        return realistic_irradiance(height)
    if sky.issue is not None:
        issues.append(sky.issue)
    used = min(max(sky.turbidity, TURBIDITIES[0]), TURBIDITIES[1])
    if used != sky.turbidity:
        issues.append(CRN_SUN_TURBIDITY % (sky.turbidity, used))
    return realistic_irradiance(height, used)


def corona_sun(key, name, v, height, sky, swatches, issues):
    """The LightDescription of a CoronaSun's values v (read_params), height degrees above the horizon (None: not known)
    under the CoronaSky sky (reading.corona_sky; None: no sky in use)."""
    strength, color = strength_and_color(_facing(v, height, sky, swatches, issues))
    strength *= _nonnegative("intensity", v["intensity"], issues)
    ld = LightDescription(key, name, SUN_LIGHT, watts=strength, power=strength, color=color, on=bool(v["on"]),
                          angle=min(math.pi, SUN_ANGLE * abs(v["size"])))
    if v["textured"]:
        issues.append(TEXMAP)
    _switches(ld, v, issues)
    return ld
