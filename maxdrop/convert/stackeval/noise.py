# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The Noise modifier (docs/FORMAT.md "Noise"), approximated: 3ds Max's rule and parameters on a public gradient
noise whose tables are MaxDrop's own, so the displacement has 3ds Max's size and character, not its spots
(maxdrop-8gz.5.9 found the rule; the exact pattern needs a table only a copy out of 3ds Max gives).

References: slot 0 the gizmo (a Position/Rotation/Scale), slot 1 the center (a Position XYZ), slot 2 the old
ParamBlock: 0 seed, 1 scale, 2 fractal, 3 roughness, 4 iterations, 5 Animate Noise, 6 frequency, 7 phase, 8 strength.
With Animate Noise off, a vertex p (object space, under an identity context) goes to p + strength * d, axis by axis:
q = p - gizmo position - center, s = q / scale + 0.5, d.x = N(s.y, s.z, w), d.y = N(s.x, s.z, w), d.z = N(s.x, s.y,
w) (each axis reads the two others), w = P[seed mod 512] a whole number. Fractal: N is replaced by the sum over i <
iterations of N(2^i a, 2^i b, 2^i w) * 2^(-i H), H = 1 - roughness. Positions only, in double precision: the faces,
groups, material IDs, map channels and the order stay. An axis without strength keeps its bits. Every evaluated
Noise gives the note APPROXIMATED; one whose strength is 0 on every axis passes the mesh without it.

N is Perlin's reference gradient noise of 1985 (noise3: a lattice of period 512 per axis, the hash P[P[x] + y] + z,
one unit gradient per table entry, the cubic 3t^2 - 2t^3 between lattice points), the function family 3ds Max uses:
the size, distribution and fractal falloff are 3ds Max's by construction. Its tables are drawn from SplitMix64
(written out below: the pattern must not depend on the Python or numpy version) started from _TABLE_SEED, MaxDrop's
own constant, never tuned to 3ds Max's results: 512 gradients by rejection inside the unit ball, then a Fisher-Yates
shuffle of 0 .. 511. No number taken from 3ds Max is used.

Above a sub-object selection it is refused, as XForm: a modifier added there gets the selection's context, a
translation, and the rule is known under the identity alone (maxdrop-8gz.5.9 lists both as open).

Refused (not applied, the reason the report gives): Animate Noise on, or a value of it or of fractal other than 0 /
1; a parameter other than the phase that a controller holds; a gizmo that is turned or scaled, or that cannot be
evaluated (xform.gizmo); a center that cannot be evaluated (xform.center); a gizmo and a center that are both moved;
no context, or a context matrix that is not the identity; with fractal on, an iteration count that is not a whole
number from 1 to MAX_ITERATIONS or a roughness outside 0 .. 1; a scale that is not above 0; a block or a value that
cannot be read or is not finite; a displaced vertex that is not finite; a sub-object selection below. No bpy; numpy is imported when a mesh is evaluated.
"""
import functools
import hashlib
import math
import struct

from ...reader import geometry
from .base import Refused, SUB_OBJECT
from .xform import center, gizmo

SLOT_BLOCK = 2
P_SEED, P_SCALE, P_FRACTAL, P_ROUGHNESS, P_ITERATIONS, P_ANIMATE, P_FREQUENCY, P_PHASE, P_STRENGTH = range(9)
PERIOD = 512
MAX_ITERATIONS = 10
APPROXIMATED = "approximated: Blender-side noise, not 3ds Max's pattern"
GIZMO_TOLERANCE = 1e-6  # off the identity in the gizmo's 3x3 part: turned or scaled
_TABLE_SEED = int.from_bytes(b"MaxDrop1", "big")
_MASK = (1 << 64) - 1
_IDENTITY = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0))
_READS = ((1, 2), (0, 2), (0, 1))  # the coordinates each axis's displacement reads


def _splitmix64(state):
    """SplitMix64 (Steele, Lea and Flood, 2014): 64-bit outputs from state, forever."""
    while True:
        state = (state + 0x9E3779B97F4A7C15) & _MASK
        z = state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK
        yield z ^ (z >> 31)


@functools.lru_cache(maxsize=1)
def tables():
    """(permutation of 0 .. PERIOD - 1, PERIOD unit gradients as 3-tuples): MaxDrop's own, the same on every run."""
    draws = _splitmix64(_TABLE_SEED)
    gradients = []
    while len(gradients) < PERIOD:
        v = [((next(draws) >> 11) * 2.0 ** -53) * 2.0 - 1.0 for _ in range(3)]  # exact in [-1, 1)
        n = v[0] * v[0] + v[1] * v[1] + v[2] * v[2]
        if 1e-6 < n <= 1.0:
            r = math.sqrt(n)
            gradients.append((v[0] / r, v[1] / r, v[2] / r))
    perm = list(range(PERIOD))
    for i in range(PERIOD - 1, 0, -1):
        j = (next(draws) * (i + 1)) >> 64
        perm[i], perm[j] = perm[j], perm[i]
    return tuple(perm), tuple(gradients)


