# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks of a CoronaLight's IES file and texture map as nodes of its light, and of a cylinder's glowing mesh."""
import contextlib
import io
import math
import os
import shutil
import tempfile

import bpy

from .checks_lights import _ies_nodes, _lookup_rows, FIXTURE_WEB
from .core import check, empty_scene
from .nodes import _cancel_run, _state, _write_png


def _painted(light):
    """The node linked into the Color of the light's Emission, None without one."""
    from maxdrop import compat
    links = compat.light_nodes(light)[1].inputs["Color"].links if light.node_tree is not None else ()
    return links[0].from_node if links else None


def _behind(node):
    """Every node that feeds node, itself included."""
    found, stack = [], [node]
    while stack:
        n = stack.pop()
        if n not in found:
            found.append(n)
            stack.extend(k.from_node for s in n.inputs for k in s.links)
    return found


def _check_faces(L, build_lights, ld, texts, made):
    """The light of ld as a flat face and as a cylinder's side shed its file: the IES Texture's candelas reach the
    Emission's Strength times the length of Normal x (0, 0, 1) and 4, of Normal x (1, 1, 0) and 4 / pi."""
    from maxdrop import compat
    profile = ld.profile
    for face, mask, factor in ((L.FACE_FLAT, (0, 0, 1), 4.0), (L.FACE_SIDE, (1, 1, 0), 4.0 / math.pi)):
        ld.profile = profile._replace(face=face)
        lamp = build_lights.make_light(ld, texts=texts)
        made.append(lamp)
        links = compat.light_nodes(lamp)[1].inputs["Strength"].links
        sources = _behind(links[0].from_node) if links else []
        parts = [n for n in sources if getattr(n, "operation", "") == 'MULTIPLY' and n.type == 'VECT_MATH']
        times = [n for n in sources if n.type == 'MATH']
        check("corona ies: %s weighs the file by the direction" % face,
              len(_ies_nodes(lamp)) == 1 and _ies_nodes(lamp)[0] in sources and len(parts) == 1 and
              tuple(parts[0].inputs[1].default_value) == mask and len(times) == 2 and
              any(not n.inputs[1].is_linked and abs(n.inputs[1].default_value - factor) < 1e-6 for n in times) and
              any(getattr(n, "operation", "") == 'LENGTH' for n in sources), "%s %s %s" % (parts, times, sources))
    ld.profile = profile


def check_corona_ies(max_path):
    """max_path (corona_lights) copied beside a self-authored fixture_crn.ies (100 cd in every direction, one plane):
    FixtureCrnIes, a sphere of radius 5 mm and intensity 7 in the default unit, is a point light with an IES Texture of
    that file, turned as a VRayIES of no rotation; its energy the flux of its unit x Light Strength, times the node's
    Strength that flux over the file's x IES_WATTS over 4.x's one-plane gain 35/32. No other light gets one."""
    from maxdrop import options
    from maxdrop.convert import lights
    empty_scene()
    scratch = tempfile.mkdtemp(prefix="maxdrop-corona-ies-")
    try:
        dst = shutil.copy(max_path, scratch)
        with open(os.path.join(scratch, "fixture_crn.ies"), "wb") as f:
            f.write(FIXTURE_WEB)
        result = bpy.ops.import_scene.maxdrop(filepath=dst)
        ob = bpy.data.objects.get("FixtureCrnIes")
        nodes = _ies_nodes(ob.data) if ob is not None else []
        others = [o.name for o in bpy.data.objects if o.type == 'LIGHT' and o is not ob and _ies_nodes(o.data)]
        check("corona ies: FixtureCrnIes a point light with the one IES Texture of the import, of fixture_crn.ies",
              result == {'FINISHED'} and len(nodes) == 1 and ob.data.type == 'POINT' and not others and
              nodes[0].ies is not None and nodes[0].ies.as_string() == FIXTURE_WEB.rstrip(b"\n").decode("ascii"),
              "%s %s %s" % (result, nodes, others))
        if not nodes:
            return
        watts = math.pi * 7.0 * 4.0 * math.pi * 0.005 ** 2 * options.LIGHT_STRENGTH
        gain = 1.0 if bpy.app.version >= (5, 0, 0) else 35.0 / 32.0
        cycles = watts * 683.0 / (400.0 * math.pi) * lights.IES_WATTS / gain
        got = ob.data.energy, ob.data.energy * nodes[0].inputs["Strength"].default_value
        check("corona ies: the energy the flux of its unit, times the node's Strength that over the file's",
              all(abs(a - b) <= b * 1e-5 for a, b in zip(got, (watts, cycles))), "%s vs %s" % (got, (watts, cycles)))
        rows = _lookup_rows(nodes[0])
        want = lights.IES_LOOKUP
        check("corona ies: its Vector a VRayIES's lookup of no rotation", rows is not None and
              all(abs(a - b) <= 1e-6 for row, w in zip(rows, want) for a, b in zip(row, w)), str(rows))
    finally:
        empty_scene()
        shutil.rmtree(scratch, ignore_errors=True)


