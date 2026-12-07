# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""stack_bases (tools/fixtures/stack_bases.ms) against 3ds Max's evaluated meshes in its sidecar
(tests/fixtures/stack_bases.eval.jsonl, object space): no Blender. Each of its 16 nodes is either applied and gives
3ds Max's mesh (vertices within 1e-4 in 3ds Max's order; the faces as a surface: each of 3ds Max's triangles inside
one of MaxDrop's faces, as many as that face cuts into, with its material ID; the hard edges, by position), or not
applied with its line in the import report (docs/FORMAT.md "On other bases").

    python -I -m unittest discover tests
"""
import collections
import json
import os
import sys
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.stackeval_support import conv, hard_from_triangles, numpy  # noqa: E402 (after the loader)

BASES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures", "stack_bases.max")
TOLERANCE = 1e-4  # file units: the sidecar's single-precision positions
_PRIMITIVE_EM = "modifiers: Edit Mesh not applied: the mesh below is a primitive: 3ds Max's order of its vertices " \
                "and faces is not known"
_EXTRUSION_EM = "modifiers: Edit Mesh not applied: the mesh below is an extrusion: 3ds Max's triangles of its caps " \
                "are not known"
# the class applied, or the line of the refusal
EXPECTED = {
    # P1, settled: 3ds Max's regions on a triangle mesh are its triangles'; prevent indirect smoothing there is open
    "FixtureBaseSmoothMesh": "Smooth",
    "FixtureBaseSmoothMeshIndirect": "modifiers: Smooth not applied: prevent indirect smoothing on a triangle mesh "
                                     "is not evaluated",
    "FixtureBaseSmoothBox": "Smooth",  # a primitive's flat polygons
    "FixtureBaseSmoothCyl": "Smooth",
    # an Editable Poly cut along its stored diagonals
    "FixtureBaseEMeshPolyVerts": "Edit Mesh",
    "FixtureBaseEMeshPolyDelete": "Edit Mesh",
    "FixtureBaseEMeshPolyMatID": "Edit Mesh",
    "FixtureBaseEMeshBoxVerts": _PRIMITIVE_EM,
    "FixtureBaseEMeshBoxDelete": _PRIMITIVE_EM,
    "FixtureBaseEMeshBoxMatID": _PRIMITIVE_EM,
    "FixtureBaseEMeshExtrudeVerts": _EXTRUSION_EM,
    "FixtureBaseEMeshExtrudeDelete": _EXTRUSION_EM,
    "FixtureBaseEMeshExtrudeMatID": _EXTRUSION_EM,
    "FixtureBaseEPolyMesh": "Edit Poly",
    "FixtureBaseEPolyBox": "modifiers: Edit Poly not applied: the mesh below is a primitive: 3ds Max's order of its "
                           "vertices is not known",
    "FixtureBaseEPolyDead": "Edit Poly",  # the dead vertex's offset dropped
}
OTHER_ORDER = {"FixtureBaseSmoothBox"}  # MaxDrop's Box: 3ds Max's points in another order (a Smooth needs none)


def _edges_by_position(points, pairs):
    """The edges (vertex pairs) as sets of two points rounded to 1e-3 file units."""
    return {frozenset(tuple(round(float(c), 3) for c in points[v]) for v in pair) for pair in pairs}


@unittest.skipIf(numpy is None, "numpy missing")
class StackBases(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        with open(BASES[:-4] + ".eval.jsonl", encoding="ascii") as f:
            cls.side = {r["name"]: r for r in map(json.loads, f) if r}
        cls.desc = conv.read(BASES)

    def test_every_node_applied_or_named(self):
        nodes = {n.name: n for n in self.desc.nodes if n.name in EXPECTED}
        self.assertEqual(sorted(nodes), sorted(EXPECTED))
        self.assertEqual(sorted(self.side), sorted(EXPECTED))
        issues = collections.defaultdict(list)
        for i, text in self.desc.issues:
            issues[i].append(text)
        for name, want in EXPECTED.items():
            node = nodes[name]
            with self.subTest(name):
                if " not applied: " in want:
                    cls = want[len("modifiers: "):want.index(" not applied: ")]
                    self.assertNotIn(cls, node.applied)
                    self.assertIn(cls, node.modifiers)
                    self.assertIn(want, issues[node.index])
                    continue
                self.assertEqual((node.applied, node.modifiers), ((want,), ()))
                self.assertEqual([x for x in issues[node.index] if x.startswith("modifiers:")], [])
                self.assertEqual_3ds_max(self.desc.meshes[node.mesh], self.side[name]["eval"], name)

    def assertEqual_3ds_max(self, md, theirs, name):
        ours = numpy.asarray(md.positions, dtype=numpy.float64) / self.desc.meters
        verts = numpy.asarray(theirs["verts"], dtype=numpy.float64)
        self.assertEqual(ours.shape, verts.shape)
        sharp = _edges_by_position(ours, md.sharp_edges.tolist())
        self.assertEqual(sharp, _edges_by_position(verts, hard_from_triangles(theirs)))
        self.assertFalse(md.sharp_faces.any())
        if name in OTHER_ORDER:
            ours, verts = (numpy.asarray(sorted(map(tuple, a.round(3)))) for a in (ours, verts))
            self.assertLessEqual(float(numpy.abs(ours - verts).max()), 1e-3)
            return
        self.assertLessEqual(float(numpy.abs(ours - verts).max()), TOLERANCE)
        # each of 3ds Max's triangles inside one face of ours, as many as that face cuts into, with its material ID
        faces = [frozenset(md.loop_vertices[s:s + t].tolist()) for s, t in zip(md.loop_starts, md.loop_totals)]
        self.assertEqual(len(set(faces)), len(faces))
        cut = collections.Counter()
        for tri, mat in zip(theirs["faces"], theirs["mat"]):
            k = next((k for k, f in enumerate(faces) if set(tri) <= f), None)
            self.assertIsNotNone(k, tri)
            cut[k] += 1
            self.assertEqual(int(md.material_indices[k]) + 1, mat, tri)
        self.assertEqual([cut[k] for k in range(len(faces))], (md.loop_totals - 2).tolist())

if __name__ == "__main__":
    unittest.main()
