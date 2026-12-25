# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks of the displacement modifiers of an import (maxdrop-r9a.18): what each displaced node's evaluated mesh does
against the heights the renderers gave (<name>.heights.jsonl) and against the rule."""
import gc
import json
import os
import shutil
import tempfile
from unittest import mock

import bpy

from .checks_displace import _png, RGB, SIZE
from .checks_objects import undisplaced
from .core import check, empty_scene, ROOT, world_of
from .nodes import described

IMAGE = "fixture_heights.png"
GREYS = (0, 64, 128, 192, 255)  # of fixture_heights.png: five bands along U, 32 pixels each
TOLERANCE = 0.05  # scene units: the renderers' heights are read from a depth image
RULE = 5e-4  # of the Strength: the color ramp's table
RATIO = {"FixtureDVUneven": 2.0 / 1.5}  # V-Ray over an uneven scale, a note in the report: its Z over the mean of three
TILES = {"FixtureDVType0Channel": 2.0}  # the Bitmap's own tiling along U, about its middle
FIXTURES = ("displacement_vray", "displacement_vray_dense", "displacement_corona", "displacement_corona_dense")


def _evaluated(ob):
    """([(position, normal)], {vertex: its UVs per layer name}) of ob's evaluated mesh, in its own space."""
    bpy.context.view_layer.update()
    mesh = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    uvs = {}
    for layer in mesh.uv_layers:
        for loop, d in zip(mesh.loops, layer.data):
            uvs.setdefault(loop.vertex_index, {}).setdefault(layer.name, set()).add(
                (round(d.uv[0], 5), round(d.uv[1], 5)))
    return [(v.co.copy(), v.normal.copy()) for v in mesh.vertices], uvs


def _band(name, uvs):
    """The grey band a vertex reads, None on the border of two (the image is interpolated there) or of two UVs."""
    if len(uvs) != 1:
        return None
    u = (next(iter(uvs))[0] - 0.5) * TILES.get(name, 1.0) + 0.5
    at = (u % 1.0) * len(GREYS)
    return int(at) if 0.05 < at % 1.0 < 0.95 else None


def check_displaced(name, desc, obs, meters):
    """Each displaced node of fixture name (desc: its wired description, obs its objects): the modifiers end with the
    simple subdivision and the Displace; each vertex moves by the rule along its normal; the flat top moves by the
    measured heights within TOLERANCE, on every band."""
    with open(os.path.join(ROOT, "tests", "fixtures", name + ".heights.jsonl"), encoding="ascii") as f:
        heights = {r["node"]: r for r in map(json.loads, f)}
    built = 0
    for node, ob in zip(desc.nodes, obs):
        md = node.converted[-1] if node.converted else None
        if md is None or md.kind != "DISPLACE":
            check("%s/%s: no Displace" % (name, node.name), not any(m.type == 'DISPLACE' for m in ob.modifiers))
            continue
        built += 1
        _check_node("%s/%s" % (name, node.name), node, ob, md, heights.get(node.name, {}), meters)
    check("%s: a displaced node" % name, built > 0, str(built))


