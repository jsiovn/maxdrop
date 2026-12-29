# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""ChamferBox and ChamferCyl (docs/FORMAT.md, "ChamferBox and ChamferCyl"): what is built of them, and their meshes.

Both run from the top cap over the fillet, the side and the lower fillet to the bottom cap, material ID 1 all over. A
height below 0 is the same mesh hanging from the pivot."""
import math

from ...reader import classids
from .specs import _TAU, PrimitiveError
from .builder import _stack
from .revolved import _pie

_BOX_MARGIN = 0.005  # file units: 3ds Max stops a ChamferBox's fillet this far short of half its smallest size
_COUNTS = {"length_segs": 1, "width_segs": 1, "height_segs": 1, "fillet_segs": 1, "cap_segs": 1, "sides": 3}


def _chamfer_check(p, issues):
    """Whether the mapping of p, a ChamferBox or ChamferCyl, is built (an issue where it is asked for and is not).
    PrimitiveError for what no mesh of 3ds Max's shows. Its meshes have a fillet too large cut to the limit, but files
    hold larger ones: refused, not cut here."""
    v = p.values
    for key, least in _COUNTS.items():
        if key in v and v[key] < least:
            raise PrimitiveError("%s %d is not built (less than %d)" % (key.replace("_", " "), v[key], least))
    for key in ("length", "width", "radius", "height", "fillet"):
        if key in v and ((v[key] < 0.0 and key != "height") or (v[key] == 0.0 and key != "fillet")):
            raise PrimitiveError("%s %g is not built" % (key, v[key]))
    if p.class_id == classids.CHAMFER_BOX:
        half, key = min((abs(v[key]) / 2, key) for key in ("length", "width", "height"))
        limit = half - _BOX_MARGIN
        if limit < 1e-6 * half:
            raise PrimitiveError("%s %g is not built (too thin for 3ds Max's fillet limit)" % (key, v[key]))
    else:
        half = limit = min(p.radius, abs(p.height) / 2)
    if p.fillet > limit + 1e-6 * half:  # one at the limit is in the file in single precision, as the sizes are
        raise PrimitiveError("fillet %g is not built (past 3ds Max's limit, %g)" % (p.fillet, limit))
    if v.get("slice"):
        turn = (p.slice_from - p.slice_to) % _TAU
        if min(turn, _TAU - turn) < 1e-6:
            raise PrimitiveError("a slice of a whole turn is not built")
        if p.height < 0.0:
            raise PrimitiveError("a slice with a height below 0 is not built (%g)" % p.height)
    if p.mapping and p.height < 0.0:
        issues.append("mapping coordinates are not built")
        return False
    return p.mapping


def _chamfer_faces(p):
    """How many polygons p makes."""
    v = p.values
    levels = 2 * v["fillet_segs"] + v["height_segs"]
    if p.class_id == classids.CHAMFER_BOX:
        x, y = v["width_segs"], v["length_segs"]
        return 2 * x * y + (4 * v["fillet_segs"] + 2 * (x + y)) * levels
    planes = 2 * (2 * (v["cap_segs"] + v["fillet_segs"]) + v["height_segs"]) if v["slice"] else 0
    return v["sides"] * (2 * v["cap_segs"] + levels) + planes


def _quarter(np, p):
    """(sine, cosine) of a quarter circle in fillet_segs equal steps."""
    a = np.arange(p.fillet_segs + 1, dtype=np.int64) * (math.pi / 2) / p.fillet_segs
    return np.sin(a), np.cos(a)


def _profile(np, p):
    """(how far out of the cap's rim, z) of the levels from the top cap's rim to the bottom's: a quarter circle, the
    side's height_segs, a quarter circle."""
    f, nh = p.fillet, p.height_segs
    top, bottom = max(p.height, 0.0), min(p.height, 0.0)
    sin, cos = _quarter(np, p)
    down = np.arange(1, nh + 1, dtype=np.int64) / nh
    out = np.concatenate((f * sin, np.full(nh, f), f * cos[1:]))
    z = np.concatenate((top - f + f * cos, top - f - (top - bottom - 2 * f) * down, bottom + f - f * sin[1:]))
    return out, z


def _side_v(np, p, first, levels):
    """V of each of the levels, for the side's (first and height_segs after it): 1 at the top .. 0, in file units with
    Real-World Map Size."""
    v = np.zeros(levels, dtype=np.float64)
    v[first:first + p.height_segs + 1] = 1.0 - np.arange(p.height_segs + 1, dtype=np.int64) / p.height_segs
    return v * (abs(p.height) - 2 * p.fillet) if p.real_world else v


def _between(b, group, ids, uv, rows, steps, corners=(0, 1, 2, 3)):
    """Faces between the rings of points ids[k] and ids[k + 1], k in range rows, one per step from a point to the next
    around in range steps: the quad (upper, lower, lower next, upper next) or the triangle its corners name. A closed
    ring has its first point again at the end; uv: (U, V), each as ids or broadcast to it."""
    np = b.np
    k, s = np.arange(*rows, dtype=np.int64)[:, None], np.arange(*steps, dtype=np.int64)[None, :]
    at = [((k, s), (k + 1, s), (k + 1, s + 1), (k, s + 1))[c] for c in corners]
    u, v = (np.broadcast_to(x, ids.shape) for x in uv)
    n = len(at)
    b.faces(np.stack([ids[x] for x in at], axis=-1).reshape(-1, n), 0, group,
            np.stack([_stack(np, u[x], v[x]) for x in at], axis=-2).reshape(-1, n, 2))


def _box_ring(np, p):
    """The points of a ring of the profile around a ChamferBox, from the back left corner counterclockwise, the first
    again at the end: the point of the cap's grid each lies out of (i along X, j from the back) and the way out (x, y).
    At each upright edge a quarter circle, then the points inside a side."""
    nx, ny = p.width_segs, p.length_segs
    sin, cos = _quarter(np, p)
    corner = np.ones(len(sin), dtype=np.int64)
    parts = []
    for ci, cj, ex, ey, si, sj, n in ((0, 0, -sin, cos, 0, 1, ny), (0, ny, -cos, -sin, 1, 0, nx),
                                      (nx, ny, sin, -cos, 0, -1, ny), (nx, 0, cos, sin, -1, 0, nx)):
        t = np.arange(1, n, dtype=np.int64)
        parts += [(ci * corner, cj * corner, ex, ey),
                  (ci + si * t, cj + sj * t, np.full(n - 1, float(-sj)), np.full(n - 1, float(-si)))]
    return [np.append(np.concatenate(x), x[0][0]) for x in zip(*parts)]


def _chamfer_box(b, p):
    """The top cap a grid from the back left corner, row by row to the front; around it the rings of the profile's
    levels (_box_ring); the bottom cap a grid from the front right corner. A cap's corner and the quarter circle
    beside it make a fan. UV: caps and fillets flat over the box's size (V mirrored below), the side's U along the
    chords of its ring."""
    np = b.np
    w, ln, f = p.width, p.length, p.fillet
    nx, ny, nf, nh = p.width_segs, p.length_segs, p.fillet_segs, p.height_segs
    group = 1 if p.smooth else 0
    out, z = _profile(np, p)
    levels = len(z)
    i, j, dx, dy = _box_ring(np, p)
    x0, y0 = w / 2 - f, ln / 2 - f  # the caps' corners

    def cap(i, j):
        return -x0 + 2 * x0 * i / nx, y0 - 2 * y0 * j / ny

    size = (nx + 1) * (ny + 1)
    cj, ci = np.divmod(np.arange(size, dtype=np.int64), nx + 1)
    cx, cy = cap(ci, cj)
    rx, ry = cap(i, j)
    px, py = rx + out[:, None] * dx, ry + out[:, None] * dy  # the first and the last level are the caps' rims
    upper = b.points(_stack(np, cx, cy, z[0], dtype=np.float64))
    rings = b.points(_stack(np, px[1:-1, :-1], py[1:-1, :-1], z[1:-1, None], dtype=np.float64))
    lower = b.points(_stack(np, cx[::-1], cy[::-1], z[-1], dtype=np.float64))
    rim = j * (nx + 1) + i
    ids = np.concatenate((upper[rim][None], np.concatenate((rings, rings[:, :1]), axis=1), lower[size - 1 - rim][None]))

    su, sv = (1.0, 1.0) if p.real_world else (1.0 / w, 1.0 / ln)

    def above(x, y):
        return (x + w / 2) * su, (y + ln / 2) * sv

    def below(x, y):
        return (x + w / 2) * su, (ln / 2 - y) * sv

    around = np.concatenate(((0.0,), np.hypot(np.diff(px[nf]), np.diff(py[nf])))).cumsum()
    if not p.real_world:  # 3ds Max's own, seen on one box of one segment a side: over four fillets more, the end at 1
        around /= around[-1] + 4 * f
        around[-1] = 1.0
    side = around, _side_v(np, p, nf, levels)[:, None]

    cell = (np.arange(ny, dtype=np.int64)[:, None] * (nx + 1) + np.arange(nx, dtype=np.int64)).reshape(-1)
    at = _stack(np, cell, cell + nx + 1, cell + nx + 2, cell + 1)
    b.faces(upper[at], 0, group, _stack(np, *above(cx[at], cy[at])))

    def beside_cap(row, uv, fan):
        """The row of faces between a cap and the ring beside it: at each corner a fan, then a side's quads."""
        s = 0
        for n in (ny, nx, ny, nx):
            _between(b, group, ids, uv, (row, row + 1), (s, s + nf), fan)
            _between(b, group, ids, uv, (row, row + 1), (s + nf, s + nf + n))
            s += nf + n

    top, bottom, whole = above(px, py), below(px, py), (0, len(rim) - 1)
    beside_cap(0, top, (0, 1, 2))
    _between(b, group, ids, top, (1, nf), whole)
    _between(b, group, ids, side, (nf, nf + nh), whole)
    _between(b, group, ids, bottom, (nf + nh, levels - 2), whole)
    beside_cap(levels - 2, bottom, (0, 1, 3))
    at = _stack(np, cell + nx + 1, cell, cell + 1, cell + nx + 2)
    b.faces(lower[at], 0, group, _stack(np, *below(cx[::-1][at], cy[::-1][at])))


def _chamfer_cyl(b, p):
    """The top cap's center and its rings from the inside out, the profile's levels, the bottom cap's rings and its
    center, each ring from +X counterclockwise; with Slice sides + 1 points over the part kept, from To to From, and
    after each of the side's rings a point on the axis. UV: caps and fillets flat over the whole circle (not mirrored
    below), the side's U around."""
    np = b.np
    r, f = p.radius, p.fillet
    ns, nc, nf, nh = p.sides, p.cap_segs, p.fillet_segs, p.height_segs
    group = 4 if p.smooth else 0
    start, arc = _pie(p)
    step = np.arange(ns + 1, dtype=np.int64)
    a = start + (step if p.slice else step % ns) * arc / ns
    out, z = _profile(np, p)
    # the rings, a cap's center one of radius 0
    inner = (r - f) * np.arange(nc, dtype=np.int64) / nc
    rho = np.concatenate((inner, r - f + out, inner[::-1]))
    z = np.concatenate((np.full(nc, z[0]), z, np.full(nc, z[-1])))
    first, last = nc + nf, nc + nf + nh  # the side's
    x, y = rho[:, None] * np.cos(a), rho[:, None] * np.sin(a)
    ring = _stack(np, x, y, z[:, None], dtype=np.float64)
    ids = np.empty(x.shape, dtype=np.int64)
    ids[0] = b.points(ring[0, 0])
    if p.slice:
        ids[1:first] = b.points(ring[1:first])
        side = slice(first, last + 1)
        made = b.points(np.concatenate((ring[side], _stack(np, 0.0, 0.0, z[side, None])), axis=1))
        ids[side], axis = made[:, :-1], made[:, -1]
        ids[last + 1:-1] = b.points(ring[last + 1:-1])
    else:
        ids[1:-1, :-1] = b.points(ring[1:-1, :-1])
        ids[1:-1, -1] = ids[1:-1, 0]
    ids[-1] = b.points(ring[-1, 0])

    size = 1.0 if p.real_world else 2 * r
    flat = (x + r) / size, (y + r) / size
    around = step / ns * (arc * r if p.real_world else arc / _TAU)
    whole = (0, ns)
    _between(b, group, ids, flat, (0, 1), whole, (0, 1, 2))
    _between(b, group, ids, flat, (1, first), whole)
    _between(b, group, ids, (around, _side_v(np, p, first, len(z))[:, None]), (first, last), whole)
    _between(b, group, ids, flat, (last, len(z) - 2), whole)
    _between(b, group, ids, flat, (len(z) - 2, len(z) - 1), whole, (0, 1, 3))
    if p.slice:
        _cut_planes(b, p, ids[:, [0, -1]], axis, rho, z)


def _cut_planes(b, p, rim, axis, rho, z):
    """The two planes of a ChamferCyl's Slice between its outline rim (level, start or end), rho out from the axis at z,
    and the points axis at the side's levels: a fan from the first of these over the top cap and fillet, a quad per step
    of the side, a fan from the last over the lower ones; each time the end's face (at From) before the start's. A fan's
    triangles are one region. UV: U out from the axis, V up."""
    np = b.np
    first, last = p.cap_segs + p.fillet_segs, p.cap_segs + p.fillet_segs + p.height_segs
    start_group, end_group = (1, 2) if p.smooth else (0, 0)
    uv = _stack(np, rho, z)
    axis_uv = _stack(np, 0.0, z[first:last + 1])
    if not p.real_world:  # 3ds Max's own: the axis' V over the side's height, the outline's over the whole
        uv /= (p.radius, p.height)
        side = p.height - 2 * p.fillet
        axis_uv *= 1.0 / side if side > 1e-6 * p.height else 0.0

    def fans(k, hub, regions):
        middle, middle_uv = np.full(len(k), axis[hub]), np.broadcast_to(axis_uv[hub], (len(k), 2))
        b.columns((_stack(np, rim[k + 1, 1], middle, rim[k, 1])[:, None], 0, end_group,
                   np.stack((uv[k + 1], middle_uv, uv[k]), axis=1)[:, None], regions[0]),
                  (_stack(np, rim[k, 0], middle, rim[k + 1, 0])[:, None], 0, start_group,
                   np.stack((uv[k], middle_uv, uv[k + 1]), axis=1)[:, None], regions[1]))

    fans(np.arange(first, dtype=np.int64), 0, (0, 1))
    n = np.arange(p.height_segs, dtype=np.int64)
    k = first + n
    b.columns((_stack(np, rim[k, 1], rim[k + 1, 1], axis[n + 1], axis[n])[:, None], 0, end_group,
               np.stack((uv[k], uv[k + 1], axis_uv[n + 1], axis_uv[n]), axis=1)[:, None]),
              (_stack(np, axis[n], axis[n + 1], rim[k + 1, 0], rim[k, 0])[:, None], 0, start_group,
               np.stack((axis_uv[n], axis_uv[n + 1], uv[k + 1], uv[k]), axis=1)[:, None]))
    fans(np.arange(last, len(z) - 1, dtype=np.int64), -1, (2, 3))
