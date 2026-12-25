# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The scene's environment, and which source gives Blender's World to each kind of ray.

    env, issues = read(scene)           # Environment of a reader Scene's RenderEnvironment, None without a readable one
    wd, more = world(dome, env, swatches, sky)   # WorldDescription, None when nothing gives a World
    wd.camera, wd.diffuse, wd.glossy, wd.transmission   # a convert.lights WorldSource each, or None
    wd.sources(), wd.rays(source)       # each source once, the main one first; the kinds of ray it feeds

RenderEnvironment (docs/FORMAT.md, "Environment"): reference 0 the current renderer, 5 the environment map, 6 to 9 the
controllers of the ambient color, the background color, the light tint and the light level; chunk 0x0120 is Use Map. A
map counts only with Use Map on. With V-Ray current, block 7 of the renderer (its reference 9) holds V-Ray's overrides.
With Corona current, block 0 of the renderer (its one reference) says which environment is in use (bg.source) and holds
Corona's own and three overrides: read() gives the environment in use, whichever it is.

Each kind of ray takes the first source that applies: a V-Ray dome light, then the renderer's override for it, then, for
diffuse rays alone, a Skylight (sky, from convert.skylight; a black one is an issue), then the environment, its map or
else its background color (measured, maxdrop-zuw.4.4: docs/FORMAT.md, "Environment, measured").

- A dome feeds the rays its switches name. Those it leaves go to the environment: an invisible dome's camera and
  transmission rays, the diffuse ones of a dome that does not affect diffuse, the glossy ones of a dome that affects
  neither specular nor reflections. Over a black background without a map the dome is the World alone, and glass shows
  it also when it is invisible (V-Ray shows the black there).
- An override that is on replaces the environment, a black one too: GI for diffuse rays, reflection / refraction for
  glossy and transmission rays, refraction for transmission rays while reflection / refraction is on. The camera sees
  none. Its strength is its color times its multiplier, or its map alone. An override that a dome hides, a refraction
  override alone and the secondary matte override (no effect found in V-Ray) are an issue each.
- Corona 12's environment (measured, maxdrop-zuw.4.3 and .4.6: docs/FORMAT.md, "Corona lights, measured"): source 0,
  and 3, is 3ds Max's; 1 is Corona's own, its color, or its map when it has one that is switched on; 2, LightMix's
  multiple maps, and a value that is not known are an issue and no source, and 3ds Max's color and map do not count.
  Its overrides replace the environment, 3ds Max's too, each for its own rays alone: direct for the camera, reflections
  for glossy rays, refractions for transmission rays, with LightMix each once per map of its list (maxdrop-zuw.4.30).
  None lights a diffuse surface.
- The environment feeds every ray, but no diffuse one under the Scanline Renderer, which lights nothing with it (a
  mirror and glass show it). A renderer no fixture shows is taken as the Scanline Renderer, with an issue.
- The map in use is the source when it is a Bitmap or a VRayBitmap in spherical environment mapping, whatever the
  background color: its image is converted as a dome's texture (convert.lights.dome_texture, by the pipeline). Another
  class or mapping is an issue, and the background color stands in for it. So it does for an image that is not there,
  which only the conversion or the build finds out: WorldDescription.without(). An override's map alike: its color
  times its multiplier stands in.
- A VRaySky in use, and with Corona current a CoronaSky, is the environment too, over any background (sky:
  convert.vraysky and convert.coronasky, which find the sun it follows, or say why the background color stands in for
  it). Its radiance is a white background's times its intensity multiplier. The camera sees it as light also with the
  gamma off, as the sun beside it is. What the World makes otherwise is in sky.issues, the report's only once it is
  built.
- A black background is no source: a scene without another one, or with black overrides alone, gets no World.

