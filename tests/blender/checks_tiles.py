# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks of the Tiles map's nodes (bead maxdrop-0nh.22): the Brick Texture of hand-made layouts, evaluated by Blender's
own formula against 3ds Max's, and procedurals_more's six Tiles as imported. Nothing is rendered."""
import math
import os

import bpy

from .checks_placement import _sample_vector
from .core import check, close, empty_scene, ROOT
from .nodes import _from, _input, _meaned, _principled

RED, BLUE = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)


def _value(tex, identifier):
    return _input(tex, identifier).default_value


def _bricks(material):
    """The Brick Textures of a material's tree."""
    tree = material.node_tree if material is not None else None
    return [n for n in tree.nodes if n.bl_idname == "ShaderNodeTexBrick"] if tree is not None else []


def _sharp(tex):
    """Whether the inputs that would soften, tint or stretch the layout are at the values it needs."""
    return (tex.offset_frequency, tex.squash) == (2, 1.0) and close(
        [_value(tex, k) for k in ("Scale", "Mortar Smooth", "Bias")], [1.0, 0.0, 0.0], 0.0)


def _fac(tex, uv):
    """The Fac Blender gives a _sharp Brick Texture at the UV uv, by its formula."""
    x, y = _sample_vector(_input(tex, "Vector"), uv)[:2]
    width, height = _value(tex, "Brick Width"), _value(tex, "Row Height")
    row = math.floor(y / height)
    x += 0.0 if row % 2 else width * tex.offset
    x -= width * math.floor(x / width)
    y -= height * row
    return float(min(x, y, width - x, height - y) < _value(tex, "Mortar Size"))


def _mix(material):
    """(the Mix node of a material's Base Color, the node and the output identifier of its factor)."""
    mix = _from(_principled(material).inputs["Base Color"])
    if mix is None or mix.bl_idname != "ShaderNodeMix":
        return None, None, None
    links = _input(mix, "Factor_Float").links
    return mix, links[0].from_node if links else None, links[0].from_socket.identifier if links else None


def check_builder_tiles():
    """MaterialBuilder on hand-made IRs: a Tiles leaf is one Brick Texture whose Fac, by Blender's formula at the vector
    that reaches it, is texmaps.tiles_value on a grid over several tiles; a TileTint its Color between two colors."""
    from maxdrop.build import materials as build_materials
    from maxdrop.convert import materials as cm
    from maxdrop.convert import texmaps as tx
    empty_scene()
    builder = build_materials.MaterialBuilder()
    turned = tx.Mapping(tiling=(3.0, 2.0), offset=(0.13, 0.27), angle=(0.0, 0.0, 1.1))
    cases = (("on the UV", tx.Tiles(tx.Mapping(), (4.0, 4.0), (0.02, 0.02), 0.5)),
             ("tiled, offset, turned", tx.Tiles(turned, (3.0, 6.0), (0.01, 0.04), 0.2)),
             ("channel 2, no joints across", tx.Tiles(tx.Mapping(channel=2), (0.0, 5.0), (0.005, 0.005), 0.498)),
             ("gap u 0", tx.Tiles(tx.Mapping(), (4.0, 5.0), (0.0, 0.02), 0.0)),
             ("gap v 0", tx.Tiles(tx.Mapping(), (4.0, 5.0), (0.02, 0.0), 0.0)),
             ("wide joints", tx.Tiles(tx.Mapping(), (1.0, 0.5), (0.2, 0.3), 0.2)),
             ("200 x 150", tx.Tiles(tx.Mapping(), (200.0, 150.0), (0.0005, 0.0004), 0.0)))
    uvs = [(-1.0 + (i + 0.5) / 16 + 0.0013, -1.0 + (j + 0.5) / 16 + 0.0017) for i in range(48) for j in range(48)]
    try:
        for k, (label, leaf) in enumerate(cases):
            side = tx.TileTint(leaf, RED, BLUE) if k == 1 else tx.Constant(RED)
            ir = cm.MaterialIR(140 + k, "Tiles%d" % k, "test", base_color=cm.Input((0.5, 0.5, 0.5), cm.MapRef(1)))
            ir.textures = {"base_color": tx.TextureGraphIR(tx.Mix(side, tx.Constant(BLUE), 0.0, leaf), tx.COLOR)}
            material = builder.make(ir)
            tex, (mix, node, output) = _bricks(material), _mix(material)
            ok = len(tex) == 1 and node == tex[0] and output == "Fac" and _sharp(node)
            check("builder tiles (%s): one Brick Texture, its Fac the mix's factor" % label, ok,
                  [len(tex), getattr(node, "bl_idname", None), output])
            if not ok:
                continue
            off = [uv for uv in uvs if _fac(node, uv) != tx.tiles_value(leaf, *uv)]
            check("builder tiles (%s): the pattern of texmaps.tiles_value on %d points" % (label, len(uvs)), not off,
                  "%d off, %s" % (len(off), off[:2]) if off else "")
            if k == 1:
                link = _input(mix, "A_Color").links[0] if _input(mix, "A_Color").is_linked else None
                check("builder tiles (%s): the tint the same node's Color between its two ends" % label,
                      link is not None and link.from_node == node and link.from_socket.identifier == "Color"
                      and close(list(_value(node, "Color1"))[:3], RED, 1e-6)
                      and close(list(_value(node, "Color2"))[:3], BLUE, 1e-6))
    finally:
        empty_scene()


