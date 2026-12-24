# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The scene's environment, and which source gives Blender's World to each kind of ray.

    env, issues = read(scene)           # Environment of a reader Scene's RenderEnvironment, None without a readable one
    wd, more = world(dome, env, swatches)   # WorldDescription, None when nothing gives a World
    wd.camera, wd.diffuse, wd.glossy, wd.transmission   # a convert.lights WorldSource each, or None
    wd.sources(), wd.rays(source)       # each source once, the main one first; the kinds of ray it feeds

RenderEnvironment (docs/FORMAT.md, "Environment"): reference 0 the current renderer, 5 the environment map, 6 to 9 the
controllers of the ambient color, the background color, the light tint and the light level; chunk 0x0120 is Use Map. A
map counts only with Use Map on.

Each kind of ray takes the first source that applies: a V-Ray dome light, then the background color (measured in V-Ray
5.2, maxdrop-zuw.4.4: docs/FORMAT.md, "Environment, measured").

- A dome feeds the rays its switches name. Over a background that is not black those it leaves go to the background: an
  invisible dome's camera and transmission rays, the diffuse ones of a dome that does not affect diffuse, the glossy
  ones of a dome that affects neither specular nor reflections. Over a black one the dome is the World alone, and glass
  shows it also when it is invisible (V-Ray shows the black there).
- The background feeds every ray, but no diffuse one under the Scanline Renderer, which lights nothing with it (a mirror
  and glass show it). A renderer no fixture shows is taken as the Scanline Renderer, with an issue.
- A black background is no source: a scene without another one gets no World.
- A map in use is not converted yet: an issue naming its class, and the background color stands in for it.

The background's radiance: V-Ray's white background is a dome of multiplier 1 in the default units (DOME_RADIANCE);
Corona 12 renders it as 1 W/m2/sr (maxdrop-zuw.4.6), the unit of its lights. Its color goes through the scene's swatch
rule and, with the gamma off, is shown as a dome's color is (WorldSource.shown). The ambient color, the light tint and
the light level are not imported: an issue each when not 3ds Max's defaults. No bpy.
"""
import collections

from ..reader import classids, controllers
from ..reader.chunks import ChunkError
from . import lights, texmaps

RENDERER_SLOT, MAP_SLOT, AMBIENT_SLOT, BACKGROUND_SLOT, TINT_SLOT, LEVEL_SLOT = 0, 5, 6, 7, 8, 9
USE_MAP = 0x0120
BLACK, WHITE = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)
TOLERANCE = 1e-6  # a tint or level this close to 3ds Max's default is the default
NAME = "Environment"  # the World's name when the background color is its main source
CAMERA, DIFFUSE, GLOSSY, TRANSMISSION = RAYS = ("camera", "diffuse", "glossy", "transmission")
CORONA_RADIANCE = 1.0  # W/m2/sr of a white background in Corona 12, as its lights: its pixel at Light Strength 1
_LIT_BY_IT = (classids.VRAY_RENDERER, texmaps.CORONA_RENDERER)  # the renderers whose environment lights surfaces

UNREAD = "the environment cannot be read: %s"
MAP = "the environment map is a %s: not imported yet (environment -> World is later work)"
KIND = "the %s is held by a controller of another kind: 3ds Max's default is used"
SWITCH = "Use Map cannot be read (%s): it counts as off"
ANIMATED = "the %s is animated: its value at frame 0 is used"
RENDERER = ("the current renderer is %s: whether its environment lights the scene is not known, the background "
            "color is not seen by diffuse rays")
AMBIENT = ("the ambient color is not black: not imported (V-Ray does not use it, the Scanline Renderer adds it to "
           "every surface)")
TINT = "the global light tint is not white: not imported, the lights keep their own colors"
LEVEL = "the global light level is %g, not 1: not imported, the lights keep their own strength"
DROPPED = "%s is not imported: %s is the World"
NO_RAY = "%s feeds no ray (invisible, it affects nothing): %s is the World"


class Environment(collections.namedtuple("Environment", "renderer renderer_name map map_name use_map background "
                                                        "ambient tint level")):
    """The RenderEnvironment object: renderer the current renderer's ClassID (None without one) and renderer_name its
    class's name; map the environment map's object index (None: an empty slot) and map_name its class's name; use_map
    the Use Map switch; background, ambient and tint colors as stored (0 to 1), level the light level, at frame 0."""
    __slots__ = ()


class WorldDescription:
    """What the World is for each kind of ray: camera, diffuse, glossy and transmission a convert.lights WorldSource
    each, None where those rays see nothing. main: the source the World is named after."""
    __slots__ = ("main",) + RAYS

    def __init__(self, main, camera=None, diffuse=None, glossy=None, transmission=None):
        self.main = main
        self.camera, self.diffuse, self.glossy, self.transmission = camera, diffuse, glossy, transmission

    def sources(self):
        """Each source once, main first."""
        found = [self.main]
        for ray in RAYS:
            source = getattr(self, ray)
            if source is not None and source not in found:
                found.append(source)
        return found

    def rays(self, source):
        """The kinds of ray source feeds, in the order of RAYS."""
        return [ray for ray in RAYS if getattr(self, ray) is source]

    def __repr__(self):
        return "WorldDescription(%s)" % ", ".join("%s: %r" % (ray, getattr(self, ray)) for ray in RAYS)


def read(scene):
    """(Environment of a reader.scene.Scene, issues); (None, issues) without a RenderEnvironment object that can be
    read."""
    holders = {e.index for e in scene.classes
               if e.superclass == classids.SC_RENDER_ENVIRONMENT and e.class_id == classids.RENDER_ENVIRONMENT}
    issues = []
    for i in range(len(scene) if holders else 0):
        if scene.class_index(i) not in holders:
            continue
        try:
            refs, chunk = scene.refs(i), scene.chunk(i)
            switch = chunk.first(USE_MAP) if chunk.container else None
        except ChunkError as exc:
            issues.append(UNREAD % exc)
            continue
        try:
            use_map = switch is not None and switch.unpack("<I")[0] != 0
        except ChunkError as exc:
            use_map = False
            issues.append(SWITCH % exc)
        renderer, renderer_name = _class_of(scene, refs.get(RENDERER_SLOT))
        texmap = refs.get(MAP_SLOT)
        background, ambient, tint, level = (
            _value(scene, refs.get(slot), what, default, issues) for slot, what, default in (
                (BACKGROUND_SLOT, "background color", BLACK), (AMBIENT_SLOT, "ambient color", BLACK),
                (TINT_SLOT, "global light tint", WHITE), (LEVEL_SLOT, "global light level", 1.0)))
        return Environment(renderer, renderer_name, texmap, _class_of(scene, texmap)[1], use_map, background, ambient,
                           tint, level), issues
    return None, issues


def _class_of(scene, i):
    """(ClassID, class name) of object i; (None, "") for None or an object without a class."""
    entry = scene.entry(i) if i is not None else None
    return (entry.class_id, entry.name) if entry is not None else (None, "")


def _value(scene, i, what, default, issues):
    """The value of controller i at frame 0, default without one or where it cannot be read or is of another kind (a
    number for a color); what it meets, and that it is animated, in issues."""
    if i is None:
        return default
    value, met = controllers.parameter_value(scene, i)
    issues.extend("the %s: %s" % (what, issue.reason) for issue in met)
    if value is None:
        return default
    if isinstance(value, tuple) != isinstance(default, tuple):
        issues.append(KIND % what)
        return default
    if _keys(scene, i) > 1:
        issues.append(ANIMATED % what)
    return value


def _keys(scene, i):
    """How many keys the keyframe controller i holds (parameter_value read it already); 0 for another class."""
    entry, chunk = scene.entry(i), scene.chunk(i)
    known = controllers._KEYFRAMED.get((entry.superclass, entry.class_id))
    if known is None:
        return 0
    _value_id, _count, key_id, size = known
    held = [h.first(key_id) for h in (chunk, chunk.first(controllers._WRAP)) if h is not None and h.container]
    return max((keys.payload_size // size for keys in held if keys is not None), default=0)


def background(env, swatches):
    """The WorldSource of env's background color, None when it is black."""
    color = swatches.color(env.background)
    if not any(color):
        return None
    source = lights.WorldSource(None, NAME, color, CORONA_RADIANCE if env.renderer == texmaps.CORONA_RENDERER else
                                lights.DOME_RADIANCE[lights.UNITS_DEFAULT], diffuse=env.renderer in _LIT_BY_IT)
    source.shown = not swatches.linear
    return source


