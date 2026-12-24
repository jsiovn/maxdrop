# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks of the World made from the environment's map or background color, V-Ray's overrides and a Skylight, alone or
beside a dome light (convert.environment, build.world): the fixtures through the operator, a World of a source per kind
of ray (its tree), undo and failures, two files in one run."""
import contextlib
import importlib.util
import math
import os
import shutil
import tempfile
import types

import bpy

from .core import check, close, empty_scene, ROOT
from .nodes import _cancel_run, _state
from .tables import USER_WORLD

_spec = importlib.util.spec_from_file_location("maxdrop_test_patching", os.path.join(ROOT, "tests", "patching.py"))
_patching = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_patching)
patch_all = _patching.patch_all  # a name of a split package, in each module that reads it

DEFAULT_UNIT = 1500.0 / (683.0 * math.pi)  # W/m2/sr of the background color 1 (docs/FORMAT.md, "Environment")
# kind of ray -> the Light Path outputs that are 1 for it (Cycles)
RAYS = {"camera": ("Is Camera Ray",), "diffuse": ("Is Diffuse Ray",), "glossy": ("Is Glossy Ray", "Is Reflection Ray"),
        "transmission": ("Is Glossy Ray", "Is Transmission Ray")}


_NONE = types.SimpleNamespace(name="")  # the entry of an object without a class


def _path(name):
    return os.path.join(ROOT, "tests", "fixtures", name + ".max")


def _linear(swatch):
    """A swatch of a gamma-off scene as linear RGB."""
    from maxdrop.convert import colors
    return tuple(colors.srgb_to_linear(c / 255.0) for c in swatch)


def _strength():
    from maxdrop import options
    return options.LIGHT_STRENGTH


def _background(world, ray):
    """The Background node a kind of ray reaches: the Mix Shaders followed by the Light Path output that drives each."""
    out = next(n for n in world.node_tree.nodes if n.bl_idname == "ShaderNodeOutputWorld")
    node = out.inputs["Surface"].links[0].from_node
    while node.bl_idname == "ShaderNodeMixShader":
        node = node.inputs[2 if node.inputs[0].links[0].from_socket.name in RAYS[ray] else 1].links[0].from_node
    return node


def _light(node):
    """color x strength of a Background without links."""
    return tuple(c * node.inputs["Strength"].default_value for c in node.inputs["Color"].default_value[:3])


def _shown(swatch, strength):
    """What camera rays see of a gamma-off scene's swatch at a strength: the value as stored times it, decoded."""
    from maxdrop.convert import colors
    return tuple(colors.srgb_to_linear(c / 255.0 * strength) for c in swatch)


def _visible(world):
    rays = world.cycles_visibility
    return rays.camera, rays.diffuse, rays.glossy


def _import(names, folder=os.path.join(ROOT, "tests", "fixtures"), **options):
    """Import fixtures (or their copies in another folder) into an emptied scene in one run: the report's text."""
    empty_scene()
    bpy.ops.import_scene.maxdrop(filepath=os.path.join(folder, names[0] + ".max"), directory=folder,
                                 files=[{"name": n + ".max"} for n in names], **options)
    text = bpy.data.texts.get("MaxDrop Report")
    return text.as_string() if text is not None else ""


def check_world_background():
    """environment_vray_color, environment_color (Scanline: the background lights nothing), a file with a black one."""
    for name, swatch, rays, said in (
            ("environment_vray_color", (70, 110, 160), (True, True, True), "the background color"),
            ("environment_color", (90, 140, 60), (True, False, True),
             "the background color (camera, glossy and transmission rays)")):
        body = _import([name])
        world, user = bpy.context.scene.world, bpy.data.worlds.get(USER_WORLD)
        made = world is not None and world.name == "Environment"
        check("%s: its background color is the World, UserWorld kept with a fake user" % name,
              made and user is not None and user.use_fake_user, world.name if world else "none")
        check("%s: the report says so" % name, "\nWorld: %s, in place of %s (kept)\n" % (said, USER_WORLD) in body,
              body[:900])
        if not made:
            continue
        value = DEFAULT_UNIT * _strength()
        light = tuple(c * value for c in _linear(swatch))
        got = [_light(_background(world, ray)) for ray in ("camera", "diffuse", "glossy", "transmission")]
        check("%s: the color x 1500 / (683 pi) x Light Strength, camera rays the value decoded" % name,
              close(got[0], _shown(swatch, value), 1e-5) and all(close(g, light, 1e-5) for g in got[1:]), str(got))
        check("%s: rays that see it (camera, diffuse, glossy) %s" % (name, rays), _visible(world) == rays,
              str(_visible(world)))
    body = _import(["box_poly_standard"])
    check("box_poly_standard: a black background leaves the scene's World alone",
          bpy.context.scene.world.name == USER_WORLD and len(bpy.data.worlds) == 1 and "\nWorld:" not in body,
          body[:600])


