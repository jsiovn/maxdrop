# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The base geometry of Editable Mesh, Editable Poly and ProBoolean objects as numpy arrays.

    mesh = read_mesh(scene, i)          # MeshData, or None for an object of another class
    mesh.positions                      # float32 (N, 3), object space, file units
    mesh.loop_vertices, mesh.loop_starts, mesh.loop_totals    # polygons stay polygons
    mesh.smoothing_groups               # uint32 per face, one bit per group (bit 0 = group 1)
    mesh.material_ids                   # uint16 per face, zero-based (3ds Max shows 1 for 0)
    mesh.maps[1].uvw, mesh.maps[1].indices                    # per channel: float32 (M, 3), int32 per loop
    mesh.diagonals, mesh.vertex_remap   # Editable Poly: its triangulation diagonals, stored -> live vertex (or None)
    mesh.hidden                         # bool per loop, its edge to the next one is hidden (or None)
    mesh.subobject                      # SubObject: the level it was left in, its selected vertices and faces,
                                        # whether soft selection is on

The first two keep their mesh in a 0x08FE container. docs/FORMAT.md says which fixture shows what.

Editable Mesh: 0x0914 = u32 count + 3 x f32 per vertex; 0x0912 = u32 count + 20 bytes per triangle (3 x u32 vertex,
u32 smoothing groups, u32 flags: 0x1, 0x2, 0x4 the edges from corner 0, 1, 2 to the next one visible, high 16 bits
the material ID). Each map channel is 0x0959 (i32 channel), then 0x2394 (u32 count + 3 x f32 per map vertex) and
0x2396 (u32 count = face count, 3 x u32 per face).

ProBoolean: 0x0150, its result as 3ds Max last evaluated it, in place of the 0x08FE of an Editable Mesh, with the same
chunks. 0x0130 = 2 x i32, the ticks from and to which it is valid: read_mesh raises OutOfDate, before it reads the mesh,
unless frame 0 is among them. The operands are not read.

Editable Poly: 0x0100 = u32 count, per vertex u32 flags and, unless the vertex is dead (flag 0x2), 3 x f32.
0x011A = u32 count, per face u32 degree, the vertices, a u16 field mask, then the fields the mask names, in this
order: 0x01 u32 face flags (a dead face has degree 0 and flag 0x2), 0x08 u16 material ID, 0x10 u32 smoothing
groups, 0x20 2 * (degree - 3) x u32 triangulation diagonals. Each map channel is 0x0124 (i32 channel), 0x0128
(u32 count + 3 x f32 per map vertex) and 0x012B (per stored face, dead ones included: u32 degree + the map
vertices; a dead face's map face keeps its old length).
Dead vertices and faces are left out; the vertices are renumbered (vertex_remap keeps how). The diagonals of the
live faces are kept as stored (diagonals), unchecked: a rule that uses them checks them.

The sub-object level the object was left in and its selection (docs/FORMAT.md "A sub-object selection below"):
Editable Poly 0x0130 (u32: POLY_LEVELS), the selection bit 0x1 of a vertex's and a live face's flags; Editable Mesh
0x092A (u32: MESH_LEVELS), 0x092C the selected vertices and 0x092D the selected faces, each a container of a 0x2700
BitArray (u32 bit count, then the bits, 8 to a byte), left out when nothing is selected. Soft selection (Use Soft
Selection, docs/FORMAT.md "A soft selection"): an Editable Mesh's u32 0x4020 in its own chunk (beside 0x08FE), an
Editable Poly's parameter 4 of its ParamBlock2 of block id 0 (read_mesh only, at a sub-object level: the block is
another object), 0 off and 1 on (SOFT_SWITCH). A level not stored, a value not listed or a selection that cannot be read is kept as such
(SubObject): never a GeometryError, the mesh is read all the same.

