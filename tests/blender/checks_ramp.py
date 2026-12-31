# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks of the Gradient Ramp map's nodes (bead maxdrop-0nh.24): the positions of hand-made leaves as the node evaluator
reads them, and procedurals_more's ten ramps as imported. Nothing is rendered."""
import math
import os

import bpy

from .checks_placement import _sample_value
from .core import check, close, empty_scene, ROOT
from .nodes import _from, _input, _principled

RED, GREEN, BLUE = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
# {node type: its inputs a ramp's tree always links}; a Math node's: LINKED_MATH, else its first
LINKED = {"ShaderNodeValToRGB": ("Fac",), "ShaderNodeFloatCurve": ("Value",), "ShaderNodeSeparateXYZ": ("Vector",),
          "ShaderNodeVectorMath": ("Vector",), "ShaderNodeGamma": ("Color",), "ShaderNodeMix": ("Factor_Float",),
          "ShaderNodeMapping": ("Vector",)}
LINKED_MATH = {'SUBTRACT': ("Value_001",), 'ARCTAN2': ("Value", "Value_001"), 'MAXIMUM': ("Value", "Value_001")}


def _kind(node):
    """A node's type, a math node's operation with it."""
    return None if node is None else (node.bl_idname, getattr(node, "operation", None))


def check_builder_ramp():
    """MaterialBuilder on hand-made IRs: a Gradient leaf across, box and spiral, as placed and tiled, offset and turned,
    is nodes that give texmaps.gradient_value on a grid; 32 flags, the most the rule draws, are 32 elements; a flag whose
    image is not found shows the color of the flag beside it."""
    from maxdrop.build import materials as build_materials
    from maxdrop.convert import materials as cm
    from maxdrop.convert import texmaps as tx
    empty_scene()
    builder = build_materials.MaterialBuilder()

    def made(k, root):
        ir = cm.MaterialIR(160 + k, "Ramp%d" % k, "test", base_color=cm.Input((0.5, 0.5, 0.5), cm.MapRef(1)))
        ir.textures = {"base_color": tx.TextureGraphIR(root, tx.COLOR)}
        return _from(_principled(builder.make(ir)).inputs["Base Color"])

    def ramp(k, leaf, stops):
        return made(k, tx.ColorRamp(leaf, stops))

    try:
        turned = tx.Mapping(tiling=(1.5, 2.0), offset=(0.1, -0.2), angle=(0.0, 0.0, math.radians(30.0)))
        uvs = [((i + 0.5) / 12, (j + 0.5) / 12) for i in range(12) for j in range(12)]
        k = 0
        for kind in (tx.GRADIENT_ACROSS, tx.GRADIENT_BOX, tx.GRADIENT_SPIRAL):
            for label, mapping in (("as placed", tx.Mapping()), ("tiled, offset, turned", turned)):
                leaf, k = tx.Gradient(mapping, kind), k + 1
                node = ramp(k, leaf, ((0.0, RED), (0.4, GREEN), (1.0, BLUE)))
                ok = node is not None and node.bl_idname == "ShaderNodeValToRGB"
                off = [uv for uv in uvs if abs(_sample_value(_input(node, "Fac"), uv)
                                               - tx.gradient_value(leaf, *uv)) > 1e-5] if ok else uvs
                check("builder ramp (%s, %s): the nodes give the position of texmaps.gradient_value" % (kind, label),
                      not off, off[:3])
        stops = tuple((n / 31, (n / 31, 0.0, 0.0)) for n in range(tx.RAMP_MAX_FLAGS))
        got = [(e.position, e.color[0]) for e in ramp(0, tx.Gradient(), stops).color_ramp.elements]
        check("builder ramp: a Color Ramp of %d elements" % len(stops), len(got) == len(stops)
              and all(close(a, (x, c[0]), 1e-6) for a, (x, c) in zip(got, stops)), len(got))
        lost = tx.Image(1, "gone.png", "gone.png", "", None)
        first, second = (tx.Remap(tx.Gradient(), ((a, 0.0), (b, 1.0))) for a, b in ((0.0, 0.4), (0.4, 1.0)))
        for k, (label, sides, want) in enumerate((
                ("middle", (tx.Constant(RED), lost), RED), ("first", (lost, tx.Constant(GREEN)), GREEN)), 8):
            node = made(k, tx.Mix(tx.Mix(*sides, 0.0, first), tx.Constant(BLUE), 0.0, second))
            ok = node is not None and node.bl_idname == "ShaderNodeMix" and not _input(node, "A_Color").is_linked
            got = [list(_input(node, i).default_value)[:3] for i in ("A_Color", "B_Color")] if ok else []
            check("builder ramp: the %s flag's image not found, the color beside it" % label,
                  ok and close(got[0], list(want), 1e-6) and close(got[1], list(BLUE), 1e-6), got)
    finally:
        empty_scene()