def check_world_map():
    """environment_vray_map: its Bitmap is the World for every ray, turned a quarter less the U offset 0.15, at the
    strength of a white background, its values as an 8-bit image's of a material are."""
    body = _import(["environment_vray_map"])
    world, user = bpy.context.scene.world, bpy.data.worlds.get(USER_WORLD)
    check("environment_vray_map: its map is the World, UserWorld kept with a fake user", world is not None and
          world.name == "Environment" and user is not None and user.use_fake_user, world.name if world else "none")
    check("environment_vray_map: the report says so",
          "\nWorld: the environment map, in place of %s (kept)\n" % USER_WORLD in body, body[:900])
    if world is None or world.name != "Environment":
        return
    seen = {_background(world, ray) for ray in RAYS}
    links = [n.inputs["Color"].links for n in seen]
    env = links[0][0].from_node if len(seen) == 1 and links[0] else None
    check("environment_vray_map: one Background, an Environment Texture of fixture_dome.png in sRGB",
          env is not None and env.bl_idname == "ShaderNodeTexEnvironment" and env.image is not None and
          env.image.name.startswith("fixture_dome") and env.image.colorspace_settings.name == "sRGB",
          "%d %s" % (len(seen), env and env.bl_idname))
    if env is None or not env.inputs["Vector"].links:
        return
    strength, turn = seen.pop().inputs["Strength"].default_value, env.inputs["Vector"].links[0].from_node
    check("environment_vray_map: strength 1500 / (683 pi) x Light Strength",
          abs(strength - DEFAULT_UNIT * _strength()) < 1e-5, str(strength))
    check("environment_vray_map: turned 36 degrees (a quarter less 0.15 of a turn), mirrored",
          close(tuple(turn.inputs["Rotation"].default_value), (0.0, 0.0, math.radians(-36.0)), 1e-5) and
          close(tuple(turn.inputs["Scale"].default_value), (1.0, -1.0, 1.0), 1e-6),
          str(tuple(turn.inputs["Rotation"].default_value)))
    check("environment_vray_map: every ray sees it", _visible(world) == (True, True, True), str(_visible(world)))


@contextlib.contextmanager
def _environment(**changes):
    """What an import reads as the environment, changed (a value, or a function of the scene)."""
    from maxdrop.convert import environment
    read = environment.read

    def changed(scene):
        env, issues = read(scene)
        return env._replace(**{k: v(scene) if callable(v) else v for k, v in changes.items()}), issues

    environment.read = changed
    try:
        yield
    finally:
        environment.read = read


