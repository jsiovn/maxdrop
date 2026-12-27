# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The edits the M7 modifiers keep: Edit Mesh, Edit Poly and Edit Spline in a context's per-node data (0x2512),
the FFDs' control points in their own chunks. Read and bounded here, never applied (convert/ decides what it can
replay).

    data = modifier.context.data                # reader/modifiers.py: the 0x2512 chunk, or None
    em = read_edit_mesh(data)                   # EditMesh(state, vertex_count, face_count, records in file order)
    ep = read_edit_poly(data)                   # EditPoly(operations in the order they were applied)
    es = read_edit_spline(data)                 # EditSpline(state, inputs, maps, stored)
    pts = read_ffd(scene.chunk(modifier.index), 27)  # an FFD's n control points (8, 27, 64), lattice coordinates
    level, raw = read_edit_mesh_level(scene.chunk(modifier.index))   # its sub-object level (also read_edit_poly_level)
    soft, raw = read_edit_mesh_soft(scene.chunk(modifier.index))     # its soft selection switch
    soft = edit_poly_soft(modifier.blocks)      # an Edit Poly's, from its parameter blocks
    bits = read_edit_poly_selection(data, 0x0200)   # an Edit Poly's selection (vertices), None when not stored
    CONTEXT_READERS[(superclass, class_id)]     # the reader of a class whose data is in its context

Edit Mesh: 0x2512{0x2740 u32 state, 0x4000{0x0100 u32 vertex count, 0x0110 u32 face count, records}}; a record is
a u32 count then fixed-size items (Clones 0x0130, Moves 0x0140, MadeFaces 0x0208, FaceRemaps 0x0210,
AttributeChanges 0x0220, SmoothingChanges 0x0230, MapVerticesSet 0x0330, MapVertices 0x0334, MapFaces 0x0338,
MapFaceRemaps 0x033B: one record per chunk), a container of a BitArray (DeletedVertices 0x0170, DeletedFaces 0x0270,
VertexChannels 0x0340, HiddenVertices 0x0430; Selection 0x0400, 0x0410, 0x0420 when they hold one), a u32 channel
then one f32 per vertex (VertexValues 0x0360), or a u32 (Constant 0x0300, 0x0320, 0x0324, 0x0328); any other record
is kept as Unknown(id, size), never dropped. Edit Poly: selections, then per operation 0x0230 u32 id,
0x0234{0x0600{0x0400 the selection, 0x0410 per parameter: u32 id and its raw value}} and an optional 0x0238 (0x12C3 u32
count, 0x12C4 that many 3 x f32 offsets, 0x12C5 the node's name; empty after a transform that moved nothing, which
is left out of the operations); the selections before them: 0x0200 vertices, 0x0210 edges, 0x0220 faces, each a container of a BitArray. The level each was left in is the modifier's own chunk's: Edit
Mesh 0x2800 (u16: EDIT_MESH_LEVELS), Edit Poly 0x0100 (u32: EDIT_POLY_LEVELS); its soft selection switch (0 off, 1 on:
geometry.SOFT_SWITCH): Edit Mesh u32 0x2820 in the same chunk, Edit Poly parameter 5 of its ParamBlock2 of block id
0. Edit Spline: 0x2512{0x1000{0x1020 u32 state, 0x1030{0x1000 u32 input splines, 0x1010{0x1010: u32 n, n records of i32 output
spline, i32 output vertex, 3 x f32 offset, u32}}, 0x1040 the shape as of the last edit, Editable Spline splines}}. A
BitArray 0x2700: u32 bit count, then the bits, 8 to a byte. docs/FORMAT.md ("Edit Spline, Edit Mesh and Edit Poly",
"Smooth and FFD 2x2x2", "The FFD family") says which fixture shows what.

