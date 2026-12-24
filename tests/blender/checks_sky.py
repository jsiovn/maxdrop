# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The Sky Texture node compat.sky_texture makes, on the Blender that runs the tests, and the World of a VRaySky."""
import math

import bpy

from .checks_world import _background, _environment, _import, _is_lit, _linear, _strength, _visible, DEFAULT_UNIT, RAYS
from .core import check, close
from .tables import USER_WORLD


def check_sky_texture():
    """compat.sky_texture on a World's tree: each model it can be asked for is the one this version has, without a note,
    with every value of the measurement (docs/FORMAT.md, "Blender's Sky Texture, measured") in place of the version's
    default, and its sun over -X +Y; a sun below the horizon is on it for Preetham and Hosek / Wilkie. For each model
    taken out of the node's own list, the one that stands in is in the list, the node takes it and the note names
    both."""
    from maxdrop import compat
    from maxdrop.build import sky
    new = bpy.app.version >= (5, 0, 0)
    haze, other_haze = ("aerosol_density", "dust_density") if new else ("dust_density", "aerosol_density")
    physical = "SINGLE_SCATTERING" if new else "NISHITA"
    world = bpy.data.worlds.new("SkyTexture")
    try:
        tree = compat.node_tree(world)
        plain = tree.nodes.new("ShaderNodeTexSky")
        models = [item.identifier for item in plain.bl_rna.properties["sky_type"].enum_items]
        check("sky texture: this version's haze", hasattr(plain, haze) and not hasattr(plain, other_haze))
        check("sky texture: every model of this version is known to the helper and measured",
              set(models) <= set(compat._SKY_NAMES) and all(sky.irradiance(m, 45) > 0.0 for m in models), str(models))
        for wanted, expected in (("PREETHAM", "PREETHAM"), ("HOSEK_WILKIE", "HOSEK_WILKIE"),
                                 (compat.SKY_PHYSICAL, physical)):
            node, used, notes = compat.sky_texture(tree, wanted, (-1.0, math.sqrt(3.0), 2.0 / math.sqrt(3.0)), 3.5, 0.6)
            label = "sky texture (%s)" % wanted.lower()
            check(label + ": the model, no note", (used, node.sky_type, notes) == (expected, expected, []),
                  "%s %s %s" % (used, node.sky_type, notes))
            check(label + ": the sun 30 degrees up, 30 from +Y toward -X, no disc",
                  close((node.sun_elevation, node.sun_rotation), (math.pi / 6, -math.pi / 6), 1e-6) and
                  close(node.sun_direction, (-math.sqrt(3.0) / 4, 0.75, 0.5), 1e-6) and node.sun_disc is False,
                  "%s %s %s" % (node.sun_elevation, node.sun_rotation, tuple(node.sun_direction)))
            values = {"altitude": 0.0, "air_density": 1.0, haze: 1.0, "ozone_density": 1.0, "sun_intensity": 1.0,
                      "sun_size": plain.sun_size}
            values.update({"turbidity": plain.turbidity, "ground_albedo": plain.ground_albedo} if used == physical else
                          {"turbidity": 3.5, "ground_albedo": 0.6})
            check(label + ": the values it was measured at",
                  all(math.isclose(getattr(node, name), value, abs_tol=1e-6) for name, value in values.items()),
                  str({name: getattr(node, name) for name in values}))
            low, _, notes = compat.sky_texture(tree, wanted, (-1.0, 0.0, -1.0))
            z, count = (-math.sqrt(0.5), 0) if used == physical else (0.0, 1)
            check(label + ": a sun 45 degrees below the horizon toward -X",
                  close((low.sun_elevation, low.sun_rotation), (-math.pi / 4, -math.pi / 2), 1e-6) and
                  close(low.sun_direction, (-math.sqrt(1.0 - z * z), 0.0, z), 1e-6) and len(notes) == count,
                  "%s %s %s %s" % (low.sun_elevation, low.sun_rotation, tuple(low.sun_direction), notes))
            left = [m for m in models if m != wanted and (wanted != compat.SKY_PHYSICAL or m not in sky.PHYSICAL)]
            used, note = compat.sky_type(wanted, left)
            node.sky_type = used
            check(label + ": without it another model of this version, said in a note",
                  used in left and node.sky_type == used and "its %s sky is used" % compat._SKY_NAMES[used] in note,
                  "%s %s" % (used, note))
    finally:
        bpy.data.worlds.remove(world)


def _physical():
    return ("SINGLE_SCATTERING", "Single Scattering") if bpy.app.version >= (5, 0, 0) else ("NISHITA", "Nishita")


def _sky_node(background):
    """The Sky Texture that colors a Background, None without one."""
    links = background.inputs["Color"].links
    node = links[0].from_node if links else None
    return node if node is not None and node.bl_idname == "ShaderNodeTexSky" else None


def _toward(node, light):
    """Whether the node's sun stands where the imported sun light shines from, for both kinds of models."""
    x, y, z = light.matrix_world.to_3x3().col[2].normalized()
    return close(node.sun_direction, (x, y, z), 1e-5) and close(
        (node.sun_elevation, math.cos(node.sun_rotation), math.sin(node.sun_rotation)),
        (math.asin(z), y / math.hypot(x, y), x / math.hypot(x, y)), 1e-5)


