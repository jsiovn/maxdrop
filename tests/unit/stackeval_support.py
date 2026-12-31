# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What the tests of maxdrop/convert/stackeval/ share: numpy when present, the package loaded without Blender, the
stack_deform sidecar (tests/fixtures/stack_deform.eval.jsonl) and hard edges as vertex pairs from its triangles and
groups, the Smooth nodes of stack_deform read once, and small mesh builders; the Edit Mesh nodes of stack_edits and
stack_emesh and their sidecars, synthetic Edit Mesh data (0x2512 chunks); the Edit Spline nodes of stack_edits and
synthetic Edit Spline data; the Edit Poly nodes of stack_edits and stack_epoly and synthetic Edit Poly data; the FFD
nodes of stack_deform evaluated in their open file and synthetic FFD modifiers; the reach of the approximated Noises of
stack_noise."""
import importlib
import importlib.util
import json
import os
import struct
import sys
import types

try:
    import numpy
except ImportError:  # optional here: CI installs it, Blender ships it
    numpy = None

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFORM = os.path.join(ROOT, "tests", "fixtures", "stack_deform.max")
DEFORM_SIDECAR = os.path.join(ROOT, "tests", "fixtures", "stack_deform.eval.jsonl")
EDITS = os.path.join(ROOT, "tests", "fixtures", "stack_edits.max")
EDITS_SIDECAR = os.path.join(ROOT, "tests", "fixtures", "stack_edits.eval.jsonl")
EMESH = os.path.join(ROOT, "tests", "fixtures", "stack_emesh.max")
EMESH_SIDECAR = os.path.join(ROOT, "tests", "fixtures", "stack_emesh.eval.jsonl")
EPOLY = os.path.join(ROOT, "tests", "fixtures", "stack_epoly.max")
EPOLY_SIDECAR = os.path.join(ROOT, "tests", "fixtures", "stack_epoly.eval.jsonl")
EPOLY_B = os.path.join(ROOT, "tests", "fixtures", "stack_epoly_b.max")
EPOLY_B_SIDECAR = os.path.join(ROOT, "tests", "fixtures", "stack_epoly_b.eval.jsonl")

_PKG = "maxdrop_convert_test"  # the same package as test_convert_scene: the add-on's __init__ never runs
if _PKG not in sys.modules:
    _pkg = types.ModuleType(_PKG)
    _pkg.__path__ = [os.path.join(ROOT, "maxdrop")]
    sys.modules[_PKG] = _pkg
conv = importlib.import_module(_PKG + ".convert.scene")
stackeval = importlib.import_module(_PKG + ".convert.stackeval")
stackeval_base = importlib.import_module(_PKG + ".convert.stackeval.base")
smooth = importlib.import_module(_PKG + ".convert.stackeval.smooth")
material = importlib.import_module(_PKG + ".convert.stackeval.material")
edit_mesh = importlib.import_module(_PKG + ".convert.stackeval.edit_mesh")
edit_spline = importlib.import_module(_PKG + ".convert.stackeval.edit_spline")
edit_poly = importlib.import_module(_PKG + ".convert.stackeval.edit_poly")
ffd = importlib.import_module(_PKG + ".convert.stackeval.ffd")
controllers = importlib.import_module(_PKG + ".reader.controllers")
shapes = importlib.import_module(_PKG + ".reader.shapes")
extrude = importlib.import_module(_PKG + ".convert.extrude")
chunks = importlib.import_module(_PKG + ".reader.chunks")
geometry = importlib.import_module(_PKG + ".reader.geometry")
cfb = importlib.import_module(_PKG + ".reader.cfb")
classids = importlib.import_module(_PKG + ".reader.classids")
pblock = importlib.import_module(_PKG + ".reader.pblock")
reader_modifiers = importlib.import_module(_PKG + ".reader.modifiers")
reader_scene = importlib.import_module(_PKG + ".reader.scene")
_spec_patching = importlib.util.spec_from_file_location("maxdrop_test_patching",
                                                        os.path.join(ROOT, "tests", "patching.py"))
patching = importlib.util.module_from_spec(_spec_patching)
_spec_patching.loader.exec_module(patching)  # patch_all(): a split package's modules read their own names


def sidecar(path=DEFORM_SIDECAR):
    """{node name: record} of a .eval.jsonl sidecar (docs/FORMAT.md: per node mesh and probed, object space)."""
    with open(path, encoding="ascii") as f:
        return {r["name"]: r for r in map(json.loads, f) if r}


def hard_from_triangles(mesh):
    """The hard edges of a sidecar mesh (verts, faces as triangles, sg) as a set of sorted vertex pairs: an edge of
    two smoothed triangles that share no group (the oracle's rule, conv.sharp_edges)."""
    faces = numpy.asarray(mesh["faces"], dtype=numpy.int32).reshape(-1, 3)
    groups = numpy.asarray(mesh["sg"], dtype=numpy.uint32)
    sharp = conv.sharp_edges(faces.ravel(), numpy.arange(0, 3 * len(faces), 3), numpy.full(len(faces), 3), groups)
    return {tuple(e) for e in sharp.tolist()}


def hard_edges(data):
    """The hard edges of reader MeshData data as a set of sorted vertex pairs (conv.sharp_edges)."""
    sharp = conv.sharp_edges(data.loop_vertices, data.loop_starts, data.loop_totals, data.smoothing_groups)
    return {tuple(e) for e in sharp.tolist()}


def deform_smooth_nodes():
    """[(node name, the Smooth's reader Modifier, the base's reader MeshData)] of stack_deform, in walk order."""
    out = []
    with cfb.CompoundFile(DEFORM) as cf:
        sc = reader_scene.Scene.from_file(cf)
        stacks = reader_modifiers.Modifiers(sc)
        for i in sc.walk():
            node = sc.node(i)
            st = stacks.stack(node)
            if st.modifiers and st.modifiers[0].class_id == classids.SMOOTH:
                out.append((node.name, st.modifiers[0], geometry.read_mesh(sc, st.base)))
    return out


def mesh(positions, faces, groups=1, stored_vertices=None, stored_faces=None):
    """A reader MeshData of positions (V, 3) and faces (lists of vertex indices), every face in groups."""
    starts = numpy.cumsum([0] + [len(f) for f in faces[:-1]]).astype(numpy.int32)
    return geometry.MeshData(numpy.asarray(positions, dtype=numpy.float32),
                             numpy.asarray([v for f in faces for v in f], dtype=numpy.int32), starts,
                             numpy.full(len(faces), groups, dtype=numpy.uint32),
                             numpy.zeros(len(faces), dtype=numpy.uint16), {}, stored_vertices, stored_faces)


class FakeBlock:
    """A ParamBlock2 stand-in: get(pid) from a dict."""

    def __init__(self, values):
        self.values = values

    def get(self, pid, tab=0, default=None):
        return self.values.get(pid, default)


def smooth_modifier(auto=1, threshold=0.5235987901687622, bits=0, indirect=0, index=7, blocks=None):
    """A reader Modifier of class Smooth with those parameters (block 0), identity context."""
    values = {smooth.P_AUTO: auto, smooth.P_THRESHOLD: threshold, smooth.P_BITS: bits, smooth.P_INDIRECT: indirect}
    tm = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0))
    return reader_modifiers.Modifier(index, classids.SMOOTH, classids.SC_OSMODIFIER, "Smooth", True, True, True,
                                     reader_modifiers.Context(tm, None), {0: FakeBlock(values)} if blocks is None
                                     else blocks, {}, {}, None, 100, False, 0)