The file comes from anywhere: a count is checked against its chunk's size before anything is made; a record cut
short or longer than its items, a BitArray longer than its chunk, a float that is not finite, a leaf where a
container belongs (but an empty 0x0238), raise EditError (a ChunkError) with a short reason: the modifier is not
applied. Everything returned is plain data (ints, floats, bytes, tuples): nothing holds the file. One read makes at
most MAX_ITEMS records, items, set bits and offsets. No bpy.
"""
import collections
import contextvars
import functools
import math
import struct

from . import chunks, classids, shapes
from .geometry import FACE, OBJECT, SOFT_SWITCH, VERTEX

ChunkError = chunks.ChunkError

FFD_2X2X2_POINTS = 8
MAX_ITEMS = 1 << 22  # per modifier read: records, items, set bits and offsets made into Python objects

_U32 = struct.Struct("<I")
_SET_BITS = bytes(bin(i).count("1") for i in range(256))  # per byte value (int.bit_count needs Python 3.10)
_BITS = 0x2700
# Edit Mesh
_MESH_STATE, _MESH_EDIT, _VERTEX_COUNT, _FACE_COUNT = 0x2740, 0x4000, 0x0100, 0x0110
_CLONES, _MOVES, _MADE_FACES, _ATTRIBUTES, _SMOOTHING = 0x0130, 0x0140, 0x0208, 0x0220, 0x0230
_DELETED_FACES, _MAP_VERTICES, _MAP_FACES = 0x0270, 0x0334, 0x0338
_FACE_REMAPS, _MAP_VERTICES_SET, _MAP_FACE_REMAPS, _VERTEX_VALUES = 0x0210, 0x0330, 0x033B, 0x0360
_DELETED_VERTICES, _VERTEX_CHANNELS, _HIDDEN_VERTICES = 0x0170, 0x0340, 0x0430
_CONSTANTS = frozenset((0x0300, 0x0320, 0x0324, 0x0328))
_SELECTIONS = frozenset((0x0400, 0x0410, 0x0420))
# Edit Poly
_OPERATION, _PARAMETERS, _NODE_DATA = 0x0230, 0x0234, 0x0238
_TRANSFORM = 53
_PARAMETER_LIST, _SELECTION, _PARAMETER = 0x0600, 0x0400, 0x0410
_PARAMETER_KNOWN = frozenset((_SELECTION, _PARAMETER, 0x0440, 0x0450))  # 0x0440, 0x0450: in every fixture, not decoded
_OFFSET_COUNT, _OFFSETS, _NODE_NAME = 0x12C3, 0x12C4, 0x12C5
# Edit Spline
_SPLINE_EDIT, _SPLINE_STATE, _SPLINE_MAP, _INPUTS, _VERTEX_MAP, _STORED = 0x1000, 0x1020, 0x1030, 0x1000, 0x1010, 0x1040
_STORED_SPLINE = 0x1010
_POLY_SELECTIONS = frozenset((0x0200, 0x0210, 0x0220))  # vertices, edges, faces
# FFD
_FFD_POINTS, _FFD_COUNTS = 0x0200, 0x0300
_COUNTS = struct.Struct("<3I")
# The level each was left in (docs/FORMAT.md "A sub-object selection below"): reader.geometry's names
_MESH_LEVEL, _POLY_LEVEL = 0x2800, 0x0100
EDIT_MESH_LEVELS = {0: OBJECT, 1: VERTEX, 3: FACE}
EDIT_POLY_LEVELS = {0: OBJECT, 1: VERTEX, 4: FACE}  # 4: polygon level
# Soft selection (docs/FORMAT.md "A soft selection"): Edit Mesh's chunk; Edit Poly's block id and parameter id
_MESH_SOFT, _POLY_SOFT_BLOCK, _POLY_SOFT = 0x2820, 0, 5
# An Edit Poly record's operation id (0x0230) -> the operation's name: docs/FORMAT.md's table (3ds Max's own
# numbering, the interface's PolyOperationID)
EDIT_POLY_OPERATIONS = {
    9: "Cap", 10: "Delete Vertex", 11: "Delete Face", 12: "Detach Vertex", 13: "Detach Face", 14: "Split Edges",
    15: "Break Vertex", 16: "Collapse Vertex", 17: "Collapse Edge", 18: "Collapse Face", 20: "Slice",
    21: "Slice Selected Faces", 22: "Weld Vertex", 23: "Weld Edge", 25: "Make Planar", 26: "Remove Isolated Vertices",
    27: "MeshSmooth", 28: "Tessellate", 29: "Retriangulate", 30: "Flip Face", 31: "Flip Element", 32: "Bevel",
    33: "Chamfer Vertex", 34: "Chamfer Edge", 35: "Cut", 38: "Inset", 39: "Extrude Vertex", 40: "Extrude Edge",
    41: "Extrude Face", 43: "Connect Edges", 44: "Connect Vertices", 48: "Remove Isolated Map Vertices",
    49: "Remove Vertex", 50: "Remove Edge", 51: "Outline", 53: "Transform", 54: "Delete Edge", 56: "Create",
    57: "Align", 59: "Target Weld Vertex", 61: "Edit Triangulation", 62: "Create Edge", 63: "Clone Vertex",
    64: "Clone Edge", 65: "Clone Face", 66: "Insert Vertex in Edge", 67: "Insert Vertex in Face", 68: "Autosmooth",
    69: "Set Smooth", 70: "Set Material", 74: "Bridge Border", 75: "Bridge Polygon", 76: "Make Planar in X",
    77: "Make Planar in Y", 78: "Make Planar in Z", 80: "Relax", 82: "Bridge Edge", 84: "Remove Edge Remove Vertices",
    87: "Make Hard Edges", 88: "Make Smooth Edges",
}

_VECTOR = struct.Struct("<3f")
_CLONE = struct.Struct("<i3f")  # source -1: a vertex made at its offset (FixtureEMTess)
_INDEXED_VECTOR = struct.Struct("<I3f")
_REMAP = struct.Struct("<5I")
_F32 = struct.Struct("<f")
_MADE_FACE = struct.Struct("<6I")
_TRIPLE = struct.Struct("<3I")
_SPLINE_RECORD = struct.Struct("<ii3fI")


class EditError(ChunkError):
    """An edit modifier's data that cannot be read; the message is a short reason."""


