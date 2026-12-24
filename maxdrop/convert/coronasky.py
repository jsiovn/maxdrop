# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A CoronaSky in use as the sky of the World, with Corona the current renderer.

    env, issues = read(scene, env, suns, names, t)   # env (convert.environment Environment) with its sky, a
                                                     # convert.vraysky SkyDescription; suns: (object index,
                                                     # convert.lights read_params values) of each CoronaSun node in
                                                     # scene order; names {node: name} of every node; t: the scene's
                                                     # reader.controllers.Transforms

In use: the map of the environment Corona uses (environment.read), 3ds Max's slot or bg.texmap.

Its sun (docs/FORMAT.md, "Corona lights, measured"):

- sun selection manual: the node picked; one that is no CoronaSun gives the direction of its +Z (assumed). None picked:
  as automatic (Corona's documentation).
- automatic: the first CoronaSun of the scene that is on; several are an issue.
- a CoronaSun that is off, or every one off when automatic: the sky of a sun straight above (measured), an issue.
- no CoronaSun that can be read: what Corona draws without one was not rendered, so no sky: the background color stands
  in for it, an issue.

Preetham et al. and Hosek & Wilkie are Blender's skies in other units (the quotient of the two is the same at every
height measured), with Blender's own turbidity and, for Hosek, ground albedo. PRG Clear Sky and Rawa-fake become
Blender's physical sky, as bright on the ground as Corona's (FLOORS, build.sky.matching). The sun's disc is left out:
the CoronaSun is a light of its own. What the World makes of the sky is in its issues, as a VRaySky's. No bpy.
"""
from ..reader import classids, pblock
from ..reader.chunks import ChunkError
from . import lights, vraysky
from .vraysky import ALBEDO, HOSEK_WILKIE, PHYSICAL, PREETHAM, TOLERANCE, TURBIDITY, UP

MODELS = {0: ("Preetham et al.", PREETHAM), 1: ("Rawa-fake", PHYSICAL), 2: ("Hosek & Wilkie", HOSEK_WILKIE),
          3: ("PRG Clear Sky", PHYSICAL)}
RAWA_FAKE, MODEL_PRG = 1, 3

# As vraysky.FLOORS: the pixel (the mean of red, green and blue) of a white floor under the sky alone at intensity 1,
# rendered in Corona 12 at turbidity 2.5.
_PRG = ((5, 1.918), (20, 5.215), (45, 7.473), (90, 8.631))
FLOORS = {
    0: {TURBIDITY: ((5, 4.196), (20, 6.833), (45, 9.610), (90, 12.544))},
    RAWA_FAKE: {TURBIDITY: ((90, 4.115),)},  # rendered with a sun straight above only
    2: {TURBIDITY: ((5, 3.026), (20, 6.110), (45, 8.293), (90, 9.658))},
    # 1.81 and 4.89 are the ends of its range in Corona's documentation. Rendered past them at 45 degrees (5.481 at 1.7,
    # 11.92 at 5 and at 10); that the light changes alike at the other heights is an assumption.
    MODEL_PRG: {turbidity: tuple((height, pixel * light / 7.473) for height, pixel in _PRG)
                for turbidity, light in ((1.81, 5.481), (TURBIDITY, 7.473), (4.89, 11.92))},
}

# block 0 of a CoronaSky: name -> (parameter, a new sky's value)
_PARAMS = {"turbidity": (101, TURBIDITY), "multiplier": (102, 1.0), "ground": (103, (ALBEDO,) * 3), "blur": (104, 0.0),
           "sky_model": (107, MODEL_PRG), "affect_ground": (108, 1), "manual": (110, 0), "altitude": (112, 0.0),
           "volume": (113, 0), "horizon": (301, (0.286275, 0.45098, 0.545098)),
           "zenith": (302, (0.0627451, 0.231373, 0.517647)), "disk": (303, 1.0), "side": (304, 0.2), "clouds": (308, 0),
           "contrails": (317, 0)}
_SUN_NODE = 109
_RAWA = ("horizon", "zenith", "disk", "side")
_CALLED = {"multiplier": "intensity multiplier", "ground": "ground color", "blur": "horizon blur",
           "sky_model": "sky model", "affect_ground": "affect ground", "manual": "sun selection",
           "volume": "volume effect", "horizon": "Rawa-fake horizon color", "zenith": "Rawa-fake zenith color",
           "disk": "Rawa-fake sun disk amount", "side": "Rawa-fake sun side amount"}  # in an issue

THE_SKY = "the CoronaSky"
ELSEWHERE = "the environment map is a CoronaSky: not imported (the current renderer is not Corona)"
UNREAD = THE_SKY + " cannot be read (%s): not imported"
NO_SUN = (THE_SKY + " has no CoronaSun that can be read to follow: not imported (what Corona draws without one is not "
          "known)")
SEVERAL = THE_SKY + " follows one of the scene's %d CoronaSuns: %s, the first that is on"
SUN_OFF = THE_SKY + "'s CoronaSun is off: its sun stands straight above, as in Corona"
NO_NODE = THE_SKY + "'s sun is to be picked by hand and none is: a CoronaSun of the scene is taken, as in Corona"
NO_DIRECTION = "the node of " + THE_SKY + "'s sun has no usable direction (a scale of 0): its sun stands straight above"
MODEL = THE_SKY + "'s sky model %d is not known: PRG Clear Sky, Corona's default, is taken"
STANDS_IN = (THE_SKY + "'s sky model is %s, which Blender does not have: its physical sky is used, as bright on the "
             "ground as Corona's")
RAWA_STANDS_IN = STANDS_IN % "Rawa-fake" + " with a sun straight above, the only one rendered"
NOT_IMPORTED = THE_SKY + "'s %s is not imported"
TURBIDITY_LIGHT = THE_SKY + "'s turbidity %g changes how bright it is, not its colors: Blender's physical sky has none"
GROUND_LEFT = "ground color, a mean of %.3g (Blender's sky of its model has none: the light is that of 0.2)"
GROUND_GRAY = THE_SKY + "'s ground color is not grey: its mean, %.3g, is used"


def read(scene, env, suns, names, t):
    """(env with the sky of the CoronaSky in use, or with why there is none as its map_issue, issues); env as it is,
    None too, when another map or none is in use."""
    if env is None or not env.use_map or env.map is None or \
            not scene.is_a(env.map, classids.SC_TEXMAP, classids.CORONA_SKY):
        return env, []
    if env.renderer != classids.CORONA_RENDERER:
        return env._replace(map_issue=ELSEWHERE), []
    try:
        blocks, issues = lights._blocks(scene, env.map)
        if 0 not in blocks:
            raise ChunkError("; ".join(["no parameter block 0"] + issues))
    except ChunkError as exc:
        return env._replace(map_issue=UNREAD % exc), []
    issues = ["%s: %s" % (THE_SKY, x) for x in issues + list(blocks[0].issues)]
    values = vraysky.held(blocks[0], _PARAMS, issues, THE_SKY, _CALLED)
    notes, node = [], None
    if values["manual"]:
        picked = blocks[0].get(_SUN_NODE)
        node = picked.index if isinstance(picked, pblock.Reference) and picked.index in names else None
        if node is None:
            notes.append(NO_NODE)
    lit = {i: bool(sun["on"]) for i, sun in suns}
    if node is None:
        if not suns:
            return env._replace(map_issue=NO_SUN), issues
        node = next((i for i, on in lit.items() if on), suns[0][0])
        if len(suns) > 1 and lit[node]:
            notes.append(SEVERAL % (len(suns), names[node]))
    sun, height = UP, 90.0
    if not lit.get(node, True):  # a node that is no CoronaSun gives its direction
        notes.append(SUN_OFF)
    else:
        found = vraysky.toward(t.world(node))
        if found is None:
            notes.append(NO_DIRECTION)
        else:
            sun, height = found
    return env._replace(map_issue="", sky=_describe(values, sun, height, issues, notes)), issues


def _describe(v, sun, height, issues, notes):
    """The SkyDescription of the values v of _PARAMS."""
    model = v["sky_model"]
    if model not in MODELS:
        notes.append(MODEL % model)
        model = MODEL_PRG
    name, asked = MODELS[model]
    if asked == PHYSICAL:
        notes.append(RAWA_STANDS_IN if model == RAWA_FAKE else STANDS_IN % name)
    if model == MODEL_PRG and _differs(v, "turbidity"):
        notes.append(TURBIDITY_LIGHT % v["turbidity"])
    if model == RAWA_FAKE:
        if _differs(v, "turbidity"):
            notes.append(NOT_IMPORTED % ("turbidity %g" % v["turbidity"]))
        notes.extend(NOT_IMPORTED % _CALLED[key] for key in _RAWA if _differs(v, key))
    met = []
    multiplier = lights._nonnegative("intensity multiplier", v["multiplier"], met)
    if not multiplier * max(pixel for rows in FLOORS[model].values() for _h, pixel in rows) <= lights.MAX_POWER:
        met.append(lights.OUT_OF_RANGE)
        multiplier = 0.0
    issues.extend("%s: %s" % (THE_SKY, x) for x in met)
    albedo = min(max(sum(v["ground"]) / 3.0, 0.0), 1.0)
    if asked == HOSEK_WILKIE:
        if max(v["ground"]) - min(v["ground"]) > TOLERANCE:
            notes.append(GROUND_GRAY % albedo)
    elif _differs(v, "ground"):
        notes.append(NOT_IMPORTED % (GROUND_LEFT % albedo))
    for key, text in (("blur", "horizon blur %g"), ("altitude", "altitude %g")):
        if _differs(v, key):
            notes.append(NOT_IMPORTED % (text % v[key]))
    if not v["affect_ground"]:
        notes.append(NOT_IMPORTED % "affect ground off")
    notes.extend(NOT_IMPORTED % _CALLED.get(key, key) for key in ("volume", "clouds", "contrails") if v[key])
    return vraysky.SkyDescription(sun, height, asked, FLOORS[model], v["turbidity"], albedo, multiplier, notes, THE_SKY)


def _differs(v, key):
    """Whether the value key of v is not a new sky's."""
    value, new = v[key], _PARAMS[key][1]
    pairs = zip(value, new) if isinstance(new, tuple) else ((value, new),)
    return any(abs(a - b) > TOLERANCE for a, b in pairs)
