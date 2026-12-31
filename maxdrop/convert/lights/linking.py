# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The nodes a light leaves out, or serves alone, by its exclude or include list.

    links = light_links(scene, i)       # LightLinks of light object i, None when its list changes nothing

As V-Ray 5.2 renders a VRaySun's list (docs/FORMAT.md, "A sun's exclude list"): a node counts when it is listed, or when
its parent is the head of a group that counts, open or closed; a child of another listed node does not. An excluded node
gets no light, casts no shadow, or both; with an include list every other node does so, all of them when nothing listed
is left in the scene. No bpy.
"""
import collections

from ...reader import nodelists
from ...reader.chunks import ChunkError


class LightLinks(collections.namedtuple("LightLinks", "include light shadows nodes")):
    """include: only nodes (object indices, in walk order) are served, else all but them; light, shadows: whether that
    is about the light the nodes receive and the shadows they cast."""
    __slots__ = ()


def light_links(scene, i):
    """The LightLinks of light object i, None without a list, for one that excludes nothing left in the scene and for
    one that is about neither light nor shadows. ChunkError when the list cannot be read."""
    listed = nodelists.read(scene, i)
    if listed is None or not (listed.light or listed.shadows) or not (listed.include or listed.handles):
        return None
    nodes = _served(scene, frozenset(listed.handles)) if listed.handles else ()
    return LightLinks(listed.include, listed.light, listed.shadows, nodes) if nodes or listed.include else None


def _served(scene, handles):
    handles -= {0}  # what Scene.handle gives a node without one
    counted, heads = [], set()  # heads: the group heads among them, whose children count too
    for n in scene.walk():  # a parent before its children
        try:
            if scene.handle(n) in handles or scene.parent(n) in heads:
                counted.append(n)
                if scene.node(n).group_head:
                    heads.add(n)
        except ChunkError:  # a damaged node: an empty (convert.scene)
            continue
    return tuple(counted)
