# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks of the 3D maps' nodes (bead maxdrop-o53.3.3): the coordinate source a Noise or Cellular takes, Cellular's
Voronoi Texture, and the procedurals fixture's five 3D maps as imported."""
import os

import bpy

from .core import check, close, empty_scene, ROOT
from .nodes import _from, _input, _principled


def _link(socket):
    """The (node, output identifier) linked into socket, (None, None) when nothing is."""
    if not socket.is_linked:
        return None, None
    link = socket.links[0]
    return link.from_node, link.from_socket.identifier


def _source_ok(mapping, coords):
    """Whether the POINT Mapping node mapping takes the source point coords names."""
    from maxdrop.build.materials import sockets
    from maxdrop.convert import texmaps as tx
    node, output = _link(_input(mapping, "Vector"))
    if node is None:
        return False
    if coords.source == tx.WORLD_XYZ:
        return node.bl_idname == "ShaderNodeNewGeometry" and output == "Position"
    if coords.source == tx.EXPLICIT and coords.channel != 1:
        return node.bl_idname == "ShaderNodeUVMap" and node.uv_map == sockets.uv_layer_name(coords.channel)
    want = "UV" if coords.source == tx.EXPLICIT else "Object"
    return node.bl_idname == "ShaderNodeTexCoord" and output == want


def _mapping_ok(mapping, placed):
    location, rotation, scale = placed
    return (mapping is not None and mapping.bl_idname == "ShaderNodeMapping" and mapping.vector_type == 'POINT'
            and close(list(_input(mapping, "Location").default_value), list(location), 1e-6)
            and close(list(_input(mapping, "Rotation").default_value), list(rotation), 1e-6)
            and close(list(_input(mapping, "Scale").default_value), list(scale), 1e-4))


def _voronoi_chain(socket, cell, label):
    """Check the nodes from a Cellular leaf's MULTIPLY_ADD at socket, over the POWER of texmaps.cellular_power,
    back to its source point."""
    from maxdrop.convert import texmaps as tx
    ramp = _from(socket)
    ok = ramp is not None and ramp.bl_idname == "ShaderNodeMath" and ramp.operation == 'MULTIPLY_ADD'
    check("builder cellular (%s): a MULTIPLY_ADD of texmaps.cellular_ramp" % label,
          ok and close([_input(ramp, "Value_001").default_value, _input(ramp, "Value_002").default_value],
                       list(tx.cellular_ramp(cell)), 1e-6), getattr(ramp, "bl_idname", None))
    if not ok:
        return
    node, output = _link(_input(ramp, "Value"))
    power = tx.cellular_power(cell)
    if power != 1.0:
        ok = node is not None and node.bl_idname == "ShaderNodeMath" and node.operation == 'POWER'
        check("builder cellular (%s): the distance to the power texmaps.cellular_power" % label,
              ok and abs(_input(node, "Value_001").default_value - power) < 1e-6, getattr(node, "bl_idname", None))
        if not ok:
            return
        node, output = _link(_input(node, "Value"))
    ok = node is not None and node.bl_idname == "ShaderNodeTexVoronoi" and output == "Distance"
    check("builder cellular (%s): a Voronoi Texture's distance, %s, Euclidean, its inputs set" % (label, cell.kind),
          ok and node.voronoi_dimensions == '3D' and node.distance == 'EUCLIDEAN'
          and node.normalize == (cell.detail > 0.0)
          and node.feature == ('DISTANCE_TO_EDGE' if cell.kind == tx.CHIPS else 'F1')
          and close([_input(node, k).default_value for k in ("Scale", "Detail", "Roughness", "Lacunarity",
                                                             "Randomness")], [1.0, cell.detail, 0.5, 2.0, 1.0], 1e-6),
          getattr(node, "bl_idname", None))
    if not ok:
        return
    mapping = _from(_input(node, "Vector"))
    check("builder cellular (%s): a POINT Mapping node of texmaps.cellular_placement" % label,
          _mapping_ok(mapping, tx.cellular_placement(cell)), getattr(mapping, "bl_idname", None))
    if mapping is not None:
        check("builder cellular (%s): on its source point" % label, _source_ok(mapping, cell.coords))