def _check_node(label, node, ob, md, want, meters):
    settings, d = dict(md.settings), md.displace
    kinds = [m.type for m in ob.modifiers][-2:]
    check(label + ": the Displace last, its subdivision below it", kinds[-1:] == ['DISPLACE'] and (
        d is None or d.density is None or kinds == ['SUBSURF', 'DISPLACE'] and ob.modifiers[-2].subdivision_type
        == 'SIMPLE' and (ob.modifiers[-2].levels, ob.modifiers[-2].render_levels) == tuple(d.density)), str(kinds))
    with undisplaced(ob, ('DISPLACE',)):
        before, uvs = _evaluated(ob)
    after, _uvs = _evaluated(ob)
    world = world_of(ob).to_3x3()
    worst, heights = 0.0, {}
    for i, ((a, normal), (b, _normal)) in enumerate(zip(before, after)):
        if d is None or d.image is None:
            band, value = 0, 1.0
        else:
            band = _band(node.name, uvs.get(i, {}).get(d.uv_layer, ()))
            if band is None:
                continue
            value = (GREYS[band] / 255.0) ** 2.2
            if d.limits:
                value = min(max(value, d.limits[0]), d.limits[1])
        move = (value - settings["mid_level"]) * settings["strength"]
        worst = max(worst, (b - a - normal * move).length / meters)
        if normal.z > 0.9999:  # the top, not its rim, where a normal leans outward
            heights.setdefault(band, []).append((world @ (b - a)).z / meters)
    check(label + ": the evaluated mesh keeps its vertices, moved by the rule along their normals",
          len(before) == len(after) and bool(heights) and worst
          < RULE * abs(settings["strength"]) / meters + 1e-5, "%d, %d, %g" % (len(before), len(after), worst))
    if "not_measured" in want:
        return
    bands = want["bands"] if "bands" in want else [want["move"]]
    bands = [b * RATIO.get(node.name, 1.0) for b in bands]
    off = max((abs(h - bands[band]) for band, found in heights.items() for h in found), default=1.0)
    check(label + ": its top moves by the measured heights, every band", len(heights) == len(bands)
          and off < TOLERANCE, "%s vs %s" % ([round(sum(heights[k]) / len(heights[k]), 3) for k in sorted(heights)],
                                              bands))


def check_displacement_failures():
    """A build that fails after the modifiers leaves no texture and no image behind; an image file that does not load
    leaves the modifier out with a line, the file among those not found; without UV maps, and without materials."""
    from maxdrop.build import emitters, report
    from maxdrop.convert import displace

    def text():
        return bpy.data.texts[report.TEXT_NAME].as_string()

    def displaces():
        """How many Displace modifiers there are."""
        return sum(m.type == 'DISPLACE' for ob in bpy.data.objects for m in ob.modifiers)
    path = os.path.join(ROOT, "tests", "fixtures", "displacement_corona.max")
    empty_scene()
    kept = {kind: set(getattr(bpy.data, kind)) for kind in ("textures", "images", "meshes", "materials")}
    seen = []

    def fail(*_args):
        seen.append(len(set(bpy.data.textures) - kept["textures"]))
        raise RuntimeError("a build that fails")
    try:
        with mock.patch.object(emitters, "spread", fail):
            bpy.ops.import_scene.maxdrop(filepath=path)
    except RuntimeError:
        pass
    left = {kind: set(getattr(bpy.data, kind)) - was for kind, was in kept.items()}
    check("displacement: a failed build leaves no texture", bool(seen) and seen[0] > 0 and not any(left.values()),
          "%s %s" % (seen, left))
    empty_scene()
    nodes = [n for n in described(path).nodes if n.converted and n.converted[-1].kind == "DISPLACE"]
    textured = sum(n.converted[-1].displace is not None and n.converted[-1].displace.image is not None for n in nodes)
    check("displacement: textured nodes", 0 < textured <= len(nodes), "%d of %d" % (textured, len(nodes)))
    bpy.ops.import_scene.maxdrop(filepath=path, object_filter={'MATERIAL'})
    check("displacement: without UV maps only the uniform moves", displaces() == len(nodes) - textured
          and text().count(displace.NO_UVS % 1) == textured, str(displaces()))
    empty_scene()
    bpy.ops.import_scene.maxdrop(filepath=path, object_filter={'UV'})
    check("displacement: without materials the images load all the same", displaces() == len(nodes)
          and not bpy.data.materials, "%d of %d" % (displaces(), len(nodes)))
    with tempfile.TemporaryDirectory() as folder:
        scene = os.path.join(folder, "scene.max")
        shutil.copyfile(path, scene)
        for made, why in ((False, displace.NOT_FOUND), (True, displace.NOT_LOADED)):
            if made:
                with open(os.path.join(folder, IMAGE), "wb") as f:
                    f.write(b"\x89PNG\r\n\x1a\n")
            empty_scene()
            bpy.ops.import_scene.maxdrop(filepath=scene, object_filter={'UV'})
            body = text()
            check("displacement: %s: a line per node, the file named once" % (why % IMAGE),
                  displaces() == len(nodes) - textured and body.count(why % IMAGE) == textured
                  and "Textures not found: 1" in body, "%d\n%s" % (displaces(), body))
        empty_scene()
        gc.collect()  # an import's reader maps the .max until the collector frees it, with or without displacement