class FakeLegacyBlock:
    """An old ParamBlock stand-in: get(i) from a values dict, controller(i) from a controllers dict (its slot, or
    None); a parameter absent from both reads as not stored."""

    def __init__(self, values, controllers=None):
        self.values = values
        self.controllers = controllers or {}

    def get(self, i, default=None):
        value = self.values.get(i)
        return default if value is None else value

    def controller(self, i):
        return self.controllers.get(i)


def material_modifier(mat_id=1, index=9, context=None, legacy=None):
    """A reader Modifier of class Material: the 1-based panel ID in legacy[0] parameter 0, identity context by
    default. legacy overrides the legacy dict (for the no-block, not-stored and animated cases)."""
    tm = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0))
    ctx = reader_modifiers.Context(tm, None) if context is None else context
    if legacy is None:
        legacy = {0: FakeLegacyBlock({0: mat_id})}
    return reader_modifiers.Modifier(index, classids.MATERIAL_MODIFIER, classids.SC_OSMODIFIER, "Material",
                                     True, True, True, ctx, {}, legacy, {}, None, 100, False, 0)


def edits_mesh_nodes():
    """[(node name, the Edit Mesh's reader Modifier, the base's reader MeshData)] of stack_edits, in walk order (the
    per-node data is a detached copy: usable once the file is closed)."""
    out = []
    with cfb.CompoundFile(EDITS) as cf:
        sc = reader_scene.Scene.from_file(cf)
        stacks = reader_modifiers.Modifiers(sc)
        for i in sc.walk():
            node = sc.node(i)
            st = stacks.stack(node)
            if st.modifiers and st.modifiers[0].class_id == classids.EDIT_MESH:
                out.append((node.name, st.modifiers[0], geometry.read_mesh(sc, st.base)))
    return out


