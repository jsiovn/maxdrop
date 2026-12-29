# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The named selection sets of a file: each a name and its nodes.

    sets, reasons = read(scene)         # of a reader.scene.Scene
    sets[0].name, sets[0].nodes         # nodes: object indices, in the order the set was given, once each
    reasons                             # what could not be read, a text each

One NamedSelSetList per file references the sets in order; a NodeNamedSelSet references its nodes by object index, not
by handle, from 0x2034 or 0x2035, and 0x0110 is its name. 0x0100 counts a set's members, but members deleted since
stay counted: the references are the members (docs/FORMAT.md, "Named selection sets"). Sets of vertices, edges or faces
are kept with their object and are not these. No bpy.
"""
import collections

from . import chunks, classids

MAX_SETS = 4096
MAX_NAME = 255  # characters

_NAME = 0x0110


class SelectionSet(collections.namedtuple("SelectionSet", "name nodes")):
    """One set: name "" when the file has none, nodes the object indices of its nodes."""
    __slots__ = ()


def read(scene):
    """([SelectionSet] in the file's order, [why something of them is not read]). A set that cannot be read is left out,
    a list that cannot be read leaves out its sets; so is what a list names past MAX_SETS sets."""
    reasons, listed = [], {}  # a set named twice is one
    for i in _lists(scene):
        try:
            for r in _references(scene, i):
                if scene.is_a(r, classids.SC_REF_MAKER, classids.NODE_NAMED_SEL_SET):
                    listed[r] = None
        except chunks.ChunkError as exc:
            reasons.append("the list of the sets is not read: %s" % exc)
    if len(listed) > MAX_SETS:
        reasons.append("the file lists %d, MaxDrop reads the first %d" % (len(listed), MAX_SETS))
    node_indices, sets = frozenset(scene.node_indices), []
    for i in list(listed)[:MAX_SETS]:
        try:
            nodes = tuple(dict.fromkeys(r for r in _references(scene, i) if r in node_indices))
            sets.append(SelectionSet(_name(scene, i), nodes))
        except chunks.ChunkError as exc:
            reasons.append("a set is not read: %s" % exc)
    return sets, reasons


def _lists(scene):
    classes = {e.index for e in scene.classes
               if e.superclass == classids.SC_REF_MAKER and e.class_id == classids.NAMED_SEL_SET_LIST}
    return [i for i in range(len(scene)) if scene.class_index(i) in classes] if classes else []


def _references(scene, i):
    """The object indices object i references, in slot order."""
    if not scene.chunk(i).container:
        raise chunks.ChunkError("object %d is a leaf chunk" % i)
    return [r for _slot, r in sorted(scene.refs(i).items())]


def _name(scene, i):
    found = scene.chunk(i).first(_NAME)
    if found is None:
        return ""
    if found.container:
        raise chunks.ChunkError("object %d: its name is no text" % i)
    raw, end = found.view(), 4 * MAX_NAME  # at most 4 bytes a character, in UTF-16 and in UTF-8
    if not found.strings.wide:
        for _ in range(3):  # not inside a character of UTF-8: the whole name would no longer decode as such
            if end < len(raw) and raw[end] & 0xC0 == 0x80:
                end -= 1
    return found.strings.text(raw[:end]).split("\0", 1)[0][:MAX_NAME]