class Bits(collections.namedtuple("Bits", "count indices")):
    """A BitArray: its bit count and the indices of the bits set, ascending."""
    __slots__ = ()


class Clone(collections.namedtuple("Clone", "source offset")):
    """A vertex made, appended: at incoming vertex source's position plus offset; source -1: at offset."""
    __slots__ = ()


class Move(collections.namedtuple("Move", "vertex offset")):
    __slots__ = ()


class MadeFace(collections.namedtuple("MadeFace", "lead vertices smoothing flags")):
    """A face made, appended: lead the face it was made from, its three vertices, its smoothing groups and flags (the
    high 16 bits: the zero-based material ID; the low bits the edge visibility 0x1, 0x2, 0x4)."""
    __slots__ = ()

    @property
    def material(self):
        return self.flags >> 16


class FaceRemap(collections.namedtuple("FaceRemap", "face corners vertices")):
    """Face face's corners in mask corners (0x1, 0x2, 0x4: corners 0, 1, 2) go to the same corner of vertices (three
    indices; a corner not in the mask holds anything): vertices in 0x0210, map vertices in 0x033B."""
    __slots__ = ()


class MapVertexSet(collections.namedtuple("MapVertexSet", "vertex uvw")):
    """Map vertex vertex set to uvw (0x0330)."""
    __slots__ = ()


class AttributeChange(collections.namedtuple("AttributeChange", "face what value")):
    """what, a mask: 0x1, 0x2, 0x4 the visibility of edges 1, 2, 3, 0x8 hidden, 0x10 the material ID; value the same
    bits, the zero-based ID shifted left by 5."""
    __slots__ = ()


class SmoothingChange(collections.namedtuple("SmoothingChange", "face mask groups")):
    """The face's groups inside mask become groups; those outside it stay."""
    __slots__ = ()


class Clones(collections.namedtuple("Clones", "items")):
    """0x0130: Clone items."""
    __slots__ = ()


class Moves(collections.namedtuple("Moves", "items")):
    """0x0140: Move items."""
    __slots__ = ()


class MadeFaces(collections.namedtuple("MadeFaces", "items")):
    """0x0208: MadeFace items."""
    __slots__ = ()


class AttributeChanges(collections.namedtuple("AttributeChanges", "items")):
    """0x0220: AttributeChange items."""
    __slots__ = ()


class SmoothingChanges(collections.namedtuple("SmoothingChanges", "items")):
    """0x0230: SmoothingChange items."""
    __slots__ = ()


class FaceRemaps(collections.namedtuple("FaceRemaps", "items")):
    """0x0210: FaceRemap items, vertices."""
    __slots__ = ()


class DeletedFaces(collections.namedtuple("DeletedFaces", "bits")):
    __slots__ = ()


