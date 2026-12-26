# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Corona's lights as Corona 12 renders them (docs/FORMAT.md, "Corona lights, measured").

    ld = corona_light(key, name, values, meters, swatches, scale, issues)   # LightDescription of a CoronaLight
    side_flux(units, intensity, area)       # W that one side of it emits
    ed, issues = corona_cylinder(key, name, values, meters, swatches)   # EmitterDescription of a cylinder without an
                                            # IES file: a glowing mesh of cylinder_corners(segments) corners
    spread, factor = corona_spread(directionality)   # Blender's spread in radians, the factor on the power
    ld = corona_sun(key, name, values, height, sky, swatches, issues)   # of a CoronaSun at a height in degrees
    rgb = realistic_irradiance(height, turbidity)    # W/m^2 per channel on a surface that faces the sun
"""
import math

from .. import texmaps
from .description import EmitterDescription, LightDescription, _nonnegative
from .ids import (
    AREA, CRN_BOTH_SIDES, CRN_CAUSTICS, CRN_CD, CRN_COLOR, CRN_CYLINDER, CRN_CYLINDER_FLAT, CRN_CYLINDER_MESH,
    CRN_DEFAULT, CRN_DIRECTIONALITY, CRN_DISK, CRN_IES, CRN_IES_BALLAST, CRN_IES_MISSING, CRN_IES_SHAPE,
    CRN_KELVIN, CRN_LIST, CRN_LM, CRN_LX, CRN_MAP, CRN_MAP_COLOR, CRN_MAP_CYLINDER, CRN_MAP_ISSUE, CRN_MAP_KEPT,
    CRN_MAP_ONE, CRN_MAP_POINT, CRN_NO_MAP, CRN_OCCLUDE, CRN_OCCLUDE_CYLINDER, CRN_REALISTIC, CRN_RECTANGLE, CRN_SPHERE,
    CRN_SPREAD, CRN_SUN_DIRECT_SET, CRN_SUN_SET, CRN_SUN_TURBIDITY, CRN_TEXMAP, CRN_UNKNOWN, DIRECTIONAL_ABOVE, DISK,
    LUMENS_PER_WATT, MAX_FLOAT, MAX_POWER, NO_FILE, OUT_OF_RANGE, POINT, RECTANGLE, SHAPE, SUN_ANGLE, SUN_LIGHT,
    SUN_NO_DIRECTION, TEXMAP,
)
from .sun import air_mass, strength_and_color

_SHAPES = {CRN_SPHERE: "sphere", CRN_RECTANGLE: "rectangle", CRN_DISK: "disk", CRN_CYLINDER: "cylinder"}
ROUND_CORNERS, MAX_CORNERS = 64, 1024  # of a cylinder's mesh: of one of fewer than 3 segments, and the most
# directionality -> (Blender's spread in degrees that meets Corona's pixels, the flux Corona gives over that at 0)
SPREADS = ((0.0, 180.0, 1.0), (0.25, 180.0, 1.457 / 1.45), (0.3, 177.9, 1.493 / 1.45), (0.35, 170.7, 1.633 / 1.45),
           (0.4, 150.2, 1.966 / 1.45), (0.45, 114.9, 2.386 / 1.45), (0.5, 77.8, 2.679 / 1.45),
           (0.55, 51.3, 2.821 / 1.45), (0.6, 34.1, 2.882 / 1.45), (0.65, 23.7, 2.905 / 1.45),
           (0.75, 14.4, 2.927 / 1.45), (0.9, 4.0, 2.928 / 1.45), (1.0, 0.0, 2.891 / 1.45))
DIRECT_IRRADIANCE = 39.577 * math.pi  # W/m^2 of a white sun of intensity 1 in the modes direct and Kelvin, any height
SKY_TURBIDITY = 2.5  # of the CoronaSky the second table was rendered under
TURBIDITIES = (1.7, 5.0)  # rendered, 45 degrees high
# (height in degrees, W/m^2 on a surface facing a realistic sun of intensity 1: red, green, blue): without a sky, and
# under a CoronaSky of turbidity 2.5
NO_SKY_FACING = ((90.0, (165.4, 140.8, 123.9)), (45.0, (156.5, 130.7, 109.4)), (20.0, (128.3, 99.31, 69.99)),
                 (5.0, (49.91, 25.52, 7.364)), (3.0, (27.28, 10.40, 1.363)), (2.0, (15.62, 4.582, 0.146)),
                 (1.0, (5.850, 1.123, 0.0)), (0.5, (2.643, 0.363, 0.0)), (0.25, (1.461, 0.165, 0.0)),
                 (0.0, (0.459, 0.0439, 0.0)), (-0.25, (0.0, 0.0, 0.0)))
SKY_FACING = ((90.0, (158.2, 133.1, 114.9)), (45.0, (146.7, 120.4, 98.21)), (20.0, (112.1, 83.78, 55.99)),
              (5.0, (29.38, 13.09, 2.906)), (3.0, (11.43, 3.530, 0.214)), (2.0, (4.492, 0.981, 0.0)),
              (1.0, (0.758, 0.086, 0.0)), (0.5, (0.158, 0.0096, 0.0)), (0.25, (0.0519, 0.0019, 0.0)),
              (0.0, (0.0100, 0.0002, 0.0)), (-0.25, (0.0, 0.0, 0.0)))
SET = -0.25  # degrees: the height from which down a realistic sun gives nothing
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


def corona_radiance(units, intensity, area):
    """The radiance in W/m^2/sr of an emitting area in m^2 in Corona's intensity units: side_flux over pi times the
    area. Raises ZeroDivisionError for an area of 0 in lm and cd."""
    if units == CRN_LM:
        return intensity / LUMENS_PER_WATT / math.pi / area
    if units == CRN_CD:
        return intensity / LUMENS_PER_WATT / area
    if units == CRN_LX:
        return intensity / LUMENS_PER_WATT / math.pi
    return intensity


def cylinder_corners(segments):
    """The corners of the polygon a cylinder's mesh stands on: the light's segments, ROUND_CORNERS for fewer than 3 (a
    round one: _area), at most MAX_CORNERS (a file may hold any number)."""
    return min(segments, MAX_CORNERS) if segments >= 3 else ROUND_CORNERS


def _area(shape, width, height, segments):
    """The emitting area in m^2 of one side: width the radius of a sphere, a disk and a cylinder, whose side alone
    emits; Corona makes a disk and a cylinder polygons of that many corners."""
    if shape == CRN_RECTANGLE:
        return width * height
    if shape == CRN_DISK:
        return width ** 2 * (segments / 2.0 * math.sin(2.0 * math.pi / segments) if segments >= 3 else math.pi)
    if shape == CRN_CYLINDER:
        return 2.0 * width * height * (segments * math.sin(math.pi / segments) if segments >= 3 else math.pi)
    return 4.0 * math.pi * width ** 2


def corona_spread(directionality):
    """(spread in radians, factor on the power) of a rectangle's or disk's directionality, 0 to 1: SPREADS, linear
    between two rows."""
    d = min(max(directionality, 0.0), 1.0)
    low, high = next((a, b) for a, b in zip(SPREADS, SPREADS[1:]) if d <= b[0])
    f = (d - low[0]) / (high[0] - low[0])
    return math.radians(low[1] + f * (high[1] - low[1])), low[2] + f * (high[2] - low[2])


def area_factor(shape, x, y, z):
    """What a node's scale along its local axes puts on the emitting area, and on the flux in every unit: a sphere
    becomes an ellipsoid (Thomsen's area, within 1.1 %), a cylinder an elliptic one (Ramanujan's perimeter)."""
    if shape == CRN_SPHERE:
        p = 1.6075
        return (((x * y) ** p + (x * z) ** p + (y * z) ** p) / 3.0) ** (1.0 / p)
    if shape == CRN_CYLINDER:
        return 0.5 * (3.0 * (x + y) - math.sqrt((3.0 * x + y) * (x + 3.0 * y))) * z
    return x * y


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
    _no_switch(v, issues)


def _no_switch(v, issues):
    """The lines of a CoronaLight's or CoronaSun's switches Blender has none for."""
    if not v["caustics"]:
        issues.append(CRN_CAUSTICS)
    if v["listed"] or v["include"]:
        issues.append(CRN_LIST % ("include" if v["include"] else "exclude", v["listed"],
                                  "" if v["listed"] == 1 else "s"))


def _no_profile(v):
    """Why the IES file a CoronaLight uses gives it no Profile."""
    if v.get("photometry") is not None:
        return CRN_IES_BALLAST
    return v.get("photometry_issue") or CRN_IES_MISSING


def _one_color(root):
    """Whether a texture graph is made of constants alone."""
    return all(isinstance(n, texmaps.Constant) or texmaps._children(n) for n in _nodes(root))


def _nodes(root):
    """Every node of a texture graph, a shared one once."""
    seen, stack = {}, [root]
    while stack:
        n = stack.pop()
        if id(n) not in seen:
            seen[id(n)] = n
            stack.extend(texmaps._children(n))
    return seen.values()


def _modes(v, issues):
    """(intensity unit, color mode) of a CoronaLight's values, each the default with a line when it is not known."""
    return (_known(v, "units", "intensity unit", (CRN_DEFAULT, CRN_LM, CRN_CD, CRN_LX), CRN_DEFAULT, issues),
            _known(v, "color_mode", "color mode", (CRN_COLOR, CRN_KELVIN, CRN_TEXMAP), CRN_COLOR, issues))