@contextlib.contextmanager
def _broken_map(name):
    """A folder with the fixture beside a fixture_dome.png that is no image."""
    folder = tempfile.mkdtemp(prefix="maxdrop-world-")
    try:
        shutil.copy(_path(name), folder)
        with open(os.path.join(folder, "fixture_dome.png"), "wb") as f:
            f.write(b"not an image")
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def check_world_map_lost():
    """An environment map without its image: the background color is the World, a black one leaves the scene's World
    alone, a line each; the image not found (environment's file does not exist; its overrides, which would be the World
    too, left out) or not an image (found at build, the lines of how it is drawn gone), with materials and without."""
    from maxdrop.convert.environment import Overrides
    from maxdrop import pipeline
    texture = pipeline._dome_texture

    def noted(*args):  # a line of how the image is drawn
        drawn, issues = texture(*args)
        return drawn, issues + ["maxdrop test: drawn so"]

    fixtures = os.path.join(ROOT, "tests", "fixtures")
    with _broken_map("environment_vray_map") as folder:
        for name, where, swatch, line in (
                ("environment", fixtures, (40, 80, 120), "its texture fixture_env.png is not found: "),
                ("environment_vray_map", folder, (200, 120, 40), "its texture fixture_dome.png does not load: ")):
            line, value = "environment: light: " + line, DEFAULT_UNIT * _strength()
            pipeline._dome_texture = noted if where is folder else texture
            try:
                with _environment(overrides=Overrides()):
                    body = _import([name], where)
                world = bpy.context.scene.world
                got = _light(_background(world, "diffuse")) if world.name == "Environment" else ()
                check("%s without its image: the background color is the World, a line" % name,
                      got and close(got, tuple(c * value for c in _linear(swatch)), 1e-5) and
                      body.count(line + "the background color is used") == 1 and "drawn so" not in body and
                      "\nWorld: the background color, in place of %s (kept)\n" % USER_WORLD in body,
                      "%s %s" % (got, body[:900]))
                for options in ({}, {"object_filter": {'UV'}}):
                    with _environment(background=(0.0, 0.0, 0.0), overrides=Overrides()):
                        body = _import([name], where, **options)
                    loaded = "World: texture not loaded: fixture_dome.png"
                    check("%s without its image over a black background: the scene's World stays, a line %s"
                          % (name, options or ""),
                          bpy.context.scene.world.name == USER_WORLD and len(bpy.data.worlds) == 1 and
                          body.count(line + "the background color is black, it gives no World") == 1 and
                          body.count(loaded) == (where is folder) and "\nWorld: the" not in body, body[:900])
            finally:
                pipeline._dome_texture = texture


def check_world_map_dome():
    """vray_dome with its own texture map in the environment slot too: the invisible dome keeps its rays, camera and
    transmission rays see the map; without the map's image the dome is the World alone, as over a black background,
    also when it fed no ray before (its texture is then converted after the map's)."""
    from maxdrop import pipeline
    from maxdrop.convert import lights

    def dome_map(scene):
        return next(i for i in range(len(scene)) if (scene.entry(i) or _NONE).name == "VRayBitmap")

    def lost(sc, source, *args):
        return (None, ["maxdrop test: lost"]) if source.node is None else texture(sc, source, *args)

    def unseen(*args):
        dd, issues = describe(*args)
        dd.camera = dd.diffuse = dd.glossy = False
        return dd, issues

    def images(world):
        return sum(n.bl_idname == "ShaderNodeTexEnvironment" and n.image is not None for n in world.node_tree.nodes)

    texture, describe = pipeline._dome_texture, lights.describe_dome
    alone = "\nWorld: the dome light FixtureDome, in place of %s (kept)\n" % USER_WORLD
    with _environment(use_map=True, map=dome_map, map_issue=""):
        body, world = _import(["vray_dome"]), bpy.context.scene.world
        check("a dome and a map: the dome's rays its own, camera and transmission rays the map's",
              "\nWorld: the dome light FixtureDome (diffuse and glossy rays), the environment map (camera and "
              "transmission rays), in place of" in body and world.name == "FixtureDome" and images(world) == 2 and
              _background(world, "camera") == _background(world, "transmission") != _background(world, "diffuse") and
              _visible(world) == (True, True, True), "%d %s" % (images(world), body[:900]))
        pipeline._dome_texture = lost
        try:
            for made, label, seen in ((describe, "a dome", (False, True, True)),
                                      (unseen, "a dome that feeds no ray", (False, False, False))):
                lights.describe_dome = made
                body, world = _import(["vray_dome"]), bpy.context.scene.world
                check("%s and a map without its image: the dome is the World with its texture, a line" % label,
                      alone in body and images(world) == 1 and _visible(world) == seen and
                      body.count("maxdrop test: lost") == 1 and "feeds no ray" not in body,
                      "%d %s %s" % (images(world), _visible(world), body[:900]))
        finally:
            pipeline._dome_texture, lights.describe_dome = texture, describe
        with _broken_map("vray_dome") as folder:
            body, world = _import(["vray_dome"], folder), bpy.context.scene.world
            check("a dome and a map that does not load: the dome is the World with its color, a line",
                  alone in body and images(world) == 0 and _visible(world) == (False, True, True) and
                  body.count("environment: light: its texture fixture_dome.png does not load: ") == 1,
                  "%d %s" % (images(world), body[:900]))


