# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""LightDescription: what every family's rule makes of a light."""
from .ids import NEGATIVE


class LightDescription:
    """One light in meters: kind AREA, POINT, SPOT or SUN; shape RECTANGLE or DISK (AREA), size and size_y the area's
    extents (a disk's diameter in size), radius a POINT's or SPOT's; spot_size (radians) and spot_blend a SPOT's cone,
    angle (radians) a SUN's; watts the total flux of the rules (a SUN's irradiance in W/m^2), power what Blender's
    light gets before the Light Strength (half of watts for a double-sided area); color linear RGB; on, invisible (to
    the camera); diffuse_rays, glossy_rays and transmission_rays whether those rays see it (Cycles); diffuse and
    specular Blender's factors (EEVEE); shadow whether it casts shadows; profile the Profile of the IES file it shines
    with (a photometric web or a VRayIES whose file is found and read: it then is a POINT light, _shine), else None;
    face how a POINT without a profile sheds its light (Cycles): FACE_SIDE, a cylinder's side, by 4 / pi sin t of the
    angle from its axis, None alike in every direction (with one, Profile.face says it);
    spread (radians) an AREA's emission angle around its normal (Blender's spread), None for the whole hemisphere;
    texture the convert.texmaps TextureGraphIR build/ draws as its color, None without one;
    users the object indices of the nodes that share it, in walk order."""
    __slots__ = ("key", "name", "kind", "shape", "size", "size_y", "radius", "spot_size", "spot_blend", "angle",
                 "watts", "power", "color", "on", "invisible", "diffuse_rays", "glossy_rays", "transmission_rays",
                 "diffuse", "specular", "shadow", "profile", "face", "spread", "texture", "users")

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
        self.face, self.texture, self.users = None, None, []

    def __repr__(self):
        return "LightDescription(%r, %s%s, %g W)" % (self.name, self.kind, " " + self.shape if self.shape else "",
                                                     self.power)


def _nonnegative(label, value, issues):
    if value < 0:
        issues.append(NEGATIVE % (label, value))
        return 0.0
    return value
