# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A writer of .cgeo files, version 8, for the tests: the layout of docs/FORMAT.md "The .cgeo file" written out on its
own, none of it taken from maxdrop/reader/cgeo.py. Arrays in, bytes out; every number of the file can be set wrong.

    cgeo([block(MESH, mesh(verts, faces, normals, corners, maps={1: (uvw, map_faces)}))])
"""
import struct
import zlib

BOX, MESH, POINTS = b"\xb5\xa8\x89\x2f", b"\xa8\x1e\xf7\x35", b"\xeb\xeb\x87\x13"
START, END = b"\x00\xef\xcd\xa3", b"\x11\xba\xd3\xfe"
LINES = [b"", b"Chaos Corona Proxy file.", b"This file contains an animated Mesh object.", b"This file is BINARY."]


def _flat(rows, kind):
    if hasattr(rows, "astype"):  # a numpy array: large meshes
        return rows.astype("<" + {"f": "f4", "I": "u4"}[kind]).tobytes()
    values = [v for row in rows for v in row]
    return struct.pack("<%d%s" % (len(values), kind), *values)


def mesh(verts, faces, normals=None, corners=None, maps=None, ids=None, visible=None, lead=1, counts=None, hair=0,
         tail=b"", channels=None):
    """The unpacked mesh of triangles: normals and the three indices into them per face (None: one normal, +Z), maps
    {channel: (map vertices, map faces)}, ids the zero-based material IDs, visible the three-bit masks of the visible
    edges per face (None: 0 and 7). lead, counts (the five) and channels ({channel: its count}) set wrong; tail: what
    follows the last tag."""
    n, maps = len(faces), maps or {}
    if normals is None:
        normals, corners = [(0.0, 0.0, 1.0)], [(0, 0, 0)] * n
    used = max(maps, default=0) + 1
    out = [struct.pack("<B5I", lead, *(counts or (len(verts), len(normals), used, n, hair)))]
    out += [_flat(verts, "f"), b"\xcc\x42\xc3\x42", _flat(normals, "f"), b"\xb0\x06\x0b\xb0"]
    for k in range(used):
        uvw = maps[k][0] if k in maps else ()
        out += [struct.pack("<I", (channels or {}).get(k, len(uvw))), _flat(uvw, "f")]
    out.append(b"\xca\x04\xac\xca")
    indices = [faces, corners] + [maps[k][1] for k in sorted(maps)]
    if hasattr(faces, "astype"):
        import numpy
        rows = numpy.zeros(n, dtype=[("i", "<u4", 3 * len(indices)), ("id", "<u2"), ("visible", "u1")])
        rows["i"], rows["visible"] = numpy.concatenate([numpy.asarray(x) for x in indices], axis=1), 7
        out.append(rows.tobytes())
    else:
        for f in range(n):
            row = [i for x in indices for i in x[f]]
            out.append(struct.pack("<%dIHB" % len(row), *row, (ids or [0] * n)[f], (visible or [7] * n)[f]))
    return b"".join(out + [b"\x66\xe5\x6f\x5d", tail])


def block(tag, data, length=None, stream=None):
    """A block of the unpacked data; stream (what is stored) and length (the packed length it states) set wrong."""
    stream = zlib.compress(data, 1) if stream is None else stream
    return tag + struct.pack("<Q", len(stream) if length is None else length) + stream


def head(count, scale=b"0.100000001", version=b"8", extra=(), drop=None):
    """The text head's bytes with the lines extra added; drop: the key of a line left out."""
    lines = LINES + [b"Version: " + version, b"Date created: 0000-00-00 00:00:00", b"Original object name: Box",
                     b"Animation snapshot count: %d" % count, b"Scale: " + scale, b"Compressed: True"] + list(extra)
    return b"\n".join(x for x in lines if drop is None or not x.startswith(drop + b":")) + b"\n\n"


def cgeo(snapshots, offsets=None, text=None, length=None, first=b"C", tags=(b"\xa1\xcc\xd0\xfa", b"\x23\xac\x80\xe5"),
         start=START, end=END, **options):
    """The bytes of a file of snapshots, each the bytes of its blocks; offsets: those the file states where not None;
    text: another head, else head(**options); length: the one stated for it."""
    text = head(len(snapshots), **options) if text is None else text
    out = first + struct.pack("<I", len(text) if length is None else length) + text + struct.pack("<I", 0)
    at, true, body = len(out) + 8 + 8 * len(snapshots), [], b""
    for blocks in snapshots:
        true.append(at + len(body) + len(start))
        body += start + blocks + end
    offsets = [t if o is None else o for t, o in zip(true, offsets or [None] * len(true))]
    return out + tags[0] + struct.pack("<%dQ" % len(offsets), *offsets) + tags[1] + body