def _color(v, mode, swatches):
    return texmaps.corona_kelvin(v["kelvin"]) if mode == CRN_KELVIN else swatches.color(v["color"])


def _textured(ld, v, meters, issues):
    """The map of a CoronaLight in color mode texmap: ld.texture (ld a LightDescription or an EmitterDescription), or
    its color when the map is one. A graph of constants alone is one color too, which build/ works out: any light can
    take it."""
    mesh = isinstance(ld, EmitterDescription)
    if v["map"] is None:
        issues.append(CRN_NO_MAP)
        return
    name, graph, said = v["texture"](meters)
    if graph is not None and isinstance(graph.root, texmaps.Constant):
        ld.color = tuple(float(c) for c in graph.root.value[:3])
    elif graph is not None and _one_color(graph.root):
        ld.texture = graph
        issues.append((CRN_MAP_ONE if mesh else CRN_MAP_COLOR) % name)
    elif graph is not None and not mesh and ld.kind == AREA:
        ld.texture = graph
        issues.append(CRN_MAP % name)
    else:
        issues.append(CRN_MAP_KEPT % (name, "; ".join(said) if graph is None else
                                      CRN_MAP_CYLINDER if mesh else CRN_MAP_POINT))
        return
    issues.extend(CRN_MAP_ISSUE % (name, x) for x in said)


