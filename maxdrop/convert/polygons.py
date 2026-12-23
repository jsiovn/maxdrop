# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The polygons 3ds Max makes of a triangle mesh before a TurboSmooth or MeshSmooth subdivides it (docs/FORMAT.md
"The polygons a smoother subdivides"; measured on 3ds Max 2020, the stack_smoothed fixture and about 190 probes).

    joined = join(data, hidden, check)  # a Joined(data, kept, loose, edges, bent, fans, seams): reader MeshData data
                                        # (triangles, or a primitive's polygons), hidden a bool per loop
                                        # (MeshData.hidden)
    joined.data                         # the MeshData with the polygons (data itself where nothing changes)
    joined.kept                         # polygons Blender cannot hold, left as the faces they are made of
    joined.loose                        # triangles on an edge of more than two faces, or of two that run it one way
    joined.edges                        # the edges joined across: their vertices in data, (E, 2)
    joined.bent                         # how many of them join two triangles that are not in one plane
    joined.fans                         # vertices more where each fan of faces has its own (split False: not made)
    joined.seams                        # joins at a map seam whose corners kept their own map values (MAP_WORK)
    hidden = inside(data, regions)      # a builder's flags: the edges between two faces of one region hidden (regions
                                        # an int per face, -1 for none), None where none is

1. A triangle that uses a vertex twice goes.
2. Face after face: one that runs an edge in a direction an earlier face already took comes loose (its own vertices);
   the others pair where one runs a -> b and the other b -> a. A vertex whose faces do not hang together through paired
   edges is split, one vertex per fan (split False: no vertex is split, the loose triangles are only not joined).
3. A paired edge hidden on both sides joins its faces, edge by edge in the order the faces make them; two triangles
   back to back on the same corners stay two. An edge with the same polygon on both sides that ends in it goes (a
   spike), also a visible one; a vertex left inside a polygon goes, one no face used stays.