def _curve_value(node, x):
    node.mapping.initialize()
    return node.mapping.evaluate(node.mapping.curves[0], x)


def check_builder_ramp_touching():
    """The rule on made-up flags in the place of FixtureRampMap's, all Ease Out, the middle two one float32 step apart:
    the Float Curve before the Color Ramp, and the three of the Mix chain a flag's map makes, give the weights on both
    sides of that step."""
    from maxdrop.build import materials as build_materials
    from maxdrop.convert import materials as cm
    from maxdrop.convert import texmaps as tx
    from maxdrop.reader import assets, cfb, classids, scene
    from maxdrop.reader import materials as reader_materials
    empty_scene()
    with cfb.CompoundFile(os.path.join(ROOT, "tests", "fixtures", "procedurals_more.max")) as cf:
        s = scene.Scene.from_file(cf)
        graph, table = reader_materials.MaterialGraph(s), assets.AssetTable.from_file(cf)
    index = next(i for i in range(len(s)) if s.is_a(i, classids.SC_TEXMAP, classids.GRADIENT_RAMP)
                 and graph.get(i).name == "FixtureRampMap")
    checker = graph.get(index).children[0]
    after = 0.5 + 2.0 ** -24
    places = (0.0, 0.5, after, 1.0)
    ways = tuple(zip(places, places[1:]))

    def weight(way, x):
        start, end = way
        return tx.ramp_weight(tx.EASE_OUT, min(max((x - start) / (end - start), 0.0), 1.0))

    builder, xs = build_materials.MaterialBuilder(), (0.0, 0.1, 0.25, 0.49, 0.51, 0.6, 0.75, 0.9, 1.0)
    try:
        for held in (None, checker):
            flags = tuple(reader_materials.RampFlag(c, p, 3, held if p == after else None)
                          for c, p in zip((RED, GREEN, BLUE, RED), places))
            graph.ramp = lambda _i, flags=flags: reader_materials.GradientRamp(tx.EASE_OUT + 1, flags, ())
            ir = cm.MaterialIR(170, "Touching", "test", base_color=cm.Input((0.5, 0.5, 0.5), cm.MapRef(index)))
            ir.textures = {"base_color": tx.TexmapConverter(graph, table).convert(cm.MapRef(index), tx.COLOR)}
            nodes = builder.make(ir).node_tree.nodes
            curves = [n for n in nodes if n.bl_idname == "ShaderNodeFloatCurve"]
            if held is None:
                want = [[a + (b - a) * weight((a, b), x) for x in xs for a, b in ways if a <= x and (x < b or b == 1.0)]]
            else:
                want = [[weight(way, x) for x in xs] for way in ways]
            got = [[_curve_value(n, x) for x in xs] for n in curves]
            check("builder ramp (two flags a float32 step apart, %s): %d Float Curves give the weights" % (
                "a map on one" if held else "colors", len(want)), len(got) == len(want) and all(
                    any(close(g, w, 0.01) for g in got) for w in want), got)
    finally:
        empty_scene()


def _dangling(material):
    """The nodes of a material's tree that miss a link they need or lead nowhere, by name."""
    out = []
    for n in material.node_tree.nodes:
        needed = LINKED_MATH.get(n.operation, ("Value",)) if n.bl_idname == "ShaderNodeMath" else LINKED.get(
            n.bl_idname, ())
        if not all(_input(n, i).is_linked for i in needed) or (n.outputs and not any(o.is_linked for o in n.outputs)):
            out.append(n.name)
    return out