def check_builder_xyz_sources():
    """MaterialBuilder on hand-made IRs: a Noise leaf's Mapping node takes Texture Coordinate > Object for Object
    XYZ, Geometry > Position for World XYZ, Texture Coordinate > UV for map channel 1 and a UV Map node of the
    channel's layer for another."""
    from maxdrop.build import materials as build_materials
    from maxdrop.convert import materials as cm
    from maxdrop.convert import texmaps as tx
    empty_scene()
    builder = build_materials.MaterialBuilder()
    try:
        for k, coords in enumerate((tx.Coordinates(), tx.Coordinates(tx.WORLD_XYZ), tx.Coordinates(tx.EXPLICIT, 1),
                                    tx.Coordinates(tx.EXPLICIT, 2))):
            noise = tx.Noise(coords, 0.25)
            ir = cm.MaterialIR(120 + k, "Source%d" % k, "test", base_color=cm.Input((0.5, 0.5, 0.5), cm.MapRef(1)))
            ir.textures = {"base_color": tx.TextureGraphIR(
                tx.Mix(tx.Constant((1.0, 0.0, 0.0)), tx.Constant((0.0, 0.0, 1.0)), 0.0, noise), tx.COLOR, True)}
            material = builder.make(ir)
            tex = [n for n in material.node_tree.nodes if n.bl_idname == "ShaderNodeTexNoise"]
            mapping = _from(_input(tex[0], "Vector")) if len(tex) == 1 else None
            check("builder xyz sources (source %d, channel %d): the Mapping node on its source point"
                  % (coords.source, coords.channel), mapping is not None and _source_ok(mapping, coords),
                  [n.bl_idname for n in material.node_tree.nodes])
        world = tx.Coordinates(tx.WORLD_XYZ)
        inner = tx.Mix(tx.Constant((1.0, 0.0, 0.0)), tx.Constant((0.0, 0.0, 1.0)), 0.0, tx.Noise(world, 0.25))
        root = tx.Mix(inner, tx.Constant((0.0, 1.0, 0.0)), 0.0,
                      tx.Remap(tx.Cellular(world, 0.5), ((0.0, 0.0), (1.0, 1.0))))
        ir = cm.MaterialIR(129, "SourceShared", "test", base_color=cm.Input((0.5, 0.5, 0.5), cm.MapRef(1)))
        ir.textures = {"base_color": tx.TextureGraphIR(root, tx.COLOR, True)}
        kinds = [n.bl_idname for n in builder.make(ir).node_tree.nodes]
        check("builder xyz sources: a Noise and a Cellular on World XYZ share one Geometry node",
              kinds.count("ShaderNodeNewGeometry") == 1 and kinds.count("ShaderNodeMapping") == 2, kinds)
    finally:
        empty_scene()


