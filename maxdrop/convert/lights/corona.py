# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Corona's lights as Corona 12 renders them (docs/FORMAT.md, "Corona lights, measured").

    ld = corona_light(key, name, values, meters, swatches, scale, issues)   # LightDescription of a CoronaLight
    side_flux(units, intensity, area)       # W that one side of it emits
"""
import math

from .. import texmaps
from .description import LightDescription, _nonnegative
from .ids import (
    AREA, CRN_CAUSTICS, CRN_CD, CRN_COLOR, CRN_DEFAULT, CRN_DIRECTIONALITY, CRN_DISK, CRN_IES, CRN_KELVIN, CRN_LIST,
    CRN_LM, CRN_LX, CRN_NO_MAP, CRN_OCCLUDE, CRN_RECTANGLE, CRN_SPHERE, CRN_TEXMAP, CRN_UNKNOWN, DISK, DOUBLE_SIDED,
    LUMENS_PER_WATT, MAX_FLOAT, NO_FILE, POINT, RECTANGLE, TEXMAP,
)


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
        issues.append(DOUBLE_SIDED)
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