def check_world_sky():
    """daylight_vray: every ray sees one Sky Texture of this version's physical model, its sun where the VRaySun is
    (with another Forward too), as bright on the ground as V-Ray's sky of that height by the sun's multiplier 0.6.
    lights_standard (Scanline): the camera, mirrors and glass see the sky, the Skylight lights."""
    from maxdrop.build import sky
    from maxdrop.convert import vraysky
    model, name = _physical()
    for options in ({}, {"axis_forward": 'X'}):
        body, world = _import(["daylight_vray"], **options), bpy.context.scene.world
        seen = {_background(world, ray) for ray in RAYS}
        node = _sky_node(next(iter(seen))) if world.name == "Environment" and len(seen) == 1 else None
        label = ("daylight_vray %s" % (options or "")).strip()
        check(label + ": its VRaySky is the World of every ray, a Sky Texture of this version's physical model",
              node is not None and node.sky_type == model and node.sun_disc is False and
              _visible(world) == (True, True, True), "%s %d %s" % (world.name, len(seen), node and node.sky_type))
        if node is None:
            continue
        check(label + ": its sun is where the VRaySun is", _toward(node, bpy.data.objects["FixtureDaySun"]),
              "%s %s" % (tuple(node.sun_direction), bpy.data.objects["FixtureDaySun"].matrix_world))
        strength = next(iter(seen)).inputs["Strength"].default_value
        want = 0.6 * DEFAULT_UNIT * _strength() * sky.matching(model, vraysky.FLOORS[4], 15.008)
        pixel = strength * sky.irradiance(model, 15.008) / math.pi  # of a white floor: V-Ray's at 10 and 20 degrees
        check(label + ": V-Ray's light on the ground",
              abs(strength - want) < 1e-4 and 0.6 * 4.957 < pixel < 0.6 * 7.911,
              "%s %s %s" % (strength, want, pixel))
        check(label + ": the report names the model",
              "\nWorld: the VRaySky as Blender's %s sky, in place of %s (kept)\n" % (name, USER_WORLD) in body and
              body.count("environment: light: %s" % vraysky.STANDS_IN % "PRG Clear Sky") == 1 and
              "not imported yet" not in body, body[:900])
    body, world = _import(["lights_standard"]), bpy.context.scene.world
    nodes = [_sky_node(_background(world, ray)) for ray in ("camera", "glossy", "transmission")]
    said = "\nWorld: the VRaySky as Blender's %s sky (camera, glossy and transmission rays), " % name
    lit = tuple(c * 0.7 * DEFAULT_UNIT * _strength() for c in _linear((0.95 * 255.0, 0.95 * 255.0, 255.0)))
    check("lights_standard: the camera, mirrors and glass see its VRaySky, the Skylight lights",
          None not in nodes and len(set(nodes)) == 1 and _toward(nodes[0], bpy.data.objects["StdSun"]) and
          _is_lit(world, {"diffuse": lit}) and
          said + "the Skylight StdSky (diffuse rays), in place of" in body, body[:900])


def check_world_sky_not_made():
    """daylight_vray after a file that gave the World, and with a World that cannot be built: the report does not say
    what the World makes of the sky."""
    from maxdrop.build import world as build_world
    make_world = build_world.make_world

    def refused(*args, **kwargs):
        make_world(*args, **kwargs)
        raise RuntimeError("maxdrop test: no World")

    body = _import(["environment_vray_color", "daylight_vray"])
    check("a VRaySky after a file that gave the World: one line",
          "environment: light: the VRaySky not imported: an earlier file of this import gave the World" in body and
          "its physical sky is used" not in body, body[-900:])
    build_world.make_world = refused
    try:
        body = _import(["daylight_vray"])
    finally:
        build_world.make_world = make_world
    check("a VRaySky whose World is not built: one line, the scene's World kept",
          "maxdrop test: no World" in body and "its physical sky is used" not in body and
          bpy.context.scene.world.name == USER_WORLD, body[:900])


def check_world_sky_manual():
    """environment_sky read as with Use Map on: the sun of its manual node, its own Hosek / Wilkie, turbidity, ground
    albedo and multiplier; a turbidity the model does not have is the node's limit, said in the report."""
    from maxdrop.convert import vraysky
    for turbidity in (5.0, 20.0):
        read = vraysky._values

        def changed(*args, turbidity=turbidity, read=read):
            values, node, issues = read(*args)
            return dict(values, turbidity=turbidity), node, issues

        vraysky._values = changed
        try:
            with _environment(use_map=True):
                body, world = _import(["environment_sky"]), bpy.context.scene.world
        finally:
            vraysky._values = read
        back = _background(world, "camera")
        node, used = _sky_node(back), min(turbidity, 10.0)
        want = 0.03 * DEFAULT_UNIT * _strength() * 181.6  # V-Ray's Hosek over Blender's
        label = "environment_sky in use, turbidity %g: " % turbidity
        check(label + "Hosek / Wilkie of its own values, the manual node's sun",
              node is not None and node.sky_type == "HOSEK_WILKIE" and
              close((node.turbidity, node.ground_albedo), (used, 50.0 / 255.0), 1e-5) and
              _toward(node, bpy.data.objects["FixtureSkySun"]) and
              math.isclose(back.inputs["Strength"].default_value, want, rel_tol=0.01),
              "%s %s" % (node and (node.sky_type, node.turbidity, node.ground_albedo, tuple(node.sun_direction)),
                         back.inputs["Strength"].default_value))
        said = "environment: light: the VRaySky: a turbidity of 20 is outside the 2 to 10 MaxDrop uses"
        check(label + "the report",
              "World: the VRaySky as Blender's Hosek / Wilkie sky (camera" in body and
              body.count(said) == (turbidity > 10.0) and "the VRaySky's horizon offset 2 is not imported" in body,
              body[:900])