def check_builder_cellular():
    """MaterialBuilder on hand-made IRs: Mix(Mix(cell, division 1) by Remap(u, low..mid), division 2) by Remap(u,
    mid..high) is two Mix nodes, each by a Float Curve over one shared MULTIPLY_ADD of a POWER of a Voronoi Texture's
    distance (F1 for circular, Distance to Edge for chips) on its Mapping node. The committed tests render nothing: the
    structure and the copied numbers are checked."""
    from maxdrop.build import materials as build_materials
    from maxdrop.convert import materials as cm
    from maxdrop.convert import texmaps as tx
    empty_scene()
    builder = build_materials.MaterialBuilder()
    red, green, blue = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
    coords = tx.Coordinates(tx.WORLD_XYZ, 1, (0.1, 0.0, 0.0), (2.0, 2.0, 2.0), (0.0, 0.0, 0.5))
    cases = (("circular", tx.Cellular(size=0.25, spread=0.6)),
             ("chips, fractal, world", tx.Cellular(coords, 0.5, 0.4, tx.CHIPS, 2.0)))
    try:
        for k, (label, cell) in enumerate(cases):
            inner = tx.Mix(tx.Constant(red), tx.Constant(green), 0.0, tx.Remap(cell, ((0.1, 0.0), (0.4, 1.0))))
            root = tx.Mix(inner, tx.Constant(blue), 0.0, tx.Remap(cell, ((0.4, 0.0), (0.9, 1.0))))
            ir = cm.MaterialIR(130 + k, "Cellular%d" % k, "test", base_color=cm.Input((0.5, 0.5, 0.5), cm.MapRef(1)))
            ir.textures = {"base_color": tx.TextureGraphIR(root, tx.COLOR, True)}
            material = builder.make(ir)
            outer = _from(_principled(material).inputs["Base Color"])
            ok = outer is not None and outer.bl_idname == "ShaderNodeMix"
            mix = _from(_input(outer, "A_Color")) if ok else None
            ok = ok and mix is not None and mix.bl_idname == "ShaderNodeMix"
            check("builder cellular (%s): a Mix of cell and division 1 under a Mix with division 2" % label,
                  ok and close(list(_input(mix, "A_Color").default_value)[:3], list(red), 1e-6)
                  and close(list(_input(mix, "B_Color").default_value)[:3], list(green), 1e-6)
                  and close(list(_input(outer, "B_Color").default_value)[:3], list(blue), 1e-6))
            if not ok:
                continue
            curves = [_from(_input(n, "Factor_Float")) for n in (mix, outer)]
            ok = all(c is not None and c.bl_idname == "ShaderNodeFloatCurve" for c in curves)
            points = [[c for p in curve.mapping.curves[0].points for c in p.location] for curve in curves] if ok else []
            check("builder cellular (%s): each Mix by a Float Curve of its thresholds" % label,
                  ok and close(points[0], [0.1, 0.0, 0.4, 1.0], 1e-6) and close(points[1], [0.4, 0.0, 0.9, 1.0], 1e-6),
                  points)
            if not ok:
                continue
            feeds = [_from(_input(c, "Value")) for c in curves]
            check("builder cellular (%s): both curves over one leaf" % label,
                  feeds[0] is not None and feeds[0] == feeds[1]
                  and len([n for n in material.node_tree.nodes if n.bl_idname == "ShaderNodeTexVoronoi"]) == 1)
            _voronoi_chain(_input(curves[0], "Value"), cell, label)
    finally:
        empty_scene()