GI, REFLECTION, REFRACTION = ("V-Ray's GI override", "V-Ray's reflection / refraction override",
                              "V-Ray's refraction override")
OVERRIDES = {"diffuse": ((60, 110, 200), 1.7), "glossy": ((200, 150, 100), 0.6), "transmission": ((20, 200, 90), 2.2)}


def _override_lights(rays):
    """{kind of ray: color x multiplier x the unit of environment's override}, black for a kind not in rays."""
    value = DEFAULT_UNIT * _strength()
    return {ray: tuple(c * times * value * (ray in rays) for c in _linear(swatch))
            for ray, (swatch, times) in OVERRIDES.items()}


def _is_lit(world, want):
    """Each kind of ray of want reaches a Background of that color x strength."""
    return all(close(_light(_background(world, ray)), light, 1e-5) for ray, light in want.items())


@contextlib.contextmanager
def _override_maps(image):
    """A folder with environment.max and the two images its maps name: PNG files, or files that are no image."""
    folder = tempfile.mkdtemp(prefix="maxdrop-world-")
    try:
        shutil.copy(_path("environment"), folder)
        for name in ("fixture_env.png", "fixture_env_gi.png"):
            path = os.path.join(folder, name)
            if image:
                made = bpy.data.images.new(name, 8, 4)
                made.filepath_raw, made.file_format = path, 'PNG'
                made.save()
                bpy.data.images.remove(made)
            else:
                with open(path, "wb") as f:
                    f.write(b"not an image")
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def check_world_overrides():
    """environment: V-Ray's GI, reflection / refraction and refraction override light, are mirrored and seen through
    glass, the camera sees the environment; its maps not there (the committed file), there, or no images."""
    fixtures = os.path.join(ROOT, "tests", "fixtures")
    said = ("\nWorld: %%s (camera rays), %s (diffuse rays), %s (glossy rays), %s (transmission rays), in place of %s "
            "(kept)\n" % (GI, REFLECTION, REFRACTION, USER_WORLD))
    value = DEFAULT_UNIT * _strength()
    camera = _shown((40, 80, 120), value)
    with _override_maps(False) as folder:
        for where, how in ((fixtures, "is not found"), (folder, "does not load")):
            body, world = _import(["environment"], where), bpy.context.scene.world
            check("environment, its maps' images: %s: the overrides' colors by their multipliers, the background" % how,
                  world.name == "Environment" and _is_lit(world, dict(_override_lights(OVERRIDES), camera=camera)),
                  "%s %s" % (world.name, {r: _light(_background(world, r)) for r in RAYS}
                             if world.name == "Environment" else ""))
            check("environment, its maps' images: %s: the report names each source and both images" % how,
                  said % "the background color" in body and _visible(world) == (True, True, True) and
                  body.count("light: its texture fixture_env.png %s: the background color is used" % how) == 1 and
                  body.count("light: its texture fixture_env_gi.png %s: the color of %s is used" % (how, GI)) == 1,
                  body[:1400])
    with _override_maps(True) as folder:
        body, world = _import(["environment"], folder), bpy.context.scene.world
        seen = {}
        for ray in ("camera", "diffuse"):
            node = _background(world, ray)
            links = node.inputs["Color"].links
            drawn = links[0].from_node if links else None
            if drawn is not None and drawn.bl_idname == "ShaderNodeGamma":  # an sRGB VRayBitmap of a gamma-off scene
                drawn = drawn.inputs["Color"].links[0].from_node
            seen[ray] = (drawn.image.name if drawn is not None and drawn.bl_idname == "ShaderNodeTexEnvironment"
                         else "", node.inputs["Strength"].default_value)
        check("environment with its images: the GI override's lights without its multiplier, the camera sees the other",
              seen["camera"][0].startswith("fixture_env.png") and seen["diffuse"][0].startswith("fixture_env_gi.png") and
              all(abs(strength - value) < 1e-5 for _name, strength in seen.values()), str(seen))
        want = _override_lights(OVERRIDES)
        check("environment with its images: mirrors and glass see the overrides' colors, the report names the map",
              _is_lit(world, {ray: want[ray] for ray in ("glossy", "transmission")}) and
              said % "the environment map" in body, body[:1400])


