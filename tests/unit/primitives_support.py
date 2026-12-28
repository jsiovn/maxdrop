# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What the tests of maxdrop/convert/primitives/ share: 3ds Max's meshes as the fixture scripts wrote them
(<fixture>.mesh.jsonl) and the comparison of a MeshData with one."""
import collections
import json

POSITION_TOLERANCE = 2e-4  # relative to the object's size: 3ds Max builds in single precision
UV_TOLERANCE = 2e-4


def load_dump(path):
    """{node name: 3ds Max's mesh} of a mesh sidecar."""
    with open(path, encoding="ascii") as f:
        return {d["name"]: d for d in (json.loads(line) for line in f if line.strip())}


def max_polygons(d):
    """3ds Max's triangles as the polygons it shows: two triangles that share an edge hidden in both, each with only
    that edge hidden and the same material ID, are one quad (the first triangle's loop with the other's far corner
    put in at the hidden edge). [(points, uvs or None, material ID, smoothing groups)]."""
    faces = d["faces"]
    hidden = collections.defaultdict(list)
    for fi, f in enumerate(faces):
        for k in range(3):
            if not f["vis"][k]:
                hidden[frozenset((f["v"][k], f["v"][(k + 1) % 3]))].append(fi)
    used, out = set(), []
    for fi, f in enumerate(faces):
        if fi in used:
            continue
        used.add(fi)
        v, uv = f["v"], f.get("uv")
        loop, loop_uv = list(v), list(uv) if uv else None
        ks = [k for k in range(3) if not f["vis"][k]]
        if len(ks) == 1:
            k = ks[0]
            a, b, c = v[k], v[(k + 1) % 3], v[(k + 2) % 3]
            for gi in hidden[frozenset((a, b))]:
                g = faces[gi]
                if gi in used or sum(1 for x in g["vis"] if not x) != 1 or g["mat"] != f["mat"]:
                    continue
                far = next(x for x in g["v"] if x not in (a, b))
                loop = [a, far, b, c]
                if uv:
                    mine = dict(zip(v, uv))
                    loop_uv = [mine[a], g["uv"][g["v"].index(far)], mine[b], mine[c]]
                used.add(gi)
                break
        out.append(([d["verts"][x] for x in loop], [u[:2] for u in loop_uv] if loop_uv else None, f["mat"], f["sg"]))
    return out


def our_polygons(data):
    lv = data.loop_vertices.tolist()
    starts = data.loop_starts.tolist() + [len(lv)]
    pos = data.positions.tolist()
    uvw = data.maps[1].uvw[data.maps[1].indices].tolist() if 1 in data.maps else None
    out = []
    for f in range(len(starts) - 1):
        loops = range(starts[f], starts[f + 1])
        out.append(([pos[lv[k]] for k in loops], [uvw[k][:2] for k in loops] if uvw else None,
                    int(data.material_ids[f]) + 1, int(data.smoothing_groups[f])))
    return out


def _near(a, b, tol):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def _on_meridian(p, size):
    """A point on GeoSphere's -X meridian: 3ds Max's single-precision rounding gives it U 0 in some faces and 1 in
    others, which is not reproduced."""
    return p[0] < 0 and abs(p[1]) <= 1e-5 * size


def compare(name, data, d):
    """The differences between MaxDrop's MeshData and 3ds Max's dump d, [] when they agree."""
    size = max(1.0, max(abs(x) for v in d["verts"] for x in v))
    tol = POSITION_TOLERANCE * size
    problems = []
    if len(data.positions) != len(d["verts"]):
        problems.append("%d vertices, 3ds Max %d" % (len(data.positions), len(d["verts"])))
    ours = our_polygons(data)
    left = list(range(len(ours)))
    for pts, uv, mat, sg in max_polygons(d):
        hit = None
        for k in left:
            o = ours[k]
            if len(o[0]) != len(pts):
                continue
            n = len(pts)
            shift = next((r for r in range(n) if all(_near(o[0][(j + r) % n], pts[j], tol) for j in range(n))), None)
            if shift is not None:
                hit = (k, shift)
                break
        if hit is None:
            problems.append("no polygon at %s" % [[round(x, 3) for x in p] for p in pts])
            continue
        k, r = hit
        left.remove(k)
        o = ours[k]
        n = len(pts)
        if (o[2], o[3]) != (mat, sg):
            problems.append("polygon at %s: ID %d group %d, 3ds Max %d %d" % (pts[0], o[2], o[3], mat, sg))
        if (uv is None) != (o[1] is None):
            problems.append("polygon at %s: UVs %s, 3ds Max %s" % (pts[0], o[1] is not None, uv is not None))
        elif uv is not None:
            seam = d["class"] == "GeoSphere" and any(_on_meridian(p, size) for p in pts)
            utol = UV_TOLERANCE * max(1.0, max(abs(x) for c in uv for x in c))
            for j in range(n):
                got, want = o[1][(j + r) % n], uv[j]
                if abs(got[1] - want[1]) > utol or (not seam and abs(got[0] - want[0]) > utol):
                    problems.append("polygon at %s: UV %s, 3ds Max %s" % (pts[0], got, want))
                    break
    if left:
        problems.append("%d polygons 3ds Max does not have" % len(left))
    return ["%s: %s" % (name, p) for p in problems]
