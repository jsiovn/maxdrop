# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The layered materials: CoronaLayeredMtl (a base and its layers), VRayBlendMtl (a base and its coats),
VRay2SidedMtl (a front, its translucency and a back) and Blend (material 1 with material 2 mixed over it)."""
import dataclasses

from ...reader import classids
from .. import texmaps as _texmaps
from ..params import finite as _finite, flag as _flag, num as _num
from . import displacement
from .ids import (
    BLEND_AMOUNT, BLEND_CURVE, BLEND_LOWER, BLEND_MAP1, BLEND_MAP2, BLEND_MASK, BLEND_MASK_ON, BLEND_UPPER,
    CORONA_AMOUNTS, CORONA_BASE, CORONA_MASK_AMOUNTS, CORONA_MASKS, CORONA_MASKS_ON, MAX_LAYER_BSDFS, MAX_LAYERS,
    VRAY_2SIDED_FORCE_ONE_SIDED, VRAY_2SIDED_FRONT, VRAY_2SIDED_MAP, VRAY_2SIDED_MULT_DIFFUSE, VRAY_2SIDED_MULTIPLIER,
    VRAY_BLEND_ADDITIVE, VRAY_BLEND_BASE, VRAY_BLEND_COLOR, VRAY_BLEND_COLORS,
    VRAY_BLEND_MAPS, VRAY_BLEND_MULTIPLIERS, VRAY_MTL_DOUBLE_SIDED,
)
from .ir import ADD, BACK, Input, Layer, MapRef, MIX
from .values import mean
from .corona import _flag_tab, _num_tab


def _layered(conv, m, ir, base_index, layers, weigh, noun="layer", item="layer %d"):
    """The base's IR, named after layered material m, with a Layer for each of layers ([(table position, object
    index)], bottom first): at most MAX_LAYERS, and no more than MAX_LAYER_BSDFS Principled BSDFs in all (the rest left
    out, an issue). A base or layer that is a Multi/Sub-Object gives its first entry (an issue); a shadow-catcher base
    mixes as its grey, not making the object a shadow catcher. weigh(k, layer IR, out) gives the Layer of table
    position k. Returns the IR: the textures are the base's, the weights' graphs made by weigh. The issues name a
    layer by noun (its plural by an s) and a layer object by item (its object index)."""
    base = conv.convert(base_index)
    if base is None:  # not a material (the peel checks only that it is set)
        return conv._grey(m.index, "%s: base is not a material" % (m.name or conv._class_name(m),))
    out = dataclasses.replace(base, index=ir.index, name=ir.name, source=ir.source, unknown=False, shadow_catcher=False,
                              textures=dict(base.textures), issues=list(base.issues), layers=list(base.layers))
    for sub in [base_index] + [i for _k, i in layers]:
        peeled = conv.peel(sub)[0]
        if peeled is not None and conv.is_class(peeled, classids.SC_MATERIAL, classids.MULTI_SUB_MTL):
            conv.issue(m.index, "%s: Multi/Sub-Object %d mixed as its first entry" % (out.name, sub), out)
    if len(layers) > MAX_LAYERS:
        conv.issue(m.index, "%s: %d %ss, only the first %d mixed" % (out.name, len(layers), noun, MAX_LAYERS), out)
    total = 1 + sum(conv.bsdf_count(layer.ir) for layer in out.layers)
    for k, index in layers[:MAX_LAYERS]:
        layer = conv.convert(index)
        if layer is None:
            conv.issue(m.index, "%s: %s is not a material" % (out.name, item % index), out)
            continue
        total += conv.bsdf_count(layer)
        if total > MAX_LAYER_BSDFS:
            conv.issue(m.index, "%s: %ss past %d Principled BSDFs not mixed" % (out.name, noun, MAX_LAYER_BSDFS), out)
            break
        if layer.medium is not None:
            conv.issue(m.index, "%s: %s's medium not converted" % (out.name, item % index), out)
        if layer.displacement is not None:
            conv.issue(m.index, displacement.LAYER % (out.name, item % index), out)
        out.layers.append(weigh(k, layer, out))
    return out


def _mask_graph(conv, mask, value, out):
    """The TextureGraphIR (MASK: it mixes two shaded colors) of a layer's mask, its issues added to out; None without
    a mask or a TexmapConverter, or when no usable map is there."""
    if mask is None or conv.texmaps is None:
        return None
    graph = conv.texmaps.convert(mask, _texmaps.MASK, value)
    if graph is not None:
        out.issues.extend(r for r in graph.issues if r not in out.issues)
    return graph


_CLAMP = ((0.0, 0.0), (1.0, 1.0))  # a Remap's points, flat past its ends: the value clamped to 0..1


def _weight(conv, w, ref, out, curve=None):
    """A weight as V-Ray 5.2 renders it (docs/FORMAT.md, "The mix rules ... measured"), drawn for Blender: (the
    constant, its DATA TextureGraphIR or None). w: the internal value without a map (a swatch's mean as stored, a
    mix amount; 0..1); ref: the MapRef of the map at its multiplier (amount), None without one. V-Ray takes
    clamp(lerp(w, map, multiplier), 0, 1), past 100 % too, the map by its own decode (a DATA graph: a swatch as
    stored, an image by its gamma); curve (lower, upper): the map through Blend's Use Curve (a Smoothstep) first. The
    scene's rule comes last: with the gamma off the display-referred scene shows the mix decoded, which one Blender
    weight gives exactly only over black (a coat over a black base, the light from behind), so the weight is decoded
    there (a Decode of the graph's mean). No graph without a map, at a multiplier of 0, without a TexmapConverter or
    a usable map; a graph's issues go to out."""
    const = conv.swatches.channel(w)
    if ref is None or ref.amount <= 0.0 or conv.texmaps is None:
        return const, None
    raw = conv.texmaps.convert(MapRef(ref.index), _texmaps.DATA)
    if raw is None:
        return const, None
    root, f = raw.root, ref.amount
    if curve is not None:
        root = _texmaps.Smoothstep(root, *curve)
    if f < 1.0:
        root = _texmaps.Mix(_texmaps.Constant(w), root, f)
    elif f > 1.0:  # (1 - f) w + f map, then clamped
        root = _texmaps.Remap(_texmaps.Blend(_texmaps.BLEND_ADD, _texmaps.Constant((1.0 - f) * w),
                                             _texmaps.Multiply(root, _texmaps.Constant(f))), _CLAMP)
    if not conv.swatches.linear:
        root = _texmaps.Decode(root, mean=True)
    out.issues.extend(r for r in raw.issues if r not in out.issues)
    return const, _texmaps.TextureGraphIR(root, _texmaps.DATA, raw.approximated, raw.issues)


def corona_layered_mtl(conv, m, ir):
    """CoronaLayeredMtl with a base and a layer on (block 0, CORONA_*): _layered over every layer that is on and set,
    each a Layer of its amount and its mask where masksOn, at the mask amount (lerp(1, mask, mask amount))."""
    def weigh(k, layer, out):
        amount = max(0.0, _num_tab(m, CORONA_AMOUNTS, k, 1.0))
        mask = None
        if _flag_tab(m, CORONA_MASKS_ON, k, True):
            mask_amount = max(0.0, _num_tab(m, CORONA_MASK_AMOUNTS, k, 1.0))
            mask = conv.to_map(m, m.param(CORONA_MASKS, 0, tab=k), "layer mask %d" % k, mask_amount, ir=out)
        return Layer(layer, amount, mask, _mask_graph(conv, mask, 1.0, out))

    return _layered(conv, m, ir, m.param(CORONA_BASE, 0).index, conv.corona_layers(m), weigh)


def vray_blend_mtl(conv, m, ir):
    """VRayBlendMtl with a base and a coat set and on (block 0, VRAY_BLEND_*): _layered over those coats (blend_coats),
    coat 1 first, each a Layer mixed over what is below (MIX: out (1 - w) + coat w) or, in additive mode, added over
    it (ADD: out + coat w, not clamped), as V-Ray 5.2 renders them (measured). Its weight w (_weight): the mean of the
    blend color's channels as stored, each clamped to 0..1, with a blend map lerped to the map by the map multiplier
    (percent). Without a graph (no TexmapConverter, an unusable map), or a graph whose map's file is not found at
    build (Layer.fallback), the weight is the blend color's. A colored blend color where it counts is an issue: V-Ray
    blends per channel, a Mix Shader by one factor (coats numbered from 1, as 3ds Max shows them)."""
    mode = ADD if _finite(m.param(VRAY_BLEND_ADDITIVE, 0)) and m.param(VRAY_BLEND_ADDITIVE, 0) else MIX
    name = m.name or conv._class_name(m)

    def weigh(k, layer, out):
        v = m.param(VRAY_BLEND_COLORS, 0, tab=k)
        if not (isinstance(v, tuple) and len(v) >= 3 and all(_finite(c) for c in v[:3])):
            v = VRAY_BLEND_COLOR
        stored = tuple(min(1.0, max(0.0, c)) for c in v[:3])
        multiplier = max(0.0, _num_tab(m, VRAY_BLEND_MULTIPLIERS, k, 100.0) / 100.0)
        ref = m.param(VRAY_BLEND_MAPS, 0, tab=k)
        mask = conv.to_map(m, ref, "coat %d blend map" % (k + 1), multiplier, ir=out)
        weight, graph = _weight(conv, mean(stored), mask, out)
        if (graph is None or multiplier != 1.0) and max(stored) - min(stored) > 0.5 / 255:
            conv.issue(m.index, "%s: coat %d's blend color (%.3f, %.3f, %.3f) drawn as its mean, not per channel"
                       % ((name, k + 1) + stored), out)
        return Layer(layer, 1.0 if graph is not None else weight, mask, graph, mode, weight)

    return _layered(conv, m, ir, m.param(VRAY_BLEND_BASE, 0).index, conv.blend_coats(m), weigh, "coat",
                    "coat object %d")


def _translucent(side, weight, ref, graph, other, dark=False):
    """A copy of IR side letting through the share weight of the light arriving on the other side, colored by IR
    other's base color (black when dark: that light is lost): translucency the Input of the weight and its map (ref;
    graph: its DATA graph, None without one), translucency_color other's base color with its graph."""
    color = Input((0.0, 0.0, 0.0)) if dark else other.base_color
    out = dataclasses.replace(side, textures=dict(side.textures), issues=list(side.issues), layers=list(side.layers),
                              translucency=Input(weight, ref), translucency_color=color)
    color_graph = None if dark else other.textures.get("base_color")
    for key, g in (("translucency", graph), ("translucency_color", color_graph)):
        out.textures.pop(key, None)
        if g is not None:
            out.textures[key] = g
    return out


def _double_sided(conv, index):
    """Whether material object index (peeled) renders both sides of a face: a VRayMtl's option_doubleSided (on as
    created), a Standard's twoSided; None for another class or no material."""
    sub = conv.peel(index)[0] if index is not None else None
    if sub is None:
        return None
    if conv.is_class(sub, classids.SC_MATERIAL, classids.VRAY_MTL):
        return _flag(conv.graph.get(sub), VRAY_MTL_DOUBLE_SIDED[1], VRAY_MTL_DOUBLE_SIDED[0], True)
    if conv.is_class(sub, classids.SC_MATERIAL, classids.STANDARD_MTL):
        sub_ir = conv.convert(sub)
        return sub_ir.two_sided if sub_ir is not None else None
    return None


def vray_2sided_mtl(conv, m, ir):
    """VRay2SidedMtl that lets light through or shows a back material (block 0, VRAY_2SIDED_*; the peel keeps any
    other: MaterialConverter._mixes_layers): its front's IR, named after it, with a translucency t, the share of the
    light arriving on the other side, drawn as a Translucent BSDF in the other side's base color (the back material's
    where it is shown, else the front's) mixed in by t: t of that light, 1 - t of the side's own, as V-Ray 5.2
    renders it seen from the front (measured). t (_weight): the mean of the translucency color's channels as stored,
    each clamped to 0..1 (a missing one black), with a translucency map lerped to the map by the multiplier
    (percent), whatever texmap_translucency_on says (V-Ray renders the map all the same). With force1SidedSubMtls off,
    a double-sided VRayMtl lets no light through from the other side (measured): its Translucent BSDF black, so the
    side keeps its 1 - t; a Standard with twoSided is taken alike (not measured), another class a line. A colored translucency color where it
    counts is an issue (V-Ray mixes per channel), and so are Mult by front diffuse (V-Ray multiplies that light by the
    front's diffuse), a front's own layers (the translucency is drawn below them) and a front's own translucency
    (replaced). A back material that is set, on and not the front (two_sided_back) is a Layer (BACK) shown on back
    faces, with the same t in the front's base color."""
    name = m.name or conv._class_name(m)
    front_index = m.param(VRAY_2SIDED_FRONT, 0).index
    front = conv.convert(front_index)
    if front is None:  # not a material (the peel checks only that it is set)
        return conv._grey(m.index, "%s: front material is not a material" % name)
    out = dataclasses.replace(front, index=ir.index, name=ir.name, source=ir.source, unknown=False,
                              shadow_catcher=False, textures=dict(front.textures), issues=list(front.issues),
                              layers=list(front.layers))
    stored = conv.two_sided_color(m)
    ref = conv.map_ref(m, VRAY_2SIDED_MAP, None, VRAY_2SIDED_MULTIPLIER, 0, ir=out)
    weight, graph = _weight(conv, mean(stored), ref, out)
    if (graph is None or ref.amount != 1.0) and max(stored) - min(stored) > 0.5 / 255:
        conv.issue(m.index, "%s: translucency color (%.3f, %.3f, %.3f) drawn as its mean, not per channel"
                   % ((name,) + stored), out)
    through = weight > 0.0 or graph is not None
    if through and _flag(m, VRAY_2SIDED_MULT_DIFFUSE, 0, False):
        conv.issue(m.index, "%s: Mult by front diffuse not drawn: the translucency is not tinted by the front's diffuse"
                   % name, out)
    if through and front.layers:
        conv.issue(m.index, "%s: translucency drawn below the front material's layers, which let no light through"
                   % name, out)
    if through and (front.translucency.value > 0.0 or "translucency" in front.textures):
        conv.issue(m.index, "%s: the front material's own translucency replaced by this one" % name, out)
    back_index = conv.two_sided_back(m)
    for sub in (front_index, back_index):
        peeled = conv.peel(sub)[0] if sub is not None else None
        if peeled is not None and conv.is_class(peeled, classids.SC_MATERIAL, classids.MULTI_SUB_MTL):
            conv.issue(m.index, "%s: Multi/Sub-Object %d drawn as its first entry" % (name, sub), out)
    back = conv.convert(back_index) if back_index is not None else None
    if back is not None and conv.bsdf_count(front) + conv.bsdf_count(back) > MAX_LAYER_BSDFS:
        conv.issue(m.index, "%s: back material not drawn: past %d Principled BSDFs" % (name, MAX_LAYER_BSDFS), out)
        back = None
    if back is not None and back.medium is not None:
        conv.issue(m.index, "%s: back material's medium not converted" % name, out)
    if back is not None and back.displacement is not None:
        conv.issue(m.index, displacement.LAYER % (name, "back material"), out)
    dark = {}  # sub-material -> whether force1SidedSubMtls off loses the light it shades through
    if through and not _flag(m, VRAY_2SIDED_FORCE_ONE_SIDED, 0, True):
        for sub in dict.fromkeys((front_index, front_index if back is None else back_index)):
            dark[sub] = _double_sided(conv, sub)
            if dark[sub] is None:
                conv.issue(m.index, "%s: force1SidedSubMtls off over material %d, not a VRayMtl or Standard: its "
                           "light drawn through as with it on" % (name, sub), out)
    shading = front_index if back is None else back_index
    out = _translucent(out, weight, ref, graph, front if back is None else back, bool(dark.get(shading)))
    if back is not None:
        out.layers.append(Layer(_translucent(back, weight, ref, graph, front, bool(dark.get(front_index))), mode=BACK))
    return out


def blend_mtl(conv, m, ir):
    """Blend with both materials set and on (block 0, BLEND_*; one alone is peeled: MaterialConverter._sub): _layered
    with material 1 as the base and material 2 a Layer mixed over it (MIX: material 1 (1 - w) + material 2 w), as
    V-Ray 5.2 renders 3ds Max's Blend (measured). w (_weight): the mask's value (the mean of its channels) when a mask
    is set and on, through Use Curve's Smoothstep (lower, upper) when that is on, else the mix amount (a fraction,
    which Use Curve leaves alone); a mask whose file is not found at build draws the mix amount (Layer.fallback)."""
    amount = min(1.0, max(0.0, _num(m, BLEND_AMOUNT, 0, 0.0)))
    curve = (_num(m, BLEND_LOWER, 0, 0.25), _num(m, BLEND_UPPER, 0, 0.75)) if _flag(m, BLEND_CURVE, 0, False) else None

    def weigh(_k, layer, out):
        mask = conv.to_map(m, m.param(BLEND_MASK, 0), "mask", 1.0, ir=out) if _flag(m, BLEND_MASK_ON, 0, True) else None
        weight, graph = _weight(conv, amount, mask, out, curve)
        return Layer(layer, 1.0 if graph is not None else weight, mask, graph, MIX, weight)

    return _layered(conv, m, ir, m.param(BLEND_MAP1, 0).index, [(1, m.param(BLEND_MAP2, 0).index)], weigh,
                    "material", "material object %d")