4. Of two polygons joined the larger (Newell's vector; a tie: the one whose face came first) keeps its material ID and
   its map corners at the edge; the groups are united. Per map channel the other's corners keep their map vertices where
   the two agree at both ends of the edge (MAP_TOLERANCE), else the larger one's mapping goes on over them: affine,
   through the edge's ends and the larger one's corner nearest to the point (3ds Max's own for two triangles, for more
   in most corners). Every such join walks the polygon's corners: past MAP_WORK corners in a mesh they keep their own
   map values (seams).
5. A polygon that meets a vertex twice (around a hole, or with nothing but hidden edges all around it) is no face in
   Blender: the faces of data it is made of stay (kept).

A larger face in data (a cap an Edit Mesh on an extrusion passes on whole, a primitive's quad) goes in as a fan of
triangles with hidden edges, which joins again. Two triangles on one hidden edge, nearly all there is in a modeled
mesh, go through arrays; the rest through a loop over its hidden edges. No bpy; numpy is imported when a mesh is
joined."""
import collections

from ..reader import geometry

MAP_TOLERANCE = 5e-4  # map vertices 1e-4 apart are one to 3ds Max, 1e-3 apart a seam
BENT = 1e-3  # radians between the normals of two triangles that are not in one plane
AREA_TOLERANCE = 1e-6  # relative: sizes this near are equal (3ds Max's single precision)
MAP_WORK = 1 << 23  # corners the joins at map seams may walk in one mesh (some 3 s)
CHECK_STEP = 1 << 18  # the loop's work between two calls of check(), in corners walked (some 0.1 s)
EDGE_WORK, SEAM_WORK = 16, 1024  # what a join costs besides, without and with a seam, in the same unit


class Joined(collections.namedtuple("Joined", "data kept loose edges bent fans seams")):
    """What join() makes (the module's docstring)."""
    __slots__ = ()


def join(data, hidden, check=None, split=True):
    """The Joined of reader MeshData data (triangles; a larger face is cut into a fan first) across its hidden edges
    (bool per loop); check() between the passes."""
    import numpy
    check = check or _unchecked
    hidden = numpy.asarray(hidden, dtype=bool)
    origin = None
    if (data.loop_totals != 3).any():
        data, hidden, origin = _fans(numpy, data, hidden)
    tri = numpy.asarray(data.loop_vertices, dtype=numpy.int64).reshape(-1, 3)
    whole = (tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 2] != tri[:, 0])
    partner, loose = _pairs(numpy, tri, whole, len(data.positions))
    check()
    half = numpy.arange(len(partner))
    ahead, back = half + numpy.where(half % 3 == 2, -2, 1), half + numpy.where(half % 3 == 0, 2, -1)
    vertices, sources = _split(numpy, tri, whole, partner, back, len(data.positions))
    fans = 0 if sources is None else len(sources)
    if not split:
        vertices, sources = tri.reshape(-1), None
    check()
    first = half[(partner > half) & hidden & hidden[partner]]  # one side of each joined edge, in the edges' order
    first = first[(partner[ahead[first]] != back[partner[first]]) | (partner[back[first]] != ahead[partner[first]])]
    edges = tri.reshape(-1)[numpy.stack((first, ahead[first]), axis=1)]
    if whole.all() and sources is None and not len(first):
        return Joined(data, 0, len(loose), edges, 0, fans, 0)
    mesh = _Mesh(numpy, data, tri, vertices, partner)
    count = numpy.bincount(numpy.concatenate((first, partner[first])) // 3, minlength=len(tri))
    pair = (count[first // 3] == 1) & (count[partner[first] // 3] == 1)
    quads = _quads(mesh, first[pair])
    check()
    rest, kept, seams = _polygons(mesh, first[~pair], check, origin)
    alone = numpy.flatnonzero(whole & (count == 0))
    single = _Faces(alone, numpy.full(len(alone), 3), (3 * alone[:, None] + half[:3]).reshape(-1),
                    data.smoothing_groups[alone])
    return Joined(_built(mesh, (single, quads, rest), sources), kept, len(loose), edges,
                  mesh.bent(first), fans, seams)


def _unchecked():
    pass


def inside(data, regions):
    """A bool per loop of reader MeshData data (the edge from it to the next loop of its face is hidden): the edges
    between two faces of one region (regions: an int per face, -1 for none); None where none is."""
    import numpy
    regions = numpy.asarray(regions, dtype=numpy.int64)
    if not (regions >= 0).any():
        return None
    totals = numpy.asarray(data.loop_totals, dtype=numpy.int64)
    starts = numpy.asarray(data.loop_starts, dtype=numpy.int64)
    corners = numpy.asarray(data.loop_vertices, dtype=numpy.int64)
    ahead = numpy.arange(1, len(corners) + 1, dtype=numpy.int64)
    ahead[starts + totals - 1] = starts
    a, b = corners, corners[ahead]
    low, high, region = numpy.minimum(a, b), numpy.maximum(a, b), numpy.repeat(regions, totals)
    live = numpy.flatnonzero(region >= 0)
    order = live[numpy.lexsort((high[live], low[live], region[live]))]
    same = ((region[order[1:]] == region[order[:-1]]) & (low[order[1:]] == low[order[:-1]]) &
            (high[order[1:]] == high[order[:-1]]))
    hidden = numpy.zeros(len(corners), dtype=bool)
    hidden[order[1:][same]] = hidden[order[:-1][same]] = True
    return hidden if hidden.any() else None


def _fans(numpy, data, hidden):
    """(data, hidden, origin) with every face of more corners cut into triangles from its first corner, the cuts
    hidden; origin, the face of data each triangle comes from."""
    starts, totals = numpy.asarray(data.loop_starts, dtype=numpy.int64), data.loop_totals
    face = numpy.repeat(numpy.arange(len(totals)), totals - 2)
    step = numpy.arange(len(face)) - numpy.repeat(numpy.cumsum(totals - 2) - (totals - 2), totals - 2)
    pick = starts[face, None] + numpy.stack((numpy.zeros_like(step), step + 1, step + 2), axis=1)
    cut = numpy.stack((step > 0, numpy.zeros(len(step), dtype=bool), step + 3 < totals[face]), axis=1)
    pick = pick.reshape(-1)
    maps = {ch: m._replace(indices=m.indices[pick]) for ch, m in data.maps.items()}
    return geometry.MeshData(data.positions, data.loop_vertices[pick],
                             numpy.arange(0, len(pick), 3, dtype=numpy.int32), data.smoothing_groups[face],
                             data.material_ids[face], maps), hidden[pick] | cut.reshape(-1), face


def _pairs(numpy, tri, whole, nv):
    """(partner, loose): per half-edge (loop 3 f + k: from corner k of face f to the next) the one it is paired with, -1
    for none; the faces that come loose."""
    a = tri.reshape(-1)
    b = tri[:, (1, 2, 0)].reshape(-1)
    live = numpy.repeat(whole, 3)
    key = a * max(nv, 1) + b
    half = numpy.flatnonzero(live)
    order = half[numpy.argsort(key[half], kind="stable")]
    same = key[order[1:]] == key[order[:-1]]
    loose = []
    if same.any():
        shared = numpy.zeros(len(a), dtype=bool)  # the half-edges another face runs too
        shared[order[1:][same]] = shared[order[:-1][same]] = True
        taken = set()
        for f in numpy.flatnonzero(shared.reshape(-1, 3).any(axis=1)).tolist():
            sides = key[3 * f:3 * f + 3].tolist()
            if taken.isdisjoint(sides):
                taken.update(sides)
            else:
                loose.append(f)
        live.reshape(-1, 3)[loose] = False
        order = order[live[order]]
    partner = numpy.full(len(a), -1, dtype=numpy.int64)
    if len(order):
        back = b[order] * max(nv, 1) + a[order]
        at = numpy.minimum(numpy.searchsorted(key[order], back), len(order) - 1)
        found = key[order][at] == back
        partner[order[found]] = order[at[found]]
    return partner, loose


def _split(numpy, tri, whole, partner, before, nv):
    """(vertices, sources): the vertex of each loop with one vertex per fan of faces that hang together through paired
    edges, the fan of a vertex's first loop keeping it; sources, the vertex each new one copies, None for none."""
    loops = tri.reshape(-1)
    half = numpy.arange(len(loops))
    turn = partner[before]  # the next loop around the same vertex: before, the half-edge that arrives at each
    ends = turn < 0
    turn = numpy.where(ends, half, turn)
    low = numpy.minimum(half, turn)
    most = int(numpy.bincount(loops[numpy.repeat(whole, 3)], minlength=1).max(initial=0))
    for _ in range(most.bit_length()):
        low = numpy.minimum(low, low[turn])
        turn = turn[turn]
    fan = numpy.where(ends[turn], turn, low)  # an open fan: its last loop; a closed one: its lowest
    live = half[numpy.repeat(whole, 3)]
    fans, at, back = numpy.unique(fan[live], return_index=True, return_inverse=True)
    if not len(fans):
        return loops, None
    owner, first = loops[fans], live[at]
    order = numpy.lexsort((first, owner))
    extra = order[1:][owner[order[1:]] == owner[order[:-1]]]
    if not len(extra):
        return loops, None
    extra = extra[numpy.argsort(first[extra])]
    number = owner.copy()
    number[extra] = nv + numpy.arange(len(extra))
    vertices = loops.copy()
    vertices[live] = number[back.reshape(-1)]
    return vertices, owner[extra]


_Faces = collections.namedtuple("_Faces", "face total loops groups")  # per polygon the triangle whose place and ID it
#                                        has, its corners and groups; loops: the loop each corner's values come from


class _Mesh:
    """The triangles while they are joined: the loops' split vertices, the faces' vectors (twice the area) and per map
    channel the values its loops get in place of their own."""

    def __init__(self, numpy, data, tri, vertices, partner):
        self.numpy, self.data, self.tri = numpy, data, tri
        self.vertices, self.partner = vertices, partner
        self.positions = numpy.asarray(data.positions, dtype=numpy.float64)
        p = self.positions[tri]
        with numpy.errstate(all="ignore"):
            self.vectors = numpy.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        self.sizes = numpy.sqrt((self.vectors ** 2).sum(axis=1))
        self.moved = {ch: ([], []) for ch in data.maps}  # (loops, values) in arrays

    def bent(self, first):
        """How many of the half-edges first lie between two triangles more than BENT apart."""
        numpy = self.numpy
        a, b = self.vectors[first // 3], self.vectors[self.partner[first] // 3]
        with numpy.errstate(all="ignore"):
            across = numpy.sqrt((numpy.cross(a, b) ** 2).sum(axis=1))
            return int((numpy.arctan2(across, (a * b).sum(axis=1)) > BENT).sum())

    def larger(self, one, other):
        """Whether size one is the larger, or as large (its face came first)."""
        return one >= other * (1.0 - AREA_TOLERANCE)


def _extended(numpy, points, values, at):
    """The affine map that takes the corners points (N, 3, 3) to values (N, 3, 3), at the points at (N, 3); where the
    corners lie on one line, along it."""
    d = points[:, 1:] - points[:, :1]
    gram = d @ d.transpose(0, 2, 1)
    with numpy.errstate(all="ignore"):
        weights = numpy.linalg.pinv(gram, rcond=1e-10, hermitian=True) @ (d @ (at - points[:, 0])[:, :, None])
        return values[:, 0] + (weights * (values[:, 1:] - values[:, :1])).sum(axis=1)


def _apart(numpy, a, b):
    """Per row whether the map vertices a and b are two (a seam); never for values that are no numbers."""
    with numpy.errstate(all="ignore"):
        return (numpy.abs(a - b) > MAP_TOLERANCE).any(axis=-1)


def _quads(mesh, first):
    """The _Faces of the pairs of triangles joined on the half-edges first."""
    numpy = mesh.numpy
    second = mesh.partner[first]
    ahead = mesh.larger(mesh.sizes[first // 3], mesh.sizes[second // 3])
    s, o = numpy.where(ahead, first, second), numpy.where(ahead, second, first)
    keeps, gives = s // 3, o // 3
    after = numpy.array([1, 2, 0])
    s1, s2 = 3 * keeps + after[s % 3], 3 * keeps + after[after[s % 3]]
    o1, o2 = 3 * gives + after[o % 3], 3 * gives + after[after[o % 3]]
    # from the keeping triangle's own first corner on, the other's third corner between the edge's ends
    k = s % 3
    loops = numpy.empty((len(first), 4), dtype=numpy.int64)
    base = 3 * keeps
    rows = numpy.arange(len(first))
    for c in range(3):
        loops[rows, c + (c > k)] = base + c
    loops[rows, k + 1] = o2
    for ch, m in mesh.data.maps.items():
        def value(loop, uvw=m.uvw, indices=m.indices):
            return numpy.asarray(uvw[indices[loop]], dtype=numpy.float64)
        seam = _apart(numpy, value(s), value(o1)) | _apart(numpy, value(s1), value(o))
        if seam.any():
            corners = numpy.stack((s[seam], s1[seam], s2[seam]), axis=1)
            mesh.moved[ch][0].append(o2[seam])
            mesh.moved[ch][1].append(_extended(numpy, mesh.positions[mesh.tri.reshape(-1)[corners]], value(corners),
                                               mesh.positions[mesh.tri.reshape(-1)[o2[seam]]]))
    groups = mesh.data.smoothing_groups
    return _Faces(keeps, numpy.full(len(first), 4), loops.reshape(-1), groups[keeps] | groups[gives])


class _Loop:
    """The triangles of the larger polygons as rings of half-edges, joined one hidden edge at a time: corner, the loop
    each half-edge's first corner takes its values from; root, the triangle each was joined into. check() is called
    by the work done."""

    def __init__(self, mesh, faces, check):
        numpy = mesh.numpy
        self.check, self.due, self.walked, self.seams = check, 0, 0, 0
        self.mesh, self.numpy = mesh, numpy
        self.next, self.before, self.corner = {}, {}, {}
        for f in faces:
            h = 3 * f
            self.next.update(((h, h + 1), (h + 1, h + 2), (h + 2, h)))
            self.before.update(((h, h + 2), (h + 1, h), (h + 2, h + 1)))
            self.corner.update(((h, h), (h + 1, h + 1), (h + 2, h + 2)))
        self.root = {f: f for f in faces}
        self.total = dict.fromkeys(faces, 3)
        self.entry = {f: 3 * f for f in faces}  # a half-edge of the ring
        self.vector = {f: v for f, v in zip(faces, mesh.vectors[faces].tolist())}
        self.groups = dict(zip(faces, mesh.data.smoothing_groups[faces].tolist()))
        self.values = {ch: {} for ch in mesh.data.maps}  # loop -> the value given to it
        self.where = mesh.tri.reshape(-1)

    def work(self, amount):
        self.due += amount
        if self.due >= CHECK_STEP:
            self.due = 0
            self.check()

    def find(self, f):
        while self.root[f] != f:
            self.root[f] = self.root[self.root[f]]
            f = self.root[f]
        return f

    def ring(self, f):
        """The half-edges of polygon f, from its entry."""
        h = start = self.entry[f]
        while True:
            yield h
            h = self.next[h]
            if h == start:
                return

    def _link(self, a, b):
        self.next[a], self.before[b] = b, a

    def _back_to_back(self, a, b, h, g):
        """Whether polygons a and b are triangles that run the same edges, each the other way (h of a and g of b: one
        of them)."""
        partner, ahead, back = self.mesh.partner, self.next, self.before
        return (self.total[a] == self.total[b] == 3 and partner[ahead[h]] == back[g] and
                partner[back[h]] == ahead[g])

    def edge(self, h):
        """Join the faces on both sides of hidden edge h (its first half-edge)."""
        self.work(EDGE_WORK)
        g = int(self.mesh.partner[h])
        a, b = self.find(h // 3), self.find(g // 3)
        if a == b:
            self.spike(a, h, g)
            return
        if self._back_to_back(a, b, h, g):
            return
        size = [sum(x * x for x in self.vector[f]) ** 0.5 for f in (a, b)]
        if self.mesh.larger(*size):
            keeps, gives, s, o = a, b, h, g
        else:
            keeps, gives, s, o = b, a, g, h
        s1, o1, s0, o0 = self.next[s], self.next[o], self.before[s], self.before[o]
        self._map(keeps, gives, s, s1, o, o1)
        self.corner[o1] = self.corner[s]
        self._link(s0, o1)
        self._link(o0, s1)
        self.root[gives] = keeps
        self.total[keeps] += self.total.pop(gives) - 2
        self.vector[keeps] = [x + y for x, y in zip(self.vector[keeps], self.vector.pop(gives))]
        self.groups[keeps] |= self.groups.pop(gives)
        del self.entry[gives]
        if self.entry[keeps] == s:  # the corner lives on in o1
            self.entry[keeps] = o1

    def spike(self, f, h, g):
        """Whether the edge of h and g, both polygon f's, ended in it; it is out then."""
        if self.total[f] <= 2:
            return False
        if self.next[h] != g:
            h, g = g, h
            if self.next[h] != g:
                return False
        before, after = self.before[h], self.next[g]
        self.corner[after] = self.corner[h]
        self._link(before, after)
        self.total[f] -= 2
        if self.entry[f] in (h, g):
            self.entry[f] = after
        return True

    def value(self, ch, loop):
        given = self.values[ch].get(loop)
        if given is not None:
            return given
        m = self.mesh.data.maps[ch]
        return self.numpy.asarray(m.uvw[m.indices[loop]], dtype=self.numpy.float64)

    def _map(self, keeps, gives, s, s1, o, o1):
        """The map values of the corners of gives that come over edge s -> s1 of keeps (o -> o1 on their side)."""
        numpy, corner = self.numpy, self.corner
        new = ring = None
        for ch, given in self.values.items():
            ends = [self.value(ch, corner[h]) for h in (s, s1, o1, o)]
            if not _apart(numpy, numpy.array(ends[:2]), numpy.array(ends[2:])).any():
                continue
            if new is None:
                corners = self.total[keeps] + self.total[gives] * (32 + self.total[keeps] // 64)
                if self.walked + corners > MAP_WORK:
                    self.seams += 1
                    return
                self.walked += corners
                self.work(SEAM_WORK + corners)
                new = []
                h = self.next[o1]
                while h != o:
                    new.append(corner[h])
                    h = self.next[h]
                ring = [corner[h] for h in self.ring(keeps) if h not in (s, s1)]
                p = self.mesh.positions
                at = p[self.where[new]]
                old = p[self.where[ring]]
                near = [ring[int(numpy.argmin(((old - x) ** 2).sum(axis=1)))] for x in at]
                a, b = p[self.where[corner[s]]], p[self.where[corner[s1]]]
                points = numpy.array([(a, b, p[self.where[x]]) for x in near])
            values = numpy.array([(ends[0], ends[1], self.value(ch, x)) for x in near])
            given.update(zip(new, _extended(numpy, points, values, at)))

    def trim(self, f):
        """Take out the spikes left in polygon f, the visible ones too."""
        partner = self.mesh.partner
        h, left = self.entry[f], self.total[f]
        while left > 0 and self.total[f] > 2:
            g = self.next[h]
            if partner[h] == g:
                back = self.before[h]
                self.spike(f, h, g)
                h, left = back if back != g else self.entry[f], self.total[f]
            else:
                h, left = g, left - 1


def _polygons(mesh, edges, check, origin=None):
    """(the _Faces of the polygons joined on the half-edges edges, one side of each in the edges' order; how many of
    them stay the faces they are made of (origin: the face each triangle was cut from, _fans; None: the triangles
    themselves); _Loop.seams)."""
    numpy = mesh.numpy
    cuts = None if origin is None else numpy.bincount(origin)
    faces = numpy.unique(numpy.concatenate((edges, mesh.partner[edges])) // 3).tolist()
    loop = _Loop(mesh, faces, check)
    for h in edges.tolist():
        loop.edge(h)
    check()
    members = collections.defaultdict(list)
    for f in faces:
        members[loop.find(f)].append(f)
    vertices = mesh.vertices
    face, total, loops, groups, kept = [], [], [], [], 0
    for f in sorted(members):
        loop.trim(f)
        corners = [loop.corner[h] for h in loop.ring(f)]
        if len(corners) < 3 or len(set(vertices[corners].tolist())) < len(corners):
            kept += 1
            for piece in _pieces(members[f], origin, cuts):
                face.append(piece[0])
                total.append(len(piece) + 2)
                loops.extend([3 * piece[0], 3 * piece[0] + 1] + [3 * t + 2 for t in piece])
                groups.append(int(mesh.data.smoothing_groups[piece[0]]))
                for given in loop.values.values():
                    for t in piece:
                        for h in range(3 * t, 3 * t + 3):
                            given.pop(h, None)
            continue
        face.append(f)
        total.append(len(corners))
        loops.extend(corners)
        groups.append(loop.groups[f])
    for ch, given in loop.values.items():
        if given:
            mesh.moved[ch][0].append(numpy.fromiter(given, dtype=numpy.int64, count=len(given)))
            mesh.moved[ch][1].append(numpy.array(list(given.values())))
    return _Faces(numpy.array(face, dtype=numpy.int64), numpy.array(total, dtype=numpy.int64),
                  numpy.array(loops, dtype=numpy.int64), numpy.array(groups, dtype=numpy.uint32)), kept, loop.seams


def _pieces(members, origin, cuts):
    """The triangles members (ascending) as the faces they were cut from (_fans), each a list of its triangles in
    order; a face some of whose triangles are not among them gives them one by one."""
    if origin is None:
        return [[t] for t in members]
    by_face = collections.defaultdict(list)
    for t in members:
        by_face[int(origin[t])].append(t)
    out = []
    for f, ts in by_face.items():
        out.extend([ts] if len(ts) == cuts[f] else [[t] for t in ts])
    return out


def _built(mesh, parts, sources):
    """The MeshData of the _Faces parts, in the order of their triangles; a vertex the triangles used and no polygon
    does is left out."""
    numpy, data = mesh.numpy, mesh.data
    face, total, loops, groups = (numpy.concatenate(x) for x in zip(*parts))
    order = numpy.argsort(face, kind="stable")
    starts = numpy.cumsum(total) - total
    face, total, groups = face[order], total[order], groups[order]
    new = numpy.cumsum(total) - total
    loops = loops[numpy.repeat(starts[order] - new, total) + numpy.arange(len(loops))]
    positions = data.positions if sources is None else numpy.concatenate((data.positions, data.positions[sources]))
    used, gone = mesh.vertices[loops], numpy.zeros(len(positions), dtype=bool)
    gone[mesh.vertices] = True
    gone[used] = False
    maps = {}
    for ch, m in data.maps.items():
        uvw, indices = m.uvw, m.indices
        if mesh.moved[ch][0]:
            at = numpy.concatenate(mesh.moved[ch][0])
            uvw = numpy.concatenate((uvw, numpy.concatenate(mesh.moved[ch][1]).astype(uvw.dtype)))
            indices = indices.copy()
            indices[at] = numpy.arange(len(m.uvw), len(uvw))
        maps[ch] = m._replace(uvw=uvw, indices=indices[loops])
    return geometry.MeshData(positions[~gone], (numpy.cumsum(~gone) - 1)[used].astype(numpy.int32),
                             new.astype(numpy.int32), groups.astype(data.smoothing_groups.dtype),
                             data.material_ids[face], maps)