class DeletedVertices(collections.namedtuple("DeletedVertices", "bits")):
    """0x0170: the incoming vertices deleted."""
    __slots__ = ()


class HiddenVertices(collections.namedtuple("HiddenVertices", "bits")):
    """0x0430: the incoming vertices hidden."""
    __slots__ = ()


class VertexChannels(collections.namedtuple("VertexChannels", "bits")):
    """0x0340: the vertex data channels the edit keeps (bit 1: the vertex weight)."""
    __slots__ = ()


class VertexValues(collections.namedtuple("VertexValues", "channel values")):
    """0x0360: a vertex data channel's values, one float per incoming vertex (channel 1: the vertex weight)."""
    __slots__ = ()


class MapVerticesSet(collections.namedtuple("MapVerticesSet", "items")):
    """Map channel 1's map vertices set (0x0330): MapVertexSet items."""
    __slots__ = ()


class MapFaceRemaps(collections.namedtuple("MapFaceRemaps", "items")):
    """Map channel 1's map faces remapped (0x033B): FaceRemap items, map vertices."""
    __slots__ = ()


class MapVertices(collections.namedtuple("MapVertices", "points")):
    """Map channel 1's map vertices made (0x0334)."""
    __slots__ = ()


class MapFaces(collections.namedtuple("MapFaces", "faces")):
    """Map channel 1's map faces made (0x0338): three map vertex indices each."""
    __slots__ = ()


class Constant(collections.namedtuple("Constant", "id value")):
    """A u32 record not decoded (0x0300, 0x0320, 0x0324, 0x0328)."""
    __slots__ = ()


class Selection(collections.namedtuple("Selection", "id bits")):
    """A selection, a BitArray: Edit Mesh 0x0400 vertices, 0x0410 edges, 0x0420 faces; Edit Poly 0x0200 vertices,
    0x0210 edges, 0x0220 faces (stack_select)."""
    __slots__ = ()


class Unknown(collections.namedtuple("Unknown", "id size")):
    """A record not read here: its chunk id and payload size."""
    __slots__ = ()


class EditMesh(collections.namedtuple("EditMesh", "state vertex_count face_count records")):
    """state: 0x2740 (None without one); the incoming mesh's counts, both 0 when nothing was ever edited; records:
    in file order."""
    __slots__ = ()


class Parameter(collections.namedtuple("Parameter", "id raw")):
    """An Edit Poly operation's parameter: its id and its value as stored (4 bytes in every fixture)."""
    __slots__ = ()

    def _value(self, fmt):
        if len(self.raw) != 4:
            raise EditError("parameter %d holds %d bytes, not 4" % (self.id, len(self.raw)))
        return struct.unpack("<" + fmt, self.raw)[0]

    @property
    def f32(self):
        """The value as a finite float; EditError otherwise."""
        v = self._value("f")
        if not math.isfinite(v):
            raise EditError("parameter %d is not finite" % self.id)
        return float(v)

    @property
    def i32(self):
        return self._value("i")


class NodeData(collections.namedtuple("NodeData", "offsets name")):
    """An operation's per-node data (0x0238): one offset per incoming vertex (None without 0x12C3) and the node's
    name (None without 0x12C5)."""
    __slots__ = ()


_UNMOVED = NodeData(None, None)  # an empty 0x0238: a transform begun, nothing moved (stack_epoly_b)


class Operation(collections.namedtuple("Operation", "op selection parameters data unknown")):
    """One Edit Poly operation: its id, the selection it was applied to (Bits; None when empty), its Parameters in
    file order, its NodeData (None without 0x0238) and the chunks of it not read (Unknown: beside 0x0234, or in its
    0x0600 other than 0x0400, 0x0410, 0x0440 and 0x0450)."""
    __slots__ = ()


class EditPoly(collections.namedtuple("EditPoly", "operations")):
    __slots__ = ()


class SplineRecord(collections.namedtuple("SplineRecord", "spline vertex offset last")):
    """One Bezier vertex of the input (in vector, knot, out vector, in that order per knot): the output spline and
    vertex it went to (-1, -1 after a topology edit), the offset added to it and the last u32 (0 in the fixture)."""
    __slots__ = ()


