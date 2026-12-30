# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A light's parameter blocks read into one dictionary: read_params(); the sky a CoronaSun shines through."""
import collections
import functools
import traceback

from ... import pathnames
from ...reader import classids, pblock
from ...reader import materials as reader_materials
from .. import texmaps
from ..materials import MapRef
from ..params import finite
from .ids import (
    _AMBIENT, _CONE, _CORONA_FILE, _CORONA_LIST, _CORONA_MAP, _CORONA_PARAMS, _CORONA_SKY_TURBIDITY, _CORONA_SUN_LIST,
    _CORONA_SUN_PARAMS, _DECAY, _IES_FILE, _IES_PARAMS, _NAMES, _NO_DIFFUSE, _NO_SPECULAR, _OLD_COLOR, _OLD_DEFAULTS,
    _OLD_FALLOFF, _OLD_HOTSPOT, _OLD_MULTIPLIER, _OLD_NAMES, _OLD_START, _ON, _OVERSHOOT, _PHOTOMETRIC,
    _PHOTOMETRIC_FILE, _PHOTOMETRIC_PARAMS, _SHADOW, _SKYLIGHT_MAP, _SKYLIGHT_PARAMS, _STANDARD, _SUN_PARAMS,
    _WEB_ROTATION, ChunkError, CLASS, CORONA, CORONA_SUN, CRN_MAP_LOST, CRN_MAP_NOTHING, CRN_MAP_PATTERN,
    CRN_MAP_PEELED, CRN_TEXMAP, DECAY_NONE, DEFAULTS, DIFFUSE_DISTRIBUTION, DIRECT, IES, ISOTROPIC, LightError,
    MESH_OBJECT, MISSING, OMNI, P_MESH_SOURCE, P_TEXMAP, PHOTOMETRIC, SKYLIGHT, SLOT_BLOCK, SLOT_MESH,
    SPOT_DISTRIBUTION, STANDARD, SUN, SUN_LIST,
)
from .corona import _nodes
from .families import light_class
from .linking import light_links


def _value(block, pid, issues, default=None, name=None):
    if name is None:
        default, name = DEFAULTS[pid], _NAMES[pid]
    v = block.get(pid)
    if isinstance(v, pblock.Animated):
        issues.append("%s is animated: %r is used" % (name, default))
        return default
    if isinstance(default, tuple):
        ok = isinstance(v, tuple) and len(v) >= 3 and all(finite(c) for c in v[:3])
        return tuple(float(c) for c in v[:3]) if ok else default
    if not finite(v):
        return default
    return int(v) if isinstance(default, int) else float(v)


def read_params(scene, i, assets=None, ies_files=None):
    """(values of light object i, issues); LightError without its block. A VRayLight's are {parameter id: value} of
    every id of DEFAULTS, the others' {name: value} with CLASS; assets (reader.assets.AssetTable) names the file of
    a web, IES or Corona light; ies_files (convert.ies.Lookup) reads the IES file of a VRayIES, of a photometric
    web light and of a CoronaLight that uses one: values "ies_name" (the base name of the file found, or
    None), "photometry" (convert.ies.Photometry, or None) and "photometry_issue" (why a file found is not read, or
    None); a web light's also "rotation" (block 3, parameters 1 to 3: X, Y, Z in degrees, an animated one 0, an
    issue)."""
    family = light_class(scene, i)
    if family == STANDARD:
        return _read_standard(scene, i)
    if family in (PHOTOMETRIC, SUN, IES, SKYLIGHT, CORONA, CORONA_SUN):
        return _read_blocks(scene, i, family, assets, ies_files)
    entry = scene.entry(i)
    refs = scene.refs(i)
    target = refs.get(SLOT_BLOCK)
    te = scene.entry(target) if target is not None and 0 <= target < len(scene) else None
    if te is None or te.superclass != classids.SC_PARAMETER_BLOCK2:
        raise LightError("no parameter block (reference slot 0)")
    block = pblock.ParamBlock2.from_chunk(scene.chunk(target), scene.refs(target), refs, len(scene),
                                          (entry.superclass, entry.class_id))
    issues = list(block.issues)
    values = {pid: _value(block, pid, issues) for pid in DEFAULTS}
    for pid in (P_TEXMAP, P_MESH_SOURCE):
        ref = block.get(pid)
        values[pid] = ref.index if isinstance(ref, pblock.Reference) else None
    own = refs.get(SLOT_MESH)
    values[MESH_OBJECT] = own if own is not None and 0 <= own < len(scene) else None
    return values, issues