Channel numbers are kept as stored: 0 = vertex color, 1 and up = texture coordinates, -1 and -2 = illumination and
alpha. Fixed-size records are read as numpy views (no Python loop); the variable-length Poly records take one loop
that only collects byte slices. The file comes from anywhere: a size that does not match its count, an index past
its array, an unknown face field, a record cut short, a map face whose degree differs from its face, or more than
MAX_VERTICES vertices or MAX_LOOPS face corners in one mesh raise GeometryError (a ChunkError) for that object
only. Arrays are copies: nothing keeps the file's mapping alive. Indices are int32, far above the caps.
read_mesh(scene, i, check) calls check() every CHECK_EVERY records of a record loop and before the map faces of each
channel past CHECK_EVERY words, never in a loop's first block (its caller asked just before the mesh): an
exception it raises (a cancelled import; not a MaxFileError, MemoryError or OverflowError) ends the read
unchanged, never as a GeometryError.
No bpy; numpy is imported when a mesh is read.
"""
import array
import collections
import struct

from . import chunks, classids, pblock
from .errors import MaxFileError

ChunkError = chunks.ChunkError

GEOMETRY = 0x08FE
# Per mesh: counts before numpy allocates, the corners of an Editable Poly once its face records are walked (their
# bytes bound that walk). Scene B's largest mesh has 1.5 million vertices and 5.6 million loops; past these a mesh
# alone takes gigabytes in Blender, and its int32 indices stay far from overflow.
MAX_VERTICES = 1 << 26  # vertices, and map vertices of one channel
MAX_LOOPS = 1 << 27  # face corners
DEAD = 0x2  # vertex, edge and face flag of Editable Poly records that are no longer part of the mesh
# Records of a Python loop between two calls of a read's check (about 50 ms of Editable Poly faces). The first block
# goes unchecked: the caller asked just before the mesh.
CHECK_EVERY = 1 << 16
# Shared by the readers of proxy files (vrmesh, cgeo); max_loops is what their caller allows
MAPS = 3  # mapping channels max_loops allows for each face corner; of a mesh with more, fewer corners fit
MAX_RATIO = 1032  # deflate packs at most 258 bytes into 2 bits: a larger declared size cannot be true

# The sub-object levels (SubObject.level); the stored values each class uses for them
OBJECT, VERTEX, FACE = "object", "vertex", "face"
POLY_LEVELS = {0: OBJECT, 1: VERTEX, 3: FACE}  # 3: polygon level
MESH_LEVELS = {1: OBJECT, 2: VERTEX, 4: FACE}
SELECTED = 0x1  # vertex and face flag of Editable Poly records that are selected
SOFT_SWITCH = {0: False, 1: True}  # the stored soft selection switch (SubObject.soft); Edit Mesh's and Edit Poly's too

# Editable Poly
_P_VERTS, _P_FACES, _P_LEVEL = 0x0100, 0x011A, 0x0130
_P_MAP_CHANNEL, _P_MAP_VERTS, _P_MAP_FACES = 0x0124, 0x0128, 0x012B
_P_SOFT_BLOCK, _P_SOFT = 0, 4  # its ParamBlock2's block id, useSoftSel's parameter id
FACE_FLAGS, FACE_MATERIAL, FACE_SMOOTHING, FACE_DIAGONALS = 0x01, 0x08, 0x10, 0x20
_FACE_FIELDS = FACE_FLAGS | FACE_MATERIAL | FACE_SMOOTHING | FACE_DIAGONALS

# Editable Mesh
_M_VERTS, _M_FACES = 0x0914, 0x0912
_M_MAP_CHANNEL, _M_MAP_VERTS, _M_MAP_FACES = 0x0959, 0x2394, 0x2396
_M_LEVEL, _M_SELECTED_VERTS, _M_SELECTED_FACES = 0x092A, 0x092C, 0x092D
_M_EDGES = (0x1, 0x2, 0x4)  # face flags: the edge from corner 0, 1, 2 to the next corner is visible
_M_SOFT = 0x4020  # in the object's own chunk, not in 0x08FE
_BITS = 0x2700

# ProBoolean
_B_RESULT, _B_VALID = 0x0150, 0x0130

_U16 = struct.Struct("<H")
_U32 = struct.Struct("<I")
_I32 = struct.Struct("<i")


class GeometryError(ChunkError):
    pass


class OutOfDate(GeometryError):
    """The file holds no result of a compound object that is valid at frame 0: nothing is damaged."""


class Asked:
    """Calls check (None: nothing) once every CHECK_EVERY elements it is told of."""

    def __init__(self, check):
        self.check, self.left = check, CHECK_EVERY

    def __call__(self, n):
        self.left -= n
        if self.left <= 0:
            self.left = CHECK_EVERY
            if self.check is not None:
                self.check()


class MapChannel(collections.namedtuple("MapChannel", "channel uvw indices")):
    """One map channel: its number, the map vertices (float32 (M, 3)) and one map vertex index per loop (int32,
    aligned with MeshData.loop_vertices)."""
    __slots__ = ()


class SubObject(collections.namedtuple("SubObject", "level raw vertices faces error soft", defaults=(None,))):
    """The sub-object level an Editable Poly or Editable Mesh was left in, and its selection: level OBJECT, VERTEX or
    FACE, None when raw (the stored value) is not listed or None (not stored); vertices and faces, bool per live
    vertex and live face (selected), None when they cannot be read; error, why not (else None); soft, whether soft
    selection is on, None when it is not stored, not listed or cannot be read (an Editable Poly's is read at a
    sub-object level only)."""
    __slots__ = ()


class MeshData:
    """A mesh as arrays: positions float32 (N, 3); loop_vertices int32 (L,) and loop_starts int32 (F,), the first
    loop of each face; smoothing_groups uint32 (F,); material_ids uint16 (F,), zero-based; maps {channel: MapChannel}
    in file order. stored_vertices and stored_faces count the records as stored, dead ones included: what 3ds Max
    reports (polyop.getNumVerts, polyop.getNumFaces). An Editable Poly's also: diagonals, uint32, the 2 (degree - 3)
    corner indices of each face as stored (face f's at 2 (loop_starts[f] - 3 f)), None when a face of more than 3
    corners stores none; vertex_remap, int64 per stored vertex, its live index or -1 for a dead one, None when no
    vertex is dead. Both None on anything else. An Editable Mesh's also: hidden, bool per loop, whether the edge from
    it to the next loop of its face is hidden on that face; the convert side sets it on the polygons of a primitive or
    an extrusion where 3ds Max hides edges between them (convert.polygons.inside); None on anything else. subobject:
    the SubObject of an Editable Poly or Editable Mesh as read, None on anything else (an evaluated mesh: the convert
    side carries the selection). A ProBoolean's mesh has what an Editable Mesh's has."""
    __slots__ = ("positions", "loop_vertices", "loop_starts", "smoothing_groups", "material_ids", "maps",
                 "stored_vertices", "stored_faces", "diagonals", "vertex_remap", "subobject", "hidden")

    def __init__(self, positions, loop_vertices, loop_starts, smoothing_groups, material_ids, maps,
                 stored_vertices=None, stored_faces=None, diagonals=None, vertex_remap=None, subobject=None,
                 hidden=None):
        self.positions, self.loop_vertices, self.loop_starts = positions, loop_vertices, loop_starts
        self.smoothing_groups, self.material_ids, self.maps = smoothing_groups, material_ids, maps
        self.stored_vertices = len(positions) if stored_vertices is None else stored_vertices
        self.stored_faces = len(loop_starts) if stored_faces is None else stored_faces
        self.diagonals, self.vertex_remap = diagonals, vertex_remap
        self.subobject, self.hidden = subobject, hidden

    def __repr__(self):
        return "MeshData(%d vertices, %d faces, %d loops, channels %s)" % (
            len(self.positions), len(self.loop_starts), len(self.loop_vertices), sorted(self.maps))

    @property
    def loop_totals(self):
        """The number of loops (vertices) of each face, int32 (F,)."""
        import numpy
        return numpy.diff(self.loop_starts, append=numpy.int32(len(self.loop_vertices))).astype(numpy.int32)


def _geometry(chunk, cid=GEOMETRY):
    geo = chunk.first(cid) if chunk.container else None
    if geo is None or not geo.container:
        raise GeometryError("no 0x%04X geometry container" % cid)
    return geo


def _required(geo, cid):
    chunk = geo.first(cid)
    if chunk is None:
        raise GeometryError("no %04X chunk" % cid)
    return chunk


def _count(chunk, item_size):
    """The u32 count at the start of chunk, checked against the payload: count items of item_size follow."""
    if chunk.payload_size < 4:
        raise GeometryError("%04X of %d bytes has no count" % (chunk.id, chunk.payload_size))
    n, = chunk.unpack("<I")
    if chunk.payload_size != 4 + n * item_size:
        raise GeometryError("%04X: %d bytes for %d items of %d bytes" % (chunk.id, chunk.payload_size, n, item_size))
    return n


def _capped(n, cap, what):
    if n > cap:
        raise GeometryError("%d %s, more than the %d MaxDrop reads in one mesh" % (n, what, cap))
    return n


def _points(chunk, what="vertices"):
    """u32 count + 3 x f32 per point as float32 (n, 3)."""
    import numpy
    n = _capped(_count(chunk, 12), MAX_VERTICES, what)
    return numpy.array(chunk.as_array("<f4", 4, n * 3), dtype=numpy.float32).reshape(n, 3)


def _indices(values, limit, what):
    """values (unsigned ints) as int32, each below limit."""
    import numpy
    if len(values) and int(values.max()) >= limit:
        raise GeometryError("%s index %d past the %d items" % (what, int(values.max()), limit))
    return numpy.array(values, dtype=numpy.int32)


def _blocks(n):
    """(start, stop) of the CHECK_EVERY-record blocks of a loop over n records."""
    return ((lo, min(n, lo + CHECK_EVERY)) for lo in range(0, n, CHECK_EVERY))


def _channels(geo, channel_id, verts_id, faces_id, read_faces, check=None):
    """The map channels in file order: a channel chunk, then its map vertices and map faces; check() before the map
    faces of each channel of a large mesh."""
    maps, channel, uvw = {}, None, None
    for chunk in geo.children:
        if chunk.id == channel_id:
            if uvw is not None:
                raise GeometryError("map channel %d has map vertices but no map faces" % channel)
            if chunk.payload_size < 4:
                raise GeometryError("map channel chunk %04X of %d bytes" % (chunk.id, chunk.payload_size))
            channel, = chunk.unpack("<i")
            if channel in maps:
                raise GeometryError("map channel %d twice" % channel)
            uvw = None
        elif chunk.id == verts_id:
            if channel is None:
                raise GeometryError("map vertices without a channel")
            if uvw is not None:
                raise GeometryError("map channel %d has its map vertices twice" % channel)
            uvw = _points(chunk, "map vertices")
        elif chunk.id == faces_id:
            if channel is None or uvw is None:
                raise GeometryError("map faces without a channel and its map vertices")
            if check is not None and chunk.payload_size > 4 * CHECK_EVERY:  # one block: the caller asked
                check()
            maps[channel] = MapChannel(channel, uvw, _indices(read_faces(chunk), len(uvw),
                                                              "map channel %d vertex" % channel))
            channel = uvw = None
    if uvw is not None:
        raise GeometryError("map channel %d has map vertices but no map faces" % channel)
    return maps


def _level(geo, cid, levels):
    """(level, raw, error) of the u32 level chunk cid in geo: raw None when it is not stored."""
    c = geo.first(cid)
    if c is None:
        return None, None, None
    if c.container or c.payload_size != 4:
        return None, None, "%04X of %d bytes is not a u32 level" % (cid, c.payload_size)
    raw, = c.unpack("<I")
    return levels.get(raw), raw, None


def _bit_mask(geo, cid, n):
    """bool (n,) of the BitArray in container cid of geo, all False when cid is left out; GeometryError when it is
    not a BitArray of n bits."""
    import numpy
    held = geo.first(cid)
    if held is None:
        return numpy.zeros(n, dtype=bool)
    bits = held.first(_BITS) if held.container else None
    if bits is None or bits.container or bits.payload_size < 4:
        raise GeometryError("%04X holds no BitArray" % cid)
    count, = bits.unpack("<I")
    if count != n:
        raise GeometryError("%04X: a BitArray of %d bits for %d items" % (cid, count, n))
    if (n + 7) // 8 > bits.payload_size - 4:
        raise GeometryError("%04X: a BitArray of %d bits in %d bytes" % (cid, n, bits.payload_size - 4))
    raw = numpy.frombuffer(bits.view()[4:4 + (n + 7) // 8], dtype=numpy.uint8)
    return numpy.unpackbits(raw, bitorder="little")[:n].astype(bool)


def _mesh_subobject(chunk, geo, nv, nf):
    """The SubObject of an Editable Mesh's chunk and its geometry container geo (nv vertices, nf faces)."""
    level, raw, error = _level(geo, _M_LEVEL, MESH_LEVELS)
    soft = _level(chunk, _M_SOFT, SOFT_SWITCH)[0]
    try:
        return SubObject(level, raw, _bit_mask(geo, _M_SELECTED_VERTS, nv), _bit_mask(geo, _M_SELECTED_FACES, nf),
                         error, soft)
    except GeometryError as exc:
        return SubObject(level, raw, None, None, error or str(exc), soft)


def _poly_soft(scene, i):
    """SubObject.soft of Editable Poly object i: its ParamBlock2 of block id _P_SOFT_BLOCK, parameter _P_SOFT. None
    when it is not stored or cannot be read (damaged references or blocks are skipped: never a GeometryError)."""
    try:
        refs = sorted(scene.refs(i).items())
    except ChunkError:
        return None
    for _slot, t in refs:
        try:
            entry = scene.entry(t)
            if entry is None or entry.superclass != classids.SC_PARAMETER_BLOCK2:
                continue
            block = pblock.ParamBlock2.from_chunk(scene.chunk(t))
        except ChunkError:
            continue
        if block.block_id == _P_SOFT_BLOCK:
            value = block.get(_P_SOFT)
            return SOFT_SWITCH.get(value) if type(value) is int else None
    return None


def read_editable_mesh(chunk, check=None, container=GEOMETRY):
    """MeshData of an Editable Mesh object's chunk, or of another object's that holds the same chunks in container;
    check() before each large map channel's faces."""
    import numpy
    geo = _geometry(chunk, container)
    positions = _points(_required(geo, _M_VERTS))
    faces = _required(geo, _M_FACES)
    nf = _count(faces, 20)
    _capped(3 * nf, MAX_LOOPS, "face corners")
    rec = faces.as_array([("v", "<u4", (3,)), ("smooth", "<u4"), ("flags", "<u4")], 4, nf)
    loop_vertices = _indices(rec["v"].reshape(-1), len(positions), "vertex")
    loop_starts = numpy.arange(0, 3 * nf, 3, dtype=numpy.int32)
    smoothing = numpy.array(rec["smooth"], dtype=numpy.uint32)
    materials = (rec["flags"] >> 16).astype(numpy.uint16)
    hidden = ((rec["flags"][:, None] & numpy.array(_M_EDGES, dtype=numpy.uint32)) == 0).reshape(-1)
    del rec

    def map_faces(c):
        n = _count(c, 12)
        if n != nf:
            raise GeometryError("%d map faces for %d faces" % (n, nf))
        return c.as_array("<u4", 4, 3 * nf)

    maps = _channels(geo, _M_MAP_CHANNEL, _M_MAP_VERTS, _M_MAP_FACES, map_faces, check)
    return MeshData(positions, loop_vertices, loop_starts, smoothing, materials, maps,
                    subobject=_mesh_subobject(chunk, geo, len(positions), nf), hidden=hidden)


def read_pro_boolean(chunk, check=None):
    """MeshData of the result a ProBoolean object's chunk stores; OutOfDate, its mesh not read, when that is not valid
    at frame 0 or no interval says so."""
    valid = chunk.first(_B_VALID)
    if chunk.first(_B_RESULT) is not None and valid is not None and not valid.container and \
            valid.payload_size == 8:
        start, end = valid.unpack("<2i")
        if start <= 0 <= end:
            return read_editable_mesh(chunk, check, _B_RESULT)
    raise OutOfDate("the ProBoolean's stored result is not valid at frame 0")


def _poly_positions(chunk, check=None):
    """(float32 (live, 3), remap or None, selected): remap[i] is the new index of stored vertex i, -1 for a dead one;
    selected, bool per live vertex (flag SELECTED)."""
    import numpy
    if chunk.payload_size < 4:
        raise GeometryError("%04X of %d bytes has no count" % (chunk.id, chunk.payload_size))
    n, = chunk.unpack("<I")
    if n > (chunk.payload_size - 4) // 4:  # a record takes at least its 4-byte flags: refuse before allocating
        raise GeometryError("%d vertices counted in %d bytes" % (n, chunk.payload_size))
    _capped(n, MAX_VERTICES, "vertices")
    if chunk.payload_size == 4 + 16 * n:  # no dead vertex: fixed-size records
        rec = chunk.as_array([("flags", "<u4"), ("p", "<f4", (3,))], 4, n)
        if numpy.any(rec["flags"] & DEAD):
            raise GeometryError("a dead vertex with a position")
        return numpy.array(rec["p"], dtype=numpy.float32), None, (rec["flags"] & SELECTED) != 0
    data = chunk.view()
    size, off, live, points, selected = len(data), 4, bytearray(n), bytearray(), bytearray()
    try:
        for lo, hi in _blocks(n):
            if lo and check is not None:
                check()
            for i in range(lo, hi):
                flags, = _U32.unpack_from(data, off)
                if flags & DEAD:
                    off += 4
                else:
                    if off + 16 > size:
                        raise GeometryError("vertex %d cut short" % i)
                    points += data[off + 4:off + 16]
                    live[i] = 1
                    selected.append(flags & SELECTED)
                    off += 16
    except struct.error:  # only unpack_from past the payload's end raises it here: that is the check, per record
        raise GeometryError("vertex records cut short (%d of %d bytes)" % (off, size)) from None
    if off != size:
        raise GeometryError("%d bytes after the %d vertex records" % (size - off, n))
    mask = numpy.frombuffer(bytes(live), dtype=numpy.uint8).astype(bool)
    remap = numpy.full(n, -1, dtype=numpy.int64)
    remap[mask] = numpy.arange(int(mask.sum()))
    return (numpy.frombuffer(bytes(points), dtype="<f4").astype(numpy.float32).reshape(-1, 3), remap,
            numpy.frombuffer(bytes(selected), dtype=numpy.uint8).astype(bool))


def _poly_faces(chunk, check=None):
    """(loops u32, degrees of every stored face, live mask, smoothing, materials, diagonals, selected) from 0x011A:
    diagonals, the live faces' diagonal words as stored, None when a live face of more than 3 corners has none;
    selected, a byte per live face (flag SELECTED)."""
    data = chunk.view()
    size = len(data)
    if size < 4:
        raise GeometryError("%04X of %d bytes has no count" % (chunk.id, size))
    n, = _U32.unpack_from(data, 0)
    if n > (size - 4) // 6:  # a record takes at least its degree and mask: refuse before allocating
        raise GeometryError("%d faces counted in %d bytes" % (n, size))
    off = 4
    loops, degrees, live = bytearray(), array.array("I"), bytearray(n)
    smooth, mats, diagonals, diagonal, selected = array.array("I"), array.array("H"), bytearray(), 0, bytearray()
    every = True  # every live face of more than 3 corners stores its diagonals
    unpack_u32, unpack_u16 = _U32.unpack_from, _U16.unpack_from
    try:
        for lo, hi in _blocks(n):
            if lo and check is not None:
                check()
            for i in range(lo, hi):
                deg, = unpack_u32(data, off)
                start = off + 4
                off = start + 4 * deg
                if off > size:
                    raise GeometryError("face %d: %d vertices past the end" % (i, deg))
                mask, = unpack_u16(data, off)
                off += 2
                if mask & ~_FACE_FIELDS:
                    raise GeometryError("face %d: unknown field mask %04X" % (i, mask))
                flags = sg = mat = 0
                if mask & FACE_FLAGS:
                    flags, = unpack_u32(data, off)
                    off += 4
                if mask & FACE_MATERIAL:
                    mat, = unpack_u16(data, off)
                    off += 2
                if mask & FACE_SMOOTHING:
                    sg, = unpack_u32(data, off)
                    off += 4
                if mask & FACE_DIAGONALS:
                    if deg < 3:
                        raise GeometryError("face %d: diagonals of a face with %d vertices" % (i, deg))
                    diagonal = off
                    off += 8 * (deg - 3)
                degrees.append(deg)
                if deg == 0 or flags & DEAD:
                    continue
                if deg < 3:
                    raise GeometryError("face %d has %d vertices" % (i, deg))
                loops += data[start:start + 4 * deg]
                if deg > 3:
                    if mask & FACE_DIAGONALS:
                        diagonals += data[diagonal:off]
                    else:
                        every = False
                live[i] = 1
                smooth.append(sg)
                mats.append(mat)
                selected.append(flags & SELECTED)
    except struct.error:  # as in _poly_positions: a record past the payload's end, checked per record
        raise GeometryError("face records cut short (%d of %d bytes)" % (off, size)) from None
    if off != size:
        raise GeometryError("%d bytes after the %d face records" % (size - off, n))
    _capped(len(loops) // 4, MAX_LOOPS, "face corners")
    return loops, degrees, live, smooth, mats, diagonals if every else None, selected


def _poly_map_faces(chunk, degrees, live, check=None):
    """The map vertex indices of the live faces from a 0x012B payload, one record per stored face. The map face of
    a dead face keeps the length it had (scene A), so its length is read, not known."""
    import numpy
    data = chunk.view()
    size, off, out = len(data), 0, bytearray()
    try:
        for lo, hi in _blocks(len(degrees)):
            if lo and check is not None:
                check()
            for i in range(lo, hi):
                deg = degrees[i]
                n, = _U32.unpack_from(data, off)
                start = off + 4
                off = start + 4 * n
                if off > size:
                    raise GeometryError("map face %d: %d vertices past the end" % (i, n))
                if live[i]:
                    if n != deg:
                        raise GeometryError("map face %d has %d vertices, its face %d" % (i, n, deg))
                    out += data[start:off]
    except struct.error:  # as in _poly_positions: a record past the payload's end, checked per record
        raise GeometryError("map faces cut short (%d of %d bytes)" % (off, size)) from None
    if off != size:
        raise GeometryError("%d bytes after the %d map faces" % (size - off, len(degrees)))
    return numpy.frombuffer(bytes(out), dtype="<u4")


def read_editable_poly(chunk, check=None):
    """MeshData of an Editable Poly object's chunk; check() every CHECK_EVERY records of its loops and before each
    large map channel's faces."""
    import numpy
    geo = _geometry(chunk)
    positions, remap, selected_vertices = _poly_positions(_required(geo, _P_VERTS), check)
    loops, stored_degrees, stored_live, smooth, mats, diagonals, selected_faces = _poly_faces(_required(geo, _P_FACES),
                                                                                              check)
    nstored = len(remap) if remap is not None else len(positions)
    loop_vertices = _indices(numpy.frombuffer(bytes(loops), dtype="<u4"), nstored, "vertex")
    if remap is not None:
        loop_vertices = remap[loop_vertices]
        if len(loop_vertices) and int(loop_vertices.min()) < 0:
            raise GeometryError("a face uses a dead vertex")
        loop_vertices = loop_vertices.astype(numpy.int32)
    degrees = numpy.frombuffer(stored_degrees, dtype=numpy.uint32).astype(numpy.int64)
    live = numpy.frombuffer(bytes(stored_live), dtype=numpy.uint8).astype(bool)
    totals = degrees[live]
    loop_starts = numpy.zeros(len(totals), dtype=numpy.int32)
    if len(totals):
        numpy.cumsum(totals[:-1], out=loop_starts[1:])
    words = int(degrees.sum()) + len(degrees)
    layout = []  # built for the first map channel: (degree positions, words of the live faces' indices)

    def map_faces(c):
        if c.payload_size == 4 * words:  # every map face as long as its face: the layout is known
            if not layout:
                heads = numpy.zeros(len(degrees), dtype=numpy.int64)
                if len(degrees):
                    numpy.cumsum(degrees[:-1] + 1, out=heads[1:])
                keep = numpy.repeat(live, degrees + 1)  # a dead face's words, its degree included, go
                keep[heads] = False
                layout[:] = heads, keep
            heads, keep = layout
            w = c.as_array("<u4")
            if numpy.array_equal(w[heads], degrees):
                return w[keep]
        return _poly_map_faces(c, stored_degrees, stored_live, check)

    maps = _channels(geo, _P_MAP_CHANNEL, _P_MAP_VERTS, _P_MAP_FACES, map_faces, check)
    level, raw, error = _level(geo, _P_LEVEL, POLY_LEVELS)
    subobject = SubObject(level, raw, selected_vertices,
                          numpy.frombuffer(bytes(selected_faces), dtype=numpy.uint8).astype(bool), error)
    return MeshData(positions, loop_vertices, loop_starts, numpy.frombuffer(smooth, dtype=numpy.uint32).copy(),
                    numpy.frombuffer(mats, dtype=numpy.uint16).copy(), maps, nstored, len(degrees),
                    None if diagonals is None else numpy.frombuffer(bytes(diagonals), dtype="<u4").astype(numpy.uint32),
                    remap, subobject)


_READERS = {
    classids.EDITABLE_MESH: read_editable_mesh,
    classids.EDITABLE_POLY: read_editable_poly,
    classids.PRO_BOOLEAN: read_pro_boolean,
}


def read_mesh(scene, i, check=None):
    """MeshData of object i when it is an Editable Mesh, Editable Poly or ProBoolean, else None. A broken mesh raises
    GeometryError naming the object, a ProBoolean's result that is not valid at frame 0 OutOfDate. check, a callable, is
    called during the read (see the module docstring); what it raises passes unchanged unless it is one of the errors
    turned into GeometryError."""
    entry = scene.entry(i)
    if entry is None or entry.superclass != classids.SC_GEOMOBJECT:
        return None
    reader = _READERS.get(entry.class_id)
    if reader is None:
        return None
    try:
        data = reader(scene.chunk(i), check)
    except OutOfDate:
        raise
    except (MaxFileError, MemoryError, OverflowError) as exc:
        raise GeometryError("object %d (%s): %s" % (i, entry.name, exc or type(exc).__name__)) from None
    if entry.class_id == classids.EDITABLE_POLY and data.subobject.level in (VERTEX, FACE):
        data.subobject = data.subobject._replace(soft=_poly_soft(scene, i))
    return data