def table_hash():
    """SHA-256 of the tables (the permutation as u16, the gradients as f64, little-endian): pinned by a unit test."""
    perm, gradients = tables()
    raw = struct.pack("<%dH" % PERIOD, *perm) + struct.pack("<%dd" % (3 * PERIOD), *(c for g in gradients for c in g))
    return hashlib.sha256(raw).hexdigest()


@functools.lru_cache(maxsize=1)
def _arrays():
    import numpy
    perm, gradients = tables()
    p = numpy.asarray(perm + perm + perm[:2], dtype=numpy.int64)  # P[P[x] + y] + z stays inside
    g = numpy.asarray(gradients + gradients + gradients[:2], dtype=numpy.float64)
    return p, g


def noise3(x, y, z):
    """N at (x, y, z), float64 arrays of one shape: Perlin's 1985 noise3 on MaxDrop's tables."""
    import numpy
    perm, grad = _arrays()
    fx, fy, fz = numpy.floor(x), numpy.floor(y), numpy.floor(z)
    rx0, ry0, rz0 = x - fx, y - fy, z - fz
    bx0, by0, bz0 = (numpy.mod(f, PERIOD).astype(numpy.int64) for f in (fx, fy, fz))
    bx1, by1, bz1 = (bx0 + 1) % PERIOD, (by0 + 1) % PERIOD, (bz0 + 1) % PERIOD
    rx1, ry1, rz1 = rx0 - 1.0, ry0 - 1.0, rz0 - 1.0
    i, j = perm[bx0], perm[bx1]
    b00, b10, b01, b11 = perm[i + by0], perm[j + by0], perm[i + by1], perm[j + by1]

    def at(b, rx, ry, rz):
        g = grad[b]
        return g[..., 0] * rx + g[..., 1] * ry + g[..., 2] * rz

    def lerp(t, a, b):
        return a + t * (b - a)

    sx, sy, sz = (t * t * (3.0 - 2.0 * t) for t in (rx0, ry0, rz0))
    near = lerp(sy, lerp(sx, at(b00 + bz0, rx0, ry0, rz0), at(b10 + bz0, rx1, ry0, rz0)),
                lerp(sx, at(b01 + bz0, rx0, ry1, rz0), at(b11 + bz0, rx1, ry1, rz0)))
    far = lerp(sy, lerp(sx, at(b00 + bz1, rx0, ry0, rz1), at(b10 + bz1, rx1, ry0, rz1)),
               lerp(sx, at(b01 + bz1, rx0, ry1, rz1), at(b11 + bz1, rx1, ry1, rz1)))
    return lerp(sz, near, far)


def phase(seed):
    """w, the third input the seed picks: P[seed mod PERIOD] on MaxDrop's permutation, a whole number."""
    return float(tables()[0][seed % PERIOD])


def octaves(roughness, iterations):
    """[(frequency 2^i, weight 2^(-i H))] for i < iterations, H = 1 - roughness."""
    h = 1.0 - roughness
    return [(2.0 ** i, 2.0 ** (-i * h)) for i in range(iterations)]


def field(positions, scale, seed, fractal=None, offset=(0.0, 0.0, 0.0), axes=(0, 1, 2)):
    """d of the rule at positions (V, 3), float64 (V, 3), on axes (0 elsewhere). fractal is None or (roughness,
    iterations); offset the gizmo position plus the center. Refused for a noise coordinate that is not finite."""
    import numpy
    p = numpy.asarray(positions, dtype=numpy.float64)
    with numpy.errstate(over="ignore", invalid="ignore"):
        s = (p - numpy.asarray(offset, dtype=numpy.float64)) / scale + 0.5
    if not numpy.isfinite(s).all():
        raise Refused("a noise coordinate is not finite")
    w = numpy.full(len(p), phase(seed))
    d = numpy.zeros_like(p)
    for axis in axes:
        a, b = _READS[axis]
        for f, weight in [(1.0, 1.0)] if fractal is None else octaves(*fractal):
            d[:, axis] += noise3(f * s[:, a], f * s[:, b], f * w) * weight
    return d


def displace(positions, strength, scale, seed, fractal=None, offset=(0.0, 0.0, 0.0)):
    """positions (V, 3) moved by strength * d (field): a new float32 array. An axis without strength keeps its bits.
    Refused for a noise coordinate or a result that is not finite."""
    import numpy
    axes = [k for k in range(3) if strength[k] != 0.0]
    d = field(positions, scale, seed, fractal, offset, axes)
    out = numpy.array(positions, dtype=numpy.float32)
    with numpy.errstate(over="ignore", invalid="ignore"):
        for k in axes:
            out[:, k] = (numpy.asarray(positions, dtype=numpy.float64)[:, k] + strength[k] * d[:, k]).astype(
                numpy.float32)
    if not numpy.isfinite(out).all():
        raise Refused("a displaced vertex is not finite")
    return out


