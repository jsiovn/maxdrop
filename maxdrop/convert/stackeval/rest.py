# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The modifiers that change nothing at rest (docs/FORMAT.md "Attribute Holder, Skin, Morpher and Physique at rest",
stack_rest and stack_rest_b, the probes maxdrop-8gz.5.8 and maxdrop-8gz.6.13): the mesh passes as it is below them.

    c, notes = attribute_holder(scene, modifier, carrier)   # the carrier as it is: applied, nothing to say
    reason = skin(scene, modifier)                           # the report's words after "Skin is not applied: "
    reason = morpher(scene, modifier)                        # the same for a Morpher
    displacement(scene, modifier)                            # None: the scene walk names it

An Attribute Holder changes nothing in any state: it is applied. A Skin and a Morpher are passed (the run goes on
above them with the mesh they receive) but stay not applied: the mesh is the bind shape, or the base shape, which is
3ds Max's own result only at rest. Their reason says what the mesh is; where the file shows cheaply that it is not at
rest, it says so too: a Morpher channel switched on whose value at frame 0, within the limits 3ds Max applies, is not
0 (on a channel that holds points), a Skin whose one bone (the fixture's layout: its only node reference, in slot 10)
moved against the skinned node since the binding (the probe's rule p * S * inverse(B) * N * inverse(S') is not the
identity: B the bone's node matrix and S the skinned node's object matrix when bound, N the bone's node matrix and S'
the skinned node's object matrix at frame 0; bone and node moved together change nothing). The plain reason never
claims rest: anything that cannot be read (another layout, several bones, a damaged chunk, a controller that cannot be
evaluated, a transform issue, a skinned node whose object offset scales, shears or mirrors (no fixture shows one), a
limit or switch that cannot be read) gives it, never a refusal. Physique is not here:
an attached one is not shown. No bpy, no numpy.
"""
import math
import struct

from ...reader import controllers
from ...reader.controllers.math3d import _inverse, multiply
from ...reader.errors import MaxFileError
from .base import is_rigid

SKIN_REST = "the mesh is in its bind shape"
SKIN_POSED = "its bones moved since the binding, the mesh is in its bind shape"
MORPHER_REST = "the mesh is its base shape"

# Skin (docs/FORMAT.md): 0x0480 the bone's node matrix when it was bound, its 0x03E8 12 f32 (rows 1 to 4); per
# context, in 0x2512, 0x0010 the skinned node's object matrix (its offset times its node matrix; the same 0x03E8) and
# 0x0510 the skinned node's index
_SKIN_BONE_TM, _MATRIX, _SKIN_NODE_TM, _SKIN_NODE = 0x0480, 0x03E8, 0x0010, 0x0510
SKIN_BONE_SLOT, SKIN_LAST_SLOT = 10, 21  # the fixture's one-bone layout: 22 slots, the bone's node in slot 10
POSE_TOLERANCE = 1e-4  # times max(1, the largest value): single-precision matrices (equal within 1.6e-8 at rest)

# Morpher: channel k (1 to MORPHER_CHANNELS) is legacy slot k's old ParamBlock, its parameter 0 held by the block's
# controller reference 0; its points in 0x0200 + k - 1, whose 0x0101 is their count (0: an empty channel) and whose
# 0x0130 its settings (7 u32 / f32: 3 its own Use Limits, 5 and 6 its Minimum and Maximum, 7 Channel Active). The
# global limits are legacy slot 0's parameters 0 (Use Limits), 1 (Minimum) and 2 (Maximum): when on, they bound every
# channel and its own are not used; else a channel's own bound it when on
MORPHER_CHANNELS, _CHANNEL, _CHANNEL_POINTS, _CHANNEL_SETTINGS = 100, 0x0200, 0x0101, 0x0130
_SETTINGS = "<IIIIffI"
MORPHER_NAMED = 3  # channels named in a line; the others counted


def attribute_holder(_scene, _modifier, carrier):
    """(carrier, no notes): an Attribute Holder changes nothing (stack_rest, also with a custom attribute)."""
    return carrier, ()


def displacement(_scene, _modifier):
    """None, a VRayDisplacementMod's and a CoronaDisplacementMod's: 3ds Max's stack goes on above them over the mesh as
    it is without the displacement (displacement_vray.eval.jsonl, displacement_corona.eval.jsonl), which the renderer
    adds. The scene walk names them, also those that are no part of a run (convert.displace)."""
    return None


def _matrix(chunk):
    """The 4 x 4 rows of a Matrix3 container (its 0x03E8: rows 1 to 4), None when it is missing or short."""
    if chunk is None or not chunk.container:
        return None
    m = chunk.first(_MATRIX)
    if m is None or m.payload_size < 48:
        return None
    v = m.unpack("<12f")
    return tuple(tuple(v[r * 3:r * 3 + 3]) + ((1.0 if r == 3 else 0.0),) for r in range(4))


def _finite(m):
    return all(isinstance(v, float) and math.isfinite(v) for row in m for v in row)


def _relative(bound, world):
    """inverse(bound) * world, None when either is not finite or bound cannot be inverted."""
    if not (_finite(bound) and _finite(world)):
        return None
    inv = _inverse(bound)
    return None if inv is None else multiply(inv, world)


def _moved(bone, node):
    """Whether the bone moved against the skinned node: inverse(B) * N against inverse(S) * S' (bone and node each
    (bound, world)); None when one cannot be computed."""
    a, b = _relative(*bone), _relative(*node)
    if a is None or b is None or not (_finite(a) and _finite(b)):
        return None
    values = [v for m in bone + node for row in m for v in row]
    scale = max(1.0, max(abs(v) for v in values))
    return any(abs(a[r][c] - b[r][c]) > POSE_TOLERANCE * scale for r in range(4) for c in range(3))


def skin_posed(scene, modifier):
    """Whether the file shows the Skin away from its binding (its bone moved against the skinned node): True or False
    in the fixture's layout (one bone, both bound matrices stored, every matrix evaluated without an issue, the
    skinned node's object offset only turning and moving), None otherwise (not known)."""
    nodes = set(scene.node_indices)
    held = [(slot, j) for slot, j in modifier.refs.items() if j in nodes]
    if len(held) != 1 or held[0][0] != SKIN_BONE_SLOT or max(modifier.refs) > SKIN_LAST_SLOT:
        return None
    bone = held[0][1]
    c = modifier.context
    if c is None or c.data is None or not c.data.container:
        return None
    bone_tm = _matrix(scene.chunk(modifier.index).first(_SKIN_BONE_TM))
    node_tm = _matrix(c.data.first(_SKIN_NODE_TM))
    which = c.data.first(_SKIN_NODE)
    if bone_tm is None or node_tm is None or which is None or which.payload_size != 4:
        return None
    skinned = which.unpack("<I")[0]
    if skinned not in nodes:
        return None
    t = controllers.Transforms(scene)
    worlds = (t.world(bone), t.object_world(skinned))
    if t.issues or not is_rigid(t.offset(skinned)):
        return None
    return _moved((bone_tm, worlds[0]), (node_tm, worlds[1]))