class EditSpline(collections.namedtuple("EditSpline", "state inputs maps stored")):
    """state: 0x1020 (None without one); inputs: the number of input splines (None without 0x1030); maps: per 0x1010
    record list, in file order, a tuple of SplineRecords (every fixture has one input spline and one list; with more,
    how the lists match the inputs is not shown: a caller compares inputs with len(maps)); stored: the shape as of the
    last edit, a tuple of reader shapes.Splines (None without 0x1040)."""
    __slots__ = ()


# Edit Mesh records that are a container of a BitArray: chunk id -> record class
_BIT_RECORDS = {_DELETED_VERTICES: DeletedVertices, _DELETED_FACES: DeletedFaces, _VERTEX_CHANNELS: VertexChannels,
                _HIDDEN_VERTICES: HiddenVertices}

_BUDGET = contextvars.ContextVar("maxdrop_edits_budget")  # per read, per thread: [items left]


def _take(n, what):
    """Charge n Python objects to the read's MAX_ITEMS before they are made."""
    left = _BUDGET.get()
    if n > left[0]:
        raise EditError("%s: more than the %d items MaxDrop reads in one modifier" % (what, MAX_ITEMS))
    left[0] -= n


def _refusing(read):
    """read with its own MAX_ITEMS budget, and every ChunkError it meets in the chunk tree (or memory it cannot
    get) turned into an EditError."""
    @functools.wraps(read)
    def wrapper(chunk, *args):
        token = _BUDGET.set([MAX_ITEMS])
        try:
            return read(chunk, *args)
        except EditError:
            raise
        except (ChunkError, MemoryError, OverflowError) as exc:
            raise EditError(str(exc) or type(exc).__name__) from None
        finally:
            _BUDGET.reset(token)
    return wrapper


def _container(chunk, what):
    if chunk is None:
        raise EditError("no %s" % what)
    if not chunk.container:
        raise EditError("%s is not a container" % what)
    return chunk


def _leaf(chunk):
    if chunk.container:
        raise EditError("0x%04X is a container, not a record" % chunk.id)
    return chunk


def _u32(chunk):
    if _leaf(chunk).payload_size != 4:
        raise EditError("0x%04X of %d bytes, not a u32" % (chunk.id, chunk.payload_size))
    return chunk.unpack("<I")[0]


def _finite(values, what):
    values = tuple(float(x) for x in values)
    if not all(math.isfinite(x) for x in values):
        raise EditError("%s not finite" % what)
    return values


def _counted(chunk, item):
    """The items of a record: a u32 count, then count items of struct item, which must fill the payload."""
    size = _leaf(chunk).payload_size
    if size < 4:
        raise EditError("0x%04X of %d bytes has no count" % (chunk.id, size))
    n = chunk.unpack("<I")[0]
    if size != 4 + n * item.size:
        raise EditError("0x%04X: %d bytes for %d records of %d bytes" % (chunk.id, size, n, item.size))
    _take(n, "0x%04X" % chunk.id)
    return list(item.iter_unpack(chunk.view()[4:])) if n else []