The radiance: V-Ray's white background, and a map at its own values, is a dome of multiplier 1 in the default units
(DOME_RADIANCE); Corona 12 renders the background as 1 W/m2/sr (maxdrop-zuw.4.6), the unit of its lights, a map
in 3ds Max's slot at its own values too (maxdrop-zuw.4.26). The color goes through the scene's swatch rule and, with the
gamma off, is shown as a dome's color is (WorldSource.shown). The ambient color, the light tint and the light level are
not imported: an issue each when not 3ds Max's defaults. No bpy.
"""
import collections

from ..reader import classids, controllers, pblock
from ..reader import materials as reader_materials
from ..reader.chunks import ChunkError
from . import lights, materials, params

RENDERER_SLOT, MAP_SLOT, AMBIENT_SLOT, BACKGROUND_SLOT, TINT_SLOT, LEVEL_SLOT = 0, 5, 6, 7, 8, 9
USE_MAP = 0x0120
BLACK, WHITE = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)
TOLERANCE = 1e-6  # a tint or level this close to 3ds Max's default is the default
NAME = "Environment"  # the World's name when the environment is its main source
CAMERA, DIFFUSE, GLOSSY, TRANSMISSION = RAYS = ("camera", "diffuse", "glossy", "transmission")
CORONA_RADIANCE = 1.0  # W/m2/sr of a white environment in Corona 12, as its lights: its pixel at Light Strength 1
_IMAGES = ((classids.SC_TEXMAP, classids.BITMAP_TEX), (classids.SC_TEXMAP, classids.VRAY_BITMAP))
# The V-Ray renderer's (reference, id) of the block of its global switches and of its displacement, and their ids
SWITCHES, DISPLACEMENT = (16, 14), (18, 16)
DISPLACES, DISPLACE_OVERRIDE, DISPLACE_AMOUNT, DISPLACE_RELATIVE = 153, 192, 233, 234
OVERRIDES_SLOT, OVERRIDES_BLOCK = 9, 7  # the V-Ray renderer's reference, the id of the block there
# override -> (its five ids: on, color, multiplier, map, map on; its name; a new renderer's color)
_OVERRIDES = {"gi": (range(60, 65), "V-Ray's GI override", (0.8, 0.9, 1.0)),
              "reflection": (range(143, 148), "V-Ray's reflection / refraction override", BLACK),
              "refraction": (range(249, 254), "V-Ray's refraction override", BLACK),
              "matte": (range(340, 345), "V-Ray's secondary matte override", BLACK)}
_OVERRIDE_TYPES = (4, 2, 0, pblock.TEXMAP, 4)  # of the five: bool, color, float, texture map, bool
CORONA_SLOT, CORONA_BLOCK = 0, 0  # the Corona renderer's reference, the id of the block there
CORONA_SOURCE, SOURCE_TYPE = 1057, 1  # bg.source, an int
FROM_MAX, FROM_CORONA, FROM_LIGHTMIX = (0, 3), 1, 2  # its values
CORONA_MAPS, MAX_MAPS = 1111, 100  # bg.mapCount, an int: how many maps LightMix's list has; the most that is believed
# as _OVERRIDES, None for what Corona does not have: a multiplier, and a switch for its own environment
_CORONA_OWN = ((None, 192, None, 1001, 1013), "Corona's environment", BLACK)
_CORONA_OVERRIDES = {"direct": ((151, 190, None, 1002, 1014), "Corona's direct visibility override", BLACK),
                     "reflection": ((153, 191, None, 1003, 1015), "Corona's reflections override", BLACK),
                     "refraction": ((172, 189, None, 1012, 1016), "Corona's refractions override", BLACK)}
_LIT_BY_IT = (classids.VRAY_RENDERER, classids.CORONA_RENDERER)  # the renderers whose environment lights surfaces

UNREAD = "the environment cannot be read: %s"
THE_MAP = "the environment map"  # how a map's lines begin (an override's name theirs: _setting)
OWN_COLOR, OWN_MAP = "Corona's environment color", "Corona's environment map"
MAP = THE_MAP + " is a %s: not imported yet (environment -> World is later work)"
MAP_MAPPING = THE_MAP + " is a %s that is not in spherical environment mapping (%s): not imported"
MAP_UNREAD = THE_MAP + " cannot be read (%s): not imported"
KIND = "the %s is held by a controller of another kind: 3ds Max's default is used"
SWITCH = "Use Map cannot be read (%s): it counts as off"
ANIMATED = "the %s is animated: its value at frame 0 is used"
RENDERER = ("the current renderer is %s: whether its environment lights the scene is not known, %s is not seen "
            "by diffuse rays")
AMBIENT = ("the ambient color is not black: not imported (V-Ray does not use it, the Scanline Renderer adds it to "
           "every surface)")
TINT = "the global light tint is not white: not imported, the lights keep their own colors"
LEVEL = "the global light level is %g, not 1: not imported, the lights keep their own strength"
DISPLACING_UNREAD = "V-Ray's displacement settings cannot be read (%s): taken as in a new scene"
DISPLACING_ANIMATED = "V-Ray's displacement setting %d is animated: %s"
OVERRIDES_UNREAD = "V-Ray's environment overrides cannot be read (%s): not imported"
OVERRIDE_UNREAD = "%s cannot be read (%s): not imported"
OVERRIDE_NEGATIVE = "the multiplier of %s is %g, negative: 0 is used"
REFRACTION_ALONE = ("V-Ray's refraction override is not imported: V-Ray uses it only with the reflection / refraction "
                    "override, which is off or cannot be read")
MATTE = "V-Ray's secondary matte override is not imported: it showed no effect in V-Ray 5.2"
CORONA_UNREAD = "Corona's environment settings cannot be read (%s): 3ds Max's environment is used"
CORONA_ELSEWHERE = "this Corona holds them elsewhere"
NO_CONTROLLER = "a controller is missing"
LIGHTMIX = "Corona's environment is LightMix's multiple maps: not imported (its overrides are)"
LIGHTMIX_EMPTY = "Corona's environment is LightMix's multiple maps and lists none: no light, and no override shows"
MAPS_UNREAD = "the number of LightMix's environment maps cannot be read: its overrides are as bright as with one"
SOURCE = "Corona's environment source %d is not imported: it is not known"
WITH_SOURCE = "%s is not imported: the environment it overrides is not"
DROPPED = "%s is not imported: %s is the World"
NO_RAY = "%s feeds no ray (invisible, it affects nothing): %s is the World"
DARK = "%s gives no light: it is black"


class Override(collections.namedtuple("Override", "label color multiplier map scale", defaults=(1.0,))):
    """One of V-Ray's or Corona's overrides that is on: label its name; color as stored (0 to 1); map the object index
    of the map that takes the place of color and multiplier, None without one, switched off or not converted; scale
    multiplies either."""
    __slots__ = ()


class Overrides(collections.namedtuple("Overrides", "gi reflection refraction direct", defaults=(None,) * 4)):
    """The renderer's overrides in use (Override, or an OverrideSource each), None for one that is not: gi is V-Ray's,
    direct Corona's."""
    __slots__ = ()