def check_import_procedurals():
    """procedurals.max imported (millimeters): FixtureNoiseRegular on the object's coordinates, FixtureNoiseFractal
    on the world position, FixtureNoiseTurbulence on UV map UVChannel_2 (its size in UV units: Mapping scale
    TURBULENCE_SCALE / 0.25), the other two at NOISE_SCALE / 0.0025 m (FixtureNoiseFractal tiled 1.5);
    FixtureCellularCircular an F1 Voronoi, FixtureCellularChips a Distance to Edge one with Detail 2, both at a
    Mapping scale of CELL_SCALE / 0.0025 m (maxdrop-o53.3.10); FixtureGradientLinear and FixtureGradientRadial each
    a Color Ramp of their stored colors (color 3, color 2 at color2Pos, color 1) under a Gamma node of 2.2 (the
    fixture's gamma is off); FixtureCheckerSoft a Mix of its stored colors by its soft pattern under a Gamma node
    (maxdrop-o53.3.9). The map without a rule (FixtureDent, a Dent with nothing below): its material's base color its
    diffuse, unlinked, the report's "Map classes without a map below" naming Dent and its "no bitmap below" line."""
    from maxdrop.build.materials import sockets
    from maxdrop.convert import texmaps as tx
    from maxdrop.convert.colors import srgb_to_linear
    path = os.path.join(ROOT, "tests", "fixtures", "procedurals.max")
    empty_scene()
    try:
        result = bpy.ops.import_scene.maxdrop(filepath=path)
        check("import procedurals: finished", result == {'FINISHED'}, result)

        def nodes(name, kind):
            m = bpy.data.materials.get(name)
            return [] if m is None or m.node_tree is None else [n for n in m.node_tree.nodes if n.bl_idname == kind]
        for name, want, scale in (("FixtureNoiseRegular", ("ShaderNodeTexCoord", "Object"), 400.0 * tx.NOISE_SCALE),
                                  ("FixtureNoiseFractal", ("ShaderNodeNewGeometry", "Position"),
                                   600.0 * tx.NOISE_SCALE),
                                  ("FixtureNoiseTurbulence", ("ShaderNodeUVMap", "UV"), 4.0 * tx.TURBULENCE_SCALE)):
            tex = nodes(name, "ShaderNodeTexNoise")
            mapping = _from(_input(tex[0], "Vector")) if len(tex) == 1 else None
            node, output = _link(_input(mapping, "Vector")) if mapping is not None else (None, None)
            ok = node is not None and (node.bl_idname, output) == want
            if ok and node.bl_idname == "ShaderNodeUVMap":
                ok = node.uv_map == sockets.uv_layer_name(2)
            check("import procedurals: %s on %s > %s" % (name, want[0], want[1]), ok and close(
                list(_input(mapping, "Scale").default_value), [scale] * 3, 1e-3),
                [getattr(node, "bl_idname", None), output, mapping and list(_input(mapping, "Scale").default_value)])
        for name, feature, detail in (("FixtureCellularCircular", 'F1', 0.0),
                                      ("FixtureCellularChips", 'DISTANCE_TO_EDGE', 2.0)):
            tex = nodes(name, "ShaderNodeTexVoronoi")
            mapping = _from(_input(tex[0], "Vector")) if len(tex) == 1 else None
            check("import procedurals: %s a Voronoi Texture %s, Detail %g" % (name, feature, detail),
                  mapping is not None and tex[0].feature == feature and tex[0].normalize == (detail > 0.0)
                  and abs(_input(tex[0], "Detail").default_value - detail) < 1e-6
                  and close(list(_input(mapping, "Scale").default_value), [400.0 * tx.CELL_SCALE] * 3, 1e-3),
                  [n.bl_idname for n in tex])
        for name, pos, colors in (("FixtureGradientLinear", 0.3, ((40, 50, 230), (30, 200, 60), (220, 30, 30))),
                                  ("FixtureGradientRadial", 0.6, ((10, 10, 40), (120, 60, 20), (250, 240, 200)))):
            ramps = nodes(name, "ShaderNodeValToRGB")
            gamma = _from(_principled(bpy.data.materials[name]).inputs["Base Color"]) if ramps else None
            got = [(e.position, [c * 255 for c in e.color[:3]]) for e in ramps[0].color_ramp.elements] if ramps else []
            check("import procedurals: %s a Color Ramp of its stored colors under a Gamma node" % name,
                  len(ramps) == 1 and gamma is not None and gamma.bl_idname == "ShaderNodeGamma"
                  and _from(_input(gamma, "Color")) == ramps[0] and len(got) == 3
                  and all(abs(x - want) < 1e-6 and close(c, list(rgb), 1e-3)
                          for (x, c), want, rgb in zip(got, (0.0, pos, 1.0), colors)),
                  [getattr(gamma, "bl_idname", None), got])
        gamma = _from(_principled(bpy.data.materials["FixtureCheckerSoft"]).inputs["Base Color"])
        mix = _from(_input(gamma, "Color")) if gamma is not None and gamma.bl_idname == "ShaderNodeGamma" else None
        soft = _from(_input(mix, "Factor_Float")) if mix is not None and mix.bl_idname == "ShaderNodeMix" else None
        check("import procedurals: FixtureCheckerSoft a Mix of its stored colors by its soft pattern under a Gamma "
              "node of 2.2",
              soft is not None and soft.bl_idname == "ShaderNodeMath" and soft.operation == 'MULTIPLY_ADD'
              and abs(_input(gamma, "Gamma").default_value - 2.2) < 1e-5
              and close(list(_input(mix, "A_Color").default_value)[:3], [230 / 255, 200 / 255, 40 / 255], 1e-5)
              and close(list(_input(mix, "B_Color").default_value)[:3], [30 / 255, 30 / 255, 120 / 255], 1e-5),
              [getattr(n, "bl_idname", None) for n in (gamma, mix, soft)])
        base = _principled(bpy.data.materials["FixtureDent"]).inputs["Base Color"]
        check("import procedurals: FixtureDent's base color its diffuse, no map",
              not base.is_linked and close(list(base.default_value)[:3], [srgb_to_linear(128 / 255)] * 3, 1e-3),
              [base.is_linked, list(base.default_value)])
        text = bpy.data.texts.get("MaxDrop Report")
        body = text.as_string() if text is not None else ""
        unsupported = [line for line in body.splitlines() if line.startswith("  Map classes without a map below ")]
        check("import procedurals: Dent a map class without a map below, its line in the report",
              len(unsupported) == 1 and "Dent 1" in unsupported[0]
              and "Dent 'FixtureDent': no bitmap below" in body, unsupported or body[-600:])
    finally:
        empty_scene()
