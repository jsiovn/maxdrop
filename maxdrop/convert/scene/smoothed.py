# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The mesh below a converted smoother: 3ds Max subdivides polygons, joined from its triangles (convert.polygons)."""
from .. import modifiers as rules, polygons
from .descriptions import BISECT_DISTANCE, PLANE_TOLERANCE
from .meshes import _positions
from .rims import _reflection, _unit

KEPT = ("modifiers: %d polygons below a smoother meet a vertex twice (around a hole, or with hidden edges all around): "
        "Blender holds no such face, the faces they are made of are smoothed instead")
LOOSE = ("modifiers: below a smoother %d triangles lie on an edge of more than two faces and %d corners hang on a single "
         "point: 3ds Max takes the mesh apart there before it smooths, MaxDrop does not where a Shell or Symmetry lies "
         "between")
SEAMS = ("modifiers: polygons of very many corners below a smoother: their map coordinates do not go on over the map "
         "seam at %d hidden edges")
CUT = ("modifiers: Symmetry slices through %d hidden edges below a smoother: 3ds Max keeps a point at each cut, the "
       "smoothed shape differs there")
BENT = ("modifiers: Shell below a smoother on faces bent along %d hidden edges: 3ds Max moves it along the triangles' "
        "normals, MaxDrop along the joined faces'")


def _below(converted):
    """The converted modifiers (ModifierDescriptions) below the lowest smoother, bottom first; None without one."""
    for k, m in enumerate(converted):
        if m.kind == rules.SUBSURF:
            return tuple(converted[:k])
    return None


def _slices(below):
    """The Mirrors of below that slice."""
    return tuple(m for m in below if m.kind == rules.MIRROR and any(dict(m.settings)["use_bisect_axis"]))


def _polygons_part(hidden, below):
    """What the join adds to a mesh key: ("polygons", the kinds of modifiers between the mesh and the smoother, the
    settings and matrices of the Mirrors between that slice: what the join and its issues depend on); None where
    nothing is joined: no smoother, or no edge visibility (the faces are the polygons)."""
    if hidden is None or below is None:
        return None
    return "polygons", tuple(sorted({m.kind for m in below})), tuple((m.settings, m.mirror) for m in _slices(below))


def _smoothed(data, hidden, below, offset, meters, check=None):
    """(reader MeshData, issues): the triangles data joined across their hidden edges (a bool per loop) as 3ds Max joins
    them for the smoother above the converted modifiers below (_below)."""
    positions = _positions(data, offset, meters)  # refuses a mesh without a place before anything is computed on it
    joined = polygons.join(data, hidden, check, split=not below)
    issues = []
    if joined.kept:
        issues.append(KEPT % joined.kept)
    if joined.seams:
        issues.append(SEAMS % joined.seams)
    if below and (joined.loose or joined.fans):
        issues.append(LOOSE % (joined.loose, joined.fans))
    if joined.bent and any(m.kind == rules.SOLIDIFY for m in below):
        issues.append(BENT % joined.bent)
    slices = _slices(below)
    if slices and len(joined.edges):
        cut = _cut(positions, joined.edges, slices, _unit(offset, meters))
        if cut:
            issues.append(CUT % cut)
    return joined.data, issues


def _cut(positions, edges, mirrors, unit):
    """How many of the edges (vertex pairs) the planes of the Mirrors mirrors run through, each on the mesh itself
    (positions in meters, unit: _unit)."""
    import numpy
    tolerance = 2.0 * min(PLANE_TOLERANCE * unit, BISECT_DISTANCE)  # |p - R p|, twice the distance to the plane
    cut = numpy.zeros(len(edges), dtype=bool)
    for m in mirrors:
        r = _reflection(m)
        d = positions - (positions @ r[:3, :3].T + r[:3, 3])  # every one along the plane's normal
        length = numpy.sqrt(numpy.einsum("ij,ij->i", d, d))
        side = numpy.where(length > tolerance, numpy.sign(d @ d[length.argmax()]), 0.0)
        cut |= side[edges[:, 0]] * side[edges[:, 1]] < 0
    return int(cut.sum())
