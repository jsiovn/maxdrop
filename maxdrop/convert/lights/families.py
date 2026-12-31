# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""describe(): the rules of each light family (VRayLight, standard, photometric, sun, IES; Corona's in corona.py)."""
import collections
import math

from ...reader import classids
from .. import colors, texmaps
from .ids import (
    _FAMILIES, _PHOTOMETRIC, _STANDARD, AMBIENT, AREA, BEAM, CLASS, CONTRIBUTION, CORONA, CORONA_SUN, CRN_BUILT,
    CRN_CYLINDER, CRN_DISK, CRN_NO_SHAPE, CRN_RECTANGLE, DECAY_NONE, DECAY_SQUARE,
    DIFFUSE_DISTRIBUTION, DIRECT, DIRECTIONAL, DIRECTIONAL_ABOVE, DIRECTIONAL_SPREAD, DISC, DISK, DOME, DOUBLE_SIDED,
    EMITTER, FACE_FLAT, FACE_SIDE, FAR, GLOSSY, IES, IES_DARK, IES_FILE, IES_PROFILE, IES_RATED, IES_SHAPE, IES_SHAPES,
    IES_SPHERE, IES_UNREAD, IES_WATTS, IES_ZERO, IMAGE_UNIT, INVERSE, ISOTROPIC, LINE_WIDTH, LUMENS_PER_WATT,
    LUX_PER_UNIT, MAX_FLOAT, MAX_POWER, MESH, MIN_CONE, NO_DECAY, NO_FILE, NOT_FINITE,
    OUT_OF_RANGE, OVERSHOOT, P_AFFECT_DIFFUSE, P_AFFECT_REFLECTIONS, P_AFFECT_SPECULAR, P_COLOR, P_COLOR_MODE,
    P_DIFFUSE, P_DIRECTIONAL, P_DOUBLE_SIDED, P_INVISIBLE, P_MULTIPLIER, P_ON, P_SHADOW, P_SIZE0, P_SIZE1, P_SPECULAR,
    P_TEMPERATURE, P_TEXMAP, P_TEXMAP_ON, P_TYPE, P_UNITS, PHOTOMETRIC, PLANE, POINT, RECTANGLE, RECTANGLE_CONE,
    REFERENCE_DISTANCE, SHAPE, SHAPE_CYLINDER, SHAPE_DISC, SHAPE_LINE, SHAPE_POINT, SHAPE_RECTANGLE, SHAPE_SPHERE,
    SKYLIGHT, SPHERE, SPOT, SPOT_DISTRIBUTION, SPOTLIGHT, STANDARD, SUN, SUN_ANGLE, SUN_LIGHT, TEXMAP, TYPE_NAMES,
    UNITS_DEFAULT, UNITS_LM, UNITS_LM_M2_SR, UNITS_W, UNITS_W_M2_SR, UPWARD, VRAY, WEB_FALLOFF, WEB_FILE, WEB_HOTSPOT,
    WEB_PROFILE, ZERO_START,
)
from .corona import area_factor, corona_light, corona_sun
from .description import LightDescription, _nonnegative
from .sun import strength_and_color, vray_sun


class Profile(collections.namedtuple("Profile", "file photometry rotation lookup face", defaults=(None,))):
    """The IES file a light shines with: file the base name of the file found; photometry its convert.ies.Photometry
    (one per file, shared); rotation a photometric web's X, Y, Z rotation, or a VRayIES's own rotation_X, _Y, _Z, in
    degrees as stored; lookup the matrix (3 rows) that turns a direction of the light's local frame into the vector
    Blender's IES Texture reads the file with (web_lookup, ies_lookup); face how a surface sheds the file's light, None
    alike in every direction: FACE_FLAT by 4 |cos t|, FACE_SIDE by 4 / pi sin t, t the angle from the light's axis.
    text, peak, nadir, flux and up are the photometry's."""
    __slots__ = ()

    text = property(lambda self: self.photometry.text)
    peak = property(lambda self: self.photometry.peak)
    nadir = property(lambda self: self.photometry.nadir)
    flux = property(lambda self: self.photometry.flux)
    up = property(lambda self: self.photometry.up)

    def __repr__(self):  # the text can be megabytes
        return "Profile(%r, peak %g cd, rotation %r)" % (self.file, self.peak, self.rotation)