def check_import_ramp():
    """procedurals_more imported: each FixtureRamp* the tree of its form under the Gamma node of a gamma-off scene, no
    node left hanging: a Color Ramp of the three stored colors, its Factor a Float Curve that bends as 3ds Max weighs
    (texmaps.ramp_weight) or the position itself; FixtureRampMap its Checker between two Mixes; the report names the
    noise it left out and no ramp without a rule."""
    from maxdrop.convert import texmaps as tx
    empty_scene()
    curved = ((20, 40, 200), 0.0), ((250, 200, 30), 0.37), ((60, 220, 120), 1.0)
    grey = ((0, 0, 0), 0.0), ((128, 128, 128), 0.5), ((255, 255, 255), 1.0)
    x_axis, math_node = ("ShaderNodeSeparateXYZ", None), "ShaderNodeMath"
    # name: (flags, the codes of the ways from the first and the second when a Float Curve bends them, the position)
    want = {"FixtureRampEaseIn": (curved, (tx.EASE_IN,) * 2, x_axis),
            "FixtureRampEaseInOut": (curved, (tx.EASE_IN_OUT,) * 2, x_axis),
            "FixtureRampEaseOut": (curved, (tx.EASE_OUT,) * 2, x_axis),
            "FixtureRampSolid": (curved, (tx.RAMP_SOLID,) * 2, x_axis),
            "FixtureRampCustom": (curved, (tx.EASE_IN_OUT, tx.RAMP_STRAIGHT), x_axis),
            "FixtureRampBox": (grey, None, (math_node, 'MULTIPLY')),
            "FixtureRampSpiral": (grey, None, (math_node, 'FRACT')),
            "FixtureRampNormal": (grey, None, (math_node, 'SUBTRACT')), "FixtureRampNoise": (grey, None, x_axis)}
    try:
        result = bpy.ops.import_scene.maxdrop(filepath=os.path.join(ROOT, "tests", "fixtures", "procedurals_more.max"))
        check("import ramp: finished", result == {'FINISHED'}, result)
        for name, (flags, codes, position) in want.items():
            gamma = _from(_principled(bpy.data.materials[name]).inputs["Base Color"])
            node = _from(_input(gamma, "Color")) if _kind(gamma) == ("ShaderNodeGamma", None) else None
            ok = node is not None and node.bl_idname == "ShaderNodeValToRGB"
            got = [(e.position, [c * 255 for c in e.color[:3]]) for e in node.color_ramp.elements] if ok else []
            check("import ramp: %s a Color Ramp of its three stored colors" % name, len(got) == 3 and all(
                abs(x - p) < 1e-6 and close(c, list(rgb), 1e-3) for (x, c), (rgb, p) in zip(got, flags)), got)
            if not ok:
                continue
            leaf = _from(_input(node, "Fac"))
            if codes is not None:
                curve, leaf = leaf, _from(_input(leaf, "Value")) if leaf.bl_idname == "ShaderNodeFloatCurve" else None
                bad = [] if leaf is not None else ["no Float Curve"]
                if leaf is not None:
                    curve.mapping.initialize()
                    for code, start, end in zip(codes, (0.0, 0.37), (0.37, 1.0)):
                        for t in (0.1, 0.25, 0.5, 0.75, 0.9):
                            x = start + (end - start) * t
                            y = start + (end - start) * tx.ramp_weight(code, t)
                            have = curve.mapping.evaluate(curve.mapping.curves[0], x)
                            if abs(have - y) > (end - start) / 255:
                                bad.append((x, have, y))
                check("import ramp: %s through a Float Curve of its interpolations" % name, not bad, bad[:3])
            check("import ramp: %s by its position" % name, _kind(leaf) == position, str(_kind(leaf)))
        facing = _from(next(i for i in _from(_input(_from(_input(_from(_principled(
            bpy.data.materials["FixtureRampNormal"]).inputs["Base Color"]), "Color")), "Fac")).inputs if i.is_linked))
        check("import ramp: FixtureRampNormal by the facing ratio of a Layer Weight at blend 0.5",
              facing.bl_idname == "ShaderNodeLayerWeight" and _input(facing, "Blend").default_value == 0.5,
              facing.bl_idname)
        nodes = bpy.data.materials["FixtureRampMap"].node_tree.nodes
        kinds = [n.bl_idname for n in nodes]
        check("import ramp: FixtureRampMap two Mixes by two Float Curves, its Checker's Mix on the middle flag",
              (kinds.count("ShaderNodeMix"), kinds.count("ShaderNodeFloatCurve")) == (3, 2)
              and any(n.bl_idname == "ShaderNodeMath" and n.operation == 'WRAP' for n in nodes), kinds)
        hanging = {m.name: _dangling(m) for m in bpy.data.materials if m.name.startswith("FixtureRamp")}
        check("import ramp: ten ramps, no node left hanging", len(hanging) == 10 and not any(hanging.values()),
              {k: v for k, v in hanging.items() if v} or len(hanging))
        text = bpy.data.texts.get("MaxDrop Report")
        lines = text.as_string().splitlines() if text is not None else []
        ramps = [line.strip() for line in lines if "Gradient Ramp" in line]
        check("import ramp: the report counts the noisy one, and says so", len(ramps) == 2
              and ramps[0].startswith("Procedural maps drawn approximately") and "Gradient Ramp 1" in ramps[0]
              and "Gradient Ramp 'FixtureRampNoise': noise amount 0.25 not converted" in ramps[1], ramps)
    finally:
        empty_scene()