def check_builder_tiles_inputs():
    """MaterialBuilder on hand-made IRs: a TileTint in a roughness and a bump input is the mean of the Brick Texture's
    Color; a Tiles whose tiles lost their image leaves the inputs the material's own values, not the mortar's."""
    from maxdrop.build import materials as build_materials
    from maxdrop.convert import materials as cm
    from maxdrop.convert import texmaps as tx
    empty_scene()
    leaf = tx.Tiles(tx.Mapping(), (4.0, 4.0), (0.02, 0.02), 0.5)
    base, rough = cm.Input((0.5, 0.6, 0.7), cm.MapRef(1)), cm.Input(0.42, cm.MapRef(1))
    try:
        builder = build_materials.MaterialBuilder()
        gray = tx.Mix(tx.TileTint(leaf, 0.3, 0.6), tx.Constant(0.1), 0.0, leaf)
        ir = cm.MaterialIR(150, "TilesFloat", "test", base_color=base, roughness=rough)
        ir.textures = {"roughness": tx.TextureGraphIR(gray, tx.DATA, True),
                       "bump": tx.TextureGraphIR(tx.Bump(gray, 1.0), tx.BUMP, True)}
        material = builder.make(ir)
        tex, p = _bricks(material), _principled(material)
        bump = _from(p.inputs["Normal"])
        for label, socket in (("roughness", p.inputs["Roughness"]),
                              ("bump", _input(bump, "Height") if bump is not None else None)):
            mix = _from(socket) if socket is not None else None
            ok = len(tex) == 1 and mix is not None and mix.bl_idname == "ShaderNodeMix"
            check("builder tiles (%s): the mean of one Brick Texture's Color, mixed by its Fac" % label, ok
                  and _meaned(_input(mix, "A_Float")) == tex[0] and _from(_input(mix, "Factor_Float")) == tex[0]
                  and close([_value(mix, "B_Float")], [0.1], 1e-6), [len(tex), getattr(mix, "bl_idname", None)])
        lost = tx.Image(1, "gone.png", "gone.png", "", None)
        ir = cm.MaterialIR(151, "TilesLost", "test", base_color=base, roughness=rough)
        ir.textures = {"base_color": tx.TextureGraphIR(tx.Mix(lost, tx.Constant(BLUE), 0.0, leaf), tx.COLOR),
                       "roughness": tx.TextureGraphIR(tx.Mix(lost, tx.Constant(0.1), 0.0, leaf), tx.DATA)}
        p = _principled(builder.make(ir))
        got = list(p.inputs["Base Color"].default_value)[:3] + [p.inputs["Roughness"].default_value]
        check("builder tiles (image not found): the material's own values", not p.inputs["Base Color"].is_linked
              and not p.inputs["Roughness"].is_linked and close(got, [0.5, 0.6, 0.7, 0.42], 1e-6), got)
    finally:
        empty_scene()


def check_import_tiles():
    """procedurals_more imported: each FixtureTiles* a Mix of the tiles' side and the mortar's color by the Fac of one
    Brick Texture, at docs/FORMAT.md's values for the four layouts; the tint of FixtureTilesVariance, the Checker on
    FixtureTilesMap's tiles; the report counts one Tiles drawn with Blender's own pattern, none without a rule."""
    from maxdrop.convert.colors import srgb_to_linear
    empty_scene()
    linear = [srgb_to_linear(c / 255) for c in (200, 100, 50)]
    values = {"FixtureTilesStack": (0.24876, 0.24876, 0.02, 0.0), "FixtureTilesRunning": (0.24969, 0.24969, 0.005, 0.5),
              "FixtureTilesThird": (0.33223, 0.04139, 0.01, 0.7), "FixtureTilesPlanks": (100.0, 0.1998, 0.005, 0.5),
              "FixtureTilesVariance": None, "FixtureTilesMap": None}
    try:
        result = bpy.ops.import_scene.maxdrop(filepath=os.path.join(ROOT, "tests", "fixtures", "procedurals_more.max"))
        check("import tiles: finished", result == {'FINISHED'}, result)
        for name, want in values.items():
            material = bpy.data.materials.get(name)
            tex = _bricks(material)
            mix, node, output = _mix(material) if tex else (None, None, None)
            ok = len(tex) == 1 and node == tex[0] and output == "Fac" and _sharp(node)
            check("import tiles: %s by one Brick Texture, the mortar its color" % name, ok and close(
                list(_value(mix, "B_Color"))[:3], [srgb_to_linear(c / 255) for c in (10, 20, 30)], 1e-5),
                [len(tex), getattr(node, "bl_idname", None), output])
            if not ok:
                continue
            side = _input(mix, "A_Color")
            if want is not None:
                got = [_value(node, k) for k in ("Brick Width", "Row Height", "Mortar Size")] + [node.offset]
                check("import tiles: %s at its values, the tiles their color" % name, close(got, want, 1e-5)
                      and not side.is_linked and close(list(side.default_value)[:3], linear, 1e-5), got)
            elif name == "FixtureTilesVariance":
                ends = [list(_value(node, k))[:3] for k in ("Color1", "Color2")]
                gray = [srgb_to_linear(128 / 255 * f) for f in (0.8228, 1.1772)]
                check("import tiles: %s tinted between 0.823 and 1.177 of its color" % name, _from(side) == node
                      and all(close(end, [g] * 3, 1e-4) for end, g in zip(ends, gray)), ends)
            else:
                check("import tiles: %s its Checker on the tiles" % name, getattr(
                    _from(side), "bl_idname", None) == "ShaderNodeMix", getattr(_from(side), "bl_idname", None))
        text = bpy.data.texts.get("MaxDrop Report")
        body = text.as_string() if text is not None else ""
        counts = [line.strip() for line in body.splitlines() if line.startswith((
            "  Procedural maps drawn with Blender's own pattern", "  Map classes without a map below "))]
        check("import tiles: the report's counts", len(counts) == 2 and counts[0].endswith("by class: Tiles 1")
              and "Tiles" not in counts[1] and "Tiles '" not in body, counts)
    finally:
        empty_scene()