def _turn(axis, degrees):
    """A right-handed turn about local X, Y or Z (axis 0, 1, 2) of a column vector: 3 rows."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    i, j = ((1, 2), (2, 0), (0, 1))[axis]
    m = [[float(r == k) for k in range(3)] for r in range(3)]
    m[i][i], m[i][j], m[j][i], m[j][j] = c, -s, s, c
    return m


def _product(*matrices):
    """The product of 3 x 3 matrices (rows), left to right, as a tuple of rows."""
    out = matrices[0]
    for m in matrices[1:]:
        out = [[sum(out[r][k] * m[k][q] for k in range(3)) for q in range(3)] for r in range(3)]
    return tuple(tuple(row) for row in out)


def web_lookup(rotation):
    """The lookup of a photometric web of this X, Y, Z rotation in degrees (measured: docs/FORMAT.md, "Photometric
    web, measured"): 3ds Max reads the file at theta = acos(-u_z), phi = atan2(-u_y, u_x) with u = R_z(-c) R_y(-b)
    R_x(a) d; Blender's node at theta = acos(-v_z), phi = atan2(v_x, v_y) + 180 ("The IES Texture node in Blender,
    measured"), so v = R_z(-90) u."""
    a, b, c = rotation
    return _product(_turn(2, -90.0 - c), _turn(1, -b), _turn(0, a))


# A VRayIES without its own rotation reads its file at phi = atan2(u_y, u_x), u = d (measured): v = (-u_y, -u_x, u_z),
# a mirror.
IES_LOOKUP = ((0.0, -1.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0))


def ies_lookup(rotation):
    """The lookup of a VRayIES of this own rotation_X, _Y, _Z in degrees (measured: docs/FORMAT.md, "VRayIES rotation,
    measured"): V-Ray reads the file at theta = acos(-u_z), phi = atan2(u_y, u_x) with u = R_z(-c) R_y(-b) R_x(a) d,
    the turns of a web's rotation; Blender's node at v = (-u_y, -u_x, u_z), IES_LOOKUP u."""
    a, b, c = rotation
    return _product(IES_LOOKUP, _turn(2, -c), _turn(1, -b), _turn(0, a))


def _profile(v, rotation=None):
    """The Profile of a light's values (read_params: "photometry" and "ies_name" of the file found), a web's when
    rotation is given, a VRayIES's (of its own rotation_x, _y, _z) when not; None without a file, and None for a file
    whose ballast-lamp factor is not above 0 (Cycles multiplies the candelas by it, V-Ray does not: the light would be
    dark or negative), nor for a web's file whose ballast factor is not (the same: V-Ray's web light leaves it out,
    measured)."""
    photometry = v.get("photometry")
    if photometry is None or not photometry.ballast_lamp > 0:
        return None
    if rotation is None:
        rotation = (v["rotation_x"], v["rotation_y"], v["rotation_z"])
        return Profile(v.get("ies_name"), photometry, rotation, ies_lookup(rotation))
    if not photometry.ballast > 0:
        return None
    return Profile(v.get("ies_name"), photometry, tuple(rotation), web_lookup(rotation))


def _shine(ld, s, line, file, issues):
    """ld shines with its profile (docs/FORMAT.md, "The IES Texture node in Blender, measured"): a point light, since a
    spot cuts the profile at half its size and above its horizon; its power s x IES_WATTS over the file's ballast-lamp
    factor (Cycles applies that factor, V-Ray does not), s the factor on the file's candelas; build/ divides by the
    gain Blender 4.x reads a file with. ld.watts stays the flux it sheds. The issue line, UPWARD appended when the
    file sends light upward."""
    p = ld.profile
    ld.kind, ld.spot_size, ld.spot_blend = POINT, 0.0, 0.0
    ld.power = s * IES_WATTS / p.photometry.ballast_lamp
    issues.append(line % file + (UPWARD % ("%.3g" % (100.0 * p.up)) if p.up > 0 else ""))


_FACES = {CRN_RECTANGLE: FACE_FLAT, CRN_DISK: FACE_FLAT, CRN_CYLINDER: FACE_SIDE}


def _corona_profile(v):
    """The Profile of the IES file a CoronaLight's values use, None without a usable one: turned as a VRayIES's of no
    rotation, shed by the light's shape (measured: docs/FORMAT.md, "Corona lights, measured")."""
    p = _profile(v, (0.0, 0.0, 0.0)) if v["ies"] else None
    return p and p._replace(lookup=IES_LOOKUP, face=_FACES.get(v["shape"]))


def light_class(scene, i):
    """The family of light object i (VRAY, STANDARD, PHOTOMETRIC, SUN, IES, SKYLIGHT, CORONA, CORONA_SUN), None for any
    other object."""
    entry = scene.entry(i)
    if entry is None or entry.superclass != classids.SC_LIGHT:
        return None
    cid = entry.class_id
    if cid in _STANDARD:
        return STANDARD
    if cid in _PHOTOMETRIC:
        return PHOTOMETRIC
    return _FAMILIES.get(cid)


def area(kind, size0, size1, double_sided, meters, units=UNITS_DEFAULT):
    """The emitting area in m^2 of a light of type kind (1 for a mesh or dome light), doubled for a double-sided
    plane or disc; a disc's is (2 size0)^2 in the radiance units lm/m2/sr and W/m2/sr, as V-Ray integrates it."""
    s0, s1 = size0 * meters, size1 * meters
    if kind == PLANE:
        a = (2.0 * s0) * (2.0 * s1)
    elif kind == DISC:
        a = (2.0 * s0) ** 2 if units in (UNITS_LM_M2_SR, UNITS_W_M2_SR) else math.pi * s0 ** 2
    elif kind == SPHERE:
        a = 4.0 * math.pi * s0 ** 2
    else:
        return 1.0
    return a * 2.0 if double_sided and kind in (PLANE, DISC) else a


def area_scale(values, world):
    """The factor a node's world matrix (reader rows: the local axes in world space) puts on the emitting area of the
    light of values, rounded to 9 digits: a plane's or disc's X times Y scale, 1 in lm and W (its flux does not
    follow the area, and Blender scales the area light's size itself); a sphere's X scale squared in every units mode
    (its radius takes the root: describe); a CoronaLight's corona.area_factor in every unit, as measured; 1 when that is
    no finite positive number."""
    family = values.get(CLASS, VRAY)
    if family not in (CORONA, VRAY):
        return 1.0
    sphere = family == VRAY and values[P_TYPE] == SPHERE
    if family == VRAY and not sphere and values[P_UNITS] in (UNITS_LM, UNITS_W):
        return 1.0
    x, y, z = (math.sqrt(sum(c * c for c in world[r][:3])) for r in range(3))
    try:
        f = area_factor(values["shape"], x, y, z) if family == CORONA else x * (x if sphere else y)
    except OverflowError:
        f = math.inf
    return float("%.9g" % f) if math.isfinite(f) and f > 0 else 1.0


def watts(units, multiplier, a):
    """The total radiant flux in watts of a light of the units mode, multiplier and emitting area a (m^2)."""
    if units == UNITS_LM:
        return multiplier / LUMENS_PER_WATT
    if units == UNITS_LM_M2_SR:
        return math.pi * multiplier * a / LUMENS_PER_WATT
    if units == UNITS_W:
        return multiplier
    if units == UNITS_W_M2_SR:
        return math.pi * multiplier * a
    return multiplier * a * IMAGE_UNIT / LUMENS_PER_WATT


def directional_spread(d):
    """(spread in radians, factor on the power) of a plane's or disc's directional d (docs/FORMAT.md, "Directional,
    measured"): Cycles at spread pi (1 - d^1.3) and the power x (1 + d^0.85) renders V-Ray 5.2's on-axis and 45 degree
    values within 5 % at 0, 0.5 and 0.9 (a plane or disc 200 mm across, 1 m away, in W and the default units). d is
    taken at most 1, V-Ray's range. Not measured: double-sided, lm, lm/m2/sr and W/m2/sr."""
    d = min(d, 1.0)
    return math.pi * (1.0 - d ** 1.3), 1.0 + d ** 0.85


def light_color(values, swatches):
    """Linear RGB: kelvin_rgb of the temperature decoded from sRGB in temperature mode, else the color swatch."""
    if values[P_COLOR_MODE] == 1:
        return colors.GAMMA_OFF.color(texmaps.kelvin_rgb(values[P_TEMPERATURE]))
    return swatches.color(values[P_COLOR])


def is_dome(values):
    """Whether the values are a VRayLight dome's: the World, not a light (describe_dome)."""
    return values.get(CLASS, VRAY) == VRAY and values[P_TYPE] == DOME


def is_mesh_light(values):
    """Whether the values are a VRayLight mesh light's: an emitter, not a light (describe_emitter)."""
    return values.get(CLASS, VRAY) == VRAY and values[P_TYPE] == MESH


def is_skylight(values):
    """Whether the values are a Skylight's: a source of the World, not a light (convert.skylight)."""
    return values.get(CLASS, VRAY) == SKYLIGHT


def is_sun(values):
    """Whether the values are a VRaySun's: its strength and color follow its height (convert.lights.sun)."""
    return values.get(CLASS, VRAY) == SUN


def is_corona_sun(values):
    """Whether the values are a CoronaSun's: a CoronaSky follows it (convert.coronasky)."""
    return values.get(CLASS, VRAY) == CORONA_SUN


def follows_height(values):
    """Whether a light of these values has a key and a description per height above the horizon: a VRaySun and a
    CoronaSun."""
    return values.get(CLASS, VRAY) in (SUN, CORONA_SUN)


def not_built(values):
    """Why a light of these values is not built (a type or shape its plugin does not have), None when it is (a dome
    too: describe_dome; a Skylight too: convert.skylight; an emitter too, is_emitter: convert.scene finds or makes its
    mesh, or says why it has none)."""
    family = values.get(CLASS, VRAY)
    if family == CORONA and values["shape"] not in CRN_BUILT:
        return CRN_NO_SHAPE % values["shape"]
    if family != VRAY:
        return None
    kind = values[P_TYPE]
    if kind not in TYPE_NAMES:
        return "type %d is not a VRayLight type" % kind
    return None


def is_corona_cylinder(values):
    """Whether the values are those of a CoronaLight of cylinder shape without a usable IES file: a glowing mesh
    (corona.corona_cylinder), not a light."""
    return values.get(CLASS, VRAY) == CORONA and values["shape"] == CRN_CYLINDER and _corona_profile(values) is None


def is_emitter(values):
    """Whether a light of these values is a mesh of its own, not a light."""
    return is_mesh_light(values) or is_corona_cylinder(values)


def describe(key, name, values, meters, swatches, scale=1.0, height=None, sky=None):
    """(LightDescription of a light's values, or None, issues): None and the reason when it is not built
    (not_built; a dome: describe_dome; a Skylight: convert.skylight; a mesh light: describe_emitter, a cylinder
    CoronaLight: corona_cylinder). scale: area_scale of its nodes; height: sun_height of a VRaySun's or CoronaSun's
    (None: not known, an issue); sky: the CoronaSky a CoronaSun shines through (corona_sky), or None."""
    reason = EMITTER if is_emitter(values) else (
        not_built(values) or ("a dome light is the World, not a light" if is_dome(values) else
                              "a Skylight is the World, not a light" if is_skylight(values) else None))
    if reason is not None:
        return None, [reason]
    family = values.get(CLASS, VRAY)
    if family != VRAY:
        issues = []
        try:
            if family == SUN:
                ld = _describe_sun(key, name, values, height, swatches, issues)
            elif family == CORONA:
                ld = _describe_corona(key, name, values, meters, swatches, scale, issues)
            elif family == CORONA_SUN:
                ld = corona_sun(key, name, values, height, sky, swatches, issues)
            else:
                ld = _DESCRIBE[family](key, name, values, meters, swatches, issues)
        except OverflowError:  # a size or intensity near the float range
            ld = None
        if ld is None or not (abs(ld.watts) <= MAX_POWER and abs(ld.power) <= MAX_POWER):  # also NaN
            if ld is None:
                ld = LightDescription(key, name, POINT)
            issues.append(OUT_OF_RANGE)
            ld.watts = ld.power = 0.0
        return ld, issues
    kind = values[P_TYPE]
    issues = []
    size0, size1 = abs(values[P_SIZE0]), abs(values[P_SIZE1])
    double = bool(values[P_DOUBLE_SIDED]) and kind in (PLANE, DISC)
    units = values[P_UNITS]
    flux_scale = 1.0 if units in (UNITS_LM, UNITS_W) else scale  # a sphere's scale is in its key in every mode
    d = values[P_DIRECTIONAL]
    spread, factor = directional_spread(d) if d > 0 and kind in (PLANE, DISC) else (None, 1.0)
    try:
        w = watts(units, values[P_MULTIPLIER], area(kind, size0, size1, double, meters, units) * flux_scale) * factor
    except OverflowError:
        w = math.inf
    if not abs(w) <= MAX_POWER:  # also NaN
        issues.append(NOT_FINITE % (size0, size1))
        w = 0.0
    if double:
        issues.append(DOUBLE_SIDED)
    if values[P_TEXMAP] is not None and values[P_TEXMAP_ON]:
        issues.append(TEXMAP)
    if d > 0:
        if spread is None:
            issues.append(DIRECTIONAL % d)
        else:
            issues.append(DIRECTIONAL_SPREAD % ("%g" % d if d <= 1.0 else DIRECTIONAL_ABOVE % d, math.degrees(spread),
                                                factor))
    diffuse, spec, refl = (bool(values[p]) for p in (P_AFFECT_DIFFUSE, P_AFFECT_SPECULAR, P_AFFECT_REFLECTIONS))
    if spec != refl:
        issues.append(GLOSSY % ("on" if spec else "off", "on" if refl else "off"))
    for on, pid, label in ((diffuse, P_DIFFUSE, "diffuse"), (spec, P_SPECULAR, "specular")):
        if on and values[pid] != 1.0:
            issues.append(CONTRIBUTION % (label, values[pid], label))
    ld = LightDescription(key, name, POINT if kind == SPHERE else AREA, watts=w, power=w / 2.0 if double else w,
                          color=light_color(values, swatches), on=bool(values[P_ON]),
                          invisible=bool(values[P_INVISIBLE]), diffuse_rays=diffuse, glossy_rays=spec or refl,
                          diffuse=values[P_DIFFUSE] if diffuse else 0.0, specular=values[P_SPECULAR] if spec else 0.0,
                          shadow=bool(values[P_SHADOW]), spread=spread)
    if kind == PLANE:
        ld.shape, ld.size, ld.size_y = RECTANGLE, 2.0 * size0 * meters, 2.0 * size1 * meters
    elif kind == DISC:
        ld.shape, ld.size = DISK, 2.0 * size0 * meters
        ld.size_y = ld.size
    else:
        ld.radius = size0 * meters * math.sqrt(scale)
        if not ld.radius <= MAX_FLOAT:  # past the float32 range a Blender light's radius holds
            ld.radius = 0.0
    return ld, issues


def _rays(ld, diffuse, specular, diffuse_contribution, specular_contribution, issues):
    """Affect diffuse / specular and V-Ray's contributions on ld, as for the VRayLight (one glossy switch)."""
    ld.diffuse_rays, ld.glossy_rays = diffuse, specular
    ld.diffuse = diffuse_contribution if diffuse else 0.0
    ld.specular = specular_contribution if specular else 0.0
    for on, value, label in ((diffuse, diffuse_contribution, "diffuse"), (specular, specular_contribution,
                                                                           "specular")):
        if on and value != 1.0:
            issues.append(CONTRIBUTION % (label, value, label))


def _cone(falloff, hotspot):
    """(spot_size, spot_blend) of a cone of falloff and hotspot in degrees (full angles): Blender's full intensity
    ends at the hotspot, as 3ds Max's does (Blender blends between cos(size / 2) and that plus (1 - cos(size / 2))
    blend)."""
    size = min(math.pi, max(MIN_CONE, math.radians(falloff)))
    edge = math.cos(size / 2.0)
    hot = math.cos(math.radians(min(max(hotspot, 0.0), math.degrees(size))) / 2.0)
    return size, min(1.0, max(0.0, (hot - edge) / (1.0 - edge)))


WEB_CONE, WEB_BLEND = _cone(WEB_FALLOFF, WEB_HOTSPOT)


def point_watts(cd):
    """The power of a point or spot light of on-axis intensity cd: its isotropic flux at 683 lm/W."""
    return 4.0 * math.pi * cd / LUMENS_PER_WATT


def _describe_standard(key, name, v, meters, swatches, issues):
    kind = v["shape"]
    m = _nonnegative("multiplier", v["multiplier"], issues)
    ld = LightDescription(key, name, POINT, color=swatches.color(v["color"]), on=bool(v["on"]),
                          diffuse_rays=v["diffuse"], glossy_rays=v["specular"], shadow=bool(v["shadow"]))
    ld.diffuse, ld.specular = float(v["diffuse"]), float(v["specular"])
    if v["ambient"]:
        issues.append(AMBIENT)
    if kind == DIRECT:
        ld.kind = SUN_LIGHT
        ld.watts = ld.power = LUX_PER_UNIT * m / LUMENS_PER_WATT
        if not v["overshoot"]:
            issues.append(BEAM % (2.0 * abs(v["falloff"]) * meters))
        return ld
    if v["decay"] == DECAY_NONE:
        d = REFERENCE_DISTANCE
        issues.append(NO_DECAY % d)
    else:
        d = abs(v["start"]) * meters
        if d == 0.0:
            issues.append(ZERO_START)
        elif v["decay"] != DECAY_SQUARE:
            issues.append(INVERSE % d)
    ld.watts = ld.power = point_watts(LUX_PER_UNIT * m * d * d)
    if kind == SPOTLIGHT:
        ld.kind = SPOT
        ld.spot_size, ld.spot_blend = _cone(v["falloff"], v["hotspot"])
        if v["rectangle"]:
            issues.append(RECTANGLE_CONE)
        if v["overshoot"]:
            issues.append(OVERSHOOT)
    return ld


def _describe_photometric(key, name, v, meters, swatches, issues):
    cd = v["intensity"] * (v["dimmer"] / 100.0 if v["use_dimmer"] else 1.0)
    cd = _nonnegative("intensity", cd, issues)
    white = colors.GAMMA_OFF.color(texmaps.kelvin_rgb(v["kelvin"])) if v["use_kelvin"] else (1.0, 1.0, 1.0)
    color = tuple(a * b for a, b in zip(white, swatches.color(v["filter"])))
    ld = LightDescription(key, name, POINT, color=color, on=bool(v["on"]), diffuse_rays=bool(v["diffuse"]),
                          glossy_rays=bool(v["specular"]), shadow=bool(v["shadow"]))
    ld.diffuse, ld.specular = float(bool(v["diffuse"])), float(bool(v["specular"]))
    shape, dist = v["shape"], v["distribution"]
    length, width, radius = (abs(v[k]) * meters for k in ("length", "width", "radius"))
    if dist == DIFFUSE_DISTRIBUTION:
        ld.kind = AREA
        ld.watts = ld.power = math.pi * cd / LUMENS_PER_WATT
        if shape == SHAPE_RECTANGLE:
            ld.shape, ld.size, ld.size_y = RECTANGLE, width, length
        elif shape == SHAPE_LINE:
            ld.shape, ld.size, ld.size_y = RECTANGLE, LINE_WIDTH, length
            issues.append(SHAPE % ("line", "a rectangle %g m wide" % LINE_WIDTH))
        else:
            ld.shape = DISK
            ld.size = ld.size_y = LINE_WIDTH if shape == SHAPE_POINT else 2.0 * radius
            if shape in (SHAPE_SPHERE, SHAPE_CYLINDER):
                issues.append(SHAPE % (shape, "a disc of its diameter"))
    else:
        ld.watts = ld.power = point_watts(cd)
        if shape in (SHAPE_DISC, SHAPE_SPHERE, SHAPE_CYLINDER):
            ld.radius = radius
            if shape != SHAPE_SPHERE:
                issues.append(SHAPE % (shape, "a sphere of its radius"))
        elif shape != SHAPE_POINT:
            issues.append(SHAPE % (shape, "not imported: a point"))
        if dist == SPOT_DISTRIBUTION:
            ld.kind = SPOT
            ld.spot_size, ld.spot_blend = _cone(v["falloff"], v["hotspot"])
        elif dist != ISOTROPIC:
            ld.kind = SPOT
            ld.spot_size, ld.spot_blend = WEB_CONE, WEB_BLEND
            ld.profile = _profile(v, v.get("rotation", (0.0, 0.0, 0.0)))
            if ld.profile is None:
                issues.append(WEB_FILE % (v["file"] or NO_FILE))
            else:
                # Measured (docs/FORMAT.md, "Photometric web, measured"): the intensity is the file's largest table
                # value, whatever its candela multiplier and ballast factor; Cycles multiplies both in (peak has the
                # multiplier) and _profile refuses a ballast factor of 0.
                peak = ld.profile.peak * ld.profile.photometry.ballast
                s = cd / peak if peak > 0 else 0.0
                ld.watts = s * ld.profile.flux / LUMENS_PER_WATT
                _shine(ld, s, WEB_PROFILE, v["file"] or NO_FILE, issues)
    if v["far"]:
        issues.append(FAR)
    if v["ambient"]:
        issues.append(AMBIENT)
    return ld


def _describe_sun(key, name, v, height, swatches, issues):
    m = _nonnegative("multiplier", v["multiplier"], issues)
    strength, color = strength_and_color(vray_sun(v, height, swatches.color(v["filter"]), issues))
    ld = LightDescription(key, name, SUN_LIGHT, watts=strength * m, power=strength * m, color=color, on=bool(v["on"]),
                          invisible=bool(v["invisible"]), angle=min(math.pi, SUN_ANGLE * abs(v["size"])))
    ld.links = v.get("links")
    _rays(ld, bool(v["diffuse"]), bool(v["specular"]), v["diffuse_contribution"], v["specular_contribution"], issues)
    return ld


def _describe_corona(key, name, v, meters, swatches, scale, issues):
    """corona_light() and, with an IES file, the light shining with it: the file gives the shape, the unit the flux
    (measured: docs/FORMAT.md, "Corona lights, measured")."""
    ld = corona_light(key, name, v, meters, swatches, scale, issues, _corona_profile(v))
    if ld.profile is not None:
        file, flux = v["file"] or NO_FILE, ld.profile.flux
        if flux <= 0 and ld.watts > 0:
            issues.append(IES_DARK % file)
            ld.watts = 0.0
        _shine(ld, ld.watts * LUMENS_PER_WATT / flux if flux > 0 else 0.0, IES_PROFILE, file, issues)
        photometry = ld.profile.photometry
        ld.watts *= {FACE_FLAT: photometry.flat, FACE_SIDE: photometry.side}.get(ld.profile.face, 1.0)
    return ld


def _describe_ies(key, name, v, meters, swatches, issues):
    # Measured (docs/FORMAT.md, "Power, measured"): the stored power is lumens in both units of the override (V-Ray's
    # panel converts cd with the file) and V-Ray renders that flux; without the override it scales the file's
    # candelas by power / the file's rated lumens, the flux only when those are the file's own. Power 0 is dark. A
    # file V-Ray cannot find renders the power as an isotropic flux, as a file not found here does (measured).
    lm = _nonnegative("power", v["power"], issues)
    file = v["file"] or NO_FILE
    if v["power"] == 0:
        issues.append(IES_ZERO)
    elif lm > 0 and not v["override"]:  # a negative power is 0 W, said by _nonnegative
        photometry = v.get("photometry")
        if photometry is not None:
            lm *= photometry.scale  # past the float range: describe() makes it 0 W, OUT_OF_RANGE
            if lm == 0:
                issues.append(IES_DARK % file)
        elif v.get("photometry_issue"):
            issues.append(IES_UNREAD % (file, v["photometry_issue"]))
        else:
            issues.append(IES_RATED)
    color = colors.GAMMA_OFF.color(texmaps.kelvin_rgb(v["temperature"])) if v["color_mode"] == 1 else \
        swatches.color(v["color"])
    ld = LightDescription(key, name, SPOT, watts=lm / LUMENS_PER_WATT, power=lm / LUMENS_PER_WATT, color=color,
                          on=bool(v["on"]), spot_size=WEB_CONE, spot_blend=WEB_BLEND, shadow=bool(v["shadow"]),
                          profile=_profile(v))
    _rays(ld, bool(v["diffuse"]), bool(v["specular"]), v["diffuse_contribution"], v["specular_contribution"], issues)
    if ld.profile is None:
        issues.append(IES_FILE % file)
    else:  # lm is the flux V-Ray renders: the file's candelas times lm / its flux
        flux = ld.profile.flux
        if flux <= 0 and lm > 0:  # the node gives no light (with the override on; without it lm is 0 already)
            issues.append(IES_DARK % file)
            ld.watts = 0.0
        _shine(ld, lm / flux if flux > 0 else 0.0, IES_PROFILE, file, issues)
    ld.radius = _ies_radius(v, meters, issues)
    return ld


def _ies_radius(v, meters, issues):
    """A VRayIES's radius in meters: with its light shape used and overridden, half the largest size the shape uses
    (a sphere's diameter exact, another shape an issue); else 0 (without the override V-Ray takes the IES file's
    shape, which is not read)."""
    if not v["use_shape"] or not v["override_shape"]:
        return 0.0
    name, sizes = IES_SHAPES.get(v["shape_type"], ("", ()))
    across = max((abs(v[k]) for k in sizes), default=0.0) * meters
    if not across <= MAX_FLOAT:  # past the float32 range a Blender light's radius holds (also inf, NaN)
        across = 0.0
    if across > 0 and v["shape_type"] != IES_SPHERE:
        issues.append(IES_SHAPE % (name, across))
    return across / 2.0


_DESCRIBE = {STANDARD: _describe_standard, PHOTOMETRIC: _describe_photometric, IES: _describe_ies}