def skin(scene, modifier):
    """The report's reason for a Skin passed: SKIN_POSED where the file shows it moved (skin_posed), else
    SKIN_REST."""
    try:
        posed = skin_posed(scene, modifier)
    except (MaxFileError, OverflowError):
        posed = None
    return SKIN_POSED if posed else SKIN_REST


def _channel_value(scene, modifier, k):
    """Channel k's value at frame 0 (percent), None when it cannot be told: no block, a stored value that is not
    a number, a block whose controller references are not the measured one (slot 0 alone), a controller with an
    issue."""
    block = modifier.legacy.get(k)
    holder = modifier.refs.get(k)
    if block is None or holder is None:
        return None
    v = block.get(0)
    if v is None:
        if block.controller(0) != 0 or block.controller_slots() != 1:
            return None
        refs = scene.refs(holder)
        if sorted(refs) != [0]:
            return None
        v, issues = controllers.parameter_value(scene, refs[0])
        if issues:
            return None
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
        return None
    return float(v)


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _limits(lo, hi):
    """(lo, hi) as floats, None when either is not a finite number or lo is above hi (not measured)."""
    if not (_number(lo) and _number(hi)) or lo > hi:
        return None
    return float(lo), float(hi)


def global_limits(modifier):
    """The Morpher's global limits: (minimum, maximum) when on, () when off, None when they cannot be read (no
    block, a value not stored or not a number)."""
    block = modifier.legacy.get(0)
    if block is None:
        return None
    on = block.get(0)
    if not isinstance(on, int) or isinstance(on, bool):
        return None
    if not on:
        return ()
    return _limits(block.get(1), block.get(2))


def _channel(chunk, k):
    """(holds points, switched on, its own limits: (minimum, maximum) when on, () when off, None when they cannot be
    read) of Morpher chunk's channel k; None when it cannot be read."""
    found = chunk.first(_CHANNEL + k - 1)
    if found is None or not found.container:
        return None
    count = found.first(_CHANNEL_POINTS)
    settings = found.first(_CHANNEL_SETTINGS)
    if count is None or count.payload_size != 4 or settings is None or \
            settings.payload_size != struct.calcsize(_SETTINGS):
        return None
    _used, _b, own, _d, lo, hi, active = settings.unpack(_SETTINGS)
    return count.unpack("<I")[0] > 0, bool(active), _limits(lo, hi) if own else ()


def morpher_channels(scene, modifier):
    """[(channel, value at frame 0 within its limits)] of the Morpher's channels that hold points, are switched on
    and are not at 0, in order; those that cannot be read are left out (all of them when the global limits cannot)."""
    chunk = scene.chunk(modifier.index)
    glob = global_limits(modifier)
    if glob is None:
        return []
    out = []
    for k in range(1, MORPHER_CHANNELS + 1):
        try:
            v = _channel_value(scene, modifier, k)
            if v is None:
                continue
            found = _channel(chunk, k)
            if found is None or not (found[0] and found[1]):
                continue
            limits = glob or found[2]  # the global limits on: the channel's own are not used
            if limits is None:
                continue
            if limits:
                v = max(limits[0], min(limits[1], v))
            if v != 0.0:
                out.append((k, v))
        except (MaxFileError, OverflowError):
            continue
    return out


def morpher(scene, modifier):
    """The report's reason for a Morpher passed: MORPHER_REST, after the channels not at 0 (morpher_channels: the
    first MORPHER_NAMED named, the others counted)."""
    try:
        moved = morpher_channels(scene, modifier)
    except (MaxFileError, OverflowError):
        moved = []
    if not moved:
        return MORPHER_REST
    words = ["channel %d is at %g %%" % (k, v) for k, v in moved[:MORPHER_NAMED]]
    more = len(moved) - MORPHER_NAMED
    if more > 0:
        words.append("%d more channel%s not at 0" % (more, " is" if more == 1 else "s are"))
    return "%s, %s" % (", ".join(words), MORPHER_REST)
