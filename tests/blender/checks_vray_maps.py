# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks of the nodes of V-Ray's utility maps: a VRayDirt's occlusion (bead maxdrop-0nh.25), a VRayCompTex' operators
(bead maxdrop-0nh.26) and a VRayEdgesTex' rounded edges (bead maxdrop-0nh.31) on hand-made graphs and as
vray_utility_maps is imported; the first two as a dome light's texture (bead maxdrop-0nh.40). Nothing is rendered."""
import os
import shutil
import tempfile

import bpy

from .checks_ramp import _dangling
from .core import check, close, empty_scene, ROOT
from .nodes import _from, _input, _meaned, _principled, _write_png

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "vray_utility_maps.max")
OPEN, CLOSED = [c / 255 for c in (200, 100, 50)], [c / 255 for c in (10, 20, 30)]


def _occlusion_of(mix):
    """The Ambient Occlusion node whose AO, taken from 1, is a Mix node's factor; None when it is not."""
    less = _from(_input(mix, "Factor_Float"))
    if less is None or less.bl_idname != "ShaderNodeMath" or less.operation != 'SUBTRACT' \
            or less.inputs[0].is_linked or less.inputs[0].default_value != 1.0:
        return None
    ao = _from(less.inputs[1])
    if ao is None or ao.bl_idname != "ShaderNodeAmbientOcclusion" or less.inputs[1].links[0].from_socket.name != "AO":
        return None
    return ao


def check_builder_dirt():
    """MaterialBuilder on hand-made IRs: the Distance a number, the nodes of an image on the radius, or the radius alone
    when that image is not found; the switches; an open side whose image is not found leaves the input its own value,
    a closed one the open side; a float input."""
    from maxdrop.build import materials as build_materials
    from maxdrop.convert import materials as cm
    from maxdrop.convert import texmaps as tx
    from maxdrop.convert import textures as ct
    empty_scene()
    scratch = tempfile.mkdtemp(prefix="maxdrop-dirt-")
    builder = build_materials.MaterialBuilder()
    own = (0.3, 0.4, 0.5)
    red, blue = tx.Constant((1.0, 0.0, 0.0)), tx.Constant((0.0, 0.0, 1.0))

    def made(root, slot="base_color", kind=tx.COLOR):
        ir = cm.MaterialIR(180, "Dirt", "test", base_color=cm.Input(own, cm.MapRef(1)),
                           roughness=cm.Input(0.25, cm.MapRef(1)))
        ir.textures = {slot: tx.TextureGraphIR(root, kind)}
        return _principled(builder.make(ir))

    try:
        png = os.path.join(scratch, "radius.png")
        _write_png(png)
        found = tx.Image(1, "radius.png", "radius.png", "", ct.Found(png, ct.SCENE), colorspace=tx.NON_COLOR)
        lost = tx.Image(2, "gone.png", "gone.png", "", None)
        for inside, local in ((False, False), (True, False), (False, True)):
            leaf = tx.Occlusion(tx.Constant(0.02), inside, local)
            ao = _occlusion_of(_from(made(tx.Mix(red, blue, 0.0, leaf)).inputs["Base Color"]))
            check("builder dirt: inside %s, only local %s, at its distance" % (inside, local), ao is not None
                  and (ao.inside, ao.only_local) == (inside, local) and not ao.inputs["Distance"].is_linked
                  and abs(ao.inputs["Distance"].default_value - 0.02) < 1e-7)
        for label, image in (("found", found), ("not found", lost)):
            radius = tx.Constant(0.02)
            leaf = tx.Occlusion(tx.Mix(radius, tx.Multiply(image, radius), 0.5))
            ao = _occlusion_of(_from(made(tx.Mix(red, blue, 0.0, leaf)).inputs["Base Color"]))
            source = _from(ao.inputs["Distance"]) if ao is not None else None
            if image is found:
                times = _from(_input(source, "B_Float")) if source is not None else None
                ok = times is not None and source.bl_idname == "ShaderNodeMix" and times.operation == 'MULTIPLY' \
                    and abs(_input(source, "A_Float").default_value - 0.02) < 1e-7 \
                    and _input(source, "Factor_Float").default_value == 0.5
            else:
                ok = ao is not None and source is None and abs(ao.inputs["Distance"].default_value - 0.02) < 1e-7
            check("builder dirt: an image %s on the radius" % label, ok)
        leaf = tx.Occlusion(tx.Constant(0.02))
        socket = made(tx.Mix(lost, blue, 0.0, leaf)).inputs["Base Color"]
        check("builder dirt: the open side's image not found, the input's own value", not socket.is_linked
              and close(list(socket.default_value)[:3], list(own), 1e-6), list(socket.default_value))
        socket = made(tx.Mix(red, lost, 0.0, leaf)).inputs["Base Color"]
        check("builder dirt: the closed side's image not found, the open side", not socket.is_linked
              and close(list(socket.default_value)[:3], [1.0, 0.0, 0.0], 1e-6), list(socket.default_value))
        mix = _from(made(tx.Mix(tx.Constant(0.2), tx.Constant(0.9), 0.0, leaf), "roughness", tx.DATA)
                    .inputs["Roughness"])
        check("builder dirt: a float input a float Mix", mix is not None and mix.data_type == 'FLOAT'
              and _occlusion_of(mix) is not None and abs(_input(mix, "B_Float").default_value - 0.9) < 1e-6)
    finally:
        empty_scene()
        for img in list(bpy.data.images):
            bpy.data.images.remove(img)
        shutil.rmtree(scratch, ignore_errors=True)