class Environment(collections.namedtuple("Environment", "renderer renderer_name map map_name map_issue use_map "
                                                        "background ambient tint level overrides sky own "
                                                        "renderer_index index",
                                         defaults=(Overrides(), None, False, None, None))):
    """The RenderEnvironment object: renderer the current renderer's ClassID (None without one) and renderer_name its
    class's name; map the environment map's object index (None: an empty slot), map_name its class's name and map_issue
    why it is not converted ("" for one that is, or is not in use); use_map the Use Map switch; background, ambient and
    tint colors as stored (0 to 1), level the light level, at frame 0; overrides V-Ray's or Corona's, with that renderer
    current; sky the convert.vraysky SkyDescription of a VRaySky or CoronaSky in use, which read() leaves None; own:
    background, map and use_map are Corona's own environment's; renderer_index: the renderer's object index, index the
    RenderEnvironment's own."""
    __slots__ = ()

    @property
    def unit(self):
        """The radiance of a white one: V-Ray's and the Scanline Renderer's, or Corona's."""
        return CORONA_RADIANCE if self.renderer == classids.CORONA_RENDERER else \
            lights.DOME_RADIANCE[lights.UNITS_DEFAULT]


class OwnSource(lights.WorldSource):
    """Corona's own environment as a source of the World."""
    __slots__ = ()

    @property
    def label(self):
        return self.sky.label if self.sky is not None else OWN_MAP if self.texmap is not None else OWN_COLOR

    @property
    def instead(self):
        return OWN_COLOR + (" is used" if any(self.color) else " is black, it gives no World")