def _bits(chunk):
    """The BitArray (0x2700) in container chunk."""
    held = _container(chunk, "0x%04X" % chunk.id).first(_BITS)
    if held is None:
        raise EditError("0x%04X holds no BitArray" % chunk.id)
    size = _leaf(held).payload_size
    if size < 4:
        raise EditError("a BitArray of %d bytes" % size)
    n = held.unpack("<I")[0]
    if (n + 7) // 8 > size - 4:
        raise EditError("a BitArray of %d bits in %d bytes" % (n, size - 4))
    raw = bytearray(held.view()[4:4 + (n + 7) // 8])
    if n % 8:
        raw[-1] &= (1 << n % 8) - 1  # the bits past the count
    _take(sum(raw.translate(_SET_BITS)), "a BitArray of %d bits" % n)
    return Bits(n, tuple(k * 8 + b for k, byte in enumerate(raw) if byte for b in range(8) if byte >> b & 1))


def _vector_items(cls, chunk, what, item=_INDEXED_VECTOR):
    return tuple(cls(v[0], _finite(v[1:], "%s %d" % (what, k))) for k, v in enumerate(_counted(chunk, item)))


def _remaps(chunk):
    return tuple(FaceRemap(v[0], v[1], v[2:]) for v in _counted(chunk, _REMAP))


def _vertex_values(chunk):
    """0x0360: a u32 channel, then f32 values filling the payload."""
    size = _leaf(chunk).payload_size
    if size < 4 or size % 4:
        raise EditError("0x%04X of %d bytes is not a channel and its values" % (chunk.id, size))
    n = (size - 4) // 4
    _take(n, "0x%04X" % chunk.id)
    values = _finite((v for (v,) in _F32.iter_unpack(chunk.view()[4:])), "vertex value")
    return VertexValues(chunk.unpack("<I")[0], values)


def _mesh_record(c):
    cid = c.id
    if cid == _CLONES:
        return Clones(_vector_items(Clone, c, "clone", _CLONE))
    if cid == _MOVES:
        return Moves(_vector_items(Move, c, "move"))
    if cid == _MADE_FACES:
        return MadeFaces(tuple(MadeFace(v[0], v[1:4], v[4], v[5]) for v in _counted(c, _MADE_FACE)))
    if cid == _ATTRIBUTES:
        return AttributeChanges(tuple(AttributeChange(*v) for v in _counted(c, _TRIPLE)))
    if cid == _SMOOTHING:
        return SmoothingChanges(tuple(SmoothingChange(*v) for v in _counted(c, _TRIPLE)))
    if cid == _FACE_REMAPS:
        return FaceRemaps(_remaps(c))
    if cid == _MAP_FACE_REMAPS:
        return MapFaceRemaps(_remaps(c))
    if cid == _MAP_VERTICES_SET:
        return MapVerticesSet(_vector_items(MapVertexSet, c, "map vertex set"))
    if cid == _VERTEX_VALUES:
        return _vertex_values(c)
    if cid in _BIT_RECORDS:
        return _BIT_RECORDS[cid](_bits(c))
    if cid == _MAP_VERTICES:
        return MapVertices(tuple(_finite(v, "map vertex %d" % k) for k, v in enumerate(_counted(c, _VECTOR))))
    if cid == _MAP_FACES:
        return MapFaces(tuple(_counted(c, _TRIPLE)))
    if cid in _CONSTANTS:
        return Constant(cid, _u32(c))
    if cid in _SELECTIONS and c.container and c.first(_BITS) is not None:
        return Selection(cid, _bits(c))
    return Unknown(cid, c.payload_size)


@_refusing
def read_edit_mesh(data):
    """The EditMesh of an Edit Mesh's per-node data (the 0x2512 chunk); EditError when it cannot be read."""
    held = _container(data, "per-node data")
    state = held.first(_MESH_STATE)
    edit = _container(held.first(_MESH_EDIT), "edit (0x4000)")
    counts = []
    for cid in (_VERTEX_COUNT, _FACE_COUNT):
        c = edit.first(cid)
        if c is None:
            raise EditError("no %s count (0x%04X)" % ("vertex" if cid == _VERTEX_COUNT else "face", cid))
        counts.append(_u32(c))
    records = []
    for c in edit.children:
        _take(1, "the records")
        if c.id not in (_VERTEX_COUNT, _FACE_COUNT):
            records.append(_mesh_record(c))
    return EditMesh(None if state is None else _u32(state), counts[0], counts[1], tuple(records))


def _selection(c):
    if c is None or not c.container or c.first(_BITS) is None:
        return None
    return _bits(c)


def _parameters(chunk, k):
    params = _container(_container(chunk, "operation %d's parameters" % k).first(_PARAMETER_LIST),
                        "operation %d's parameter list (0x0600)" % k)
    out, unknown = [], []
    _take(len(params.children), "operation %d's parameters" % k)
    for c in params.children:
        if c.id not in _PARAMETER_KNOWN:
            unknown.append(Unknown(c.id, c.payload_size))
        elif c.id == _PARAMETER:
            if _leaf(c).payload_size < 4:
                raise EditError("operation %d: a parameter of %d bytes" % (k, c.payload_size))
            raw = c.tobytes()
            out.append(Parameter(_U32.unpack_from(raw)[0], raw[4:]))
    return _selection(params.first(_SELECTION)), tuple(out), unknown


def _node_data(chunk, k, op):
    if not chunk.container:
        if chunk.payload_size == 0:
            return _UNMOVED
        raise EditError("operation %d (%s): node data of %d bytes that is not a container"
                        % (k, EDIT_POLY_OPERATIONS.get(op, "id %d" % op), chunk.payload_size))
    held = chunk
    count, values = held.first(_OFFSET_COUNT), held.first(_OFFSETS)
    if (count is None) != (values is None):
        raise EditError("operation %d: offsets without their count, or a count without offsets" % k)
    offsets = None
    if count is not None:
        n = _u32(count)
        if _leaf(values).payload_size != n * _VECTOR.size:
            raise EditError("operation %d: %d bytes for %d offsets" % (k, values.payload_size, n))
        _take(n, "operation %d's offsets" % k)
        offsets = tuple(_finite(v, "operation %d's offset %d" % (k, i))
                        for i, v in enumerate(_VECTOR.iter_unpack(values.view())))
    name = held.first(_NODE_NAME)
    return NodeData(offsets, None if name is None else _leaf(name).text())


@_refusing
def read_edit_poly(data):
    """The EditPoly of an Edit Poly's per-node data (the 0x2512 chunk): its operations; the selections stored before
    them are skipped (read_edit_poly_selection), and so is a transform that moved nothing (an empty 0x0238). EditError
    when it cannot be read."""
    held = _container(data, "per-node data")
    ops = []
    for c in held.children:
        _take(1, "the operations")
        if c.id == _OPERATION:
            ops.append([_u32(c), None, None, None, []])
        elif not ops:
            continue  # the modifier's selections
        elif c.id == _PARAMETERS:
            if ops[-1][2] is not None:
                raise EditError("operation %d has two parameter records" % (len(ops) - 1))
            ops[-1][1], ops[-1][2], more = _parameters(c, len(ops) - 1)
            ops[-1][4].extend(more)
        elif c.id == _NODE_DATA:
            if ops[-1][3] is not None:
                raise EditError("operation %d has two node data records" % (len(ops) - 1))
            ops[-1][3] = _node_data(c, len(ops) - 1, ops[-1][0])
        else:
            ops[-1][4].append(Unknown(c.id, c.payload_size))
    return EditPoly(tuple(Operation(op, sel, params or (), nd, tuple(unknown)) for op, sel, params, nd, unknown in ops
                          if op != _TRANSFORM or nd is not _UNMOVED))


@_refusing
def read_edit_poly_selection(data, cid):
    """The Bits of the Edit Poly selection cid (0x0200 vertices, 0x0210 edges, 0x0220 faces) stored before the
    operations in its per-node data (the 0x2512 chunk), None when it is not there or holds no BitArray. EditError
    when it cannot be read."""
    if cid not in _POLY_SELECTIONS:
        raise EditError("0x%04X is not an Edit Poly selection" % cid)
    for c in _container(data, "per-node data").children:
        if c.id == _OPERATION:
            break
        if c.id == cid and c.container and c.first(_BITS) is not None:
            return _bits(c)
    return None


def _stored(chunk):
    held = _container(chunk, "stored shape (0x1040)")
    splines, total = [], 0
    for k, c in enumerate(held.find_all(_STORED_SPLINE)):
        try:
            sp = shapes._spline(c)
        except ChunkError as exc:
            raise EditError("stored spline %d: %s" % (k, exc)) from None
        total += len(sp.knots)
        if total > shapes.MAX_KNOTS:
            raise EditError("a stored shape of more than %d knots" % shapes.MAX_KNOTS)
        splines.append(sp)
    return tuple(splines)


@_refusing
def read_edit_spline(data):
    """The EditSpline of an Edit Spline's per-node data (the 0x2512 chunk); EditError when it cannot be read."""
    held = _container(_container(data, "per-node data").first(_SPLINE_EDIT), "edit (0x1000)")
    state, mapped, stored = held.first(_SPLINE_STATE), held.first(_SPLINE_MAP), held.first(_STORED)
    inputs, maps = None, []
    if mapped is not None:
        _container(mapped, "vertex map (0x1030)")
        count = mapped.first(_INPUTS)
        if count is None:
            raise EditError("no input spline count (0x1030 > 0x1000)")
        inputs = _u32(count)
        for group in mapped.find_all(_VERTEX_MAP):
            for c in _container(group, "vertex map list (0x1010)").find_all(_VERTEX_MAP):
                maps.append(tuple(SplineRecord(v[0], v[1], _finite(v[2:5], "record %d's offset" % k), v[5])
                                  for k, v in enumerate(_counted(c, _SPLINE_RECORD))))
    return EditSpline(None if state is None else _u32(state), inputs, tuple(maps),
                      None if stored is None else _stored(stored))


@_refusing
def read_ffd(chunk, count=FFD_2X2X2_POINTS):
    """An FFD's control points from the modifier's own chunk: count (x, y, z) in lattice coordinates (0 .. 1 at
    rest). FFD 2x2x2, 3x3x3 and 4x4x4, m points per axis: point (i, j, k) at index (i m + j) m + k (z fastest; FFD
    2x2x2's point i at the corner ((i >> 2) & 1, (i >> 1) & 1, i & 1)); FFD(box) and FFD(cyl), their counts from
    read_ffd_counts: x (around) fastest. Charged to MAX_ITEMS. EditError when they cannot be read."""
    held = _container(chunk, "modifier chunk")
    points = held.first(_FFD_POINTS)
    if points is None:
        raise EditError("no control points (0x0200)")
    if _leaf(points).payload_size != count * _VECTOR.size:
        raise EditError("0x0200 of %d bytes for %d points" % (points.payload_size, count))
    _take(count, "0x0200")
    return tuple(_finite(v, "control point %d" % k) for k, v in enumerate(_VECTOR.iter_unpack(points.view())))


@_refusing
def read_ffd_counts(chunk):
    """FFD(box)'s points per axis (x, y, z), or FFD(cyl)'s around, across and along its axis, from the modifier's own
    chunk 0x0300 (docs/FORMAT.md "The FFD family"); read_ffd reads that many points, x (around) fastest. EditError
    when they cannot be read or a count is below 2."""
    held = _container(chunk, "modifier chunk")
    counts = held.first(_FFD_COUNTS)
    if counts is None:
        raise EditError("no point counts (0x0300)")
    if _leaf(counts).payload_size != _COUNTS.size:
        raise EditError("0x0300 of %d bytes, not three counts" % counts.payload_size)
    n = counts.unpack("<3I")
    if min(n) < 2:
        raise EditError("point counts %d x %d x %d" % n)
    return n


def _level(chunk, cid, fmt, levels):
    held = _container(chunk, "modifier chunk")
    c = held.first(cid)
    if c is None:
        return None, None
    if _leaf(c).payload_size != struct.calcsize(fmt):
        raise EditError("0x%04X of %d bytes is not a level" % (cid, c.payload_size))
    raw = c.unpack(fmt)[0]
    return levels.get(raw), raw


@_refusing
def read_edit_mesh_level(chunk):
    """(level, raw) an Edit Mesh was left in, from its own chunk: raw the stored u16 0x2800, level its
    EDIT_MESH_LEVELS name (None when not listed); (None, None) when it is not stored. EditError when it cannot be
    read."""
    return _level(chunk, _MESH_LEVEL, "<H", EDIT_MESH_LEVELS)


@_refusing
def read_edit_poly_level(chunk):
    """(level, raw) an Edit Poly was left in, from its own chunk's u32 0x0100 (EDIT_POLY_LEVELS), as
    read_edit_mesh_level."""
    return _level(chunk, _POLY_LEVEL, "<I", EDIT_POLY_LEVELS)


@_refusing
def read_edit_mesh_soft(chunk):
    """(soft, raw) of an Edit Mesh, from its own chunk's u32 0x2820: soft True or False (SOFT_SWITCH), None when raw is not
    listed; (None, None) when it is not stored. EditError when it cannot be read."""
    return _level(chunk, _MESH_SOFT, "<I", SOFT_SWITCH)


def edit_poly_soft(blocks):
    """Whether an Edit Poly's soft selection is on, from its parameter blocks (reader Modifier.blocks): True or
    False, None when not stored or not listed."""
    for _slot, block in sorted(blocks.items()):
        if block.block_id == _POLY_SOFT_BLOCK:
            value = block.get(_POLY_SOFT)
            return SOFT_SWITCH.get(value) if type(value) is int else None
    return None


CONTEXT_READERS = {
    (classids.SC_OSMODIFIER, classids.EDIT_MESH): read_edit_mesh,
    (classids.SC_OSMODIFIER, classids.EDIT_POLY): read_edit_poly,
    (classids.SC_OSMODIFIER, classids.EDIT_SPLINE): read_edit_spline,
}