def check_import_dirt():
    """vray_utility_maps imported: under the Gamma node of a gamma-off scene each FixtureDirt* a Mix of its two stored
    colors by an Ambient Occlusion node, at the distance and with the switches its parameters give."""
    empty_scene()
    # name: (distance, inside, only local)
    want = {"FixtureDirt": (0.1, False, False), "FixtureDirtWide": (0.4, False, False),
            "FixtureDirtUniform": (0.1, False, False), "FixtureDirtFalloff": (0.04, False, False),
            "FixtureDirtUniformFalloff": (0.1 / 1.5, False, False), "FixtureDirtGrazing": (0.1, False, False),
            "FixtureDirtInner": (0.1, True, False), "FixtureDirtInvert": (0.1, False, False),
            "FixtureDirtSame": (0.1, False, True), "FixtureDirtMaps": (0.075, False, False)}
    try:
        result = bpy.ops.import_scene.maxdrop(filepath=FIXTURE)
        check("import dirt: finished", result == {'FINISHED'}, result)
        for name, (distance, inside, local) in want.items():
            gamma = _from(_principled(bpy.data.materials[name]).inputs["Base Color"])
            mix = _from(_input(gamma, "Color")) if gamma is not None and gamma.bl_idname == "ShaderNodeGamma" else None
            ao = _occlusion_of(mix) if mix is not None and mix.bl_idname == "ShaderNodeMix" else None
            got = None if ao is None else (ao.inputs["Distance"].default_value, ao.inside, ao.only_local)
            check("import dirt: %s by an Ambient Occlusion node" % name, got is not None
                  and abs(got[0] - distance) < 1e-6 and got[1:] == (inside, local), str(got))
            if got is not None and name != "FixtureDirtMaps":
                sides = [list(_input(mix, i).default_value)[:3] for i in ("A_Color", "B_Color")]
                check("import dirt: %s from its unoccluded to its occluded color" % name,
                      close(sides[0], OPEN, 1e-6) and close(sides[1], CLOSED, 1e-6), sides)
        text = bpy.data.texts.get("MaxDrop Report")
        lines = [x.strip() for x in text.as_string().splitlines() if "VRayDirt" in x] if text is not None else []
        check("import dirt: the report counts the four drawn approximately, and says why", len(lines) > 1
              and lines[0].startswith("Procedural maps drawn approximately") and "VRayDirt 4" in lines[0]
              and any("falloff 1.5 drawn as a hard end" in x for x in lines), lines)
    finally:
        empty_scene()


