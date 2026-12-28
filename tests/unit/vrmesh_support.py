# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A writer of .vrmesh files, version 0x1000 and the older layout, for the tests: the layouts of docs/FORMAT.md "The
.vrmesh file" and "The older .vrmesh layout" written out on their own, none of it taken from maxdrop/reader/vrmesh.py.
Arrays in, bytes out; every number of the file can be set wrong.

    vrmesh([[(GEOMETRY, voxel(mesh_channels(verts, faces, groups, visible, ids, {1: (uvw, map_faces)})))]])
"""
import array
import struct
import sys
import zlib

GEOMETRY, PREVIEW = 1, 2
PACKED = 0x10
HEAD, OLDER_HEAD = 7 + 4 + 8, 4 + 8


def words(values, kind):
    """The little-endian bytes of a flat iterable of floats ("f") or ints ("i", "I")."""
    out = array.array(kind, values)
    if sys.byteorder == "big":
        out.byteswap()
    return out.tobytes()


def _flat(rows, kind):
    if hasattr(rows, "astype"):  # a numpy array: large meshes
        return rows.astype({"f": "<f4", "i": "<i4"}[kind]).tobytes()
    return words((v for row in rows for v in row), kind)


def checksum(data, size, count, cid, depends, flags):
    total = sum(memoryview(data).cast("I")) if sys.byteorder == "little" else \
        sum(w for w, in struct.iter_unpack("<I", data))
    return (total + size + count + cid + depends + flags) & 0xFFFFFFFF


def channel(cid, size, data, flags=0, depends=0, packed=True, count=None, stream=None, stored=None):
    """(head, data as stored, sum) of one channel; count, stream (the zlib stream) and stored (the sum) set wrong."""
    n = len(data) // size if count is None else count
    flags |= PACKED if packed else 0
    head = struct.pack("<IIHHI", size, n, cid, depends, flags)
    if packed:
        stream = zlib.compress(data, 1) if stream is None else stream
        body = struct.pack("<I", len(stream)) + stream
    else:
        body = data
    return head, body, struct.pack("<I", checksum(data, size, n, cid, depends, flags) if stored is None else stored)


def voxel(channels, count=None):
    """The bytes of a voxel of channel() triples."""
    return struct.pack("<I", len(channels) if count is None else count) + b"".join(
        part for k in range(3) for part in (c[k] for c in channels))


def mesh_channels(verts, faces, groups=None, visible=None, ids=None, maps=None, packed=True, seconds=None):
    """The channels of a mesh of triangles, as V-Ray orders them: groups the smoothing groups, visible the three-bit
    masks of the visible edges and ids the zero-based material IDs per face (None: 1, 7 and 0), maps {channel:
    (map vertices, map faces)}. seconds: the second material ID of each face (None: the first again)."""
    n = len(faces)
    if groups is None and visible is None and ids is None and seconds is None and hasattr(faces, "astype"):
        data = struct.pack("<IHHi", 1, 7, 0, 0) * n
    else:
        ids = ids or [0] * n
        data = b"".join(struct.pack("<IHHi", g, v, m, second) for g, v, m, second in zip(
            groups or [1] * n, visible or [7] * n, ids, seconds or ids))
    out = [channel(0, 12, _flat(verts, "f"), 0x401, packed=packed),
           channel(1, 12, _flat(faces, "i"), 0x402, packed=packed),
           channel(6, 12, data, 0x408, packed=packed)]
    for k, (uvw, map_faces) in sorted((maps or {}).items()):
        out.append(channel(1000 + k, 12, _flat(uvw, "f"), 0x401, packed=packed))
        out.append(channel(2000 + k, 12, _flat(map_faces, "i"), 0x402, 1000 + k, packed=packed))
    return out


def preview_channels(verts, faces, ids=None, visible=7, packed=True):
    """The channels of a preview of triangles as V-Ray 5.2 writes them, but 8 and 12: each face's three vertices its
    own, no smoothing group, the first material ID 0 and the second the zero-based one of ids (None: no channel 6, as in
    the older layout)."""
    corners = [verts[v] for face in faces for v in face]
    out = [channel(0, 12, _flat(corners, "f"), 0x1, packed=packed),
           channel(1, 12, words(range(len(corners)), "i"), 0x2, packed=packed)]
    if ids is not None:
        out.append(channel(6, 12, b"".join(struct.pack("<IHHi", 0, visible, 0, m) for m in ids), 0x8, packed=packed))
    return out


def vrmesh(frames, version=0x1000, magic=b"vrmesh\0", tables=None, end=b"\0\0\0\0"):
    """The bytes of a file of frames, each [(voxel flags, voxel bytes)]; a voxel given as an int is that offset, none
    written. version: None for a head without one; tables: the offset the head names (None: the true one); end: what
    follows the last table."""
    head = magic + (b"" if version is None else struct.pack("<I", version))
    out, records = bytearray(len(head) + 8), []
    for frame in frames:
        table = []
        for flags, data in frame:
            if isinstance(data, int):
                table.append((data, flags))
            else:
                table.append((len(out), flags))
                out += data
        records.append(table)
    at = len(out)
    for table in records:
        out += struct.pack("<I", len(table))
        for offset, flags in table:
            out += struct.pack("<Q6fI", offset, 0, 0, 0, 1, 1, 1, flags)
    out += end
    out[:len(head) + 8] = head + struct.pack("<Q", at if tables is None else tables)
    return bytes(out)


def older(frames, end=b"", **options):
    """vrmesh() in the older layout: another head, and the last table ends the file. As downloaded files have it the
    channels are not packed and there is one frame; what else V-Ray reads under that head can be written too."""
    return vrmesh(frames, version=None, magic=b"vray", end=end, **options)


def grid(rows, columns):
    """(vertices, faces, uvw) of a wavy sheet of 2 x rows x columns triangles, as numpy arrays."""
    import numpy
    x, y = numpy.meshgrid(numpy.arange(columns + 1), numpy.arange(rows + 1))
    x, y = x.ravel(), y.ravel()
    verts = numpy.stack((x, y, numpy.sin(x * 0.1) + numpy.cos(y * 0.13)), axis=1)
    uvw = numpy.stack((x / columns, y / rows, 0.0 * x), axis=1)
    a = (numpy.arange(rows)[:, None] * (columns + 1) + numpy.arange(columns)).ravel()
    b = a + columns + 1
    faces = numpy.stack((a, a + 1, b + 1, a, b + 1, b), axis=1).reshape(-1, 3)
    return verts, faces, uvw
