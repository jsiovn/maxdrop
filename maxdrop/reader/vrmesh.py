# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The mesh of a .vrmesh, the file a VRayProxy shows: version 0x1000 (docs/FORMAT.md "The .vrmesh file") and the older
layout, which has another head and is read by the same code ("The older .vrmesh layout").

    p = read(path, max_loops=budget, check=stop)    # Proxy, or VrmeshError with the reason
    p = read(path, max_loops=budget, preview=True)  # the same of the frame's preview
    p.data                                          # reader.geometry MeshData of one frame, the first by default
    p.frames                                        # how many frames the file has (1: not animated)
    p.notes                                         # lines for the caller: a wrong sum, voxels or IDs left out

The mesh is in the file's own units and axes: the file stores no unit, and a proxy's flip, scale and the meters are the
caller's. It is what 3ds Max shows of the file (the sidecars of proxies, proxy_voxels and proxy_layouts): the geometry
voxels of the frame joined, the last of the table first, each with its vertices and faces in the order of the file.
Nothing is welded: a vertex on a cut between two voxels is in both and stays double. A mapping channel that one voxel
has and another lacks is (0, 0, 0) at the corners of the other.

Read: channel 0 (vertices), 1 (faces), 6 (smoothing groups, visible edges, material IDs, zero-based as stored: the
second of a face's two, as V-Ray does) and 1000 + k with 2000 + k (mapping channel k, 0 the vertex color). Skipped:
the preview voxel (flag 2), the normals (4, 5: MeshData has no place for them, the smoothing groups carry the shading
as for an Editable Mesh), the velocity (7), names, the wire color and the list of objects (3, 8, 12), 3ds Max's hidden
map channels (k from 990 up: 999 is its vertex illumination, 998 its alpha).

With preview=True the preview voxel is read instead of the geometry voxels: a simplified mesh of the frame, three
vertices to a face, under the same limits and checks. Of it channels 0, 1 and 6 are read, of channel 6 the material ID
alone: the smoothing groups of V-Ray's previews are 0, so its faces are flat, and its triangles stay triangles whatever
the visible edges say (one committed preview says none is). It has no mapping channel. The older layout's preview has no
channel 6: ID 0. A frame without a preview is a VrmeshError.

The file comes from anywhere and is read through seeks, never whole. First the layout alone: every offset and count
against the file's size, the numbers of frames, voxels and channels against the limits below, the vertices and corners
of the whole frame against theirs and the caller's max_loops. Only then is a channel read; a compressed one is inflated
no further than one byte past its declared size. The voxels of a frame may not overlap, so no byte is read twice.
Whatever is wrong is a VrmeshError, but a wrong sum: whoever writes a file writes its sums, and another version of
V-Ray may count them differently, so it is a note. check is called about every geometry.CHECK_EVERY elements; what it
raises passes unchanged. No bpy; numpy is imported when a mesh is read.
"""
import collections
import os
import struct
import zlib

from . import geometry
from .errors import MaxFileError

MAGIC, OLD_MAGIC = b"vrmesh\0", b"vray"
VERSION = 0x1000  # the older layout has none
MAX_FRAMES = 1 << 16  # 36 minutes at 30 frames a second; each costs a seek
MAX_VOXELS = 1 << 16  # of one frame: at V-Ray's 20,000 faces a voxel far past geometry.MAX_LOOPS
MAX_CHANNELS = 256  # of one voxel: two for each of 3ds Max's 100 mapping channels, and nine others
MAX_FRAME_CHANNELS = 1 << 17  # of a frame's voxels together: each costs an object before the totals are known

GEOMETRY, PREVIEW = 1, 2  # a voxel's flags
COMPRESSED = 0x10  # a channel's flag
VERTICES, FACES, FACE_DATA = 0, 1, 6
# 1000 + k and 2000 + k, k below 990: 3ds Max has the channels 0 to 99, and hidden ones below 0 (-1 gives 999 and 1999)
MAP_VERTICES, MAP_FACES, MAP_CHANNELS = 1000, 2000, 990
ELEMENT = 12  # bytes of an element of every channel read here
_EDGES = (1, 2, 4)  # channel 6: the edges 1 to 3 that are visible
MAX_ID = 0xFFFF  # channel 6 has 32 bits for a material ID, MeshData.material_ids 16

_HEAD, _OLD_HEAD = struct.Struct("<7sIQ"), struct.Struct("<4sQ")  # the last value: the offset of the voxel tables
_COUNT = struct.Struct("<I")
_RECORD = struct.Struct("<Q6fI")
_CHANNEL = struct.Struct("<IIHHI")
_PIECE = 1 << 20  # packed bytes read at once
_STEP = ELEMENT * geometry.CHECK_EVERY  # bytes between two calls of the check


class VrmeshError(MaxFileError):
    """A .vrmesh that is not read; str() is the reason."""


class TooLarge(VrmeshError):
    """A .vrmesh that is only past the caller's max_loops."""


class Proxy(collections.namedtuple("Proxy", "data frames notes")):
    """What read() gives: data, the reader.geometry MeshData of the frame; frames, the number of frames in the file;
    notes, lines for the report."""
    __slots__ = ()


class _Channel(collections.namedtuple("_Channel", "size count id depends flags start packed sum_at")):
    """A channel of a voxel: its head's values, where its data starts, packed (the bytes of its zlib stream, None
    without compression) and where its sum is."""
    __slots__ = ()


class _Voxel(collections.namedtuple("_Voxel", "channels vertices faces maps")):
    """A geometry or preview voxel: {id: _Channel} of the channels read here, its numbers of vertices and faces, and its
    mapping channels, sorted."""
    __slots__ = ()


def read(path, max_loops=geometry.MAX_LOOPS, frame=0, check=None, preview=False):
    """The Proxy of frame (0: the first) of the .vrmesh at path, of its preview with preview; VrmeshError with the
    reason when it is not read, TooLarge when only the weight() of what is asked for is over max_loops (known before any
    mesh data is read)."""
    try:
        with open(path, "rb") as f:
            return read_stream(f, os.fstat(f.fileno()).st_size, max_loops, frame, check, preview)
    except OSError as exc:
        raise VrmeshError("cannot be read: %s" % (exc.strerror or type(exc).__name__)) from exc


def read_stream(f, size, max_loops=geometry.MAX_LOOPS, frame=0, check=None, preview=False):
    """read() of an open, seekable binary file of size bytes."""
    try:
        first, tables = _head(f, size)
        frames, records = _tables(f, size, tables, frame, geometry.Asked(check))
        voxels, notes = _voxels(f, records, first, tables, max_loops, geometry.Asked(check), preview)
        data, odd, wrong, summed = _mesh(f, voxels, geometry.Asked(check), preview)
    except MemoryError:
        raise VrmeshError("does not fit in memory") from None
    if odd:
        notes.append("%d faces with a material ID outside 0 to %d: ID 1" % (odd, MAX_ID))
    if wrong:
        notes.append("%d of its %d checksums do not match their data" % (wrong, summed))
    return Proxy(data, frames, notes)


def _bytes(f, at, n, what):
    f.seek(at)
    data = f.read(n)
    if len(data) != n:
        raise VrmeshError("the file ends inside its %s" % what)
    return data


def _head(f, size):
    """(the size of the head, the offset of the voxel tables) of a file of either layout."""
    f.seek(0)
    head = f.read(_HEAD.size)
    if head.startswith(MAGIC):
        layout = _HEAD
    elif head.startswith(OLD_MAGIC):
        layout = _OLD_HEAD
    else:
        raise VrmeshError("not a .vrmesh file of a layout MaxDrop reads")
    if len(head) < layout.size:
        raise VrmeshError("the file ends inside its head")
    _magic, *version, tables = layout.unpack_from(head)
    if version and version[0] != VERSION:
        raise VrmeshError("version 0x%X is not read (only 0x%X)" % (version[0], VERSION))
    if not layout.size <= tables <= size - _COUNT.size:
        raise VrmeshError("its voxel tables are at %d, outside the file's %d bytes" % (tables, size))
    return layout.size, tables


def _tables(f, size, tables, frame, asked):
    """(the number of frames, [(offset, flags)] of frame's voxels) of the tables at offset tables: a count of 0 ends
    them, or the end of the file."""
    frames, at, records = 0, tables, None
    while at < size:
        asked(1)
        n, = _COUNT.unpack(_bytes(f, at, _COUNT.size, "voxel tables"))
        at += _COUNT.size
        if n == 0:
            break
        if frames == MAX_FRAMES:
            raise VrmeshError("more than %d frames" % MAX_FRAMES)
        if n > MAX_VOXELS:
            raise VrmeshError("%d voxels in a frame, more than %d" % (n, MAX_VOXELS))
        if n * _RECORD.size > size - at:
            raise VrmeshError("the file ends inside its voxel tables")
        if frames == frame:
            table = _bytes(f, at, n * _RECORD.size, "voxel tables")
            records = [(r[0], r[-1]) for r in _RECORD.iter_unpack(table)]
        frames += 1
        at += n * _RECORD.size
    if records is None:
        raise VrmeshError("no frame %d: it has %d" % (frame + 1, frames))
    return frames, records


def _voxels(f, records, first, tables, max_loops, asked, preview):
    """([_Voxel] of the geometry voxels of records, or of its preview, in the table's order, the notes), nothing but
    heads read; each voxel between the offsets first and tables, the totals of the frame checked."""
    wanted = [(offset, k) for k, (offset, flags) in enumerate(records) if flags & (PREVIEW if preview else GEOMETRY)]
    if not wanted:
        raise VrmeshError("no %s in its frame" % ("preview" if preview else "geometry"))
    found, end, last, total = {}, first, None, 0
    for offset, k in sorted(wanted):
        if offset == last:
            raise VrmeshError("two entries of its voxel table name one voxel")
        if not end <= offset <= tables - _COUNT.size:
            raise VrmeshError("a voxel at %d overlaps another part of the file or is outside it" % offset)
        channels, end = _channels(f, offset, tables)
        asked(len(channels))
        total += len(channels)
        if total > MAX_FRAME_CHANNELS:
            raise VrmeshError("more than %d channels in a frame" % MAX_FRAME_CHANNELS)
        found[k], last = _voxel(channels, preview), offset
    voxels = [found[k] for k in sorted(found)]
    _totals(voxels, max_loops)
    if preview:
        return voxels, []
    other = sum(1 for _offset, flags in records if not flags & (GEOMETRY | PREVIEW))
    notes = ["%d voxels of another kind than a mesh left out" % other] if other else []
    bare = sum(v.faces for v in voxels if FACE_DATA not in v.channels)
    if bare:
        notes.append("%d faces without smoothing groups and material IDs: flat, ID 1" % bare)
    return voxels, notes


def _channels(f, at, end):
    """([_Channel] of the voxel at offset at, the offset after it): all of it before end."""
    n, = _COUNT.unpack(_bytes(f, at, _COUNT.size, "voxels"))
    if n > MAX_CHANNELS:
        raise VrmeshError("%d channels in a voxel, more than %d" % (n, MAX_CHANNELS))
    at += _COUNT.size
    if n * _CHANNEL.size > end - at:
        raise VrmeshError("a voxel leaves its part of the file")
    heads = list(_CHANNEL.iter_unpack(_bytes(f, at, n * _CHANNEL.size, "voxels")))
    at += n * _CHANNEL.size
    found = []
    for size, count, cid, depends, flags in heads:
        packed, length = None, size * count
        if flags & COMPRESSED:
            if _COUNT.size > end - at:
                raise VrmeshError("a voxel leaves its part of the file")
            packed, = _COUNT.unpack(_bytes(f, at, _COUNT.size, "voxels"))
            at += _COUNT.size
            if length > packed * geometry.MAX_RATIO:
                raise VrmeshError("channel %d: %d bytes cannot come from %d packed ones" % (cid, length, packed))
            length = packed
        if length > end - at:
            raise VrmeshError("a voxel leaves its part of the file")
        found.append((size, count, cid, depends, flags, at, packed))
        at += length
    if n * _COUNT.size > end - at:
        raise VrmeshError("a voxel leaves its part of the file")
    return [_Channel(*c, at + k * _COUNT.size) for k, c in enumerate(found)], at + n * _COUNT.size


def _voxel(channels, preview):
    """The _Voxel of a geometry voxel's channels, or of a preview's without its mapping channels, their sizes and counts
    checked against each other."""
    kept = {}
    for c in channels:
        if c.id not in (VERTICES, FACES, FACE_DATA) and (preview or not any(
                0 <= c.id - part < MAP_CHANNELS for part in (MAP_VERTICES, MAP_FACES))):
            continue
        if c.id in kept:
            raise VrmeshError("a voxel has channel %d twice" % c.id)
        if c.size != ELEMENT:
            raise VrmeshError("channel %d has elements of %d bytes, not %d" % (c.id, c.size, ELEMENT))
        kept[c.id] = c
    for cid, what in ((VERTICES, "vertices"), (FACES, "faces")):
        if cid not in kept:
            raise VrmeshError("a %s voxel without %s" % ("preview" if preview else "geometry", what))
    faces = kept[FACES].count
    maps = sorted({c - (MAP_FACES if c >= MAP_FACES else MAP_VERTICES) for c in kept if c >= MAP_VERTICES})
    for k in maps:
        if MAP_VERTICES + k not in kept or MAP_FACES + k not in kept:
            raise VrmeshError("mapping channel %d has only one of its two parts" % k)
    for cid in [MAP_FACES + k for k in maps] + [FACE_DATA] * (FACE_DATA in kept):
        if kept[cid].count != faces:
            raise VrmeshError("channel %d has %d elements for %d faces" % (cid, kept[cid].count, faces))
    return _Voxel(kept, kept[VERTICES].count, faces, maps)


def weight(data, normals=0):
    """What MeshData data takes of a caller's max_loops: its face corners; its vertices where they are more, or its map
    vertices or map corners past MAPS channels' worth, the normals held beside it (cgeo.py) counted as map vertices.
    read() gives no mesh of more than max_loops."""
    return max(len(data.loop_vertices), len(data.positions),
               -(-(sum(len(m.uvw) for m in data.maps.values()) + normals) // geometry.MAPS),
               -(-sum(len(m.indices) for m in data.maps.values()) // geometry.MAPS))


def _map_channels(voxels):
    return sorted({k for v in voxels for k in v.maps})


def _totals(voxels, max_loops):
    """The frame's totals against the limits: max_loops bounds the vertices too (more than one per corner serve no
    face) and, MAPS times, the map data, counted over all channels together (weight())."""
    corners = 3 * sum(v.faces for v in voxels)
    if not corners:
        raise VrmeshError("no faces in its frame")
    maps = _map_channels(voxels)
    limits = ((sum(v.vertices for v in voxels), max_loops, geometry.MAX_VERTICES, "vertices"),
              (corners, max_loops, geometry.MAX_LOOPS, "face corners"),
              (sum(v.channels[MAP_VERTICES + k].count for v in voxels for k in v.maps) + len(maps),
               geometry.MAPS * max_loops, geometry.MAX_VERTICES, "map vertices"),
              (corners * len(maps), geometry.MAPS * max_loops, geometry.MAX_LOOPS, "map face corners"))
    for error, which in ((VrmeshError, 2), (TooLarge, 1)):
        for row in limits:
            if row[0] > row[which]:
                raise error("%d %s, more than the %d read here" % (row[0], row[3], row[which]))


def _data(f, c, asked):
    """The bytes of channel c, exactly size x count of them."""
    want = c.size * c.count
    f.seek(c.start)
    if c.packed is None:
        out = bytearray()
        while len(out) < want:
            piece = f.read(min(want - len(out), _STEP))
            if not piece:
                raise VrmeshError("the file ends inside channel %d" % c.id)
            out += piece
            asked(len(piece) // c.size)
        return out
    out, left = bytearray(), c.packed
    d, buf, pending = zlib.decompressobj(), b"", False
    try:
        while not d.eof:
            if not buf and not pending:
                buf = f.read(min(left, _PIECE))
                left -= len(buf)
                if not buf:
                    raise VrmeshError("channel %d: its packed data is cut short" % c.id)
            limit = min(want + 1 - len(out), _STEP)  # one byte past the size: enough to see that there is more
            piece = d.decompress(buf, limit)
            out += piece
            if len(out) > want:
                raise VrmeshError("channel %d unpacks to more than its %d bytes" % (c.id, want))
            asked(len(piece) // c.size)
            pending = len(piece) == limit  # output may wait inside zlib with no input left
            buf = d.unconsumed_tail
    except zlib.error:
        raise VrmeshError("channel %d: its packed data is damaged" % c.id) from None
    if len(out) != want:
        raise VrmeshError("channel %d unpacks to %d bytes, not %d" % (c.id, len(out), want))
    return out


class _Reading:
    """Reads the channels of one frame as arrays and counts the sums that do not hold."""

    def __init__(self, f, asked):
        self.f, self.asked = f, asked
        self.wrong = self.summed = 0

    def words(self, c):
        """Channel c as u32 (count, 3), its sum checked; one of no elements has another word there."""
        import numpy
        self.asked(1)
        if not c.count:
            return numpy.zeros((0, 3), dtype="<u4")
        words = numpy.frombuffer(_data(self.f, c, self.asked), dtype="<u4")
        stored, = _COUNT.unpack(_bytes(self.f, c.sum_at, _COUNT.size, "voxels"))
        total = int(words.sum(dtype=numpy.uint64)) + c.size + c.count + c.id + c.depends + c.flags
        self.summed += 1
        self.wrong += total & 0xFFFFFFFF != stored
        return words.reshape(-1, 3)

    def points(self, c):
        return self.words(c).view("<f4")

    def corners(self, c, limit):
        """The indices of channel c, a row per face, each below limit (a negative one is a large u32)."""
        words = self.words(c)
        if len(words) and int(words.max()) >= limit:
            raise VrmeshError("channel %d: an index past its %d vertices" % (c.id, limit))
        return words


def _mesh(f, voxels, asked, preview):
    """(MeshData, faces whose material ID is out of range, wrong sums, sums checked) of the voxels joined, the last
    first; of a preview without groups and hidden edges."""
    import numpy
    voxels = voxels[::-1]
    nv, nf = sum(v.vertices for v in voxels), sum(v.faces for v in voxels)
    reading = _Reading(f, asked)
    positions = numpy.empty((nv, 3), dtype=numpy.float32)
    loops = numpy.empty((nf, 3), dtype=numpy.int32)
    groups = numpy.zeros(nf, dtype=numpy.uint32)
    ids = numpy.zeros(nf, dtype=numpy.uint16)
    hidden = numpy.zeros((nf, 3), dtype=bool)
    at_v = at_f = odd = 0
    for v in voxels:
        to_v, to_f = at_v + v.vertices, at_f + v.faces
        positions[at_v:to_v] = reading.points(v.channels[VERTICES])
        loops[at_f:to_f] = reading.corners(v.channels[FACES], v.vertices)
        loops[at_f:to_f] += at_v
        if FACE_DATA in v.channels:
            # u32 groups, u16 visible edges, u16 ID, i32 the ID again: V-Ray takes this one, where they differ too
            words = reading.words(v.channels[FACE_DATA])
            if not preview:
                groups[at_f:to_f] = words[:, 0]
                hidden[at_f:to_f] = (words[:, 1:2] & numpy.array(_EDGES, dtype=numpy.uint32)) == 0
            fits = words[:, 2] <= MAX_ID  # a negative one is a large u32
            ids[at_f:to_f] = numpy.where(fits, words[:, 2], 0)
            odd += v.faces - int(numpy.count_nonzero(fits))
        at_v, at_f = to_v, to_f
    maps = {k: _map(reading, voxels, k, nf) for k in _map_channels(voxels)}
    data = geometry.MeshData(positions, loops.reshape(-1), numpy.arange(0, 3 * nf, 3, dtype=numpy.int32), groups, ids,
                             maps, hidden=hidden.reshape(-1))
    return data, odd, reading.wrong, reading.summed


def _map(reading, voxels, k, faces):
    """The MapChannel k of the voxels joined; the faces of a voxel without it all on one map vertex, (0, 0, 0)."""
    import numpy
    counts = [v.channels[MAP_VERTICES + k].count if k in v.maps else 0 for v in voxels]
    lacking = any(k not in v.maps for v in voxels)
    uvw = numpy.zeros((sum(counts) + lacking, 3), dtype=numpy.float32)
    indices = numpy.full((faces, 3), len(uvw) - 1, dtype=numpy.int32)
    at_v = at_f = 0
    for v, n in zip(voxels, counts):
        if k in v.maps:
            uvw[at_v:at_v + n] = reading.points(v.channels[MAP_VERTICES + k])
            rows = indices[at_f:at_f + v.faces]
            rows[:] = reading.corners(v.channels[MAP_FACES + k], n)
            rows += at_v
        at_v, at_f = at_v + n, at_f + v.faces
    return geometry.MapChannel(k, uvw, indices.reshape(-1))