class OverrideSource(lights.WorldSource):
    """An Override as a source of the World, unit the radiance of a white one of multiplier 1. plain: the radiance of
    its color times its multiplier, which counts without its map."""
    __slots__ = ("plain",)

    def __init__(self, override, swatches, unit):
        self.plain = unit * override.multiplier
        super().__init__(None, override.label, swatches.color(override.color),
                         self.plain if override.map is None else unit, texmap=override.map)
        self.shown = not swatches.linear

    @property
    def label(self):
        return self.name

    @property
    def instead(self):
        return "the color of %s is used" % self.name if self.plain and any(self.color) else "%s is black" % self.name


class WorldDescription:
    """What the World is for each kind of ray: camera, diffuse, glossy and transmission a convert.lights WorldSource
    each, None where those rays see nothing. main: the source the World is named after. issues: what world() gave with
    it; parts: what _world() made it of."""
    __slots__ = ("main", "issues", "parts") + RAYS

    def __init__(self, main, camera=None, diffuse=None, glossy=None, transmission=None):
        self.main, self.issues, self.parts = main, [], None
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

    def without(self, source):
        """(WorldDescription or None, issues): what the World is when the image of source's map is not there. The map is
        taken from source, which is not a dome's; every source stays the same object."""
        source.texmap = source.texture = None
        if isinstance(source, OverrideSource):
            source.radiance = source.plain
        return _world(*self.parts)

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
        map_name = _class_of(scene, texmap)[1]
        map_issue = _map_issue(scene, texmap, map_name) if use_map and texmap is not None else ""
        background, ambient, tint, level = (
            _value(scene, refs.get(slot), what, default, issues) for slot, what, default in (
                (BACKGROUND_SLOT, "background color", BLACK), (AMBIENT_SLOT, "ambient color", BLACK),
                (TINT_SLOT, "global light tint", WHITE), (LEVEL_SLOT, "global light level", 1.0)))
        overrides = Overrides()
        if renderer == classids.VRAY_RENDERER:
            overrides = _overrides(scene, refs[RENDERER_SLOT], issues)
        env = Environment(renderer, renderer_name, texmap, map_name, map_issue, use_map, background, ambient, tint,
                          level, overrides, renderer_index=refs.get(RENDERER_SLOT), index=i)
        return (_corona(scene, refs[RENDERER_SLOT], env, issues) if renderer == classids.CORONA_RENDERER else env), \
            issues
    return None, issues


def displacing(scene):
    """The materials.Displacing of a reader.scene.Scene: its current renderer and, of V-Ray's, the settings a material's
    displacement depends on; one that is not stored or cannot be read as in a new scene, a note where it is damaged."""
    env, _issues = read(scene)
    if env is None or env.renderer != classids.VRAY_RENDERER:
        return materials.Displacing(env.renderer if env is not None else None)
    found, notes = {}, []

    def heard(pid, _controller, _read, issues):
        notes.extend(DISPLACING_ANIMATED % (pid, x) for x in issues)

    for (slot, block_id), ids in ((SWITCHES, {"on": DISPLACES}), (DISPLACEMENT, {
            "override": DISPLACE_OVERRIDE, "amount": DISPLACE_AMOUNT, "relative": DISPLACE_RELATIVE})):
        try:
            block = _renderer_block(scene, env.renderer_index, slot, block_id)
        except ChunkError as exc:
            notes.append(DISPLACING_UNREAD % exc)
            continue
        for key, pid in ids.items() if block is not None else ():
            stored = block.param(pid)
            if stored is None:
                continue
            if stored.error:
                notes.append(DISPLACING_UNREAD % stored.error)
                continue
            v = params.frame_zero(scene, block, pid, block.get(pid), heard)
            if params.finite(v):
                found[key] = float(v) if key == "amount" else bool(v)
            elif v is not None:
                notes.append(DISPLACING_UNREAD % ("parameter %d is not a number" % pid))
    return materials.Displacing(env.renderer, notes=tuple(notes), **found)