def world(dome, env, swatches):
    """(WorldDescription, issues) of the scene's dome light (a convert.lights DomeDescription, or None) and its
    Environment (or None) under its colors.Swatches; (None, issues) when neither gives a World."""
    issues = []
    back = None
    if env is not None:
        issues = _left_out(env)
        back = background(env, swatches)
    if back is None:
        if dome is None:
            return None, issues
        return WorldDescription(dome, *(dome if on else None for on in (dome.camera, dome.diffuse, dome.glossy)),
                                dome), issues
    lit = back if back.diffuse else None
    if dome is None:
        wd = WorldDescription(back, back, lit, back, back)
    else:
        seen = dome if dome.camera else back
        wd = WorldDescription(dome, seen, dome if dome.diffuse else lit, dome if dome.glossy else back, seen)
        if not wd.rays(dome):
            wd.main = back
            issues.append(NO_RAY % (dome.label, back.label))
    if not wd.rays(back):
        issues.append(DROPPED % (back.label, dome.label))
    elif env.renderer not in _LIT_BY_IT + (classids.SCANLINE_RENDERER,):
        issues.append(RENDERER % (env.renderer_name or "not known"))
    return wd, issues


def _left_out(env):
    """The issues of what env holds that the World does not take."""
    issues = []
    if env.use_map and env.map is not None:
        issues.append(MAP % (env.map_name or "map of an unknown class"))
    if any(env.ambient):
        issues.append(AMBIENT)
    if any(abs(c - 1.0) > TOLERANCE for c in env.tint):
        issues.append(TINT)
    if abs(env.level - 1.0) > TOLERANCE:
        issues.append(LEVEL % env.level)
    return issues