def corona_cylinder(key, name, v, meters, swatches):
    """(EmitterDescription, issues) of the values v (read_params) of a CoronaLight of cylinder shape without a usable
    IES file: the side of a cylinder of cylinder_corners corners, bright outside, black inside, no ends (measured:
    docs/FORMAT.md, "Corona lights, measured"). Its radiance is that of the unscaled light in every unit: a scaled node
    widens the mesh, and so the flux, as in Corona. It never blocks another light, as no light made of a CoronaLight
    does."""
    issues = []
    units, mode = _modes(v, issues)
    area = _area(CRN_CYLINDER, abs(v["width"]) * meters, abs(v["height"]) * meters, cylinder_corners(v["segments"]))
    dark = None  # why it gives no light
    try:
        radiance = corona_radiance(units, _nonnegative("intensity", v["intensity"], issues), area)
    except ZeroDivisionError:
        radiance, dark = 0.0, CRN_CYLINDER_FLAT % ("lumens" if units == CRN_LM else "candelas")
    if not radiance <= MAX_POWER:  # also NaN
        radiance, dark = 0.0, OUT_OF_RANGE
    ed = EmitterDescription(key, name, _color(v, mode, swatches), radiance, area, on=bool(v["on"]),
                            camera=bool(v["visible"]), occluder=False, glossy_rays=bool(v["reflections"]),
                            transmission_rays=bool(v["refractions"]))
    issues.append(dark or SHAPE % (_SHAPES[CRN_CYLINDER], CRN_CYLINDER_MESH))
    if mode == CRN_TEXMAP:
        _textured(ed, v, meters, issues)
    if v["ies"]:
        issues.append(CRN_IES % (v["file"] or NO_FILE, _no_profile(v)))
    if v["directionality"] > 0:
        issues.append(CRN_DIRECTIONALITY % (v["directionality"], _SHAPES[CRN_CYLINDER]))
    _no_switch(v, issues)
    if not v["occlude"]:
        issues.append(CRN_OCCLUDE_CYLINDER)
    return ed, issues