def check_displacement_textures():
    """What only the build sees: a mesh without room for the UV map of the modifier's own channel, a color image
    (used as stored), one past the cap, a texture that raises: a line each, never the import."""
    from maxdrop.build import displace as helpers, objects, report
    from maxdrop.convert import displace

    def text():
        return bpy.data.texts[report.TEXT_NAME].as_string()

    def displaced():
        return {ob.name for ob in bpy.data.objects for m in ob.modifiers if m.type == 'DISPLACE'}
    path = os.path.join(ROOT, "tests", "fixtures", "displacement_vray.max")
    empty_scene()
    bpy.ops.import_scene.maxdrop(filepath=path, object_filter={'UV'})
    whole = displaced()
    empty_scene()
    with mock.patch.object(objects, "MAX_UV_LAYERS", 1):
        bpy.ops.import_scene.maxdrop(filepath=path, object_filter={'UV'})
    check("displacement: no room for channel 2: its modifier alone is left out, by that channel",
          whole - displaced() == {"FixtureDVType0Channel"} and text().count(displace.NO_UVS % 2) == 1
          and displace.NO_UVS % 1 not in text(), "%s\n%s" % (whole - displaced(), text()))
    empty_scene()
    with mock.patch.object(helpers, "texture", side_effect=ValueError("a texture that fails")):
        bpy.ops.import_scene.maxdrop(filepath=path, object_filter={'UV'})
    check("displacement: a texture that raises costs its modifiers, not the import", displaced() == {"FixtureDVZero"}
          and text().count(displace.NOT_MADE % ("ValueError", "a texture that fails")) == len(whole) - 1, text())
    empty_scene()
    with mock.patch.object(helpers, "GREY_PIXELS", 160 * 32 - 1), mock.patch.object(helpers, "is_grey") as read:
        bpy.ops.import_scene.maxdrop(filepath=path, object_filter={'UV'})
    check("displacement: an image past the cap is not read, a line per node", displaced() == {"FixtureDVZero"}
          and not read.called and text().count(displace.TOO_LARGE % (160, 32)) == len(whole) - 1, text())
    with tempfile.TemporaryDirectory() as folder:
        scene = os.path.join(folder, "scene.max")
        shutil.copyfile(path, scene)
        _png(os.path.join(folder, IMAGE), [[(255, 128, 0)] * SIZE] * SIZE, RGB)
        empty_scene()
        bpy.ops.import_scene.maxdrop(filepath=scene, object_filter={'UV'})
        ob = bpy.data.objects["FixtureDVType1"]
        with undisplaced(ob, ('DISPLACE',)):
            before, _uvs = _evaluated(ob)
        after, _uvs = _evaluated(ob)
        rise = [(b - a).z for (a, normal), (b, _n) in zip(before, after) if normal.z > 0.9999]
        mod = ob.modifiers[-1]
        want = (383.0 / 765.0 - mod.mid_level) * mod.strength
        check("displacement: a color image is used as stored, a line per node", displaced() == whole and rise
              and max(abs(z - want) for z in rise) < 1e-6 and text().count(displace.COLOR_NOTE) == len(whole) - 1,
              "%s vs %g, %d lines" % (rise[:3], want, text().count(displace.COLOR_NOTE)))
        empty_scene()
        gc.collect()