def check_world_override_alone():
    """One of environment's overrides alone over a black background: its rays see it, the others black (in the tree,
    also for EEVEE and for glass); all of them black: the scene's World stays."""
    from maxdrop.convert.environment import Override, Overrides
    for kind, rays, label in (("gi", ("diffuse",), GI), ("reflection", ("glossy", "transmission"), REFLECTION)):
        swatch, times = OVERRIDES[rays[0]]
        override = Override(label, tuple(c / 255.0 for c in swatch), times, None)
        with _environment(background=(0.0, 0.0, 0.0), use_map=False, overrides=Overrides(**{kind: override})):
            body, world = _import(["environment"]), bpy.context.scene.world
        light = tuple(c * times * DEFAULT_UNIT * _strength() for c in _linear(swatch))
        want = {ray: light if ray in rays else (0.0, 0.0, 0.0) for ray in RAYS if ray != "diffuse" or ray in rays}
        check("%s alone over black: %s rays see it, the others black" % (label, " and ".join(rays)),
              world.name == label and _is_lit(world, want) and
              _visible(world) == (False, "diffuse" in rays, "glossy" in rays) and
              "\nWorld: %s (%s rays), in place of %s (kept)\n" % (label, " and ".join(rays), USER_WORLD) in body,
              "%s %s %s" % (world.name, _visible(world), body[:900]))
    with _environment(background=(0.0, 0.0, 0.0), use_map=False,
                      overrides=Overrides(gi=Override(GI, (0.0, 0.0, 0.0), 1.7, None))):
        body = _import(["environment"])
    check("a black override over black: the scene's World stays", bpy.context.scene.world.name == USER_WORLD and
          len(bpy.data.worlds) == 1 and "\nWorld:" not in body, body[:900])


def _colors(world):
    """{kind of ray: color x strength of the Background it reaches}, for messages."""
    return {ray: tuple(round(c, 4) for c in _light(_background(world, ray))) for ray in RAYS}


def check_world_skylight():
    """environment_sky and lights_standard (Scanline; its VRaySky read as switched off): the first Skylight that is on lights, the camera, mirrors and
    glass see the environment, black or not; environment_owner: V-Ray ignores one."""
    value = DEFAULT_UNIT * _strength()
    default = (0.95 * 255.0, 0.95 * 255.0, 255.0)  # a new Skylight's color
    for name, node, swatch, times in (("environment_sky", "FixtureSkyLight", (200, 220, 255), 1.5),
                                      ("lights_standard", "StdSky", default, 0.7)):
        light = tuple(c * times * value for c in _linear(swatch))
        with _environment(use_map=False):
            body, world = _import([name]), bpy.context.scene.world
        black = dict.fromkeys(("camera", "glossy", "transmission"), (0.0, 0.0, 0.0))
        check("%s: its Skylight lights the diffuse rays, the others see black" % name,
              world.name == node and _is_lit(world, dict(black, diffuse=light)) and
              _visible(world) == (False, True, False), "%s %s" % (world.name, _visible(world)))
        check("%s: the report says so, the node is an empty" % name,
              "\nWorld: the Skylight %s (diffuse rays), in place of %s (kept)\n" % (node, USER_WORLD) in body and
              bpy.data.objects[node].type == 'EMPTY', body[:900])
        with _environment(background=(1.0, 0.0, 0.0), use_map=False):
            body, world = _import([name]), bpy.context.scene.world
        red = dict.fromkeys(("glossy", "transmission"), (value, 0.0, 0.0))
        check("%s over a red background: the camera, mirrors and glass see that" % name,
              world.name == "Environment" and _is_lit(world, dict(red, diffuse=light)) and
              close(_light(_background(world, "camera")), _shown((255, 0, 0), value), 1e-5) and
              _visible(world) == (True, True, True) and
              "\nWorld: the background color (camera, glossy and transmission rays), the Skylight %s (diffuse rays), "
              "in place of" % node in body, "%s %s" % (_colors(world), body[:900]))
    body = _import(["environment_owner"])
    check("environment_owner: V-Ray renders nothing for its Skylight: the scene's World stays, a line",
          bpy.context.scene.world.name == USER_WORLD and len(bpy.data.worlds) == 1 and "\nWorld:" not in body and
          "FixtureOwnerSkyLight: light: not built: the current renderer is V-Ray" in body, body[:900])