def _class_of(scene, i):
    """(ClassID, class name) of object i; (None, "") for None or an object without a class."""
    entry = scene.entry(i) if i is not None else None
    return (entry.class_id, entry.name) if entry is not None else (None, "")


def _overrides(scene, renderer, issues):
    """The Overrides in use of the V-Ray renderer at object index renderer, what they meet in issues. One whose ids a
    block lacks, or holds at other types (another V-Ray), is off."""
    try:
        block = _renderer_block(scene, renderer, OVERRIDES_SLOT, OVERRIDES_BLOCK)
    except ChunkError as exc:
        issues.append(OVERRIDES_UNREAD % exc)
        return Overrides()
    if block is None:
        return Overrides()
    gi, reflection = (_override(scene, block, _OVERRIDES[key], issues) for key in ("gi", "reflection"))
    met = []
    refraction = _override(scene, block, _OVERRIDES["refraction"], met)
    if refraction is not None and reflection is None:
        refraction, met = None, [REFRACTION_ALONE]
    issues.extend(met)
    if _override(scene, block, _OVERRIDES["matte"], []) is not None:
        issues.append(MATTE)
    return Overrides(gi, reflection, refraction)


def _renderer_block(scene, renderer, slot, block_id):
    """The ParamBlock2 of that id at reference slot of the renderer at object index renderer, or of the exposure control
    there (convert.exposure), None without it."""
    refs = scene.refs(renderer)
    i = refs.get(slot)
    if i is None or not scene.is_a(i, classids.SC_PARAMETER_BLOCK2, classids.PARAM_BLOCK2):
        return None
    entry = scene.entry(renderer)
    block = pblock.ParamBlock2.from_chunk(scene.chunk(i), scene.refs(i), refs, len(scene),
                                          (entry.superclass, entry.class_id))
    return block if block.block_id == block_id else None


def _corona(scene, renderer, env, issues):
    """env as the Corona renderer at object index renderer uses it: with its overrides, and with Corona's own color and
    map in place of 3ds Max's, or none, as bg.source says; what it meets in issues."""
    why = CORONA_ELSEWHERE
    try:
        block = _renderer_block(scene, renderer, CORONA_SLOT, CORONA_BLOCK)
    except ChunkError as exc:
        block, why = None, exc
    held = block.param(CORONA_SOURCE) if block is not None else None
    if held is not None and held.type == SOURCE_TYPE and held.values and held.values[0] == pblock.Animated(None):
        held, why = None, NO_CONTROLLER
    if held is None or held.error or held.type != SOURCE_TYPE:
        issues.append(CORONA_UNREAD % (held.error if held is not None and held.error else why))
        return env
    source = held.values[0]
    if isinstance(source, pblock.Animated):
        source = int(_value(scene, source.index, "source of Corona's environment", 0.0, issues))
    met, unread, found = [], [], {}
    for key, spec in _CORONA_OVERRIDES.items():
        lines = []
        found[key] = _override(scene, block, spec, lines)
        met.extend(lines)
        if found[key] is None:
            unread.extend(lines)
    overrides = Overrides(**found)
    if source in FROM_MAX:
        issues.extend(met)
        return env._replace(overrides=overrides)
    none = env._replace(background=BLACK, map=None, map_name="", map_issue="", use_map=False)
    if source == FROM_LIGHTMIX:  # each of its maps adds the overrides once more (measured with 0 to 3)
        maps = block.param(CORONA_MAPS)
        count = maps.values[0] if maps is not None and maps.values else None
        if count == 0:
            issues.append(LIGHTMIX_EMPTY)
            return none
        issues.append(LIGHTMIX)
        if not isinstance(count, int) or not 0 < count <= MAX_MAPS:
            issues.append(MAPS_UNREAD)
            count = 1
        issues.extend(met)
        return none._replace(overrides=Overrides(*(x and x._replace(scale=float(count)) for x in overrides)))
    if source != FROM_CORONA:
        issues.append(SOURCE % source)
        issues.extend([WITH_SOURCE % x.label for x in overrides if x is not None] + unread)
        return none
    before = len(issues)
    own = _setting(scene, block, _CORONA_OWN, issues)
    if own is None and len(issues) == before:
        issues.append(OVERRIDE_UNREAD % (_CORONA_OWN[1], CORONA_ELSEWHERE))
    issues.extend(met)
    env = none._replace(overrides=overrides, own=True)
    if own is None:
        return env
    color, _multiplier, texmap, issue = own
    return env._replace(background=color, map=texmap, map_name=_class_of(scene, texmap)[1], use_map=texmap is not None,
                        map_issue=issue.replace("the map of " + _CORONA_OWN[1], OWN_MAP, 1))