def emesh_nodes():
    """[(node name, its Edit Mesh reader Modifiers bottom first, whether nothing else is above them, the base's reader
    MeshData)] of stack_emesh, in walk order (detached: usable once the file is closed)."""
    out = []
    with cfb.CompoundFile(EMESH) as cf:
        sc = reader_scene.Scene.from_file(cf)
        stacks = reader_modifiers.Modifiers(sc)
        for i in sc.walk():
            node = sc.node(i)
            st = stacks.stack(node)
            ems = [m for m in st.modifiers if m.class_id == classids.EDIT_MESH]
            if ems:
                out.append((node.name, ems, len(ems) == len(st.modifiers), geometry.read_mesh(sc, st.base)))
    return out


def leaf(cid, payload=b""):
    return struct.pack("<HI", cid, 6 + len(payload)) + payload


def node(cid, *children):
    body = b"".join(children)
    return struct.pack("<HI", cid, (6 + len(body)) | 0x80000000) + body


def u32(v):
    return struct.pack("<I", v)


def edit_mesh_data(*records, counts=(4, 2)):
    """An Edit Mesh's per-node data (a 0x2512 Chunk) of the incoming counts and the records (chunk bytes)."""
    return chunks.index(node(0x2512, leaf(0x2740, u32(4)), node(0x4000, leaf(0x0100, u32(counts[0])),
                                                                 leaf(0x0110, u32(counts[1])), *records)))[0]


def counted(cid, fmt, *items):
    """A record of a u32 count and items packed by fmt."""
    return leaf(cid, u32(len(items)) + b"".join(struct.pack(fmt, *it) for it in items))


def deleted(count, *faces):
    """A deleted faces record (0x0270): a BitArray of count bits, faces set."""
    return node(0x0270, bit_array(count, *faces))


IDENTITY = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0))
# context matrices that only turn and move (an edit modifier's offsets stay in object space under them:
# stack_contexts): moved; turned 30 degrees about Z and moved, its rows as 0x2510 stores them (single precision)
MOVED_CONTEXT = IDENTITY[:3] + ((-22.1962, -6.4641, -10.0, 1.0),)
TURNED_CONTEXT = ((0.866025, 0.5, 0.0, 0.0), (-0.5, 0.866025, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0),
                  (17.8038, 3.5359, -5.0, 1.0))
# and those no fixture shows: a scale, a shear, a mirror, a value that is not finite
NOT_RIGID_CONTEXTS = {"scale": ((1.5, 0.0, 0.0, 0.0),) + IDENTITY[1:],
                      "slight scale": ((1.001, 0.0, 0.0, 0.0),) + IDENTITY[1:],
                      "shear": (IDENTITY[0], (0.5, 1.0, 0.0, 0.0)) + IDENTITY[2:],
                      "mirror": ((-1.0, 0.0, 0.0, 0.0),) + IDENTITY[1:],
                      "nan": ((float("nan"), 0.0, 0.0, 0.0),) + IDENTITY[1:],
                      "inf": IDENTITY[:3] + ((float("inf"), 0.0, 0.0, 1.0),),
                      "last column": ((1.0, 0.0, 0.0, 0.5),) + IDENTITY[1:]}


def edit_mesh_modifier(data, tm=IDENTITY, index=11):
    """A reader Modifier of class Edit Mesh whose context holds data (a 0x2512 Chunk, or None)."""
    return reader_modifiers.Modifier(index, classids.EDIT_MESH, classids.SC_OSMODIFIER, "Edit Mesh", True, True, True,
                                     reader_modifiers.Context(tm, None, data), {}, {}, {}, None, 100, False, 0)


def edits_spline_nodes():
    """[(node name, the Edit Spline's reader Modifier, the base's reader Shape, the reader Modifiers that render
    above it, bottom first)] of stack_edits, in walk order (detached: usable once the file is closed)."""
    out = []
    with cfb.CompoundFile(EDITS) as cf:
        sc = reader_scene.Scene.from_file(cf)
        stacks = reader_modifiers.Modifiers(sc)
        for i in sc.walk():
            node = sc.node(i)
            st = stacks.stack(node)
            if st.modifiers and st.modifiers[0].class_id == classids.EDIT_SPLINE:
                out.append((node.name, st.modifiers[0], shapes.read_shape(sc, st.base),
                            tuple(m for m in st.modifiers[1:] if m.renders)))
    return out


