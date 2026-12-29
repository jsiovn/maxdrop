# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks of the nodes of V-Ray's utility maps: a VRayDirt's occlusion (bead maxdrop-0nh.25) on hand-made leaves and as
vray_utility_maps is imported. Nothing is rendered."""
import os
import shutil
import tempfile

import bpy

from .core import check, close, empty_scene, ROOT
from .nodes import _from, _input, _principled, _write_png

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