def _override(scene, block, spec, issues):
    """The Override of spec (of _OVERRIDES or _CORONA_OVERRIDES) in the renderer's block, None when it is off or cannot
    be read."""
    found = _setting(scene, block, spec, issues)
    if found is None:
        return None
    color, multiplier, texmap, issue = found
    if issue:
        issues.append(issue)
        texmap = None
    if texmap is None and multiplier < 0:
        issues.append(OVERRIDE_NEGATIVE % (spec[1], multiplier))
    return Override(spec[1], color, max(0.0, multiplier), texmap)


def _setting(scene, block, spec, issues):
    """(color, multiplier, map's object index or None, why that is not converted or "") of spec (ids, name, default
    color) in the renderer's block, a map switched off None; None when it is off, or cannot be read (an issue; none when
    the block lacks its ids or has them at other types)."""
    ids, label, default = spec
    held = [None if pid is None else block.param(pid) for pid in ids]
    if any(pid is not None and (p is None or not p.error and p.type != kind)
           for pid, p, kind in zip(ids, held, _OVERRIDE_TYPES)):
        return None

    def damage(some):
        return next((p.error or NO_CONTROLLER for p in some if p is not None and
                     (p.error or isinstance(p.values[0], pblock.Animated) and p.values[0].index is None)), None)

    def value(k, what, default):
        if held[k] is None:
            return default
        v = held[k].values[0]
        return v if not isinstance(v, pblock.Animated) else _value(scene, v.index, "%s of %s" % (what, label), default,
                                                                   issues)

    why = damage(held[:1])
    if why is None:
        if held[0] is not None and not value(0, "switch", 0.0):
            return None
        why = damage(held)
    if why is None:
        color, multiplier = value(1, "color", default), value(2, "multiplier", 1.0)
        if not all(params.finite(x) for x in (multiplier, *color)):
            why = "a value that is not a number"
    if why is not None:
        issues.append(OVERRIDE_UNREAD % (label, why))
        return None
    texmap, issue = None, ""
    if value(4, "map switch", 1.0):
        texmap = held[3].values[0].index
        if texmap is not None:
            issue = _map_issue(scene, texmap, _class_of(scene, texmap)[1])
        else:  # an empty slot, or a reference the block lost: its own, or all after a damaged entry before it
            stored = block.ids()
            before = {str(pid) for pid in stored[:stored.index(ids[3])]}
            lost = next((x for x in block.issues if x.startswith("parameter %d: " % ids[3]) or
                         x.startswith("block references") and x.split()[-2] in before), None)
            issue = MAP_UNREAD % lost if lost else ""
    return color, multiplier, texmap, issue.replace(THE_MAP, "the map of " + label, 1)


