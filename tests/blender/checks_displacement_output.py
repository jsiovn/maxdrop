# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks of the materials' Displacement output (maxdrop-r9a.20): the node and the method of each displacing material
of the fixtures against a table by hand and against the heights the renderers gave (<name>.heights.jsonl), the
report, what is left out, the limits of the method."""
import gc
import json
import os
import shutil
import tempfile
from unittest import mock

import bpy

from .checks_displace import _png, GREY, SIZE
from .checks_displaced import GREYS, IMAGE, TOLERANCE
from .core import check, empty_scene, ROOT
from .nodes import _from, _meaned, _output_of
from .tables import DISPLACED_MATERIALS, MM


def _displacement_of(material):
    """The Displacement node on material's Material Output, None without one."""
    return _from(_output_of(material).inputs["Displacement"])


def _values(node):
    return tuple(node.inputs[k].default_value for k in ("Scale", "Midlevel", "Height"))


def _near(a, b):
    return abs(a - b) <= 1e-5 * max(1.0, abs(b))


def check_displacement_outputs(name):
    """The materials of fixture name, imported, that have a linked Displacement are those of DISPLACED_MATERIALS, each
    as its row says, moving by the measured heights; every other one keeps Blender's own method."""
    want = DISPLACED_MATERIALS.get(name, {})
    # an emitter's material and one without nodes have no displacement either
    found = {m.name: _displacement_of(m) for m in bpy.data.materials if m.node_tree is not None}
    linked = sorted(k for k, node in found.items() if node is not None)
    check("%s: the materials with a displacement" % name, linked == sorted(want), str(linked))
    still = sorted(k for k, node in found.items() if node is None and bpy.data.materials[k].displacement_method != 'BUMP')
    check("%s: the others keep the default method" % name, still == [], str(still))
    if not want:
        return
    with open(os.path.join(ROOT, "tests", "fixtures", name + ".heights.jsonl"), encoding="ascii") as f:
        heights = {r["node"]: r for r in map(json.loads, f)}
    for key, row in want.items():
        if found.get(key) is not None:
            _check_output("%s/%s" % (name, key), bpy.data.materials[key], found[key], row, heights)


def _check_output(label, material, node, row, heights):
    from maxdrop.convert.colors import srgb_to_linear
    measured, method, space, scale, middle, constant = row
    got = _values(node)
    check(label + ": a Displacement node, its method and space", node.bl_idname == "ShaderNodeDisplacement"
          and (material.displacement_method, node.space) == (method, space),
          "%s %s %s" % (node.bl_idname, material.displacement_method, node.space))
    check(label + ": its Scale and Midlevel", _near(got[0] / MM, scale) and _near(got[1], middle), str(got))
    if constant is not None:
        check(label + ": a constant Height", not node.inputs["Height"].is_linked and _near(got[2] / MM, constant),
              str(got))
        moves = [(got[2] - got[1]) * got[0] / MM]
    else:
        top = node.inputs["Height"]
        clamp = _from(top)
        clamped = clamp is not None and clamp.bl_idname == "ShaderNodeClamp"
        image = _meaned(clamp.inputs["Value"] if clamped else top)
        check(label + ": its Height the image, decoded, the mean of its channels, clamped under V-Ray alone",
              clamped == label.startswith("displacement_vray") and image is not None
              and image.bl_idname == "ShaderNodeTexImage" and image.image is not None
              and os.path.basename(image.image.filepath) == IMAGE and image.image.colorspace_settings.name == "sRGB"
              and (not clamped or [clamp.inputs[k].default_value for k in ("Min", "Max")] == [0.0, 1.0]),
              "%s %s" % (getattr(clamp, "bl_idname", None), getattr(image, "bl_idname", None)))
        moves = [(srgb_to_linear(g / 255.0) - got[1]) * got[0] / MM for g in GREYS]
    if measured is None:
        return
    if space == "OBJECT":
        size = bpy.data.objects[measured].matrix_world.to_scale().z
        moves = [m * size for m in moves]
    ref = heights[measured].get("bands") or [heights[measured]["move"]]
    check(label + ": moves by the measured heights", len(ref) == len(moves)
          and all(abs(a - b) < TOLERANCE for a, b in zip(moves, ref)), "%s vs %s" % (
              [round(m, 3) for m in moves], ref))


def _text():
    return bpy.data.texts["MaxDrop Report"].as_string()


def _linked():
    return sorted(m.name for m in bpy.data.materials if _displacement_of(m) is not None)