def _blocks(scene, i):
    """({block id: ParamBlock2} of the ParamBlock2s light object i references (the first of each id), issues): a
    block that cannot be read is skipped, an issue (its id is unknown: a needed one then counts as missing)."""
    entry = scene.entry(i)
    refs = scene.refs(i)
    found, issues = {}, []
    for slot in sorted(refs):
        target = refs[slot]
        te = scene.entry(target) if target is not None and 0 <= target < len(scene) else None
        if te is None or te.superclass != classids.SC_PARAMETER_BLOCK2:
            continue
        try:
            block = pblock.ParamBlock2.from_chunk(scene.chunk(target), scene.refs(target), refs, len(scene),
                                                  (entry.superclass, entry.class_id))
        except ChunkError as exc:
            issues.append("the parameter block of reference %d cannot be read: %s" % (slot, exc))
            continue
        found.setdefault(block.block_id, block)
    return found, issues


def _asset(blocks, where, assets):
    """The reader.assets.AssetEntry at (block id, parameter id), None when there is none or the table lacks it."""
    block = blocks.get(where[0])
    return assets.entry(block.get(where[1])) if block is not None and assets is not None else None


def _file_name(entry):
    """The base name of an asset entry, None without one."""
    if entry is None:
        return None
    return pathnames.base_name(entry.path) or pathnames.base_name(entry.resolved) or None


def _listed(block, pid):
    """How many nodes the node list pid of a block holds (a deleted one leaves an empty place)."""
    p = block.param(pid)
    return sum(isinstance(v, pblock.Reference) and v.index is not None for v in p.values or ()) if p else 0


def _read_blocks(scene, i, family, assets, ies_files=None):
    """The values of a photometric light, VRaySun, VRayIES, Skylight, CoronaLight or CoronaSun: its parameters by
    name, its file's name; a Skylight's and a CoronaLight's "map" the object index of its map, None without one; a
    VRaySun's "links" the LightLinks of its exclude or include list, None without one, also when it cannot be read (an
    issue); a CoronaLight's "ies" whether it holds an IES file and uses it, its "texture" the function _texture for its
    meters when its color is that map, else None; Corona's "listed" how many nodes the exclude list holds."""
    spec, where = {PHOTOMETRIC: (_PHOTOMETRIC_PARAMS, _PHOTOMETRIC_FILE), SUN: (_SUN_PARAMS, None),
                   IES: (_IES_PARAMS, _IES_FILE), SKYLIGHT: (_SKYLIGHT_PARAMS, None),
                   CORONA: (_CORONA_PARAMS, _CORONA_FILE), CORONA_SUN: (_CORONA_SUN_PARAMS, None)}[family]
    blocks, issues = _blocks(scene, i)
    if 0 not in blocks:
        raise LightError("no parameter block 0" + ("".join("; " + x for x in issues)))
    issues += [x for b in blocks.values() for x in b.issues]
    values = {CLASS: family}
    for name, (bid, pid, default) in spec.items():
        block = blocks.get(bid)
        values[name] = default if block is None else _value(block, pid, issues, default, name)
    for bid in sorted({bid for bid, _pid, _default in spec.values()} - set(blocks)):
        issues.append("parameter block %d is missing: its defaults are used" % bid)
    if family == PHOTOMETRIC:
        values["shape"] = _PHOTOMETRIC[scene.entry(i).class_id]
    if family == SUN:
        try:
            values["links"] = light_links(scene, i)
        except ChunkError as exc:
            values["links"] = None
            issues.append(SUN_LIST % exc)
    if family in (SKYLIGHT, CORONA):
        ref = blocks[0].get(_SKYLIGHT_MAP if family == SKYLIGHT else _CORONA_MAP)
        values["map"] = ref.index if isinstance(ref, pblock.Reference) else None
    if family == CORONA:
        values["ies"] = bool(values["ies_on"]) and blocks[0].get(_CORONA_FILE[1]) is not None
        values["texture"] = None
        if values["color_mode"] == CRN_TEXMAP and values["map"] is not None:
            index = ies_files.index if ies_files is not None else None
            values["texture"] = functools.lru_cache(maxsize=None)(  # described once per scale of its nodes
                functools.partial(_texture, scene, values["map"], assets, index))
    if family in (CORONA, CORONA_SUN):
        values["listed"] = _listed(blocks[0], _CORONA_LIST if family == CORONA else _CORONA_SUN_LIST)
    entry = _asset(blocks, where, assets) if where else None
    values["file"] = _file_name(entry)
    web = family == PHOTOMETRIC and values["distribution"] not in (ISOTROPIC, SPOT_DISTRIBUTION, DIFFUSE_DISTRIBUTION)
    if web:
        block = blocks.get(_WEB_ROTATION[0][0])
        values["rotation"] = tuple(0.0 if block is None else _value(block, pid, issues, 0.0, "web %s rotation" % axis)
                                   for (_bid, pid), axis in zip(_WEB_ROTATION, "XYZ"))
    if family == IES or web or values.get("ies"):
        values["ies_name"] = values["photometry"] = values["photometry_issue"] = None
        if ies_files is not None and entry is not None:
            values["ies_name"], values["photometry"], values["photometry_issue"] = ies_files.found(entry.path,
                                                                                                   entry.resolved)
    return values, issues


