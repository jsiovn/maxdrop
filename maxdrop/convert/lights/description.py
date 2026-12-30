# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""LightDescription, what every family's rule makes of a light, and EmitterDescription, of one that is a mesh."""
from .ids import NEGATIVE, UNITS_DEFAULT


class LightDescription:
    """One light in meters: kind AREA, POINT, SPOT or SUN; shape RECTANGLE or DISK (AREA), size and size_y the area's
    extents (a disk's diameter in size), radius a POINT's or SPOT's; spot_size (radians) and spot_blend a SPOT's cone,
    angle (radians) a SUN's; watts the total flux of the rules (a SUN's irradiance in W/m^2), power what Blender's
    light gets before the Light Strength (half of watts for a double-sided area); color linear RGB; on, invisible (to
    the camera); diffuse_rays, glossy_rays and transmission_rays whether those rays see it (Cycles); diffuse and
    specular Blender's factors (EEVEE); shadow whether it casts shadows; profile the Profile of the IES file it shines
    with (a photometric web or a VRayIES whose file is found and read: it then is a POINT light, _shine), else None;
    spread (radians) an AREA's emission angle around its normal (Blender's spread), None for the whole hemisphere;
    texture the convert.texmaps TextureGraphIR build/ draws as its color, None without one; links the
    convert.lights.linking LightLinks of its exclude or include list, None without one;
    users the object indices of the nodes that share it, in walk order."""
    __slots__ = ("key", "name", "kind", "shape", "size", "size_y", "radius", "spot_size", "spot_blend", "angle",
                 "watts", "power", "color", "on", "invisible", "diffuse_rays", "glossy_rays", "transmission_rays",
                 "diffuse", "specular", "shadow", "profile", "spread", "texture", "links", "users")

    def __init__(self, key, name, kind, shape=None, size=0.0, size_y=0.0, radius=0.0, watts=0.0, power=0.0,
                 color=(1.0, 1.0, 1.0), on=True, invisible=False, diffuse_rays=True, glossy_rays=True, diffuse=1.0,
                 specular=1.0, spot_size=0.0, spot_blend=0.0, angle=0.0, shadow=True, profile=None, spread=None,
                 transmission_rays=True):
        self.key, self.name, self.kind, self.shape = key, name, kind, shape
        self.size, self.size_y, self.radius, self.spread = size, size_y, radius, spread
        self.spot_size, self.spot_blend, self.angle = spot_size, spot_blend, angle
        self.watts, self.power, self.color = watts, power, color
        self.on, self.invisible, self.diffuse_rays, self.glossy_rays = on, invisible, diffuse_rays, glossy_rays
        self.transmission_rays = transmission_rays
        self.diffuse, self.specular, self.shadow, self.profile = diffuse, specular, shadow, profile
        self.texture, self.links, self.users = None, None, []

    def __repr__(self):
        return "LightDescription(%r, %s%s, %g W)" % (self.name, self.kind, " " + self.shape if self.shape else "",
                                                     self.power)


class EmitterDescription:
    """A mesh light or a cylinder CoronaLight as an emissive mesh: key and name (its first node's); color linear
    RGB; radiance in W/m^2/sr (the Emission strength before the Light Strength); area the mesh's object-space area
    in m^2; double_sided: both sides emit, else the side its faces' normals point to (flip: the other one); on;
    camera: the camera sees it; occluder: it shadows other lights (V-Ray: when visible; a CoronaLight's: never);
    diffuse_rays, glossy_rays and transmission_rays as a light's; texture a convert.texmaps TextureGraphIR of
    constants alone that build/ works out to the color, None without one; users the object indices of its nodes, in
    walk order; units and multiplier a VRayLight's (spread), the defaults on a CoronaLight's, whose unit codes are
    others."""
    __slots__ = ("key", "name", "color", "radiance", "area", "double_sided", "flip", "on", "camera", "occluder",
                 "diffuse_rays", "glossy_rays", "transmission_rays", "texture", "users", "units", "multiplier")

    def __init__(self, key, name, color=(1.0, 1.0, 1.0), radiance=0.0, area=0.0, double_sided=False, flip=False,
                 on=True, camera=True, occluder=True, diffuse_rays=True, glossy_rays=True, units=UNITS_DEFAULT,
                 multiplier=1.0, transmission_rays=True):
        self.key, self.name, self.color, self.radiance, self.area = key, name, color, radiance, area
        self.double_sided, self.flip, self.on, self.camera, self.occluder = double_sided, flip, on, camera, occluder
        self.diffuse_rays, self.glossy_rays, self.transmission_rays = diffuse_rays, glossy_rays, transmission_rays
        self.units, self.multiplier = units, multiplier
        self.texture, self.users = None, []

    def __repr__(self):
        return "EmitterDescription(%r, %g W/m2/sr)" % (self.name, self.radiance)


def _nonnegative(label, value, issues):
    if value < 0:
        issues.append(NEGATIVE % (label, value))
        return 0.0
    return value