@contextlib.contextmanager
def _sky_folder(image):
    """A folder with environment_owner and its Skylight's map: a PNG file, or a file that is no image."""
    folder = tempfile.mkdtemp(prefix="maxdrop-world-")
    try:
        shutil.copy(_path("environment_owner"), folder)
        path = os.path.join(folder, "fixture_sky.png")
        if image:
            made = bpy.data.images.new("fixture_sky.png", 8, 4)
            made.filepath_raw, made.file_format = path, 'PNG'
            made.save()
            bpy.data.images.remove(made)
        else:
            with open(path, "wb") as f:
                f.write(b"not an image")
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@contextlib.contextmanager
def _skylights(**changes):
    """What an import reads of each Skylight, changed."""
    from maxdrop.convert import lights
    read = lights.read_params

    def changed(*args):
        values, issues = read(*args)
        return (dict(values, **changes) if lights.is_skylight(values) else values), issues

    with patch_all(lights, "read_params", changed):
        yield


def check_world_skylight_map():
    """environment_owner read as if the Scanline Renderer were current: its Skylight's map covers 70 % of its color;
    without its image, or with one that does not load, the color alone and a line. In scene environment mode with that
    map as the environment's: the map for every ray, or the background color for every ray and a line for each of the
    two sources."""
    from maxdrop.convert import lights
    from maxdrop.reader import classids
    fixtures = os.path.join(ROOT, "tests", "fixtures")
    value, sky = DEFAULT_UNIT * _strength(), _linear((200, 220, 255))
    said = "\nWorld: the Skylight FixtureOwnerSkyLight (diffuse rays), in place of %s (kept)\n" % USER_WORLD

    def bitmap(scene):
        return next(i for i in range(len(scene)) if (scene.entry(i) or _NONE).name == "Bitmap")

    def drawn(node):
        """The image of the Environment Texture a socket's link comes from."""
        env = node.links[0].from_node if node.links else None
        return env.image.name if env is not None and env.bl_idname == "ShaderNodeTexEnvironment" else ""

    shared = dict(use_map=True, map=bitmap, map_issue="", background=(0.0, 1.0, 0.0))
    with _environment(renderer=classids.SCANLINE_RENDERER), _sky_folder(False) as broken, _sky_folder(True) as folder:
        for where, how in ((fixtures, "is not found"), (broken, "does not load")):
            lost = "light: its texture fixture_sky.png %s: " % how
            body, world = _import(["environment_owner"], where), bpy.context.scene.world
            check("a Skylight's map whose image %s: its color by its multiplier, a line" % how,
                  world.name == "FixtureOwnerSkyLight" and said in body and
                  _is_lit(world, {"diffuse": tuple(c * 1.2 * value for c in sky)}) and
                  body.count("FixtureOwnerSkyLight: %sits color is used" % lost) == 1, body[:900])
            with _environment(**shared), _skylights(mode=lights.SKY_ENVIRONMENT):
                body, world = _import(["environment_owner"], where), bpy.context.scene.world
            check("the environment's map a Skylight takes, whose image %s: the background color for both, a line each"
                  % how, world.name == "Environment" and
                  _is_lit(world, {"diffuse": (0.0, 1.2 * value, 0.0), "glossy": (0.0, value, 0.0)}) and
                  all(body.count("%s: %sthe background color is used" % (label, lost)) == 1
                      for label in ("environment", "FixtureOwnerSkyLight")), body[:900])
        body, world = _import(["environment_owner"], folder), bpy.context.scene.world
        node = _background(world, "diffuse")
        links = node.inputs["Color"].links
        mix = links[0].from_node if links else None
        made = mix is not None and mix.bl_idname == "ShaderNodeVectorMath" and mix.operation == 'MULTIPLY_ADD'
        check("a Skylight's map at 70 %: over 30 % of its color, by its multiplier",
              made and said in body and drawn(mix.inputs[0]).startswith("fixture_sky.png") and
              close(tuple(mix.inputs[1].default_value), (0.7,) * 3, 1e-6) and
              close(tuple(mix.inputs[2].default_value), tuple(0.3 * c for c in sky), 1e-5) and
              abs(node.inputs["Strength"].default_value - 1.2 * value) < 1e-5, body[:900])
        with _environment(**shared), _skylights(mode=lights.SKY_ENVIRONMENT):
            body, world = _import(["environment_owner"], folder), bpy.context.scene.world
        seen = {ray: _background(world, ray) for ray in RAYS}
        check("the environment's map a Skylight takes: the whole map for every ray, by the multiplier for diffuse ones",
              all(drawn(n.inputs["Color"]).startswith("fixture_sky.png") for n in seen.values()) and
              abs(seen["diffuse"].inputs["Strength"].default_value - 1.2 * value) < 1e-5 and
              abs(seen["glossy"].inputs["Strength"].default_value - value) < 1e-5 and
              "\nWorld: the environment map (camera, glossy and transmission rays), the Skylight FixtureOwnerSkyLight "
              "(diffuse rays), in place of" in body, body[:900])


