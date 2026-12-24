# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A VRaySky in the environment slot as the sky of the World.

    env, issues = read(scene, env, suns, names, t)   # env (convert.environment Environment) with its sky, a
                                                     # SkyDescription; suns: (object index, its base's, convert.lights
                                                     # read_params values) of each VRaySun node; names {node: name} of
                                                     # every node; t: the scene's reader.controllers.Transforms

Which sun it follows (V-Ray 5.2, measured in maxdrop-zuw.4.5: docs/FORMAT.md, "Daylight, measured"):

- "manual sun node" off, the default: the last VRaySun made that is on, or the last one made when none is on. The last
  made has the highest node handle. Everything comes from that sun but its filter color; the sky's own values do not
  count. Without a sun V-Ray draws a sky whose settings are not known: no sky here, the background color stands in for
  it.
- on: the direction of the node picked, the sky's own values. No node picked: a sun straight above.

build.world makes the sky with Blender's Sky Texture: Preetham et al. and Hosek et al. are Blender's too, the other
models its physical sky, which has no turbidity and no ground albedo. Its light on the ground is V-Ray's: FLOORS, for
a ground albedo of 0.2 (build.sky.matching). The sun's disc is left out: the VRaySun is a light of its own. Ozone,
water vapour and the size multiplier do not change V-Ray's sky. No bpy.

