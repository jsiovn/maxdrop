# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""stack_bases (tools/fixtures/stack_bases.ms) against 3ds Max's evaluated meshes in its sidecar
(tests/fixtures/stack_bases.eval.jsonl, object space): no Blender. Each of its 16 nodes is either applied and gives
3ds Max's mesh (vertices within 1e-4 in 3ds Max's order; the faces as a surface: each of 3ds Max's triangles inside
one of MaxDrop's faces, as many as that face cuts into, with its material ID; the hard edges, by position), or not
applied with its line in the import report (docs/FORMAT.md "On other bases"). And the triangles 3ds Max makes of an
Editable Poly, in order, against every sidecar whose node has one below (the cut an Edit Mesh replays its edit on).

    python -I -m unittest discover tests
"""
import collections
import glob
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
from maxdrop_unit_tests.stackeval_support import (  # noqa: E402 (after the loader)
    cfb, classids, conv, edit_mesh, geometry, hard_from_triangles, numpy, reader_scene, stackeval,
)

BASES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures", "stack_bases.max")
TOLERANCE = 1e-4  # file units: the sidecar's single-precision positions
_PRIMITIVE_EM = "modifiers: Edit Mesh not applied: the mesh below is a primitive: 3ds Max's order of its vertices " \
                "and faces is not known"
_EXTRUSION_EM = "modifiers: Edit Mesh not applied: its moves on the extrusion below are not evaluated: 3ds Max's " \
                "triangles of its caps are not known"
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
    # an extrusion: its side quads cut so, its caps whole (a move takes them out of their plane)
    "FixtureBaseEMeshExtrudeVerts": _EXTRUSION_EM,
    "FixtureBaseEMeshExtrudeDelete": "Edit Mesh",
    "FixtureBaseEMeshExtrudeMatID": "Edit Mesh",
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
                self.assertEqual((node.applied[-1:], node.modifiers), ((want,), ()))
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

# per sidecar: its nodes whose Editable Poly (all live, its diagonals stored) 3ds Max cut as the rule says, compared in
# order with the first of probed, below, eval, mesh (docs/FORMAT.md "On other bases"; a node whose mesh there has
# another triangle count, its topology edited above, is not compared). The FFDs', Noises', XForms' and Edit Polys'
# probed meshes are cut so after their vertices moved: the diagonals stay
CUT_NODES = {"stack_bases": 3, "stack_contexts": 4, "stack_deform": 12, "stack_edits": 3, "stack_epoly": 17,
             "stack_ffd": 10, "stack_ffd_b": 5, "stack_ffd_c": 4,
             "stack_material": 10,  # its Editable Poly boxes (the Material leaves the geometry, so eval cuts as the base)
             "stack_noise": 8, "stack_rest": 7, "stack_rest_b": 8, "stack_select": 10, "stack_smoothed": 1,
             "stack_soft": 4,
             "stack_xform": 12, "stack_epoly_b": 4}
_KEYS = ("probed", "below", "eval", "mesh")


@unittest.skipIf(numpy is None, "numpy missing")
class Triangulation(unittest.TestCase):

    def test_every_editable_poly_cut_as_3ds_max_cuts_it(self):
        compared, diagonals = collections.Counter(), set()
        for side in sorted(glob.glob(os.path.join(os.path.dirname(BASES), "*.eval.jsonl"))):
            with open(side, encoding="ascii") as f:
                records = {r["name"]: r for r in map(json.loads, f) if r}
            name = os.path.basename(side)[:-len(".eval.jsonl")]
            with cfb.CompoundFile(side[:-len(".eval.jsonl")] + ".max") as cf:
                sc = reader_scene.Scene.from_file(cf)
                for i in sc.walk():
                    node = sc.node(i)
                    if node.name not in records or node.object is None:
                        continue
                    base = sc.object_stack(node.object).base
                    if base is None or not sc.is_a(base, classids.SC_GEOMOBJECT, classids.EDITABLE_POLY):
                        continue
                    c = stackeval.of_base(geometry.read_mesh(sc, base), stackeval.EDITABLE_POLY)
                    if c.order != stackeval.POLYGONS or c.diagonals is None:
                        continue
                    try:
                        tris = edit_mesh._triangles(numpy, c.data, c.diagonals)
                    except stackeval.Refused:
                        continue
                    ours = tris.loop_vertices.reshape(-1, 3).tolist()
                    theirs = next((records[node.name][k]["faces"] for k in _KEYS
                                   if "faces" in records[node.name].get(k, {})), None)
                    if theirs is None or len(theirs) != len(ours):
                        continue
                    self.assertEqual(ours, theirs, "%s %s" % (name, node.name))
                    compared[name] += 1
                    diagonals.update(map(tuple, c.diagonals.reshape(-1, 2).tolist()))
        self.assertEqual(dict(compared), CUT_NODES)
        self.assertEqual(diagonals, {(0, 2), (1, 3), (2, 0)})


if __name__ == "__main__":
    unittest.main()
