# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The exclude or include list of a light: the nodes it leaves out, or the only ones it serves.

    nodes = read(scene, i)              # NodeList of light object i of a reader.scene.Scene, None without one
    nodes.include                       # True: only the listed nodes, False: all but them
    nodes.light, nodes.shadows          # what the list is about: the light the nodes receive, the shadows they cast
    nodes.handles                       # node handles (Scene.handle), in the file's order, once each

A VRaySun keeps it in its own chunk 0x0200 (docs/FORMAT.md, "A sun's exclude list"): 0x03E9 the number of nodes, 0x03EA
their handles in one array, 0x03EC the flags. A node deleted since stays listed: its handle is no node's. No bpy.
"""
import collections

from .chunks import ChunkError

MAX_LISTED = 1 << 20  # nodes: as many as a scene may have (scene.MAX_NODES)

_LIST = 0x0200
_COUNT, _HANDLES, _FLAGS = 0x03E9, 0x03EA, 0x03EC
_INCLUDE, _LIGHT, _SHADOWS = 1, 2, 4


class NodeList(collections.namedtuple("NodeList", "include light shadows handles")):
    """See the module's docstring."""
    __slots__ = ()


def read(scene, i):
    """The NodeList of light object i, also an empty one; None when the object has none. ChunkError when it is damaged:
    no flags, or not as many handles as it counts."""
    chunk = scene.chunk(i)
    found = chunk.first(_LIST) if chunk.container else None
    if found is None:
        return None
    if not found.container:
        raise ChunkError("%04X is not a container" % _LIST)
    count, flags = _u32(found, _COUNT), _u32(found, _FLAGS)
    handles = found.first(_HANDLES)
    size = 0 if handles is None else handles.payload_size
    if count > MAX_LISTED or size != 4 * count or (count and handles.container):
        raise ChunkError("%d bytes of handles for %d nodes" % (size, count))
    values = handles.unpack("<%dI" % count) if count else ()
    return NodeList(bool(flags & _INCLUDE), bool(flags & _LIGHT), bool(flags & _SHADOWS), tuple(dict.fromkeys(values)))


def _u32(chunk, cid):
    c = chunk.first(cid)
    if c is None or c.container or c.payload_size != 4:
        raise ChunkError("no usable %04X" % cid)
    return c.unpack("<I")[0]
