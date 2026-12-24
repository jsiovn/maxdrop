# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The World of a scene saved with Corona current: Corona's own environment and its overrides, a CoronaSky."""
import contextlib
import math
from unittest import mock

import bpy

from .checks_sky import _physical, _sky_node, _toward

from .checks_world import (
    _background, _broken_map, _environment, _import, _is_lit, _light, _linear, _shown, _strength, _visible, RAYS,
)
from .core import check, close
from .tables import USER_WORLD


def check_world_corona():
    """corona_lights: bg.source 1, bg.color (30, 60, 90) and the three overrides, each its own rays', a white one 1
    W/m2/sr; the CoronaSky in 3ds Max's slot is not in use."""
    body, world = _import(["corona_lights"]), bpy.context.scene.world
    made = world is not None and world.name == "Environment"
    check("corona_lights: Corona's own environment is the World", made, world.name if world else "none")
    if not made:
        return
    want = {ray: tuple(c * _strength() for c in _linear(swatch)) for ray, swatch in (
        ("diffuse", (30, 60, 90)), ("glossy", (60, 90, 30)), ("transmission", (10, 70, 130)))}
    want["camera"] = _shown((90, 30, 60), _strength())
    check("corona_lights: each kind of ray its color x Light Strength, the camera's as stored",
          _is_lit(world, want) and _visible(world) == (True, True, True),
          str({ray: (_light(_background(world, ray)), want[ray]) for ray in RAYS}))
    check("corona_lights: the report names each source and its rays, the Checker it leaves, not the sky",
          "\nWorld: Corona's environment color (diffuse rays), Corona's direct visibility override (camera rays), "
          "Corona's reflections override (glossy rays), Corona's refractions override (transmission rays), in place of "
          "%s (kept)\n" % USER_WORLD in body and
          body.count("environment: light: the map of Corona's reflections override is a Checker: not imported yet") == 1
          and "CoronaSky" not in body, body[:1400])


def check_world_corona_lightmix():
    """corona_lights read as LightMix's multiple maps, of which it lists 2: no source, the overrides twice as bright."""
    from maxdrop.convert import environment
    with mock.patch.object(environment, "FROM_LIGHTMIX", 1), mock.patch.object(environment, "FROM_CORONA", 2):
        body, world = _import(["corona_lights"]), bpy.context.scene.world
    want = {ray: tuple(2.0 * c * _strength() for c in _linear(swatch)) for ray, swatch in (
        ("glossy", (60, 90, 30)), ("transmission", (10, 70, 130)))}
    want["camera"] = _shown((90, 30, 60), 2.0 * _strength())
    check("LightMix's multiple maps: the overrides, once per map, no diffuse light, a line",
          world.name != USER_WORLD and _is_lit(world, want) and _visible(world) == (True, False, True) and
          body.count(environment.LIGHTMIX) == 1,
          "%s %s" % (world.name, body[:900]))


def check_world_corona_map():
    """environment_vray_map read as Corona's own environment: its Bitmap at 1 W/m2/sr; without its image the color."""
    from maxdrop.reader import classids
    corona = dict(renderer=classids.CORONA_RENDERER, own=True)
    with _environment(**corona):
        body, world = _import(["environment_vray_map"]), bpy.context.scene.world
    back = _background(world, "diffuse") if world.name == "Environment" else None
    check("Corona's own environment map is the World of every ray at its strength",
          back is not None and {_background(world, ray) for ray in RAYS} == {back} and
          back.inputs["Color"].links and abs(back.inputs["Strength"].default_value - _strength()) < 1e-5 and
          "\nWorld: Corona's environment map, in place of" in body, body[:900])
    with _broken_map("environment_vray_map") as folder, _environment(**corona):
        body, world = _import(["environment_vray_map"], folder), bpy.context.scene.world
    back = _background(world, "diffuse") if world.name == "Environment" else None
    light = tuple(c * _strength() for c in _linear((200, 120, 40)))
    check("Corona's own environment map that does not load: Corona's environment color, a line",
          back is not None and close(_light(back), light, 1e-5) and
          body.count("does not load: Corona's environment color is used") == 1 and
          "\nWorld: Corona's environment color, in place of" in body, body[:900])


