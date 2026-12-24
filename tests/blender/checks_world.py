# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks of the World made from the environment's background color, alone or beside a dome light
(convert.environment, build.world): the fixtures through the operator, a World of a source per kind of ray (its tree
and its renders), undo and failures, two files in one run."""
import math
import os
import shutil
import tempfile

import bpy

from .core import check, close, empty_scene, ROOT
from .checks_builder_inputs import _render_mean
from .nodes import _cancel_run, _state
from .tables import USER_WORLD

DEFAULT_UNIT = 1500.0 / (683.0 * math.pi)  # W/m2/sr of the background color 1 (docs/FORMAT.md, "Environment")
# kind of ray -> the Light Path outputs that are 1 for it (Cycles)
RAYS = {"camera": ("Is Camera Ray",), "diffuse": ("Is Diffuse Ray",), "glossy": ("Is Glossy Ray", "Is Reflection Ray"),
        "transmission": ("Is Glossy Ray", "Is Transmission Ray")}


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


def _import(names):
    """Import fixtures into an emptied scene in one run: the report's text."""
    empty_scene()
    folder = os.path.join(ROOT, "tests", "fixtures")
    bpy.ops.import_scene.maxdrop(filepath=_path(names[0]), directory=folder,
                                 files=[{"name": n + ".max"} for n in names])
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


def check_split_render():
    """A World of a source per kind of ray rendered by Cycles: diffuse 0.2, glossy 0.4, transmission 0.6, camera 0.8,
    each seen by the surface (or the empty sky) of its kind; and by EEVEE, whose mirrors and glass both show the glossy
    source (diffuse light too in 4.x: docs/SUPPORT.md)."""
    from maxdrop import compat
    from maxdrop.build import world as build_world
    from maxdrop.convert import environment
    empty_scene()
    scene = bpy.context.scene
    scratch = tempfile.mkdtemp(prefix="maxdrop-world-split-")
    diffuse, glossy, through, seen = (_source(n, (v, v, v))
                                      for n, v in (("D", 0.2), ("G", 0.4), ("T", 0.6), ("C", 0.8)))
    kinds = (("diffuse", "ShaderNodeBsdfDiffuse", 0.0), ("mirror", "ShaderNodeBsdfGlossy", 0.0),
             ("rough mirror", "ShaderNodeBsdfGlossy", 0.4), ("glass", "ShaderNodeBsdfRefraction", 0.0),
             ("rough glass", "ShaderNodeBsdfRefraction", 0.4), ("sky", None, 0.0))
    engines = (("CYCLES", (0.2, 0.4, 0.4, 0.6, 0.6, 0.8)),
               ("BLENDER_EEVEE", (0.2, 0.4, 0.4, 0.4, 0.4, 0.8)) if bpy.app.version >= (5, 0, 0) else
               ("BLENDER_EEVEE_NEXT", (None, 0.4, 0.4, 0.4, 0.4, 0.8)))
    try:
        scene.world = build_world.make_split_world(
            environment.WorldDescription(diffuse, seen, diffuse, glossy, through), [None] * 4)
        mesh = bpy.data.meshes.new("SplitFloor")
        mesh.from_pydata([(-50, -50, 0), (50, -50, 0), (50, 50, 0), (-50, 50, 0)], [], [(0, 1, 2, 3)])
        floor = bpy.data.objects.new("SplitFloor", mesh)
        scene.collection.objects.link(floor)
        cam = bpy.data.objects.new("SplitCamera", bpy.data.cameras.new("SplitCamera"))
        cam.location = (0.0, 0.0, 1.0)
        scene.collection.objects.link(cam)
        scene.render.resolution_x = scene.render.resolution_y = 8
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = 'OPEN_EXR'
        scene.render.image_settings.color_depth = '32'
        scene.view_settings.view_transform = 'Standard'
        for engine, wants in engines:
            scene.render.engine = engine
            if engine == 'CYCLES':
                scene.cycles.samples = 64
                scene.cycles.use_denoising = False
            else:
                scene.eevee.taa_render_samples = 16
            for (name, kind, roughness), want in zip(kinds, wants):
                floor.hide_render = kind is None
                if kind is not None:
                    mat = bpy.data.materials.new("Split " + name)
                    tree = compat.node_tree(mat)
                    tree.nodes.clear()
                    surface = tree.nodes.new(kind)
                    surface.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
                    if "Roughness" in surface.inputs:
                        surface.inputs["Roughness"].default_value = roughness
                    if "IOR" in surface.inputs:
                        surface.inputs["IOR"].default_value = 1.0
                    tree.links.new(surface.outputs[0],
                                   tree.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
                    mat.use_raytrace_refraction = True
                    mesh.materials.clear()
                    mesh.materials.append(mat)
                if want is None:
                    continue
                got = _render_mean(scene, cam, os.path.join(scratch, "split.exr"))
                check("split World rendered, %s: %s sees %g" % (engine, name, want), abs(got - want) <= 0.02,
                      "%.4f" % got)
    finally:
        empty_scene()
        shutil.rmtree(scratch, ignore_errors=True)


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
    """The first file of a run that gives a World gives it, a dome's or a background's; the later one's is a line."""
    earlier = "an earlier file of this import gave the World"
    for names, world, line in (
            (("environment_vray_color", "vray_dome"), "Environment",
             "FixtureDome: light: dome light not imported: %s (Environment)" % earlier),
            (("vray_dome", "environment_vray_color"), "FixtureDome",
             "environment: light: the background color not imported: %s (FixtureDome)" % earlier),
            (("box_poly_standard", "environment_vray_color"), "Environment", "")):
        body = _import(names)
        got = sorted(w.name for w in bpy.data.worlds)
        check("%s, then %s: the World is %s" % (names + (world,)), bpy.context.scene.world.name == world and
              got == sorted((world, USER_WORLD)) and line in body, "%s | %s" % (got, body[-900:]))