def spline_record(spline, vertex, offset=(0.0, 0.0, 0.0), last=0):
    return struct.pack("<ii3fI", spline, vertex, *offset, last)


def stored_spline(knots, closed=True):
    """An Editable Spline's 0x1010 spline chunk of reader Knots."""
    raw = b"".join(struct.pack("<iif9fI", k.kind, k.segment, 0.0, *k.point, *k.in_vec, *k.out_vec, k.material << 16)
                   for k in knots)
    return node(0x1010, leaf(0x2900, u32(len(knots))), leaf(0x290A, raw), leaf(0x290D, u32(int(closed))))


def edit_spline_data(records=None, state=4, inputs=1, lists=None, stored=None):
    """An Edit Spline's per-node data (a 0x2512 Chunk): state (None: no 0x1020), the input spline count and the record
    lists (lists, each a list of spline_record bytes; records: one list; neither: no 0x1030), stored (a list of
    stored_spline chunks; None: no 0x1040)."""
    parts = [] if state is None else [leaf(0x1020, u32(state))]
    if lists is None and records is not None:
        lists = [records]
    if lists is not None:
        parts.append(node(0x1030, leaf(0x1000, u32(inputs)),
                          *(node(0x1010, leaf(0x1010, u32(len(rs)) + b"".join(rs))) for rs in lists)))
    if stored is not None:
        parts.append(node(0x1040, *stored))
    return chunks.index(node(0x2512, node(0x1000, *parts)))[0]


def edit_spline_modifier(data, tm=IDENTITY, index=13):
    """A reader Modifier of class Edit Spline whose context holds data (a 0x2512 Chunk, or None)."""
    return reader_modifiers.Modifier(index, classids.EDIT_SPLINE, classids.SC_OSMODIFIER, "Edit Spline", True, True,
                                     True, reader_modifiers.Context(tm, None, data), {}, {}, {}, None, 100, False, 0)


def edits_poly_nodes(path=EDITS):
    """[(node name, the Edit Poly's reader Modifier, the base's reader MeshData)] of stack_edits (or the file at
    path: stack_epoly), in walk order (detached: usable once the file is closed)."""
    out = []
    with cfb.CompoundFile(path) as cf:
        sc = reader_scene.Scene.from_file(cf)
        stacks = reader_modifiers.Modifiers(sc)
        for i in sc.walk():
            node = sc.node(i)
            st = stacks.stack(node)
            if st.modifiers and st.modifiers[0].class_id == classids.EDIT_POLY:
                out.append((node.name, st.modifiers[0], geometry.read_mesh(sc, st.base)))
    return out


