# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The older Boolean compound object (classids.BOOLEAN, MAXScript's Boolean2): its two operands and what joins them.

    b = read_boolean(scene, i)          # Boolean(operation, operands, shown)
    a, b = b.operands                   # Operand(object, controller, name, matrix); object None: none picked
    most_keys(scene, a.controller)      # 1 or 0 where the operand stands still

The object stores no result (docs/FORMAT.md, "Compound objects"). Reference slots: 0 and 1 the operands A and B,
objects with their own modifier stacks and no nodes, 2 and 3 their transform controllers, 4 an old ParamBlock whose
index 0 is the operation. 0x0110 and 0x0120 are the operands' names; 0x0130 is B's matrix, 0x03E8 = 12 x f32, rows 1 to
4, row 4 the translation, about the identity when the node B was had no object offset; 0x0100 holds flags, of which only
bit 0x4 is read: the object shows its result, not its operands. A point of an operand goes through its matrix, then
through its controller at frame 0, into the compound's object space. A has no matrix.

The file comes from anywhere: a missing or cut chunk, a matrix that is not finite, an operation past the cut raise
ChunkError. Not read: the kind of a cut (index 1), 0x03F2, 0x0140, 0x0142, 0x0144, the other flags. The newer class
(classids.BOOLEAN_NEW) and a ProBoolean's operands are not read at all. No bpy.
"""
import collections
import math
import struct

from . import chunks, classids, pblock
from .controllers.ids import _KEYFRAMED, _WRAP, IDENTITY

ChunkError = chunks.ChunkError

UNION, INTERSECTION, A_LESS_B, B_LESS_A, CUT = range(5)  # one less than MAXScript's boolObj.getBoolOp
MAX_CONTROLLERS = 256  # the controllers below an operand's, itself counted: a PRS of Euler XYZ and Scale XYZ has 11
_OPERANDS, _CONTROLLERS, _BLOCK = (0, 1), (2, 3), 4  # reference slots
_FLAGS, _NAMES, _MATRIX_B, _TM = 0x0100, (0x0110, 0x0120), 0x0130, 0x03E8
_SHOWS_RESULT = 0x4
_ROWS = struct.Struct("<12f")
_CONTROLLER_CLASSES = 0x9000  # the superclasses of controllers: 0x9001 and up


class Operand(collections.namedtuple("Operand", "object controller name matrix")):
    """One operand: object, the object index of the operand (a base object, or a derived object with its modifiers;
    None: none picked); controller, that of its transform controller (None without one); name, its node's before it was
    joined; matrix, what a point goes through before the controller (the identity for A)."""
    __slots__ = ()


class Boolean(collections.namedtuple("Boolean", "operation operands shown")):
    """operation: UNION, INTERSECTION, A_LESS_B, B_LESS_A or CUT, None when a controller holds it; operands: the
    Operands A and B; shown: whether the object shows its result (False: its operands)."""
    __slots__ = ()


def read_boolean(scene, i):
    """The Boolean of object i of a reader.scene.Scene, an older Boolean; ChunkError when it is damaged."""
    refs, chunk = scene.refs(i), scene.chunk(i)
    if not chunk.container:
        raise ChunkError("object %d is a leaf chunk" % i)
    flags = chunk.first(_FLAGS)
    if flags is None:
        raise ChunkError("object %d has no flags" % i)
    names = [chunk.first(cid) for cid in _NAMES]
    matrices = (IDENTITY, _matrix(chunk, i) if refs.get(_OPERANDS[1]) is not None else IDENTITY)
    operands = tuple(Operand(refs.get(slot), refs.get(ctrl), name.text() if name is not None else "", matrix)
                     for slot, ctrl, name, matrix in zip(_OPERANDS, _CONTROLLERS, names, matrices))
    return Boolean(_operation(scene, i, refs.get(_BLOCK)), operands, bool(flags.unpack("<I")[0] & _SHOWS_RESULT))


def _operation(scene, i, block):
    """The operation in parameter block object block of object i, None when a controller holds it."""
    if block is None or not scene.is_a(block, classids.SC_PARAMETER_BLOCK, classids.PARAM_BLOCK):
        raise ChunkError("object %d has no parameter block" % i)
    params = pblock.ParamBlock.from_chunk(scene.chunk(block))
    if params.controller(0) is not None:
        return None
    operation = params.get(0)
    if not isinstance(operation, int) or not UNION <= operation <= CUT:
        raise ChunkError("object %d: operation %r" % (i, operation))
    return operation


def _matrix(chunk, i):
    """Operand B's matrix (4 rows of 4) in the chunk of object i."""
    holder = chunk.first(_MATRIX_B)
    rows = holder.first(_TM) if holder is not None and holder.container else None
    if rows is None:
        raise ChunkError("object %d has no matrix of operand B" % i)
    if rows.payload_size < _ROWS.size:
        raise ChunkError("object %d: a matrix of %d bytes" % (i, rows.payload_size))
    v = rows.unpack(_ROWS.format)
    if not all(map(math.isfinite, v)):
        raise ChunkError("object %d: the matrix of operand B is not finite" % i)
    return tuple(tuple(v[r * 3:r * 3 + 3]) + (1.0 if r == 3 else 0.0,) for r in range(4))


def most_keys(scene, i):
    """The most keys a keyframe controller has among controller i and those below it, 0 without any (a controller of a
    class whose keys are not known counts none: controllers.matrix names it); ChunkError past MAX_CONTROLLERS."""
    most, todo, seen = 0, [i], set()
    while todo:
        i = todo.pop()
        entry = scene.entry(i)
        if i in seen or entry is None or entry.superclass & 0xFF00 != _CONTROLLER_CLASSES:
            continue
        seen.add(i)
        if len(seen) > MAX_CONTROLLERS:
            raise ChunkError("more than %d controllers below one" % MAX_CONTROLLERS)
        found = _KEYFRAMED.get((entry.superclass, entry.class_id))
        if found is not None:
            most = max(most, _keys(scene.chunk(i), *found[2:]))
        todo.extend(scene.refs(i).values())
    return most


def _keys(chunk, key_id, size):
    """The keys of size bytes in a keyframe controller's chunk, a part of one counted as one."""
    if not chunk.container:
        return 0
    wrapped = chunk.first(_WRAP)
    holders = (chunk,) if wrapped is None or not wrapped.container else (chunk, wrapped)
    keys = [holder.first(key_id) for holder in holders]
    return max((-(-k.payload_size // size) for k in keys if k is not None), default=0)