def check_corona_map(max_path):
    """max_path (corona_lights): the Checker of FixtureCrnTex feeds the Color of its light's Emission through nodes on
    Texture Coordinate > UV, the light white; no other light has a texture."""
    empty_scene()
    try:
        bpy.ops.import_scene.maxdrop(filepath=max_path)
        lit = {o.name: _painted(o.data) for o in bpy.data.objects if o.type == 'LIGHT'}
        named = [name for name, node in lit.items() if node is not None]
        check("corona map: FixtureCrnTex alone has a texture", named == ["FixtureCrnTex"], str(named))
        if named == ["FixtureCrnTex"]:
            behind = _behind(lit["FixtureCrnTex"])
            uvs = [n for n in behind if n.bl_idname == "ShaderNodeTexCoord"]
            check("corona map: a Checker's Math nodes on Texture Coordinate > UV", len(uvs) == 1 and
                  uvs[0].outputs["UV"].is_linked and any(n.bl_idname == "ShaderNodeMath" and n.operation == 'WRAP'
                                                         for n in behind), str([n.bl_idname for n in behind]))
            check("corona map: the light is white", tuple(bpy.data.objects["FixtureCrnTex"].data.color) == (1, 1, 1))
    finally:
        empty_scene()


def check_corona_map_undo(max_path):
    """max_path (corona_lights) through the run's steps, the map of FixtureCrnTex converted to an image beside it: the
    light's nodes hold its Image; undo() leaves no light, image or anything else."""
    from maxdrop.convert import texmaps as tx
    from maxdrop.convert import textures
    from maxdrop.convert.lights import reading
    empty_scene()
    scratch = tempfile.mkdtemp(prefix="maxdrop-corona-undo-")
    original = reading._texture
    try:
        dst = shutil.copy(max_path, scratch)
        png = os.path.join(scratch, "face.png")
        _write_png(png)
        reading._texture = lambda *args: ("Face", tx.TextureGraphIR(
            tx.Image(1, "face.png", png, found=textures.Found(png, "test")), tx.COLOR), [])
        before = _state()
        run = _cancel_run([dst])
        for _ in run.steps():
            pass
        node = _painted(bpy.data.objects["FixtureCrnTex"].data)
        check("corona map undo: the light holds the image", node is not None and node.image is not None, str(node))
        run.undo()
        check("corona map undo: undo() leaves nothing", _state() == before, "%s | %s" % (_state(), before))
    finally:
        reading._texture = original
        empty_scene()
        shutil.rmtree(scratch, ignore_errors=True)


