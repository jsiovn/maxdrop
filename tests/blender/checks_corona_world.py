# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The World of a scene saved with Corona current: Corona's own environment and its overrides."""
import bpy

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