def check_displacement_report():
    """The report of an import counts the materials that move, show bump only and are skipped, and names each that does
    not move. An image that holds no pixels leaves its materials without a displacement, a line each."""
    from maxdrop.build.materials import displacement
    from maxdrop.convert.materials import displacement as rule
    for name, counts in (("displacement_vray", (8, 3, 0)), ("displacement_corona", (9, 2, 0))):
        empty_scene()
        bpy.ops.import_scene.maxdrop(filepath=os.path.join(ROOT, "tests", "fixtures", name + ".max"))
        body, bumps = _text(), [k for k, row in DISPLACED_MATERIALS[name].items() if row[1] == "BUMP"]
        check("%s: the report counts its displacing materials" % name, "Material displacement: %d move the surface, %d "
              "show it as bump only, %d skipped" % counts in body, body)
        lines = [x for x in body.split("\n") if "shown as shading only" in x]
        check("%s: a line per material shown as bump" % name, len(lines) == len(bumps)
              and all(any("material %s: displacement: " % k in x for x in lines) for k in bumps), str(lines))
        coarse = [x for x in lines if "the mesh is too coarse" in x]
        check("%s: the plane's names the mesh, the others the scale" % name, len(coarse) == 1 and "PlaneMtl" in coarse[0]
              and all("scaled by 1 to 2" in x for x in lines if x not in coarse), str(lines))
        empty_scene()
        bpy.ops.import_scene.maxdrop(filepath=os.path.join(ROOT, "tests", "fixtures", name + ".max"),
                                     object_filter={'MATERIAL'})
        moving = sorted(m.name for m in bpy.data.materials if m.displacement_method == 'BOTH')
        constant = [k for k, row in DISPLACED_MATERIALS[name].items() if row[5] is not None]
        mapped = len(DISPLACED_MATERIALS[name]) - len(constant)
        check("%s: without UV maps only the constant moves the surface" % name, moving == constant
              and _text().count(displacement.NO_UVS % 1) == mapped
              and "1 move the surface, %d show it as bump only, 0 skipped" % mapped in _text(), "%s\n%s" % (
                  moving, _text()))
    with tempfile.TemporaryDirectory() as folder:
        scene, image = os.path.join(folder, "scene.max"), os.path.join(folder, IMAGE)
        shutil.copyfile(os.path.join(ROOT, "tests", "fixtures", "displacement_vray.max"), scene)
        mapped = len(DISPLACED_MATERIALS["displacement_vray"]) - 1
        for what, data in (("no image", b"\x89NOT"), ("an image cut short", b"\x89PNG\r\n\x1a\n")):
            with open(image, "wb") as f:
                f.write(data)
            empty_scene()
            result = bpy.ops.import_scene.maxdrop(filepath=scene)
            body, why = _text(), displacement.ISSUE % (displacement.NOT_LOADED % IMAGE)
            check("displacement output: a file that holds %s: the constant's alone, a line per material" % what,
                  result == {'FINISHED'} and _linked() == ["FixtureDVMtlConstMtl"] and body.count(why) == mapped
                  and "1 move the surface, 0 show it as bump only, %d skipped" % mapped in body,
                  "%s %s\n%s" % (_linked(), body.count(why), body))
        os.remove(image)
        empty_scene()
        bpy.ops.import_scene.maxdrop(filepath=scene)
        body = _text()
        check("displacement output: a file not found: the constant's alone, the conversion's line per material", _linked()
              == ["FixtureDVMtlConstMtl"] and body.count("displacement: " + rule.NOT_FOUND % IMAGE) == mapped
              and "1 move the surface, 0 show it as bump only, 0 skipped" in body, "%s\n%s" % (_linked(), body))
        empty_scene()
        gc.collect()  # an import's reader maps the .max until the collector frees it


