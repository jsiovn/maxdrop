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

- sun selection manual: the CoronaSun picked. None picked, or a node that is no CoronaSun: as automatic, an issue.
- automatic: of the CoronaSuns that are on, the hidden ones only when no other is, the one whose name the sky holds
  (111, the one Corona took when it last rendered; which it takes follows no order of the scene, so a sun switched on or
  off since then can change it unseen); when it names none of them, the first, an issue with several.
- a CoronaSun picked by hand that is off, every one off when automatic, or none in the scene: the sky of a sun straight
  above, an issue.

Preetham et al. and Hosek & Wilkie are Blender's skies in other units (the quotient of the two is the same at every
height and turbidity measured), with Blender's own turbidity and, for Hosek, ground albedo. PRG Clear Sky and Rawa-fake
become Blender's physical sky, as bright on the ground as Corona's (FLOORS, build.sky.matching), PRG's times what its
ground color adds (ground_light); Rawa-fake has one light at every height. The sun's disc is left out:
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
# rendered in Corona 12, the ground color as made (0.2). Preetham and Hosek stay at the horizon's light below it, as
# Blender's do.
FLOORS = {
    0: {TURBIDITY: ((5, 4.196), (20, 6.833), (45, 9.610), (90, 12.544))},
    RAWA_FAKE: {TURBIDITY: ((-5, 4.119),)},  # the same from -5 to 90 degrees, and at turbidity 5
    2: {TURBIDITY: ((5, 3.026), (20, 6.110), (45, 8.293), (90, 9.658))},
    # 1.81 and 4.89 are the ends of its range in Corona's documentation: past them it stays as at them.
    MODEL_PRG: {1.81: ((-5, 0.00542), (-2, 0.1182), (0, 0.4381), (2, 0.9698), (5, 1.796), (10, 2.835), (20, 4.077),
                       (45, 5.488), (60, 5.910), (90, 6.202)),
                TURBIDITY: ((-5, 0.0051), (-2, 0.112), (0, 0.407), (1, 0.649), (2, 0.952), (3, 1.262), (5, 1.918),
                            (10, 3.339), (20, 5.215), (45, 7.473), (60, 8.118), (90, 8.631)),
                4.89: ((-5, 0.00413), (-2, 0.0924), (0, 0.3334), (2, 0.7767), (5, 1.704), (10, 3.547), (20, 6.869),
                       (45, 11.876), (60, 13.466), (90, 14.650))},
}
# height -> what a black and a white ground color add to PRG's light at turbidity 2.5, as a share of that at 0.2
_GROUND = ((90, (-0.133, 0.609)), (60, (-0.116, 0.549)), (45, (-0.104, 0.468)), (20, (-0.058, 0.277)),
           (5, (-0.027, 0.123)), (0, (-0.020, 0.106)))
_GROUND_TURBIDITY = ((4.89, (0.67,)), (TURBIDITY, (1.0,)), (1.81, (1.25,)))  # turbidity -> what multiplies that share

# block 0 of a CoronaSky: name -> (parameter, a new sky's value)
_PARAMS = {"turbidity": (101, TURBIDITY), "multiplier": (102, 1.0), "ground": (103, (ALBEDO,) * 3), "blur": (104, 0.0),
           "sky_model": (107, MODEL_PRG), "affect_ground": (108, 1), "manual": (110, 0), "altitude": (112, 0.0),
           "volume": (113, 0), "horizon": (301, (0.286275, 0.45098, 0.545098)),
           "zenith": (302, (0.0627451, 0.231373, 0.517647)), "disk": (303, 1.0), "side": (304, 0.2), "clouds": (308, 0),
           "contrails": (317, 0)}
_SUN_NODE, _SUN_NAME = 109, 111
_RAWA = ("horizon", "zenith", "disk", "side")
_CALLED = {"multiplier": "intensity multiplier", "ground": "ground color", "blur": "horizon blur",
           "sky_model": "sky model", "affect_ground": "affect ground", "manual": "sun selection",
           "volume": "volume effect", "horizon": "Rawa-fake horizon color", "zenith": "Rawa-fake zenith color",
           "disk": "Rawa-fake sun disk amount", "side": "Rawa-fake sun side amount"}  # in an issue