def check_builder_comp():
    """MaterialBuilder on hand-made IRs: a difference that goes below 0 and a product of an image and a color as one Mix
    node each, not clamped and not floored; a float input the mean after the product; an image over a color by its own
    alpha, from the node that draws it; without its file the other source, or the input's own value when that is a
    color; a product that is left a color in an inverted float input."""
    from maxdrop.build import materials as build_materials
    from maxdrop.convert import materials as cm
    from maxdrop.convert import texmaps as tx
    from maxdrop.convert import textures as ct
    empty_scene()
    scratch = tempfile.mkdtemp(prefix="maxdrop-comp-")
    builder = build_materials.MaterialBuilder()
    own, red = (0.3, 0.4, 0.5), (1.0, 0.0, 0.0)

    def made(root, slot="base_color", kind=tx.COLOR):
        ir = cm.MaterialIR(181, "Comp", "test", base_color=cm.Input(own, cm.MapRef(1)),
                           roughness=cm.Input(0.25, cm.MapRef(1)))
        ir.textures = {slot: tx.TextureGraphIR(root, kind)}
        return _principled(builder.make(ir)).inputs["Base Color" if slot == "base_color" else "Roughness"]

    try:
        png = os.path.join(scratch, "source.png")
        _write_png(png)
        found = tx.Image(1, "source.png", "source.png", "", ct.Found(png, ct.SCENE))
        lost = tx.Image(2, "gone.png", "gone.png", "", None)
        for op, blend in ((tx.BLEND_MINUS, 'SUBTRACT'), (tx.BLEND_MULTIPLY, 'MULTIPLY')):
            node = _from(made(tx.Blend(op, found, tx.Constant(red))))
            check("builder comp: %s one Mix node, neither clamped nor floored" % op, node.bl_idname == "ShaderNodeMix"
                  and (node.blend_type, node.clamp_result) == (blend, False)
                  and _input(node, "Factor_Float").default_value == 1.0
                  and _from(_input(node, "A_Color")).bl_idname == "ShaderNodeTexImage"
                  and close(list(_input(node, "B_Color").default_value)[:3], list(red), 1e-6), node.bl_idname)
        node = _meaned(made(tx.Blend(tx.BLEND_MULTIPLY, found, tx.Constant(red)), "roughness", tx.DATA))
        check("builder comp: a float input takes the mean of the product", node is not None
              and node.bl_idname == "ShaderNodeMix" and node.blend_type == 'MULTIPLY')
        for image, label in ((found, "found"), (lost, "not found")):
            socket = made(tx.Mix(tx.Constant(red), image, 0.0, tx.ImageAlpha(image)))
            node = _from(socket)
            if image is found:
                factor = _input(node, "Factor_Float").links[0]
                ok = factor.from_socket.name == "Alpha" and factor.from_node == _from(_input(node, "B_Color"))
            else:
                ok = node is None and close(list(socket.default_value)[:3], list(red), 1e-6)
            check("builder comp: an image %s over a color, by its alpha" % label, ok)
        over = tx.Mix(tx.Constant(red), tx.Constant((0.0, 0.0, 0.0)), 0.0, tx.ImageAlpha(found))
        node = _from(made(tx.Blend(tx.BLEND_ADD, over, found)))
        check("builder comp: a premultiplied image over a color, its alpha and its color from one node",
              _from(_input(_from(_input(node, "A_Color")), "Factor_Float")) == _from(_input(node, "B_Color")))
        half = tx.Mix(tx.Constant(red), lost, 0.5)
        socket = made(tx.Invert(tx.Blend(tx.BLEND_MULTIPLY, half, tx.Constant((0.6, 1.0, 1.0)))), "roughness", tx.DATA)
        check("builder comp: an image not found below a product in an inverted float input", not socket.is_linked
              and abs(socket.default_value - 0.8) < 1e-6, socket.default_value)
        for op in (tx.BLEND_MINUS, tx.BLEND_MULTIPLY):
            socket = made(tx.Blend(op, tx.Constant(red), lost))
            check("builder comp: %s, an image not found and a color, the input's own value" % op, not socket.is_linked
                  and close(list(socket.default_value)[:3], list(own), 1e-6), list(socket.default_value))
            node = _from(made(tx.Blend(op, found, lost)))
            check("builder comp: %s, an image not found and one found, that one" % op,
                  node is not None and node.bl_idname == "ShaderNodeTexImage")
    finally:
        empty_scene()
        for img in list(bpy.data.images):
            bpy.data.images.remove(img)
        shutil.rmtree(scratch, ignore_errors=True)