def check_corona_cylinder(max_path):
    """max_path (corona_lights) with its cylinder's values changed: off, not visible directly, in reflections and in
    refractions, in lm, its color mode texmap with a product of two colors as the map. The object is hidden in the
    viewport and in renders, no camera, glossy or transmission ray sees it and it casts no shadow; its Emission is that
    product, without a node more than with a color, of the radiance of its lumens. One color that takes nodes is linked
    into the Emission's Color. A map that fails leaves its color. undo() leaves no mesh or material."""
    from maxdrop import options
    from maxdrop.convert import lights as L
    from maxdrop.convert import texmaps as tx
    original = L.read_params
    empty_scene()
    try:
        for root, want, word in ((tx.Multiply(tx.Constant((0.5, 0.5, 0.0)), tx.Constant((0.5, 1.0, 1.0))),
                                  (0.25, 0.5, 0.0), ""),
                                 (tx.ColorRamp(tx.Constant((0.5, 0.5, 0.5)), ((0.0, (0.0,) * 3), (1.0, (1.0,) * 3))),
                                  None, ""),
                                 (tx.ColorRamp(tx.Constant((0.5, 0.5, 0.5)), None), (1.0, 0.0, 1.0), "Traceback")):
            graph = tx.TextureGraphIR(root, tx.COLOR)

            def read(*args, graph=graph):
                values, issues = original(*args)
                if values.get("shape") == L.CRN_CYLINDER:
                    values.update(on=0, visible=0, reflections=0, refractions=0, units=L.CRN_LM, intensity=100.0,
                                  color=(1.0, 0.0, 1.0), color_mode=L.CRN_TEXMAP, map=1,
                                  texture=lambda meters: ("Map", graph, []))
                return values, issues
            before = _state()
            L.read_params = read
            run = _cancel_run([max_path])
            with contextlib.redirect_stdout(io.StringIO()) as out:
                for _ in run.steps():
                    pass
            L.read_params = original
            ob = bpy.data.objects.get("FixtureCrnCyl")
            check("corona cylinder: a mesh", ob is not None and ob.type == 'MESH', str(ob))
            if ob is None or ob.type != 'MESH':
                return
            check("corona cylinder: off, seen by no camera, glossy or transmission ray, no shadow",
                  ob.hide_viewport and ob.hide_render and not ob.visible_camera and not ob.visible_glossy and
                  not ob.visible_transmission and not ob.visible_shadow and ob.visible_diffuse)
            nodes = ob.data.materials[0].node_tree.nodes
            lit = next(n for n in nodes if n.bl_idname == "ShaderNodeEmission" and n.inputs["Strength"].default_value)
            color = tuple(lit.inputs["Color"].default_value)[:3]
            links = lit.inputs["Color"].links
            if want is None:
                check("corona cylinder: one color that takes nodes is linked", len(links) == 1 and
                      links[0].from_node.bl_idname == "ShaderNodeValToRGB" and "Traceback" not in out.getvalue(),
                      str([n.bl_idname for n in nodes]))
            else:
                check("corona cylinder: its map's one color, or its own when that fails", max(
                    abs(a - b) for a, b in zip(color, want)) < 1e-6 and len(nodes) == 5 and not links and
                    word in out.getvalue(), "%s %s" % (color, len(nodes)))
            area = 32.0 * math.sin(math.pi / 16.0) * 0.004 * 0.04
            radiance = 100.0 / 683.0 / math.pi / area * options.LIGHT_STRENGTH
            check("corona cylinder: the radiance of its lumens", abs(
                lit.inputs["Strength"].default_value - radiance) < radiance * 1e-5, str(radiance))
            run.undo()
            check("corona cylinder: undo() leaves nothing", _state() == before, "%s | %s" % (_state(), before))
    finally:
        L.read_params = original
        empty_scene()


