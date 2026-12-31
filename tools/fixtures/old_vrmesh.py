# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Rewrite a .vrmesh of the layout V-Ray 5.2 writes in the older one, so that there is a test file of it.

    python -I tools/fixtures/old_vrmesh.py <in.vrmesh> <out.vrmesh>

Nothing here writes the older layout as downloaded files have it (docs/FORMAT.md, "The older .vrmesh layout"). This
does, from a file of version 0x1000 with one frame: the head `vray`, every channel unpacked and without the flags 0x10
and 0x400, its sum counted again, of the preview voxel the channels 0 and 1 only, no u32 0 after the voxel table. The
data of the channels, the order of voxels and channels and the bounding boxes stay. The same input gives the same
bytes. A file of another head, version or number of frames, with a size or a sum that does not hold or a damaged stream
is refused and nothing is written; it is no check of a file otherwise (it takes voxels with a gap between them, and
flags it does not know as they are). Exit 0 when the file is written, 1 when not. Standard library only.
"""
import struct
import sys
import zlib

HEAD, OLD_HEAD = struct.Struct("<7sIQ"), struct.Struct("<4sQ")
COUNT, RECORD, CHANNEL = struct.Struct("<I"), struct.Struct("<Q6fI"), struct.Struct("<IIHHI")
PREVIEW = 2  # a voxel's flag
COMPRESSED, NEWER = 0x10, 0x400  # a channel's flags the older layout does not have


def _unpack(layout, data, at):
    if at + layout.size > len(data):
        raise ValueError("the file ends too early")
    return layout.unpack_from(data, at), at + layout.size


def _channels(data, at):
    """[(size, count, id, depends, flags, unpacked bytes, stored sum)] of the voxel at offset at."""
    (n,), at = _unpack(COUNT, data, at)
    heads, found = [], []
    for _ in range(n):
        head, at = _unpack(CHANNEL, data, at)
        heads.append(head)
    for head in heads:
        want = length = head[0] * head[1]
        if head[4] & COMPRESSED:
            (length,), at = _unpack(COUNT, data, at)
        raw, at = data[at:at + length], at + length
        if head[4] & COMPRESSED:
            try:
                raw = zlib.decompress(raw)
            except zlib.error as e:
                raise ValueError("channel %d: %s" % (head[2], e)) from None
        if len(raw) != want:
            raise ValueError("channel %d: %d bytes, not %d" % (head[2], len(raw), want))
        found.append(head + (raw,))
    sums = []
    for _ in range(n):
        (stored,), at = _unpack(COUNT, data, at)
        sums.append(stored)
    return [c + (s,) for c, s in zip(found, sums)]


def checksum(head, raw):
    """The sum of a channel of whole u32 words: head (size, count, id, depends, flags) and its unpacked bytes."""
    if len(raw) % 4:
        raise ValueError("channel %d: no whole number of words" % head[2])
    return (sum(w for w, in COUNT.iter_unpack(raw)) + sum(head)) & 0xFFFFFFFF


def _voxel(data, at, preview):
    """The bytes of the voxel at offset at, in the older layout."""
    heads, blocks, sums = [], [], []
    for *head, raw, stored in _channels(data, at):
        if preview and head[2] not in (0, 1):
            continue
        if checksum(head, raw) != stored:
            raise ValueError("channel %d: its sum does not hold" % head[2])
        head[4] &= ~(COMPRESSED | NEWER)
        heads.append(CHANNEL.pack(*head))
        blocks.append(raw)
        sums.append(COUNT.pack(checksum(head, raw)))
    return COUNT.pack(len(heads)) + b"".join(heads + blocks + sums)


def derive(data):
    """The bytes of a .vrmesh of version 0x1000 with one frame, in the older layout. ValueError for another file."""
    (magic, version, at), _end = _unpack(HEAD, data, 0)
    if magic != b"vrmesh\0" or version != 0x1000:
        raise ValueError("not a .vrmesh of version 0x1000")
    (n,), at = _unpack(COUNT, data, at)
    records = []
    for _ in range(n):
        record, at = _unpack(RECORD, data, at)
        records.append(record)
    (after,), at = _unpack(COUNT, data, at)
    if not n or after or at != len(data):
        raise ValueError("not one voxel table at its end")
    out, table = bytearray(OLD_HEAD.size), COUNT.pack(n)
    for offset, *box, flags in records:
        table += RECORD.pack(len(out), *box, flags)
        out += _voxel(data, offset, flags & PREVIEW)
    OLD_HEAD.pack_into(out, 0, b"vray", len(out))
    return bytes(out) + table


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    try:
        with open(argv[1], "rb") as f:
            new = derive(f.read())
        with open(argv[2], "wb") as f:
            f.write(new)
    except (OSError, ValueError) as e:
        print("old_vrmesh: %s: %s" % (argv[1], e), file=sys.stderr)
        return 1
    print("old_vrmesh: %s: %d bytes" % (argv[2], len(new)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