def check_import_comp():
    """vray_utility_maps imported: each FixtureComp* the one color its operator gives of its two VRayColors, decoded as a
    gamma-off scene shows it, a channel below 0 as 0; no node of the file left hanging; what the report says of them."""
    empty_scene()
    a, b, alpha = (0.8, 0.4, 0.1), (0.25, 0.5, 0.75), 0.7
    want = {"FixtureComp0": [x + y for x, y in zip(a, b)], "FixtureComp1": [x - y for x, y in zip(a, b)],
            "FixtureComp3": [x * y for x, y in zip(a, b)], "FixtureComp4": [x / y for x, y in zip(a, b)],
            "FixtureComp9": [x * (1 - alpha) + y * alpha for x, y in zip(a, b)],
            "FixtureComp10": [x * (1 - alpha) + y for x, y in zip(a, b)],
            "FixtureCompHalf": [x + 0.5 * y for x, y in zip(a, b)]}
    try:
        result = bpy.ops.import_scene.maxdrop(filepath=FIXTURE)
        check("import comp: finished", result == {'FINISHED'}, result)
        for name, stored in want.items():
            socket = _principled(bpy.data.materials[name]).inputs["Base Color"]
            shown = [max(0.0, c) / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in stored]
            check("import comp: %s the color of its operator" % name, not socket.is_linked
                  and close(list(socket.default_value)[:3], shown, 1e-5), [list(socket.default_value), shown])
        hanging = {}
        for m in (m for m in bpy.data.materials if m.name.startswith("Fixture")):
            nodes = m.node_tree.nodes  # a Mix by a number, as a VRayDirt's side with a map amount, is whole
            hanging[m.name] = [n for n in _dangling(m) if nodes[n].bl_idname != "ShaderNodeMix"
                               or not any(o.is_linked for o in nodes[n].outputs)]
        check("import comp: no node of the file left hanging", len(hanging) == 25 and not any(hanging.values()),
              {k: v for k, v in hanging.items() if v} or len(hanging))
        text = bpy.data.texts.get("MaxDrop Report")
        lines = [x.strip() for x in text.as_string().splitlines() if "VRayCompTex" in x] if text is not None else []
        check("import comp: the report counts the two whose alpha shows, and says why", len(lines) == 3
              and lines[0].startswith("Procedural maps drawn approximately") and "VRayCompTex 2" in lines[0]
              and all("operator %d: the material's color below it not converted" % op in line
                      for op, line in zip((1, 2), lines[1:])), lines)
    finally:
        empty_scene()