def _texture(scene, i, assets, index, meters):
    """(name, graph, issues) of map object i as the color of a CoronaLight: its convert.texmaps TextureGraphIR, its
    image files looked up by index (a convert.textures.TextureIndex), meters per file unit; graph None and the reason in
    issues when it converts to nothing, an image is not found or a texture rule fails (it costs the light its map, never
    the scene)."""
    name = "object %d" % i
    try:
        graph = reader_materials.MaterialGraph(scene)
        name = graph.get(i).name or name
        converter = texmaps.TexmapConverter(graph, assets, textures=index, renderer=texmaps.CORONA_RENDERER,
                                            meters=meters)
        out = converter.convert(MapRef(i), texmaps.COLOR)
    except ChunkError as exc:
        return name, None, [str(exc)]
    except Exception as exc:
        print("MaxDrop: texture %s of a CoronaLight not converted:\n%s" % (name, traceback.format_exc()), end="")
        return name, None, ["%s: %s" % (type(exc).__name__, exc)]
    if out is None:
        return name, None, [reason for _index, reason in converter.stats.issues] or [CRN_MAP_NOTHING]
    lost = next((n.name for n in _nodes(out.root) if isinstance(n, texmaps.Image) and n.found is None), None)
    if lost is not None:
        return name, None, [CRN_MAP_LOST % lost]
    stats = converter.stats
    simpler = [text % ", ".join(sorted(classes)) for text, classes in ((CRN_MAP_PEELED, stats.peeled),
                                                                       (CRN_MAP_PATTERN, stats.approximated))
               if out.approximated and classes]
    return name, out, list(out.issues) + simpler


class CoronaSky(collections.namedtuple("CoronaSky", "turbidity issue")):
    """The CoronaSky a CoronaSun shines through; issue: why its turbidity is only the default, or None."""
    __slots__ = ()


def corona_sky(scene, env):
    """The CoronaSky in use as the environment map of env (convert.environment Environment, or None), None without
    one."""
    if env is None or not env.use_map or env.map is None or \
            not scene.is_a(env.map, classids.SC_TEXMAP, classids.CORONA_SKY):
        return None
    pid, default = _CORONA_SKY_TURBIDITY
    try:
        blocks, _issues = _blocks(scene, env.map)
    except ChunkError:
        blocks = {}
    v = blocks[0].get(pid) if 0 in blocks else None
    if finite(v):
        return CoronaSky(float(v), None)
    return CoronaSky(default, MISSING % ("the turbidity of its CoronaSky", default))


def _u16(chunk, cid, default):
    c = chunk.first(cid) if chunk.container else None
    if c is None or c.container or c.payload_size < 2:
        return default
    return c.unpack("<H")[0]


def _read_standard(scene, i):
    """The values of a standard light: its old ParamBlock (reference 0) and the chunks of the light object."""
    entry = scene.entry(i)
    target = scene.refs(i).get(SLOT_BLOCK)
    if target is None or not 0 <= target < len(scene) or not scene.is_a(target, classids.SC_PARAMETER_BLOCK,
                                                                         classids.PARAM_BLOCK):
        raise LightError("no parameter block (reference slot 0)")
    block = pblock.ParamBlock.from_chunk(scene.chunk(target))
    issues = list(block.issues)
    kind = _STANDARD[entry.class_id]

    def old(index):
        default = _OLD_DEFAULTS[index]
        v = block.get(index)
        if isinstance(default, tuple):
            ok = isinstance(v, tuple) and len(v) >= 3 and all(finite(c) for c in v[:3])
            v = tuple(float(c) for c in v[:3]) if ok else None
        elif finite(v):
            v = float(v)
        else:
            v = None
        if v is None:
            issues.append(MISSING % (_OLD_NAMES[index], default))
            return default
        return v

    chunk = scene.chunk(i)

    def present(cid):
        return chunk.container and chunk.first(cid) is not None

    values = {CLASS: STANDARD, "shape": kind, "on": _u16(chunk, _ON, 1), "decay": _u16(chunk, _DECAY, DECAY_NONE),
              "color": old(_OLD_COLOR), "multiplier": old(_OLD_MULTIPLIER), "start": 0.0,
              "rectangle": kind != OMNI and _u16(chunk, _CONE, 1) == 0, "overshoot": present(_OVERSHOOT),
              "diffuse": not present(_NO_DIFFUSE), "specular": not present(_NO_SPECULAR),
              "ambient": present(_AMBIENT), "shadow": _u16(chunk, _SHADOW, 1)}
    if kind != DIRECT and values["decay"] != DECAY_NONE:  # unused otherwise: no issue when it is missing
        values["start"] = old(_OLD_START[kind])
    if kind != OMNI:
        values["hotspot"], values["falloff"] = old(_OLD_HOTSPOT), old(_OLD_FALLOFF)
    return values, issues
