# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Part 2's fixtures whose stack MaxDrop evaluates whole, against 3ds Max's evaluated mesh in their sidecars
(tests/fixtures/<name>.eval.jsonl: per node, object space): no Blender. stack_bases' Smooths and edits (their faces
and refusals in test_stackeval_bases.py), stack_epoly's Edit Polys, stack_select's FFDs, Smooths, UVW Maps, Edit
Meshes and Edit Polys, stack_soft's FFDs above a hard selection, stack_epoly_b's Edit Polys, stack_contexts' shared
Edit Meshes, Edit Polys and Edit Splines (each node under its own turned and moved context): the vertices in 3ds Max's
order, the knots with their vectors; stack_select's Smooths also their hard edges (3ds Max's acts on the selected faces
of a Sub node alone).

    python -I -m unittest discover tests
"""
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
from maxdrop_unit_tests.convert_scene_support import conv, numpy, ROOT  # noqa: E402 (after the loader)
from maxdrop_unit_tests.stackeval_support import hard_from_triangles  # noqa: E402

FIXTURES = ("stack_bases", "stack_epoly", "stack_select", "stack_contexts", "stack_soft", "stack_epoly_b")
TOLERANCE = 1e-4  # file units: the sidecar's single-precision positions
# MaxDrop's Box has another vertex order than 3ds Max's (docs/FORMAT.md, stack_bases): a Smooth needs none, so the
# same points, sorted
OTHER_ORDER = {"FixtureBaseSmoothBox"}


@unittest.skipIf(numpy is None, "numpy missing")
class Sidecars(unittest.TestCase):

    def test_evaluated_vertices_equal_3ds_max(self):
        compared, shared = [], set()
        for name in FIXTURES:
            path = os.path.join(ROOT, "tests", "fixtures", name + ".max")
            with open(path[:-4] + ".eval.jsonl", encoding="ascii") as f:
                records = {r["name"]: r for r in map(json.loads, f) if r}
            desc = conv.read(path)
            for node in desc.nodes:
                if node.kind != conv.MESH or node.modifiers or not node.applied:
                    continue
                ours = numpy.asarray(desc.meshes[node.mesh].positions, dtype=numpy.float64) / desc.meters
                theirs = numpy.asarray(records[node.name]["eval"]["verts"], dtype=numpy.float64)
                self.assertEqual(ours.shape, theirs.shape, node.name)
                if node.name in OTHER_ORDER:
                    ours, theirs = (numpy.asarray(sorted(map(tuple, a.round(3)))) for a in (ours, theirs))
                off = float(numpy.abs(ours - theirs).max())
                self.assertLessEqual(off, TOLERANCE, node.name)
                compared.append(node.name)
                if name == "stack_contexts":
                    shared.add(node.mesh)
        # one shared modifier, two contexts: a mesh of each node's own
        self.assertEqual(len(shared), 8)
        # stack_bases' three Smooths, five Edit Meshes and two Edit Polys, stack_epoly's 17 Edit Polys, stack_select's
        # 20, stack_contexts' four Edit Meshes and four Edit Polys (two under a UVW Map), stack_soft's four FFDs above a
        # hard selection (above a soft one refused: test_stackeval_selection), stack_epoly_b's five Edit Polys
        self.assertEqual(len(compared), 10 + 17 + 20 + 8 + 4 + 5)

    def test_smooth_over_a_face_selection_gives_3ds_max_hard_edges(self):
        """stack_select's Smooths: on a Sub node the selected faces alone (14 hard edges: between the selection's two
        sides and around it), on an Obj node every face (24), as 3ds Max's evaluated groups give them."""
        path = os.path.join(ROOT, "tests", "fixtures", "stack_select.max")
        with open(path[:-4] + ".eval.jsonl", encoding="ascii") as f:
            records = {r["name"]: r for r in map(json.loads, f) if r}
        desc = conv.read(path)
        got = {}
        for node in desc.nodes:
            if "Smooth" not in node.name:
                continue
            self.assertEqual((node.applied, node.modifiers), (("Smooth",), ()), node.name)
            md = desc.meshes[node.mesh]
            ours = numpy.asarray(md.positions, dtype=numpy.float64) / desc.meters
            theirs = numpy.asarray(records[node.name]["eval"]["verts"], dtype=numpy.float64)

            def at(points, pairs):
                return {frozenset(tuple(round(float(c), 3) for c in points[v]) for v in pair) for pair in pairs}

            sharp = at(ours, md.sharp_edges.tolist())
            self.assertEqual(sharp, at(theirs, hard_from_triangles(records[node.name]["eval"])), node.name)
            got[node.name] = len(sharp)
        self.assertEqual(got, {"FixtureSelPolyFaceSmoothSub": 14, "FixtureSelMeshFaceSmoothSub": 14,
                               "FixtureSelPolyFaceSmoothObj": 24, "FixtureSelMeshFaceSmoothObj": 24})

    def test_edited_knots_equal_3ds_max(self):
        """stack_contexts' Edit Splines: each node's knots, in and out vectors (object space) as 3ds Max evaluates
        them; under a UVW Map, which 3ds Max fills into a mesh where MaxDrop keeps the curve, its probed splines."""
        path = os.path.join(ROOT, "tests", "fixtures", "stack_contexts.max")
        with open(path[:-4] + ".eval.jsonl", encoding="ascii") as f:
            records = {r["name"]: r for r in map(json.loads, f) if r}
        desc = conv.read(path)
        compared = []
        for node in desc.nodes:
            if node.curve is None:
                continue
            self.assertEqual(node.applied, ("Edit Spline",), node.name)
            r = records[node.name]
            want = (r["eval"] if "splines" in r["eval"] else r["probed"])["splines"]
            cd = desc.curves[node.curve]
            self.assertEqual([(len(sp.points), sp.cyclic) for sp in cd.splines],
                             [(len(w["knots"]), w["closed"]) for w in want], node.name)
            for sp, w in zip(cd.splines, want):
                for key, ours in (("pos", sp.points), ("in", sp.left), ("out", sp.right)):
                    theirs = numpy.asarray([k[key] for k in w["knots"]], dtype=numpy.float64)
                    off = float(numpy.abs(numpy.asarray(ours, dtype=numpy.float64) / desc.meters - theirs).max())
                    self.assertLessEqual(off, TOLERANCE, "%s %s" % (node.name, key))
            compared.append(node.name)
        self.assertEqual(sorted(compared), ["FixtureCtxESplA", "FixtureCtxESplB", "FixtureCtxESplUVWA",
                                            "FixtureCtxESplUVWB"])


if __name__ == "__main__":
    unittest.main()