def check_builder_displacement():
    """Descriptions made here through MaterialBuilder: equal heights and none, heights turned over, a map without a clamp,
    the limits of the method, no users, a lost image inside a Mix, a map no node draws, a Blender without the socket, a
    failure in the displacement."""
    from maxdrop.build import materials as build_materials
    from maxdrop.build.materials import displacement as output
    from maxdrop.convert import materials as cm, textures as ct, texmaps as tx
    from maxdrop.convert.report import BUMPED, MOVED, SKIPPED
    from maxdrop.convert.materials import OBJECT, Users, WORLD
    empty_scene()
    fine = Users(1, 0.01, 0.02, (1.0, 1.0))
    with tempfile.TemporaryDirectory() as folder:
        png = os.path.join(folder, "height.png")
        _png(png, [[(255,)] * SIZE] * SIZE, GREY)
        image = tx.Image(1, "height.png", png, "", ct.Found(png, ct.SCENE), colorspace=tx.NON_COLOR)
        lost = tx.Image(2, "lost.png", "lost.png")

        def make(low, high, users=fine, root=image, builder=None, **more):
            """(material, its Displacement node, what the builder counted, its lines)."""
            builder = builder or build_materials.MaterialBuilder()
            ir = cm.MaterialIR(90, "Displaced", "test", displacement=cm.Displacement(cm.MapRef(1), low, high, users=users,
                                                                                    **more))
            if low != high:
                ir.textures = {"displacement": tx.TextureGraphIR(root, tx.DATA)}
            m = builder.make(ir)
            return m, _displacement_of(m) if m is not None else None, dict(builder.displacements), [
                x for _l, x in builder.issues()]

        m, node, counts, lines = make(0.3, 0.3)
        check("displacement built: equal heights: a constant Height, no map, BOTH", counts == {MOVED: 1} and not lines
              and [round(v, 6) for v in _values(node)] == [1.0, 0.0, 0.3] and not node.inputs["Height"].is_linked
              and m.displacement_method == 'BOTH' and not any(n.bl_idname == "ShaderNodeTexImage"
                                                              for n in m.node_tree.nodes), "%s %s" % (counts, lines))
        m, node, counts, lines = make(0.0, 0.0)
        check("displacement built: heights of 0: nothing", node is None and not counts and not lines, str(counts))
        _m, node, counts, _lines = make(0.003, -0.001, space=OBJECT)
        check("displacement built: heights turned over: a negative Scale, object space", counts == {MOVED: 1}
              and _near(_values(node)[0], -0.004) and _near(_values(node)[1], 0.75) and node.space == 'OBJECT',
              str(_values(node)))
        for clamp in (False, True):
            _m, node, _c, _l = make(0.0, 0.01, clamp=clamp, space=WORLD)
            first = _from(node.inputs["Height"])
            check("displacement built: clamp %s" % clamp, (first.bl_idname == "ShaderNodeClamp") == clamp
                  and _meaned(first.inputs["Value"] if clamp else node.inputs["Height"]).bl_idname
                  == "ShaderNodeTexImage" and node.space == 'WORLD', first.bl_idname)
        for what, users, reason in (
                ("a move as long as the edge", Users(1, 0.02, 0.02, (1.0, 1.0)), None),
                ("a move longer than the edge", Users(1, 0.0201, 0.02, (1.0, 1.0)), "too coarse"),
                ("scales of 0.91 to 1.09", Users(2, 0.01, 0.02, (0.91, 1.09)), None),
                ("a scale of 0.89", Users(2, 0.01, 0.02, (0.89, 1.0)), "scaled by 0.89 to 1"),
                ("a scale of 1.11", Users(2, 0.01, 0.02, (1.0, 1.11)), "scaled by 1 to 1.11"),
                ("a mesh without the map's UV map", Users(2, 0.01, 0.02, (1.0, 1.0), (1, 3)), "map channel 1, 3"),
                ("no object to measure", None, "no object with a mesh")):
            m, node, counts, lines = make(0.0, 0.01, users=users)
            check("displacement built: %s: %s" % (what, "BUMP and a line" if reason else "BOTH"), node is not None
                  and m.displacement_method == ('BUMP' if reason else 'BOTH') and counts == {BUMPED if reason else MOVED: 1}
                  and len(lines) == bool(reason) and all(reason in x for x in lines), "%s %s" % (counts, lines))
        m, _node, counts, lines = make(0.3, 0.3, users=Users(1, 0.3, 0.02, (0.5, 2.0)))
        check("displacement built: a uniform move is BOTH on any mesh", m.displacement_method == 'BOTH'
              and counts == {MOVED: 1} and not lines, str(lines))
        for what, root, reason in (("an image not there inside a Mix", tx.Mix(image, lost, 0.5), output.NOT_LOADED
                                    % "lost.png"), ("a map that no node draws", tx.Invert(tx.Constant(0.25)),
                                                    output.NO_HEIGHT)):
            m, node, counts, lines = make(0.0, 0.01, root=root)
            check("displacement built: %s: no node, a line" % what, m is not None and node is None
                  and counts == {SKIPPED: 1} and output.ISSUE % reason in lines and m.displacement_method == 'BUMP'
                  and not any(n.bl_idname == "ShaderNodeDisplacement" for n in m.node_tree.nodes), str(lines))
        with mock.patch.object(output, "OUTPUT", "No such socket"):
            m, node, counts, lines = make(0.0, 0.01)
        check("displacement built: a Blender without the socket: no node, a line", node is None
              and counts == {SKIPPED: 1} and lines == [output.ISSUE % output.NO_SOCKET], str(lines))
        with mock.patch.object(output.displace, "set_method", side_effect=RuntimeError("a method that fails")):
            m, node, counts, lines = make(0.0, 0.01)
        check("displacement built: a failure costs the displacement, not the material", m is not None and node is None
              and {n.bl_idname for n in m.node_tree.nodes} == {"ShaderNodeOutputMaterial", "ShaderNodeBsdfPrincipled"}
              and counts == {SKIPPED: 1} and lines == [output.ISSUE % (output.NOT_MADE % (
                  "RuntimeError", "a method that fails"))], str(lines))
        empty_scene()