A SkyDescription's issues say what the World makes of the sky, so they are the report's once there is a World (the
pipeline adds them); read()'s are there with or without one.
"""
import math

from ..reader import classids, pblock
from ..reader.chunks import ChunkError
from . import environment, lights

PREETHAM, HOSEK_WILKIE, PHYSICAL = "PREETHAM", "HOSEK_WILKIE", "PHYSICAL"  # compat.sky_texture's requests
MODELS = {0: ("Preetham et al.", PREETHAM), 1: ("CIE Clear", PHYSICAL), 2: ("CIE Overcast", PHYSICAL),
          3: ("Hosek et al.", HOSEK_WILKIE), 4: ("PRG Clear Sky", PHYSICAL)}
CIE_CLEAR, CIE_OVERCAST, MODEL_PRG = 1, 2, 4
TURBIDITY, ALBEDO, BLEND, HORIZON = 2.5, 0.2, 0.5, 0.0  # a new VRaySky's, what FLOORS was rendered at
TOLERANCE = 1e-4
UP = (0.0, 0.0, 1.0)

# The pixel (the mean of red, green and blue) of a white floor under the sky alone, where a white environment gives 1:
# model -> {turbidity: ((the sun's height in degrees, pixel), ...)}
FLOORS = {
    0: {2.0: ((10, 12.69), (30, 16.12), (60, 16.28)),
        2.5: ((2, 7.71), (10, 10.117), (30, 15.166), (60, 18.113), (90, 22.293)),
        3.0: ((10, 9.493), (30, 16.0), (60, 21.02)),
        5.0: ((10, 9.332), (30, 20.63), (60, 32.24)),
        10.0: ((10, 10.64), (30, 30.82), (60, 56.43))},
    3: {2.0: ((10, 6.981), (30, 11.5), (60, 13.99)),
        2.5: ((2, 3.21), (10, 7.267), (30, 12.173), (60, 14.838), (90, 16.243)),
        3.0: ((10, 7.523), (30, 12.83), (60, 15.72)),
        5.0: ((10, 9.039), (30, 16.83), (60, 21.49)),
        10.0: ((10, 10.56), (30, 27.77), (60, 52.54))},
    MODEL_PRG: {TURBIDITY: ((-5, 0.06304), (-2, 0.19127), (0, 0.5821), (2, 1.3677), (5, 2.8007), (10, 4.957),
                            (20, 7.911), (30, 9.77), (45, 11.537), (60, 12.598), (90, 13.385))},
}
CIE_HEIGHT = 2  # the floor of a CIE sky is the same from here up, the lowest sun measured

# block 0 of a VRaySky: name -> (parameter, default); the names of the sun's values are read_params'
_PARAMS = {"manual": (2, 0), "turbidity": (1, TURBIDITY), "multiplier": (3, 1.0), "sky_model": (10, MODEL_PRG),
           "horizontal": (11, 25000.0), "filter": (12, (1.0, 1.0, 1.0)), "albedo": (13, (ALBEDO,) * 3),
           "blend": (14, BLEND), "horizon": (15, HORIZON)}
_SUN_NODE = 0
# block 0 of a VRaySun: what only a sky takes from it
_SUN_PARAMS = {"horizontal": (13, 25000.0), "albedo": (21, (ALBEDO,) * 3), "blend": (22, BLEND),
               "horizon": (23, HORIZON)}
_CALLED = {"manual": "manual sun node", "multiplier": "intensity multiplier", "sky_model": "sky model",
           "horizontal": "indirect horizontal illumination", "filter": "filter color", "albedo": "ground albedo",
           "blend": "blend angle", "horizon": "horizon offset"}  # in an issue, where it is not the name

THE_SKY = "the VRaySky"
NO_SUN = (THE_SKY + " has no VRaySun to follow: not imported (V-Ray draws one of a sun straight above, with settings "
          "that are not known)")
SEVERAL = THE_SKY + " follows one of the scene's %d VRaySuns: %s, the last one made%s, as in V-Ray"
NO_NODE = THE_SKY + "'s manual sun node is not set: its sun stands straight above, as in V-Ray"
NO_DIRECTION = "the node of " + THE_SKY + "'s sun has no usable direction (a scale of 0): its sun stands straight above"
MODEL = THE_SKY + "'s sky model %d is not known: PRG Clear Sky, V-Ray's default, is taken"
STANDS_IN = (THE_SKY + "'s sky model is %s, which Blender does not have: its physical sky is used, as bright on the "
             "ground as V-Ray's")
NOT_IMPORTED = THE_SKY + "'s %s is not imported"
ALBEDO_LEFT = "ground albedo %.3g (Blender's sky of its model has none: the light is that of 0.2)"
ALBEDO_GRAY = THE_SKY + "'s ground albedo is colored: its mean, %.3g, is used"


class SkyDescription:
    """The sky of a World: sun the direction toward its sun in the file's frame, height that direction's degrees above
    the horizon; model what compat.sky_texture is asked for, with turbidity and albedo (the ground's); multiplier the
    sky's intensity; floors {turbidity: ((height, pixel), ...)} its renderer's white floor at multiplier 1 (FLOORS), one
    pair when it is the same from that height up; issues what of it the World does not have; name what the report calls
    it (convert.coronasky has another). The build sets used, the name of Blender's model, and notes, its own issues."""
    __slots__ = ("sun", "height", "model", "turbidity", "albedo", "multiplier", "floors", "issues", "name", "used",
                 "notes")

    def __init__(self, sun, height, model, floors, turbidity=TURBIDITY, albedo=ALBEDO, multiplier=1.0, issues=(),
                 name=THE_SKY):
        self.sun, self.height, self.model, self.floors = sun, height, model, floors
        self.turbidity, self.albedo, self.multiplier, self.issues = turbidity, albedo, multiplier, list(issues)
        self.name, self.used, self.notes = name, "", []

    @property
    def label(self):
        return self.name + (" as Blender's %s sky" % self.used if self.used else "")

    def __repr__(self):
        return "SkyDescription(%s, %g degrees, x %g)" % (self.model, self.height, self.multiplier)


def read(scene, env, suns, names, t):
    """(env with the sky of the VRaySky in use in its environment slot, or with why there is none as its map_issue,
    issues); env as it is, None too, when another map or none is in use."""
    if env is None or not env.use_map or env.map is None or \
            not scene.is_a(env.map, classids.SC_TEXMAP, classids.VRAY_SKY):
        return env, []
    try:
        values, picked, issues = _values(scene, env.map)
    except ChunkError as exc:
        return env._replace(map_issue=environment.MAP_UNREAD % exc), []
    notes, node = [], None
    if values["manual"]:
        node = picked if picked in names else None
        if node is None:
            notes.append(NO_NODE)
        if any(abs(c - 1.0) > TOLERANCE for c in values["filter"]):
            notes.append(NOT_IMPORTED % "filter color")
    else:
        if not suns:
            return env._replace(map_issue=NO_SUN), issues
        lit = [s for s in suns if s[2]["on"]]
        node, base, sun = max(lit or suns, key=lambda sun: (scene.handle(sun[0]), sun[0]))
        blocks, _known = lights._blocks(scene, base)  # its issues are the light's
        values = dict(sun, **held(blocks[0], _SUN_PARAMS, issues))
        if len(suns) > 1:
            notes.append(SEVERAL % (len(suns), names[node], " that is on" if lit else " (all are off)"))
    sun, height = UP, 90.0
    if node is not None:
        found = toward(t.world(node))
        if found is None:
            notes.append(NO_DIRECTION)
        else:
            sun, height = found
    return env._replace(map_issue="", sky=_describe(values, sun, height, issues, notes)), issues


def toward(world):
    """(the direction a sun of this world matrix shines from, a unit vector, its degrees above the horizon); None
    without one (a scale of 0)."""
    height = lights.sun_height(world)
    if height is None:
        return None
    length = math.hypot(*world[2][:3])
    return tuple(c / length for c in world[2][:3]), height


def _values(scene, i):
    """(the values of the VRaySky i by the names of _PARAMS, the node index its manual sun node holds or None, issues,
    of its values only when they count: manual); a ChunkError without its block."""
    blocks, issues = lights._blocks(scene, i)
    if 0 not in blocks:
        raise ChunkError("; ".join(["no parameter block 0"] + issues))
    block = blocks[0]
    issues = ["%s: %s" % (THE_SKY, x) for x in issues + list(block.issues)]
    manual = held(block, {"manual": _PARAMS["manual"]}, issues)["manual"]
    values = dict(held(block, _PARAMS, issues if manual else []), manual=manual)
    node = block.get(_SUN_NODE)
    return values, node.index if isinstance(node, pblock.Reference) else None, issues


def held(block, params, issues, sky=THE_SKY, called=_CALLED):
    """{name: value} of the params {name: (parameter, default)} of a block; what they meet in issues, sky's, with the
    names of called."""
    met = []
    values = {name: lights._value(block, pid, met, default, called.get(name, name))
              for name, (pid, default) in params.items()}
    issues.extend("%s: %s" % (sky, x) for x in met)
    return values


def _describe(v, sun, height, issues, notes):
    """The SkyDescription of the values v, the sky's own or its sun's."""
    model = v["sky_model"]
    if model not in MODELS:
        notes.append(MODEL % model)
        model = MODEL_PRG
    name, asked = MODELS[model]
    if asked == PHYSICAL:
        notes.append(STANDS_IN % name)
    met = []
    multiplier = lights._nonnegative("intensity multiplier", v["multiplier"], met)
    turbidity, floors = TURBIDITY, FLOORS.get(model)
    if model in (CIE_CLEAR, CIE_OVERCAST):
        horizontal = lights._nonnegative("indirect horizontal illumination", v["horizontal"], met)
        floors = {TURBIDITY: ((CIE_HEIGHT, horizontal / lights.LUX_PER_UNIT),)}
        if not horizontal:
            multiplier = 0.0
        if abs(v["turbidity"] - TURBIDITY) > TOLERANCE:
            notes.append(NOT_IMPORTED % ("turbidity %g" % v["turbidity"]))
    elif model != MODEL_PRG:  # which renders the same at every turbidity
        turbidity = v["turbidity"]
    if not multiplier * max(pixel for rows in floors.values() for _h, pixel in rows) <= lights.MAX_POWER:
        met.append(lights.OUT_OF_RANGE)
        multiplier = 0.0
    issues.extend("%s: %s" % (THE_SKY, x) for x in met)
    albedo = min(max(sum(v["albedo"]) / 3.0, 0.0), 1.0)
    if asked == HOSEK_WILKIE:
        if max(v["albedo"]) - min(v["albedo"]) > TOLERANCE:
            notes.append(ALBEDO_GRAY % albedo)
    elif any(abs(c - ALBEDO) > TOLERANCE for c in v["albedo"]):
        notes.append(NOT_IMPORTED % (ALBEDO_LEFT % albedo))
    if abs(v["blend"] - BLEND) > TOLERANCE:
        notes.append(NOT_IMPORTED % ("blend angle %g" % v["blend"]))
    if abs(v["horizon"] - HORIZON) > TOLERANCE:
        notes.append(NOT_IMPORTED % ("horizon offset %g" % v["horizon"]))
    return SkyDescription(sun, height, asked, floors, turbidity, albedo, multiplier, notes)