def _map_issue(scene, i, name):
    """Why the map at object index i, of the class name, is not converted; "" for a Bitmap or VRayBitmap in spherical
    environment mapping."""
    entry = scene.entry(i)
    if entry is None or (entry.superclass, entry.class_id) not in _IMAGES:
        return MAP % (name or "map of an unknown class")
    try:
        mapping = lights.projection(params.at_frame_zero(reader_materials.MaterialGraph(scene)).get(i), scene)
    except ChunkError as exc:
        return MAP_UNREAD % exc
    return "" if mapping is None else MAP_MAPPING % (name, mapping)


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


def environment_source(env, swatches):
    """The WorldSource of env: its map when that is converted (texmap, or sky), else its background color, a black one
    too."""
    lit, make = env.renderer in _LIT_BY_IT, OwnSource if env.own else lights.WorldSource
    if env.sky is not None:
        source = make(None, NAME, WHITE, env.unit * env.sky.multiplier, diffuse=lit)
        source.sky = env.sky
        return source
    texmap = env.map if env.use_map and not env.map_issue else None
    source = make(None, NAME, swatches.color(env.background), env.unit, texmap=texmap, diffuse=lit)
    source.shown = not swatches.linear
    return source


def world(dome, env, swatches, sky=None):
    """(WorldDescription, issues) of the scene's dome light (a convert.lights DomeDescription, or None) and its
    Environment (or None) under its colors.Swatches, and of its Skylight (a convert.skylight SkylightSource, or None);
    (None, issues) when none gives a World."""
    if env is None:
        return _world(dome, None, None, Overrides(), sky)
    return _world(dome, env, environment_source(env, swatches),
                  Overrides(*(x and OverrideSource(x, swatches, env.unit * x.scale) for x in env.overrides)), sky)


def _dark(source):
    return source.texmap is None and not (source.radiance and any(source.color))


def _world(dome, env, back, overrides, sky):
    """world() of its sources: back the environment's (None without env), overrides the OverrideSource of each."""
    issues = _left_out(env) if env is not None else []
    parts = dome, env, back, overrides, sky
    if sky is not None and _dark(sky):
        issues.append(DARK % sky.label)
        sky = None
    used = [s for s in (*overrides, sky) if s is not None]
    if back is not None and _dark(back):
        back = None
    if dome is None and back is None and all(map(_dark, used)):
        return None, issues
    lead = back or next((s for s in used if not _dark(s)), used[0] if used else None)  # the main one without a dome
    gi, reflection, refraction, direct = overrides
    camera = direct or back
    diffuse = gi or sky or (back if back is not None and back.diffuse else None)
    glossy = reflection or back
    transmission = refraction or (back if env is not None and env.renderer == classids.CORONA_RENDERER else glossy)
    if dome is None:
        wd = WorldDescription(lead, camera, diffuse, glossy, transmission)
    else:
        wd = WorldDescription(dome, dome if dome.camera else camera, dome if dome.diffuse else diffuse,
                              dome if dome.glossy else glossy, dome if dome.camera else transmission or dome)
        if not wd.rays(dome):
            wd.main = lead
            issues.append(NO_RAY % (dome.label, lead.label))
        issues.extend(DROPPED % (s.label, dome.label) for s in ([back] if back is not None else []) + used
                      if not wd.rays(s))
    if back is not None and wd.rays(back) and env.renderer not in _LIT_BY_IT + (classids.SCANLINE_RENDERER,):
        issues.append(RENDERER % (env.renderer_name or "not known", back.label))
    wd.issues, wd.parts = issues, parts
    return wd, issues


def _left_out(env):
    """The issues of what env holds that the World does not take."""
    issues = []
    if env.map_issue:
        issues.append(env.map_issue)
    if any(env.ambient):
        issues.append(AMBIENT)
    if any(abs(c - 1.0) > TOLERANCE for c in env.tint):
        issues.append(TINT)
    if abs(env.level - 1.0) > TOLERANCE:
        issues.append(LEVEL % env.level)
    return issues