def check_builder_edges():
    """MaterialBuilder on hand-made IRs: a Bevel leaf alone, the surface's own normal in; over a normal map, that map's
    normal in; the Translucent BSDF of a two-sided material takes the same normal as the shader."""
    from maxdrop.build import materials as build_materials
    from maxdrop.convert import materials as cm
    from maxdrop.convert import texmaps as tx
    empty_scene()
    builder = build_materials.MaterialBuilder()
    bevel = tx.TextureGraphIR(tx.Bevel(0.02), tx.BUMP)
    tilted = tx.TextureGraphIR(tx.NormalMap(tx.Constant((0.6, 0.5, 0.9))), tx.NORMAL)

    def made(textures, **more):
        ir = cm.MaterialIR(182, "Edges", "test", **more)
        ir.textures = textures
        material = builder.make(ir)
        return material, _from(_principled(material).inputs["Normal"])

    try:
        for label, textures in (("alone", {"bump": bevel}), ("over a normal map", {"normal": tilted, "bump": bevel})):
            material, node = made(textures)
            ok = node is not None and node.bl_idname == "ShaderNodeBevel" \
                and abs(node.inputs["Radius"].default_value - 0.032) < 1e-7
            check("builder edges: %s, a Bevel node at 1.6 times the radius" % label, ok)
            below = _from(node.inputs["Normal"]) if ok else None
            check("builder edges: %s, the normal it takes" % label, below is None if "normal" not in textures
                  else below is not None and below.bl_idname == "ShaderNodeNormalMap")
        material, node = made({"bump": bevel}, translucency=cm.Input(0.5))
        leaf = next(n for n in material.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfTranslucent")
        check("builder edges: a Translucent BSDF takes the same normal", node is not None
              and _from(leaf.inputs["Normal"]) == node)
    finally:
        empty_scene()


def check_import_edges():
    """vray_utility_maps imported: the two VRayEdgesTex in a bump slot a Bevel node on the shader's Normal, no Bump node
    in their trees, the three in a color slot nothing; what the report says of the five."""
    empty_scene()
    rounded = ("FixtureEdgesRound", "FixtureEdgesRoundPixels")
    try:
        result = bpy.ops.import_scene.maxdrop(filepath=FIXTURE)
        check("import edges: finished", result == {'FINISHED'}, result)
        for name in rounded + ("FixtureEdgesWorld", "FixtureEdgesPixels", "FixtureEdgesMap"):
            material = bpy.data.materials[name]
            node = _from(_principled(material).inputs["Normal"])
            kinds = {n.bl_idname for n in material.node_tree.nodes}
            if name in rounded:
                check("import edges: %s a Bevel node, thickness 20 mm times 1.6" % name, node is not None
                      and node.bl_idname == "ShaderNodeBevel" and not node.inputs["Normal"].is_linked
                      and abs(node.inputs["Radius"].default_value - 0.032) < 1e-7 and "ShaderNodeBump" not in kinds, kinds)
            else:
                check("import edges: %s keeps the surface's normal" % name, node is None
                      and "ShaderNodeBevel" not in kinds, kinds)
        text = bpy.data.texts.get("MaxDrop Report")
        lines = [x.strip() for x in text.as_string().splitlines() if "VRayEdgesTex" in x] if text is not None else []
        check("import edges: the report counts the two drawn approximately and names all five",
              any(x.startswith("Procedural maps drawn approximately") and "VRayEdgesTex 2" in x for x in lines)
              and sum("rounded edges drawn with a Bevel node (Cycles only)" in x for x in lines) == 2
              and sum("no bitmap below" in x for x in lines) == 3, lines)
    finally:
        empty_scene()


def check_world_vray_maps():
    """pipeline._dome_texture on maps of vray_utility_maps as a dome light's: neither an occlusion nor an operator is drawn
    there. A VRayDirt without a map is its unoccluded color, no image; a VRayCompTex of two colors has no image below."""
    from maxdrop import pipeline
    from maxdrop.convert import lights, texmaps
    from maxdrop.reader import cfb, classids, scene
    from maxdrop.reader import materials as reader_materials
    with cfb.CompoundFile(FIXTURE) as cf:
        sc = scene.Scene.from_file(cf)
        graph = reader_materials.MaterialGraph(sc)
        for cid, name, line in ((texmaps.VRAY_DIRT, "FixtureDirt", lights.DOME_ROOT % ("Constant", "%s")),
                                (texmaps.VRAY_COMP_TEX, "FixtureComp0", lights.DOME_NO_TEXTURE)):
            index = next(i for i in range(len(sc)) if sc.is_a(i, classids.SC_TEXMAP, cid) and graph.get(i).name == name)
            source = lights.DomeDescription(None, "", texmap=index)
            got = pipeline._dome_texture(sc, source, None, None)
            check("world vray maps: %s" % name, got == (None, [line % source.instead]), str(got))