def bit_array(count, *indices):
    """A BitArray (0x2700) of count bits, indices set."""
    raw = bytearray((count + 7) // 8)
    for i in indices:
        raw[i // 8] |= 1 << i % 8
    return leaf(0x2700, u32(count) + bytes(raw))


def poly_operation(op, params=((14, u32(0)), (71, u32(0))), offsets=None, count=None, data=True, selection=None):
    """The chunks of one Edit Poly operation: its id, its parameters ((id, raw value) pairs), the selection it was
    applied to (None: an empty 0x0400, as a transform's; else (bit count, *indices set)) and, when data, its per-node
    data with offsets (a list of 3-tuples; None: no 0x12C3 / 0x12C4) and their count (default: theirs)."""
    sel = leaf(0x0400) if selection is None else node(0x0400, bit_array(*selection))
    plist = node(0x0600, sel, *(leaf(0x0410, u32(pid) + raw) for pid, raw in params), leaf(0x0440, u32(4)),
                 leaf(0x0450, u32(4)))
    parts = [leaf(0x0230, u32(op)), node(0x0234, plist)]
    if data:
        held = [] if offsets is None else [
            leaf(0x12C3, u32(len(offsets) if count is None else count)),
            leaf(0x12C4, b"".join(struct.pack("<3f", *o) for o in offsets))]
        parts.append(node(0x0238, *held, leaf(0x12C5, "Node".encode("utf-16-le"))))
    return b"".join(parts)


def edit_poly_data(*operations):
    """An Edit Poly's per-node data (a 0x2512 Chunk): an empty vertex selection, then the operations (chunk bytes)."""
    return chunks.index(node(0x2512, node(0x0200, leaf(0x2700, u32(0))), leaf(0x0240), *operations))[0]


def edit_poly_modifier(data, tm=IDENTITY, block=IDENTITY, index=17):
    """A reader Modifier of class Edit Poly whose context holds data (a 0x2512 Chunk, or None) and whose block (slot
    0) holds parameter 13 = block (block None: no parameter block; FakeBlock: that one)."""
    blocks = {} if block is None else {0: block if isinstance(block, FakeBlock) else FakeBlock({13: block})}
    return reader_modifiers.Modifier(index, classids.EDIT_POLY, classids.SC_OSMODIFIER, "Edit Poly", True, True, True,
                                     reader_modifiers.Context(tm, None, data), blocks, {}, {}, None, 100, False, 0)


def deform_ffd_nodes():
    """{node name: (the FFD's reader Modifier, the base's reader MeshData, ffd.evaluate's (Carrier, notes) or the
    Refused it raised, the lattice's matrix)} of stack_deform, evaluated while the file is open (the evaluator reads
    the scene)."""
    out = {}
    with cfb.CompoundFile(DEFORM) as cf:
        sc = reader_scene.Scene.from_file(cf)
        stacks = reader_modifiers.Modifiers(sc)
        for i in sc.walk():
            node = sc.node(i)
            st = stacks.stack(node)
            if st.modifiers and st.modifiers[0].class_id == classids.FFD_2X2X2:
                m, data = st.modifiers[0], geometry.read_mesh(sc, st.base)
                try:
                    result = ffd.evaluate(sc, m, stackeval.of_base(data, stackeval.EDITABLE_POLY))
                except stackeval.Refused as exc:
                    result = exc
                out[node.name] = (m, data, result, controllers.matrix(sc, m.refs[ffd.SLOT_LATTICE])[0])
    return out


REST = tuple(((i >> 2) & 1, (i >> 1) & 1, i & 1) for i in range(8))  # the FFD 2x2x2 points at rest
REST_3 = tuple((i / 2, j / 2, k / 2) for i in range(3) for j in range(3) for k in range(3))  # FFD 3x3x3's, z fastest
UNIT_BOX = ((0.0, 0.0, 0.0), (1.0, 1.0, 1.0))


def ffd_points(points=REST):
    """An FFD's own chunk (a container holding 0x0200) of the points (3-tuples: 8 by default)."""
    return chunks.index(node(0x2500, leaf(0x0200, b"".join(struct.pack("<3f", *p) for p in points))))[0]


class FakeScene:
    """A scene stand-in: chunk(i) gives the chunk held for object i."""

    def __init__(self, held):
        self.held = held

    def chunk(self, i):
        return self.held[i]


def ffd_modifier(deform=0, refs=None, tm=IDENTITY, box=UNIT_BOX, blocks=None, context=True, index=19,
                 cls=classids.FFD_2X2X2):
    """A reader Modifier of class cls (FFD 2x2x2 by default): block (slot 1) id 2 = deform (FakeBlock values when
    blocks is None), references refs (default: the lattice in slot 0, the block, the Master Point Controller), the
    context tm and box (context False: none)."""
    blocks = {1: FakeBlock({} if deform is None else {2: deform})} if blocks is None else blocks
    refs = {0: 3, 1: 4, 2: 5} if refs is None else refs
    ctx = reader_modifiers.Context(tm, box) if context else None
    return reader_modifiers.Modifier(index, cls, classids.SC_OSMODIFIER, classids.CLASSES[classids.SC_OSMODIFIER, cls],
                                     True, True, True, ctx, blocks, {}, refs, refs.get(0), 100, False, 1)


# the nodes under an approximated Noise (convert/stackeval/noise.py) by name, from tools/fixtures/stack_noise.ms: the
# Noise's reach per axis in file units, its strength (|N| < 1), with fractal times the sum of the octave weights
# 2^(-i H). MaxDrop's pattern is not 3ds Max's: a test that compares such a node with 3ds Max takes its counts and
# layout exactly, a side of its box or a coordinate within this reach, never a vertex equal to 3ds Max's
_XYZ = (4.0, 3.0, 5.0)
NOISE_REACH = {name: _XYZ for name in ("FixtureNoiseXYZ", "FixtureNoiseSeed", "FixtureNoiseScale", "FixtureNoiseGizmo",
                                       "FixtureNoiseCenter", "FixtureNoiseUVW")}
NOISE_REACH["FixtureNoiseZ"] = (0.0, 0.0, 5.0)
NOISE_REACH["FixtureNoiseFractal"] = tuple(v * sum(2.0 ** (-i * (1.0 - 0.3)) for i in range(4)) for v in _XYZ)