THE_SKY = "the CoronaSky"
ELSEWHERE = "the environment map is a CoronaSky: not imported (the current renderer is not Corona)"
UNREAD = THE_SKY + " cannot be read (%s): not imported"
NO_SUN = THE_SKY + " has no CoronaSun that can be read to follow: its sun stands straight above, as in Corona"
SEVERAL = THE_SKY + " names none of the scene's %d CoronaSuns that are on: it follows %s, the first"
SUN_OFF = THE_SKY + "'s CoronaSun is off: its sun stands straight above, as in Corona"
NO_NODE = THE_SKY + "'s sun is to be picked by hand and none is: a CoronaSun of the scene is taken, as in Corona"
NOT_A_SUN = (THE_SKY + "'s sun picked by hand, %s, is no CoronaSun that can be read: one of the scene is taken, as in "
             "Corona")
NO_DIRECTION = "the node of " + THE_SKY + "'s sun has no usable direction (a scale of 0): its sun stands straight above"
MODEL = THE_SKY + "'s sky model %d is not known: PRG Clear Sky, Corona's default, is taken"
STANDS_IN = (THE_SKY + "'s sky model is %s, which Blender does not have: its physical sky is used, as bright on the "
             "ground as Corona's")
NOT_IMPORTED = THE_SKY + "'s %s is not imported"
TURBIDITY_LIGHT = THE_SKY + "'s turbidity %g changes how bright it is, not its colors: Blender's physical sky has none"
GROUND_LIGHT = (THE_SKY + "'s ground color, a mean of %.3g, changes how bright it is, not its colors: Blender's "
                "physical sky has none")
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
    lit = {i: bool(sun["on"]) for i, sun in suns}
    if values["manual"]:
        picked = blocks[0].get(_SUN_NODE)
        node = picked.index if isinstance(picked, pblock.Reference) else None
        if node not in lit:
            if suns:
                notes.append(NOT_A_SUN % names[node] if node in names else NO_NODE)
            node = None
    if node is None:
        shining, named = [i for i, sun in suns if sun["on"]], blocks[0].get(_SUN_NAME)
        shining = [i for i, sun in suns if sun["on"] and not sun["hidden"]] or shining
        node = next((i for i in shining if names[i] == named), None)
        if node is None and shining:
            node = shining[0]
            if len(shining) > 1:
                notes.append(SEVERAL % (len(shining), names[node]))
    sun, height = UP, 90.0
    if not suns:
        notes.append(NO_SUN)
    elif not lit.get(node):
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
        notes.append(STANDS_IN % name)
    if model == MODEL_PRG and _differs(v, "turbidity"):
        notes.append(TURBIDITY_LIGHT % v["turbidity"])
    if model == RAWA_FAKE:  # its light and colors do not change with the turbidity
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
    elif model == MODEL_PRG and _differs(v, "ground"):  # it changes nothing in the other two
        notes.append(GROUND_LIGHT % albedo)
        multiplier *= ground_light(albedo, height, v["turbidity"])
    for key, text in (("blur", "horizon blur %g"), ("altitude", "altitude %g")):
        if _differs(v, key):
            notes.append(NOT_IMPORTED % (text % v[key]))
    if not v["affect_ground"]:
        notes.append(NOT_IMPORTED % "affect ground off")
    notes.extend(NOT_IMPORTED % _CALLED.get(key, key) for key in ("volume", "clouds", "contrails") if v[key])
    return vraysky.SkyDescription(sun, height, asked, FLOORS[model], v["turbidity"], albedo, multiplier, notes, THE_SKY)


def ground_light(albedo, height, turbidity):
    """PRG Clear Sky's light over that of a ground color of 0.2, for one of a mean of albedo (docs/FORMAT.md, "Corona
    lights, measured": within 2 % of the grounds rendered)."""
    black, white = lights.by_height(_GROUND, height)
    share = black * (ALBEDO - albedo) / ALBEDO if albedo < ALBEDO else white * (albedo - ALBEDO) / (1.0 - ALBEDO)
    return 1.0 + share * lights.by_height(_GROUND_TURBIDITY, turbidity)[0]


def _differs(v, key):
    """Whether the value key of v is not a new sky's."""
    value, new = v[key], _PARAMS[key][1]
    pairs = zip(value, new) if isinstance(new, tuple) else ((value, new),)
    return any(abs(a - b) > TOLERANCE for a, b in pairs)
