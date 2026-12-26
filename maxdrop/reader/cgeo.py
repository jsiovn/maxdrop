# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The mesh of a .cgeo, the file a Corona proxy shows (docs/FORMAT.md "The .cgeo file"): version 8.

    p = read(path, max_loops=budget, check=stop)    # Proxy, or CgeoError with the reason
    p.data                                          # reader.geometry MeshData of one snapshot, the first by default
    p.normals, p.corners                            # the file's normals and which of them each face corner has
    p.unit                                          # meters of one of the file's units
    p.frames                                        # how many snapshots the file has (1: not animated)
    p.notes                                         # lines for the caller: what of the file is not read

The mesh is in the file's own units, its vertices and faces in the order of the file, which is 3ds Max's (the sidecar of
corona_proxy). The file has normals and no smoothing groups: every face is in group 1 (0 would shade it flat), the
edges the normals make sharp are the caller's to find.

Read: of the text head the lines Version, Animation snapshot count and Scale; of one snapshot the mesh block. Skipped:
the other lines (two hold names of the scene), the flag before the offsets, the bounding box block, and with a note the
points of the viewport display, hair, and every block with a tag not known here.

The file comes from anywhere and is read through seeks, never whole. First the layout alone: the length of the head,
every offset and the packed length of every block of the snapshot against the file's size, their numbers against the
limits below. A block does not say what it unpacks to: the mesh is inflated piece by piece, each piece as long as the
counts met so far say and no longer. The counts of vertices, normals and faces stand first and are judged (the limits,
the caller's max_loops, what the packed bytes can give) before an array is inflated, a mapping channel's before its own.
Behind the last array one more byte is an error; only hair may follow, up to MAX_HAIR. Whatever is wrong is a
CgeoError. check is called about every geometry.CHECK_EVERY elements; what it raises passes unchanged. No bpy; numpy is
imported when a mesh is read.
"""
import collections
import math
import os
import re
import struct
import zlib

from . import geometry
from .errors import MaxFileError

VERSION = 8
MAX_HEAD = 1 << 16  # the text head: some 20 short lines, two of them with a name of the scene
MAX_SNAPSHOTS = 1 << 16  # 36 minutes at 30 frames a second
MAX_BLOCKS = 256  # of one snapshot: Corona writes three, each costs a seek
MAX_CHANNELS = 256  # mapping channels: 3ds Max has 100; millions of empty ones pack into some kB
MAX_HAIR = 1 << 28  # bytes inflated behind a mesh with hair, only to be dropped: under a second

SNAPSHOTS, SNAPSHOTS_END = bytes.fromhex("a1ccd0fa"), bytes.fromhex("23ac80e5")
SNAPSHOT, SNAPSHOT_END = bytes.fromhex("00efcda3"), bytes.fromhex("11bad3fe")
BOX, MESH, POINTS = (bytes.fromhex(x) for x in ("b5a8892f", "a81ef735", "ebeb8713"))  # a block's tag
VERTICES_END, NORMALS_END, MAPS_END, FACES_END = (bytes.fromhex(x) for x in (
    "cc42c342", "b0060bb0", "ca04acca", "66e56f5d"))
WHOLE = 1  # the mesh's first byte; 0 is a later snapshot in another form
_EDGES = (1, 2, 4)  # the visible edges 1 to 3 of a face

_LEAD = struct.Struct("<cI")
_BLOCK = struct.Struct("<4sQ")
_COUNTS = struct.Struct("<B5I")
_COUNT = struct.Struct("<I")
_TAG = 4
_POINT = 12  # bytes of a vertex, a normal or a map vertex; of a face's indices into one of them
_FACE = 2 * _POINT + 3  # bytes of a face without mapping channels
_WHOLE_NUMBER = re.compile(rb"\d{1,9}")
_NUMBER = re.compile(rb"\d{1,40}(?:\.\d{0,40})?(?:[eE][+-]?\d{1,3})?")
_PIECE = 1 << 16  # packed bytes read at once
_STEP = _POINT * geometry.CHECK_EVERY  # the most bytes inflated at once


class CgeoError(MaxFileError):
    """A .cgeo that is not read; str() is the reason."""


class TooLarge(CgeoError):
    """A .cgeo that is only past the caller's max_loops."""


class Proxy(collections.namedtuple("Proxy", "data normals corners unit frames notes")):
    """What read() gives: data, the reader.geometry MeshData of the snapshot; normals, float32 (N, 3) as stored, and
    corners, the index of each face corner's (int32, aligned with data.loop_vertices); unit, the meters of one of the
    file's units; frames, the number of snapshots in the file; notes, lines for the report."""
    __slots__ = ()


def read(path, max_loops=geometry.MAX_LOOPS, frame=0, check=None):
    """The Proxy of snapshot frame (0: the first) of the .cgeo at path; CgeoError with the reason when it is not read,
    TooLarge when only max_loops is too low: it bounds the face corners, the vertices and the normals and, three times
    over, the map vertices of all channels and the normals together, and the map corners (as vrmesh.weight() counts)."""
    try:
        with open(path, "rb") as f:
            return read_stream(f, os.fstat(f.fileno()).st_size, max_loops, frame, check)
    except OSError as exc:
        raise CgeoError("cannot be read: %s" % (exc.strerror or type(exc).__name__)) from exc


def read_stream(f, size, max_loops=geometry.MAX_LOOPS, frame=0, check=None):
    """read() of an open, seekable binary file of size bytes."""
    try:
        count, unit, at = _head(f, size)
        start = _snapshot(f, size, at, count, frame)
        where, packed, notes = _blocks(f, size, start, geometry.Asked(check))
        data, normals, corners, hair = _mesh(_Stream(f, where, packed, geometry.Asked(check)), packed, max_loops)
    except MemoryError:
        raise CgeoError("does not fit in memory") from None
    if hair:
        notes.append("its hair is not read")
    return Proxy(data, normals, corners, unit, count, notes)


def _bytes(f, at, n, what):
    f.seek(at)
    data = f.read(n)
    if len(data) != n:
        raise CgeoError("the file ends inside its %s" % what)
    return data


def _head(f, size):
    """(the number of snapshots, the meters of a unit, the offset after the text head)."""
    lead = f.read(_LEAD.size)
    if lead[:1] != b"C":
        raise CgeoError("not a .cgeo file")
    if len(lead) != _LEAD.size:
        raise CgeoError("the file ends inside its head")
    _c, length = _LEAD.unpack(lead)
    if length > size - _LEAD.size:
        raise CgeoError("its head of %d bytes is longer than the file" % length)
    if length > MAX_HEAD:
        raise CgeoError("a head of %d bytes, more than %d" % (length, MAX_HEAD))
    lines = _bytes(f, _LEAD.size, length, "head").split(b"\n")
    version = _value(lines, b"Version", _WHOLE_NUMBER, int)
    if version != VERSION:
        raise CgeoError("version %d is not read (only %d)" % (version, VERSION))
    count = _value(lines, b"Animation snapshot count", _WHOLE_NUMBER, int)
    if not 0 < count <= MAX_SNAPSHOTS:
        raise CgeoError("%d snapshots, not 1 to %d" % (count, MAX_SNAPSHOTS))
    scale = _value(lines, b"Scale", _NUMBER, float)  # units per millimeter
    unit = 0.001 / float("%.7g" % scale) if scale > 0.0 else math.inf  # a single written out: 0.100000001 is 0.1
    if not (math.isfinite(unit) and unit > 0.0):
        raise CgeoError("its Scale is not a usable number")
    return count, unit, _LEAD.size + length


def _value(lines, key, form, kind):
    """The value of the one line of key: a second one could come out of a name, which is the scene's."""
    found = [line[len(key) + 1:].strip() for line in lines if line.startswith(key + b":")]
    if len(found) != 1:
        raise CgeoError("%s %s line in its head" % ("no" if not found else "more than one", key.decode("ascii")))
    if not form.fullmatch(found[0]):
        raise CgeoError("its %s is not a usable number" % key.decode("ascii"))
    return kind(found[0])


def _snapshot(f, size, at, count, frame):
    """The offset of the first block of snapshot frame; the offsets of all are judged."""
    if not 0 <= frame < count:
        raise CgeoError("no snapshot %d: it has %d" % (frame + 1, count))
    at += _COUNT.size  # a flag: 1 when the mesh moves
    if 2 * _TAG + 8 * count > size - at:
        raise CgeoError("the file ends inside its snapshot offsets")
    table = _bytes(f, at, 2 * _TAG + 8 * count, "snapshot offsets")
    if table[:_TAG] != SNAPSHOTS or table[-_TAG:] != SNAPSHOTS_END:
        raise CgeoError("its snapshot offsets are damaged")
    first = at + len(table) + _TAG
    offsets = struct.unpack("<%dQ" % count, table[_TAG:-_TAG])
    for offset in offsets:
        if not first <= offset <= size - _TAG:
            raise CgeoError("a snapshot at %d, outside its part of the file" % offset)
    if _bytes(f, offsets[frame] - _TAG, _TAG, "snapshots") != SNAPSHOT:
        raise CgeoError("no snapshot at %d" % offsets[frame])
    return offsets[frame]


def _blocks(f, size, at, asked):
    """(where the mesh's packed bytes start, how many they are, the notes) of the snapshot whose first block is at
    offset at, nothing but the heads of its blocks read."""
    tags, mesh = [], None
    while True:
        asked(1)
        tag = _bytes(f, at, _TAG, "snapshots")
        if tag == SNAPSHOT_END:
            break
        if len(tags) == MAX_BLOCKS:
            raise CgeoError("more than %d blocks in a snapshot" % MAX_BLOCKS)
        _tag, length = _BLOCK.unpack(_bytes(f, at, _BLOCK.size, "snapshots"))
        at += _BLOCK.size
        if length > size - at:
            raise CgeoError("a block of %d bytes is longer than the rest of the file" % length)
        if tag == MESH:
            if mesh is not None:
                raise CgeoError("two meshes in a snapshot")
            mesh = at, length
        tags.append(tag)
        at += length
    if mesh is None:
        raise CgeoError("no mesh in its snapshot")
    notes = ["its point cloud, what the viewport shows, is not read"] if POINTS in tags else []
    unknown = sum(tag not in (BOX, MESH, POINTS) for tag in tags)
    if unknown:
        notes.append("%d blocks of an unknown kind left out" % unknown)
    return mesh + (notes,)


class _Stream:
    """A block's zlib stream, given out in the pieces asked for and inflated no further."""

    def __init__(self, f, at, packed, asked):
        f.seek(at)
        self.f, self.left, self.asked = f, packed, asked
        self.d, self.buf, self.pending = zlib.decompressobj(), b"", False

    def _more(self, limit):
        """1 to limit further bytes, b"" at the end of the stream."""
        try:
            while not self.d.eof:
                if not self.buf and not self.pending:
                    self.buf = self.f.read(min(self.left, _PIECE))
                    self.left -= len(self.buf)
                    if not self.buf:
                        raise CgeoError("its packed mesh is cut short")
                piece = self.d.decompress(self.buf, limit)
                self.buf = self.d.unconsumed_tail
                self.pending = len(piece) == limit  # output may wait inside zlib with no input left
                if piece:
                    self.asked(len(piece) // _POINT)
                    return piece
        except zlib.error:
            raise CgeoError("its packed mesh is damaged") from None
        return b""

    def take(self, n):
        """The next n bytes."""
        out = bytearray()
        while len(out) < n:
            piece = self._more(min(n - len(out), _STEP))
            if not piece:
                raise CgeoError("its mesh is shorter than its counts say")
            out += piece
        return out

    def tag(self, want):
        if self.take(_TAG) != want:
            raise CgeoError("its mesh is damaged: an array does not end where its count says")

    def points(self, count, end=None):
        """float32 (count, 3), then the tag end."""
        import numpy
        out = numpy.frombuffer(self.take(_POINT * count), dtype="<f4").reshape(-1, 3)
        if end is not None:
            self.tag(end)
        return out

    def finish(self, limit):
        """The stream's end, up to limit bytes before it dropped."""
        while True:
            piece = self._more(min(limit + 1, _STEP))
            if not piece:
                return
            limit -= len(piece)
            if limit < 0:
                raise CgeoError("its mesh is longer than its counts say")


def _within(max_loops, *rows):
    """Each row (a count, the caller's limit, the reader's, what) checked: what no caller can have before the caller's."""
    for error, which in ((CgeoError, 2), (TooLarge, 1)):
        for row in rows:
            if row[0] > row[which]:
                raise error("%d %s, more than the %d read here" % (row[0], row[3], row[which]))


def _mesh(stream, packed, max_loops):
    """(MeshData, normals, the normal index of each corner, the hair count) of a mesh block of packed bytes."""
    import numpy
    whole, nv, nn, channels, nf, hair = _COUNTS.unpack(stream.take(_COUNTS.size))
    if whole != WHOLE:
        raise CgeoError("its snapshot does not hold a whole mesh")
    if channels > MAX_CHANNELS:
        raise CgeoError("%d mapping channels, more than %d" % (channels, MAX_CHANNELS))
    if not nf:
        raise CgeoError("no faces in its mesh")
    _within(max_loops, (nv, max_loops, geometry.MAX_VERTICES, "vertices"),
            (nn, max_loops, geometry.MAX_VERTICES, "normals"),
            (3 * nf, max_loops, geometry.MAX_LOOPS, "face corners"))
    least = _COUNTS.size + _POINT * (nv + nn) + _COUNT.size * channels + _FACE * nf + 4 * _TAG
    if least > packed * geometry.MAX_RATIO:
        raise CgeoError("a mesh of at least %d bytes cannot come from %d packed ones" % (least, packed))
    positions, normals = stream.points(nv, VERTICES_END), stream.points(nn, NORMALS_END)
    uvw, total = {}, 0
    for channel in range(channels):
        stream.asked(1)
        count, = _COUNT.unpack(stream.take(_COUNT.size))
        if count:
            total += count
            _within(max_loops,
                    (total + nn, geometry.MAPS * max_loops, geometry.MAX_VERTICES, "map vertices and normals"),
                    (3 * nf * (len(uvw) + 1), geometry.MAPS * max_loops, geometry.MAX_LOOPS, "map face corners"))
            uvw[channel] = stream.points(count)
    stream.tag(MAPS_END)
    record = numpy.dtype([("vertices", "<u4", 3), ("normals", "<u4", 3)]
                         + [("map %d" % k, "<u4", 3) for k in uvw] + [("id", "<u2"), ("visible", "u1")])
    arrays = [("vertices", nv, "vertices"), ("normals", nn, "normals")]
    arrays += [("map %d" % k, len(v), "vertices of mapping channel %d" % k) for k, v in uvw.items()]
    indices = {name: numpy.empty((nf, 3), dtype=numpy.int32) for name, _count, _what in arrays}
    ids, hidden = numpy.empty(nf, dtype=numpy.uint16), numpy.empty((nf, 3), dtype=bool)
    rows = _STEP // record.itemsize
    for a in range(0, nf, rows):
        faces = numpy.frombuffer(stream.take(record.itemsize * min(rows, nf - a)), dtype=record)
        to = a + len(faces)
        for name, count, what in arrays:
            if int(faces[name].max()) >= count:
                raise CgeoError("a face's index past its %d %s" % (count, what))
            indices[name][a:to] = faces[name]
        ids[a:to] = faces["id"]
        hidden[a:to] = (faces["visible"][:, None] & numpy.array(_EDGES, dtype=numpy.uint8)) == 0
    stream.tag(FACES_END)
    stream.finish(MAX_HAIR if hair else 0)
    maps = {k: geometry.MapChannel(k, v, indices["map %d" % k].reshape(-1)) for k, v in uvw.items()}
    data = geometry.MeshData(positions, indices["vertices"].reshape(-1), numpy.arange(0, 3 * nf, 3, dtype=numpy.int32),
                             numpy.ones(nf, dtype=numpy.uint32), ids, maps, hidden=hidden.reshape(-1))
    return data, normals, indices["normals"].reshape(-1), hair