def corona_light(key, name, v, meters, swatches, scale, issues, profile=None):
    """The LightDescription of a CoronaLight's values v (read_params), a cylinder's only with a profile (else
    corona_cylinder); scale: area_scale of its nodes; profile: the families.Profile of the IES file it uses, None
    without a usable one. With one it is a point light of the flux of its unit, which describe() makes shine with the
    file (_shine): both sides and directionality then change nothing, as in Corona, whose flat light sheds the file's
    light from both faces."""
    shape = v["shape"]
    width, height = abs(v["width"]) * meters, abs(v["height"]) * meters
    units, mode = _modes(v, issues)
    flux = side_flux(units, _nonnegative("intensity", v["intensity"], issues),
                     _area(shape, width, height, v["segments"])) * scale
    point = profile is not None or shape == CRN_SPHERE
    both = bool(v["two_sided"]) and not point
    directed = v["directionality"] > 0
    spread, factor = corona_spread(v["directionality"]) if directed and not point else (None, 1.0)
    flux *= factor
    ld = LightDescription(key, name, POINT if point else AREA, watts=2.0 * flux if both else flux, power=flux,
                          color=_color(v, mode, swatches), on=bool(v["on"]), profile=profile, spread=spread)
    if point:
        ld.radius = (math.sqrt(width * height / math.pi) if shape == CRN_RECTANGLE else width) * math.sqrt(scale)
        if not ld.radius <= MAX_FLOAT:  # past the float32 range a Blender light's radius holds
            ld.radius = 0.0
        if shape != CRN_SPHERE:
            issues.append(SHAPE % (_SHAPES[shape], CRN_IES_SHAPE % (2.0 * ld.radius)))
    elif shape == CRN_RECTANGLE:
        ld.shape, ld.size, ld.size_y = RECTANGLE, width, height
    else:
        ld.shape, ld.size, ld.size_y = DISK, 2.0 * width, 2.0 * width
    if both:
        issues.append(CRN_BOTH_SIDES)
    if mode == CRN_TEXMAP:
        _textured(ld, v, meters, issues)
    if v["ies"] and profile is None:
        issues.append(CRN_IES % (v["file"] or NO_FILE, _no_profile(v)))
    if spread is not None:
        d = v["directionality"]
        issues.append(CRN_SPREAD % ("%g" % d if d <= 1.0 else DIRECTIONAL_ABOVE % d, math.degrees(spread), factor))
    elif directed and shape in (CRN_SPHERE, CRN_CYLINDER):
        issues.append(CRN_DIRECTIONALITY % (v["directionality"], _SHAPES[shape]))
    _switches(ld, v, issues)
    if not v["occlude"]:
        issues.append(CRN_OCCLUDE)
    return ld


def realistic_irradiance(height, turbidity=None):
    """W/m^2 per channel that a CoronaSun of intensity 1 in color mode realistic gives a surface facing it, at a height
    above the horizon; turbidity: that of the CoronaSky in use, which dims it, None without one. Between two rows the
    logarithm is linear in the air mass, as the rows from 5 degrees up are within 3 %; toward a row of 0 the light is
    linear in the height."""
    rows = NO_SKY_FACING if turbidity is None else SKY_FACING
    height = min(max(height, SET), 90.0)
    mass = air_mass(height)
    upper, lower = next((a, b) for a, b in zip(rows, rows[1:]) if height >= b[0])
    start, end = air_mass(upper[0]), air_mass(lower[0])
    f, down = (mass - start) / (end - start), (upper[0] - height) / (upper[0] - lower[0])
    over = 0.0 if turbidity is None else turbidity - SKY_TURBIDITY
    return tuple((a * (b / a) ** f if b > 0 else a * (1.0 - down)) * math.exp(-k * mass * over)
                 for a, b, k in zip(upper[1], lower[1], _EXTINCTION))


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
    if height <= SET:
        issues.append(CRN_SUN_SET % height)
        return 0.0, 0.0, 0.0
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