@contextlib.contextmanager
def _sky_values(**changes):
    """What an import reads as the CoronaSky's values, changed."""
    from maxdrop.convert import vraysky
    read = vraysky.held

    def changed(*args):
        return dict(read(*args), **changes)

    vraysky.held = changed
    try:
        yield
    finally:
        vraysky.held = read


def check_world_corona_sky():
    """corona_environment: every ray sees one Sky Texture, Hosek / Wilkie with the CoronaSky's turbidity and ground
    color, its sun where the CoronaSun is (with another Forward too), at the strength that gives Corona's ground. As PRG
    Clear Sky: this version's physical sky."""
    from maxdrop.build import sky
    from maxdrop.convert import coronasky
    model, name = _physical()
    for label, options, changes, asked, called in (
            ("corona_environment", {}, {}, "HOSEK_WILKIE", "Hosek / Wilkie"),
            ("corona_environment, Forward X", {"axis_forward": 'X'}, {}, "HOSEK_WILKIE", "Hosek / Wilkie"),
            ("corona_environment as PRG Clear Sky", {}, {"sky_model": 3}, model, name)):
        with _sky_values(**changes):
            body, world = _import(["corona_environment"], **options), bpy.context.scene.world
        seen = {_background(world, ray) for ray in RAYS} if world.name == "Environment" else set()
        back = next(iter(seen)) if len(seen) == 1 else None
        node = _sky_node(back) if back is not None else None
        check(label + ": its CoronaSky is the World of every ray, a Sky Texture without a disc",
              node is not None and node.sky_type == asked and node.sun_disc is False and
              _visible(world) == (True, True, True), "%s %d %s" % (world.name, len(seen), node and node.sky_type))
        if node is None:
            continue
        check(label + ": its sun is where the CoronaSun is", _toward(node, bpy.data.objects["FixtureCrnDaySun"]) and
              abs(math.degrees(node.sun_elevation) - 20.0) < 0.05, str(tuple(node.sun_direction)))
        if not changes:
            check(label + ": its turbidity and ground color",
                  close((node.turbidity, node.ground_albedo), (3.5, 230.0 / 765.0), 1e-5),
                  "%s %s" % (node.turbidity, node.ground_albedo))
        strength = back.inputs["Strength"].default_value
        want = 0.7 * _strength() * sky.matching(asked, coronasky.FLOORS[changes.get("sky_model", 2)],
                                                math.degrees(node.sun_elevation), 3.5)
        if changes:  # PRG's light over a ground of 0.301, 20 degrees at turbidity 3.5
            want *= 1.0 + 0.277 * (230.0 / 765.0 - 0.2) / 0.8 * (1.0 - 0.33 * 1.0 / 2.39)
        check(label + ": Corona's light on the ground", math.isclose(strength, want, rel_tol=1e-4),
              "%s %s" % (strength, want))
        check(label + ": the report names the model and what is left out",
              "\nWorld: the CoronaSky as Blender's %s sky, in place of %s (kept)\n" % (called, USER_WORLD) in body and
              body.count("environment: light: %s" % coronasky.STANDS_IN % "PRG Clear Sky") == bool(changes) and
              "environment: light: the CoronaSky's altitude 300 is not imported" in body and
              "environment: light: the CoronaSky's horizon blur 0.1 is not imported" in body, body[:1400])


def check_world_corona_sky_low():
    """A turbidity Blender's model does not have is said of the CoronaSky, not of a VRaySky."""
    with _sky_values(turbidity=1.7):
        body = _import(["corona_environment"])
    check("a CoronaSky of turbidity 1.7: the node's limit, a line that names it",
          body.count("environment: light: the CoronaSky: a turbidity of 1.7 is outside the 2 to 10") == 1 and
          "VRaySky" not in body, body[:1200])
