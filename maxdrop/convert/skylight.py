# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A standard Skylight as a source of the World.

    sky, issues = source(scene, nodes, env, swatches)   # nodes: (object index, name, convert.lights.read_params values)
                                                        # of each Skylight node; issues: (object index, text) each

The first Skylight node that is on is the light, a black one too; another one, an instance of it too, is an issue, one
that is off gives nothing. convert.environment.world() gives it the diffuse rays: 3ds Max's Scanline Renderer lights
surfaces with it, and the camera, mirrors and glass see the environment (measured, maxdrop-zuw.4.4: docs/FORMAT.md,
"Environment, measured"). V-Ray 5.2 and Corona 12 render nothing for it (maxdrop-zuw.4.4, maxdrop-zuw.4.28), and what
another renderer does no fixture shows: not built, an issue on each that is on.

- Sky color mode: its color x its multiplier, a white one of multiplier 1 as bright as a white dome light of multiplier
  1 in the default units. A sky color map covers map_amount percent of the color (measured with a white map at 70 %).
  A mode 3ds Max does not have is read as this one, an issue.
- Scene environment mode: the environment's map (a VRaySky's sky too), else its background color, x the multiplier; the
  Skylight's own color and map do not count.
- A map is converted as the environment's is (a Bitmap or a VRayBitmap in spherical environment mapping), in the
  directions of the environment slot. Another one is an issue, and the color stands in for it.

Measured (maxdrop-zuw.4.28): the multiplier multiplies the color, the map and the environment alike; a map faces as in
the environment slot, a Bitmap's U offset and a VRayBitmap's horizontal rotation turning it; the light comes from all
around, a surface that faces down gets as much as one that faces up; how the node is turned does not matter. No bpy.
"""
from ..reader import classids
from . import environment, lights

NOT_BUILT = "not built: "
IN_DARK = "the current renderer is %s, which renders nothing for a Skylight"
DARK = {classids.VRAY_RENDERER: "V-Ray", classids.CORONA_RENDERER: "Corona"}
IN_ANOTHER = "the current renderer is %s: whether a Skylight lights its scene is not known"
SECOND = "a second Skylight: not imported (the first that is on, %s, is the one used)"
MODE = "its sky mode %d is not known: its sky color is used"


class SkylightSource(lights.WorldSource):
    """A Skylight as a source of the World: node and name are its node's; cover the part of its map in its light;
    from_scene: its color and map are the scene environment's."""
    __slots__ = ("from_scene",)

    def __init__(self, node, name, color, radiance, texmap=None, cover=1.0, from_scene=False):
        super().__init__(node, name, color, radiance, texmap=texmap, camera=False, glossy=False)
        self.cover, self.from_scene = cover, from_scene

    @property
    def label(self):
        return "the Skylight %s" % (self.name or "object %d" % self.node)

    @property
    def instead(self):
        return "%s is %s" % ("the background color" if self.from_scene else "its color",
                             "used" if any(self.color) else "black")


def source(scene, nodes, env, swatches):
    """(SkylightSource or None, issues) of the Skylight nodes of a reader Scene under its convert.environment
    Environment (None: not read) and colors.Swatches."""
    lit = [node for node in nodes if node[2]["on"]]
    renderer = env.renderer if env is not None else None
    if renderer != classids.SCANLINE_RENDERER:
        reason = NOT_BUILT + (IN_DARK % DARK[renderer] if renderer in DARK else
                              IN_ANOTHER % (env is not None and env.renderer_name or "not known"))
        return None, [(node, reason) for node, _name, _values in lit]
    if not lit:
        return None, []
    node, name, values = lit[0]
    issues = []
    radiance = lights._nonnegative("multiplier", values["multiplier"], issues) * \
        lights.DOME_RADIANCE[lights.UNITS_DEFAULT]
    if not radiance <= lights.MAX_POWER:
        issues.append(lights.OUT_OF_RANGE)
        radiance = 0.0
    if values["mode"] == lights.SKY_ENVIRONMENT:
        back = environment.environment_source(env, swatches)
        if env.sky is not None:
            radiance *= env.sky.multiplier
            if not radiance <= lights.MAX_POWER:
                issues.append(lights.OUT_OF_RANGE)
                radiance = 0.0
        sky = SkylightSource(node, name, back.color, radiance, back.texmap, from_scene=True)
        sky.sky = back.sky
    else:
        if values["mode"] != lights.SKY_COLOR:
            issues.append(MODE % values["mode"])
        texmap, cover = _own_map(scene, values, issues)
        sky = SkylightSource(node, name, swatches.color(values["color"]), radiance, texmap, cover)
    if not radiance:
        sky.texmap = None
    return sky, [(node, x) for x in issues] + [(other, SECOND % (name or "object %d" % node)) for other, *_ in lit[1:]]


def _own_map(scene, values, issues):
    """(object index, the part of the light it gives) of the Skylight's sky color map; (None, 1.0) without one, switched
    off, at 0 %, or not converted (an issue)."""
    i, cover = values["map"], min(values["map_amount"] / 100.0, 1.0)
    if i is None or not values["map_on"] or not cover > 0:
        return None, 1.0
    issue = environment._map_issue(scene, i, environment._class_of(scene, i)[1])
    if issue:
        issues.append(issue.replace(environment.THE_MAP, "its sky color map", 1))
        return None, 1.0
    return i, cover