def check_light_texture():
    """Hand-made area lights with a texture: an image is an Image Texture on Texture Coordinate > UV, also on another map
    channel, the light white; two lights share its Image, and a material's builder reuses it. A product of two colors is
    the light's color, without nodes; a point light with an IES file takes it too and keeps its IES Texture. An image
    file without image data and a graph whose drawing raises leave the light its color, its Emission alone in the tree,
    a line on the console."""
    from maxdrop.build import lights as build_lights
    from maxdrop.build.materials import MaterialBuilder
    from maxdrop.convert import ies
    from maxdrop.convert import lights as L
    from maxdrop.convert import texmaps as tx
    from maxdrop.convert import textures
    empty_scene()
    scratch = tempfile.mkdtemp(prefix="maxdrop-light-texture-")
    made = []
    texts = {}
    before = {image.as_pointer() for image in bpy.data.images}

    def image(name, **mapping):
        path = os.path.join(scratch, name)
        return tx.Image(1, name, path, found=textures.Found(path, "test"), mapping=tx.Mapping(**mapping))

    def light(name, root):
        ld = L.LightDescription(1, name, L.AREA, shape=L.RECTANGLE, size=1.0, size_y=0.5, watts=3.0, power=3.0,
                                color=(0.5, 0.25, 1.0))
        ld.texture = tx.TextureGraphIR(root, tx.COLOR)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            made.append(build_lights.make_light(ld))
        return made[-1], out.getvalue()

    try:
        _write_png(os.path.join(scratch, "face.png"))
        with open(os.path.join(scratch, "empty.png"), "wb"):
            pass
        images = []
        for name, mapping in (("LightFace", {}), ("LightFaceTwo", {"channel": 3, "tiling": (2.0, 1.0)})):
            lamp, said = light(name, image("face.png", **mapping))
            tex = _painted(lamp)
            sources = [n.bl_idname for n in _behind(tex) if not n.inputs] if tex is not None else []
            check("light texture: %s an Image Texture on Texture Coordinate > UV, the light white" % name,
                  tex is not None and tex.bl_idname == "ShaderNodeTexImage" and tex.image is not None and
                  tex.inputs["Vector"].is_linked and "ShaderNodeUVMap" not in sources and
                  tuple(lamp.color) == (1, 1, 1) and not said, "%s %s %s" % (tex, sources, said))
            images.append(tex.image if tex is not None else None)
        again = MaterialBuilder().image(image("face.png"), "test")
        check("light texture: one Image for both and for a material", images[0] is not None and
              images[0] == images[1] == again, "%s %s" % (images, again))
        lamp, said = light("LightProduct", tx.Multiply(tx.Constant((0.5, 0.5, 0.0)), tx.Constant((0.5, 1.0, 1.0))))
        check("light texture: a product of colors is the light's color, no nodes", _painted(lamp) is None and
              len(lamp.node_tree.nodes) == 2 and tuple(lamp.color) == (0.25, 0.5, 0.0) and not said,
              "%s %s" % (tuple(lamp.color), said))
        ld = L.LightDescription(1, "LightWeb", L.POINT, watts=3.0, power=3.0, color=(0.5, 0.25, 1.0),
                                profile=L.Profile("a.ies", ies.parse(FIXTURE_WEB), (0.0, 0.0, 0.0),
                                                  L.web_lookup((0.0, 0.0, 0.0))))
        plain = build_lights.make_light(ld, texts=texts)
        _check_faces(L, build_lights, ld, texts, made)
        ld.texture = tx.TextureGraphIR(tx.Multiply(tx.Constant((0.5, 0.5, 0.0)), tx.Constant((0.5, 1.0, 1.0))),
                                       tx.COLOR)
        lamp = build_lights.make_light(ld, texts=texts)
        made += [plain, lamp]
        web = _ies_nodes(lamp)
        check("light texture: a light with an IES file takes a product of colors, its IES nodes as without one",
              len(web) == 1 and web[0].outputs[0].is_linked and web[0].inputs["Vector"].is_linked and
              tuple(lamp.color) == (0.25, 0.5, 0.0) and
              len(lamp.node_tree.nodes) == len(plain.node_tree.nodes), "%s %s" % (tuple(lamp.color), web))
        loaded = len(bpy.data.images)
        for name, root, word in (("LightEmpty", image("empty.png"), "empty.png"),
                                 ("LightBroken", tx.ColorRamp(tx.Checker(), None), "Traceback")):
            lamp, said = light(name, root)
            kinds = sorted(n.bl_idname for n in lamp.node_tree.nodes)
            check("light texture: %s keeps its color, a line on the console" % name, _painted(lamp) is None and
                  kinds == ["ShaderNodeEmission", "ShaderNodeOutputLight"] and
                  tuple(lamp.color) == (0.5, 0.25, 1.0) and word in said and name in said and
                  len(bpy.data.images) == loaded, "%s %s" % (kinds, said))
    finally:
        for lamp in made:
            bpy.data.lights.remove(lamp)
        for text in texts.values():
            bpy.data.texts.remove(text)
        for block in [i for i in bpy.data.images if i.as_pointer() not in before]:
            bpy.data.images.remove(block)
        empty_scene()
        shutil.rmtree(scratch, ignore_errors=True)