def _number(block, i, what, integer=False):
    """Parameter i of the old ParamBlock: a finite number (an integer when integer; bool is neither); Refused
    otherwise."""
    v = block.get(i)
    if v is None:
        raise Refused("parameter %d (%s) is not stored" % (i, what))
    if isinstance(v, bool) or not isinstance(v, int if integer else (int, float)):
        raise Refused("parameter %d (%s) is not %s: %r" % (i, what, "an integer" if integer else "a number", v))
    if not math.isfinite(v):
        raise Refused("parameter %d (%s) is not finite" % (i, what))
    return v


def _switch(block, i, what):
    """A 0 / 1 parameter as a bool; Refused for another value."""
    v = _number(block, i, what, integer=True)
    if v not in (0, 1):
        raise Refused("%s %d is not known" % (what, v))
    return v == 1


def _strength(block):
    v = block.get(P_STRENGTH)
    if v is None:
        raise Refused("parameter %d (strength) is not stored" % P_STRENGTH)
    if not isinstance(v, tuple) or len(v) != 3 or any(isinstance(x, bool) or not isinstance(x, (int, float))
                                                      for x in v):
        raise Refused("parameter %d (strength) is not a point: %r" % (P_STRENGTH, v))
    if not all(math.isfinite(x) for x in v):
        raise Refused("parameter %d (strength) is not finite" % P_STRENGTH)
    return tuple(float(x) for x in v)


def params(modifier):
    """(strength, scale, seed, fractal: None or (roughness, iterations)) of a Noise; Refused where it is not
    evaluated. Every parameter is read first: a controller on any but the phase refuses."""
    block = modifier.legacy.get(SLOT_BLOCK)
    if block is None:
        raise Refused("no parameter block (reference slot %d)" % SLOT_BLOCK)
    animated = [i for i in range(P_STRENGTH + 1) if i != P_PHASE and block.controller(i) is not None]
    if animated:
        raise Refused("parameter %d is animated (a controller)" % animated[0])
    strength = _strength(block)
    if not any(strength):
        return strength, None, None, None
    if _switch(block, P_ANIMATE, "Animate Noise"):
        raise Refused("Animate Noise is not evaluated")
    seed = _number(block, P_SEED, "seed", integer=True)
    scale = float(_number(block, P_SCALE, "scale"))
    if not scale > 0.0:
        raise Refused("a scale of %g" % scale)
    fractal = None
    if _switch(block, P_FRACTAL, "fractal"):
        roughness = float(_number(block, P_ROUGHNESS, "roughness"))
        iterations = float(_number(block, P_ITERATIONS, "iterations"))
        if not 0.0 <= roughness <= 1.0:
            raise Refused("a roughness of %g" % roughness)
        if iterations != int(iterations) or not 1 <= iterations <= MAX_ITERATIONS:
            raise Refused("%g iterations (not measured)" % iterations)
        fractal = (roughness, int(iterations))
    return strength, scale, seed, fractal


def evaluate(scene, modifier, carrier):
    """(the Carrier with the vertices displaced, notes); Refused when it is not applied."""
    strength, scale, seed, fractal = params(modifier)
    if scale is None:  # no strength on any axis: nothing moves
        return carrier, ()
    if carrier.selection is not None:
        raise Refused("%s is not evaluated (not measured)" % SUB_OBJECT)
    if modifier.context is None:
        raise Refused("no modifier context")
    if tuple(map(tuple, modifier.context.tm)) != _IDENTITY:
        raise Refused("its modifier context is not the identity (not measured)")
    g, notes = gizmo(scene, modifier)
    if any(abs(g[r][c] - _IDENTITY[r][c]) > GIZMO_TOLERANCE for r in range(3) for c in range(3)):
        raise Refused("its gizmo is turned or scaled (not measured)")
    c, more = center(scene, modifier)
    moved = tuple(g[3][:3])
    if any(moved) and any(c):
        raise Refused("its gizmo and its center are both moved (not measured)")
    offset = tuple(a + b for a, b in zip(moved, c))
    data = carrier.data
    positions = displace(data.positions, strength, scale, seed, fractal, offset)
    out = geometry.MeshData(positions, data.loop_vertices, data.loop_starts, data.smoothing_groups, data.material_ids,
                            data.maps, data.stored_vertices, data.stored_faces)
    return carrier._replace(data=out), notes + more + (APPROXIMATED,)