def check_world_split():
    """environment_dome: the invisible dome lights and is reflected, camera and transmission rays see the background."""
    body = _import(["environment_dome"])
    world = bpy.context.scene.world
    made = world is not None and world.name == "FixtureEnvDome"
    check("environment_dome: the World is named after the dome", made, world.name if world else "none")
    check("environment_dome: the report names both sources",
          "\nWorld: the dome light FixtureEnvDome (diffuse and glossy rays), "
          "the background color (camera and transmission rays), in place of %s (kept)\n" % USER_WORLD in body,
          body[:900])
    if not made:
        return
    value = DEFAULT_UNIT * _strength()
    back, dome = (200, 90, 40), (120, 170, 255)
    want = {"camera": _shown(back, value), "transmission": tuple(c * value for c in _linear(back)),
            "diffuse": tuple(c * 1.6 * value for c in _linear(dome))}
    want["glossy"] = want["diffuse"]
    got = {ray: _light(_background(world, ray)) for ray in RAYS}
    check("environment_dome: each ray's source by color and strength", all(close(got[r], want[r], 1e-5) for r in RAYS),
          "%s | %s" % (got, want))
    check("environment_dome: every ray sees the World", _visible(world) == (True, True, True), str(_visible(world)))


def _source(name, color, **changes):
    from maxdrop.convert import lights
    return lights.WorldSource(None, name, color, 1.0, **changes)


