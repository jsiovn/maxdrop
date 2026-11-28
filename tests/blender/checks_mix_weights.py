# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks of the material builder on the measured mix weights (maxdrop-o53.3.2): a Blend mask through Use Curve,
decoded, and a multiplier past 100 % clamped, on a layer's Mix Shader; a lost map's fallback."""
import os
import shutil
import tempfile

import bpy

from .core import check, empty_scene
from .nodes import _float_value as _value, _from, _output_of, _write_png


def _smooth(x, lower, upper):
    u = min(1.0, max(0.0, (x - lower) / (upper - lower)))
    return u * u * (3.0 - 2.0 * u)


def check_builder_mix_weights():
    """Four coats mixed over a base: Decode(Smoothstep(mask)) (a gamma-off Blend mask under Use Curve), the clamped
    lerp past 100 % (a Float Curve flat past 0 and 1 over (1 - f) w + f map), a lost mask under its curve and a
    constant map past 100 %: the first two linked into their Mix Shaders and evaluated from the nodes against the
    formulas, the third at its fallback, unlinked, the fourth folded into the Float Curve's input."""
    from maxdrop.build import materials as build_materials
    from maxdrop.convert import colors
    from maxdrop.convert import materials as cm
    from maxdrop.convert import texmaps as tx
    from maxdrop.convert import textures as ct
    empty_scene()
    scratch = tempfile.mkdtemp(prefix="maxdrop-mix-weights-")
    try:
        png = os.path.join(scratch, "mask.png")
        _write_png(png)
        img = tx.Image(1, "mask.png", "mask.png", "", ct.Found(png, ct.SCENE), colorspace=tx.NON_COLOR)
        lost = tx.Image(2, "nothere.png", "nothere.png", "", None, colorspace=tx.NON_COLOR)
        curve = tx.TextureGraphIR(tx.Decode(tx.Smoothstep(img, 0.3, 0.7), mean=True), tx.DATA)
        over = tx.TextureGraphIR(tx.Remap(tx.Blend(tx.BLEND_ADD, tx.Constant(-0.1),
                                                   tx.Multiply(img, tx.Constant(1.5))), ((0.0, 0.0), (1.0, 1.0))),
                                 tx.DATA)
        gone = tx.TextureGraphIR(tx.Decode(tx.Smoothstep(lost, 0.3, 0.7), mean=True), tx.DATA)
        flat = tx.TextureGraphIR(tx.Remap(tx.Blend(tx.BLEND_ADD, tx.Constant(-0.1),
                                                   tx.Multiply(tx.Constant(0.5), tx.Constant(1.5))),
                                          ((0.0, 0.0), (1.0, 1.0))), tx.DATA)
        base = cm.MaterialIR(90, "MixWeights", "test", base_color=cm.Input((1.0, 0.0, 0.0)))
        coat = cm.MaterialIR(91, "MixCoat", "test", base_color=cm.Input((0.0, 1.0, 0.0)))
        base.layers = [cm.Layer(coat, 1.0, cm.MapRef(1), curve, cm.MIX, 0.2),
                       cm.Layer(coat, 1.0, cm.MapRef(1, 1.5), over, cm.MIX, 0.3),
                       cm.Layer(coat, 1.0, cm.MapRef(2), gone, cm.MIX, 0.4),
                       cm.Layer(coat, 1.0, cm.MapRef(3, 1.5), flat, cm.MIX, 0.5)]
        m = build_materials.MaterialBuilder().make(base)
        top = _from(_output_of(m).inputs["Surface"])
        chain = []
        while top is not None and top.bl_idname == "ShaderNodeMixShader":
            chain.append(top)
            top = _from(top.inputs[1])
        chain.reverse()  # bottom first
        check("mix weights: a Mix Shader per coat, bottom first", len(chain) == 4, str(len(chain)))
        if len(chain) != 4:
            return
        image = next(n for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeTexImage")
        samples = (0.0, 0.2, 0.35, 0.5, 0.62, 0.9, 1.0)
        got = [_value(chain[0].inputs[0], f, image) for f in samples]
        want = [colors.srgb_to_linear(_smooth(f, 0.3, 0.7)) for f in samples]
        check("mix weights: the curved mask decoded, on the factor", chain[0].inputs[0].is_linked
              and all(abs(a - b) <= 1e-5 for a, b in zip(got, want)), "%s %s" % (got, want))
        got = [_value(chain[1].inputs[0], f, image) for f in samples]
        want = [min(1.0, max(0.0, 1.5 * f - 0.1)) for f in samples]
        check("mix weights: past 100 % the lerp extrapolated, then clamped", chain[1].inputs[0].is_linked
              and all(abs(a - b) <= 1e-4 for a, b in zip(got, want)), "%s %s" % (got, want))
        check("mix weights: a lost mask under its curve draws the fallback", not chain[2].inputs[0].is_linked
              and abs(chain[2].inputs[0].default_value - 0.4) < 1e-6, str(chain[2].inputs[0].default_value))
        got = _value(chain[3].inputs[0], 0.0, image)
        check("mix weights: a constant map past 100 % folded, through the clamp: 1.5 x 0.5 - 0.1",
              abs(got - 0.65) < 1e-4, str(got))
        bpy.data.materials.remove(m)
    finally:
        empty_scene()
        for i in list(bpy.data.images):
            bpy.data.images.remove(i)
        shutil.rmtree(scratch, ignore_errors=True)