def check_split_tree():
    """make_split_world of made-up sources: a textured, shown hemisphere the camera and diffuse rays see, two colors for
    glossy and transmission; and one whose diffuse rays nothing feeds."""
    from maxdrop.build import world as build_world
    from maxdrop.convert import environment, lights, texmaps
    empty_scene()
    image = bpy.data.images.new("SplitHalf", 8, 4, float_buffer=True)
    sky, mirror, glass = _source("Sky", (1, 1, 1), hemisphere=True), _source("M", (0, 1, 0)), _source("T", (0, 0, 1))
    sky.texture = lights.DomeTexture(texmaps.Image(1, "half.exr", "half.exr", colorspace=texmaps.LINEAR, gamma=1.0),
                                     shown=True)
    wd = environment.WorldDescription(sky, sky, sky, mirror, glass)
    world = build_world.make_split_world(wd, [image if s is sky else None for s in wd.sources()], 1.0)
    got = {ray: _background(world, ray) for ray in RAYS}
    masked = [n.inputs["Strength"].is_linked and n.inputs["Color"].is_linked for n in (got["camera"], got["diffuse"])]
    check("split World: camera rays the shown texture, diffuse the texture, both under the hemisphere's mask",
          got["camera"].name == build_world.CAMERA_BACKGROUND and got["diffuse"] != got["camera"] and all(masked),
          "%s %s" % ({r: n.name for r, n in got.items()}, masked))
    check("split World: glossy and transmission rays their own colors",
          (_light(got["glossy"]), _light(got["transmission"])) == ((0, 1, 0), (0, 0, 1)),
          str([_light(got[r]) for r in ("glossy", "transmission")]))
    world = build_world.make_split_world(environment.WorldDescription(mirror, glass, None, mirror, glass), [None] * 2)
    check("split World: diffuse rays without a source are off, the others keep theirs",
          _visible(world) == (True, False, True) and
          [_light(_background(world, r)) for r in ("camera", "glossy", "transmission")] ==
          [(0, 0, 1), (0, 1, 0), (0, 0, 1)], str(_visible(world)))
    bpy.data.images.remove(image)


def check_world_undo():
    """environment_dome: undo() of a finished run, a build that fails after the World is made, and a World that cannot
    be built (a line, the scene imported): the World before is back or still there, nothing left of the new one."""
    from maxdrop import pipeline
    from maxdrop.build import world as build_world
    path = _path("environment_dome")
    empty_scene()
    before = _state()
    run = _cancel_run([path])
    for _ in run.steps():
        pass
    made = bpy.context.scene.world is not None and bpy.context.scene.world.name == "FixtureEnvDome"
    run.undo()
    check("split World undo: the World before is back without a fake user, nothing made",
          made and _state() == before and not bpy.data.worlds[USER_WORLD].use_fake_user, "%s | %s" % (_state(), before))

    empty_scene()
    before = _state()
    make_world, split = pipeline._make_world, build_world.make_split_world

    def failing(*args, **kwargs):
        make_world(*args, **kwargs)
        raise RuntimeError("maxdrop test: build fails after the World")

    def refused(*args, **kwargs):
        split(*args, **kwargs)
        raise RuntimeError("maxdrop test: no World")

    pipeline._make_world = failing
    failed = ""
    try:
        for _ in _cancel_run([path]).steps():
            pass
    except Exception as e:  # the runner may wrap it
        failed = str(e)
    finally:
        pipeline._make_world = make_world
    check("split World undo: a build that fails after the World puts the World before back, nothing made",
          "maxdrop test" in failed and _state() == before and not bpy.data.worlds[USER_WORLD].use_fake_user,
          "%s | %s | %s" % (failed, _state(), before))

    build_world.make_split_world = refused
    try:
        body = _import(["environment_dome"])
    finally:
        build_world.make_split_world = split
    check("split World not built: the scene is imported, its World kept, the report says why",
          bpy.context.scene.world.name == USER_WORLD and len(bpy.data.worlds) == 1 and len(bpy.data.objects) > 0 and
          "maxdrop test: no World" in body and "\nWorld:" not in body, body[:900])


def check_world_two_files():
    """The first file of a run that gives a World gives it, a dome's, a background's or a Skylight's; the later one's is
    a line."""
    earlier = "an earlier file of this import gave the World"
    for names, world, line in (
            (("environment_vray_color", "vray_dome"), "Environment",
             "FixtureDome: light: dome light not imported: %s (Environment)" % earlier),
            (("vray_dome", "environment_vray_color"), "FixtureDome",
             "environment: light: the background color not imported: %s (FixtureDome)" % earlier),
            (("environment_vray_color", "environment_sky"), "Environment",
             "FixtureSkyLight: light: the Skylight FixtureSkyLight not imported: %s (Environment)" % earlier),
            (("box_poly_standard", "environment_vray_color"), "Environment", "")):
        body = _import(names)
        got = sorted(w.name for w in bpy.data.worlds)
        check("%s, then %s: the World is %s" % (names + (world,)), bpy.context.scene.world.name == world and
              got == sorted((world, USER_WORLD)) and line in body, "%s | %s" % (got, body[-900:]))
