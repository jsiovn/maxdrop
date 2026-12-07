# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Part 2's fixtures whose stack MaxDrop evaluates whole, against 3ds Max's evaluated mesh in their sidecars
(tests/fixtures/<name>.eval.jsonl: per node, object space): no Blender. stack_bases' Smooths and edits (their faces
and refusals in test_stackeval_bases.py), stack_epoly's moves and
hides, stack_select's FFDs, Smooths, UVW Maps, Edit Meshes and Edit Polys, stack_contexts' shared Edit Meshes, Edit
Polys and Edit Splines (each node under its own turned and moved context): the vertices in 3ds Max's order, the
knots with their vectors, but where the provisional rules (docs/FORMAT.md) leave 3ds Max's result.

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

FIXTURES = ("stack_bases", "stack_epoly", "stack_select", "stack_contexts")
TOLERANCE = 1e-4  # file units: the sidecar's single-precision positions
# MaxDrop's Box has another vertex order than 3ds Max's (docs/FORMAT.md, stack_bases): a Smooth needs none, so the
# same points, sorted
OTHER_ORDER = {"FixtureBaseSmoothBox"}
# stack_select: an FFD above a vertex selection deforms every vertex inside the lattice, where 3ds Max moves the
# selected ones (provisional P2, maxdrop-8gz.6.3): 3.0 off, the "everything" column of docs/FORMAT.md
SELECTION_IGNORED = {"FixtureSelPolyVertFFDSub": 3.0, "FixtureSelMeshVertFFDSub": 3.0,
                     "FixtureSelEMeshVertFFDSub": 3.0, "FixtureSelEPolyVertFFDSub": 3.0}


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
                self.assertAlmostEqual(off, SELECTION_IGNORED.get(node.name, 0.0), delta=TOLERANCE, msg=node.name)
                compared.append(node.name)
                if name == "stack_contexts":
                    shared.add(node.mesh)
        # one shared modifier, two contexts: a mesh of each node's own
        self.assertEqual(len(shared), 8)
        # stack_bases' three Smooths, three Edit Meshes and two Edit Polys, stack_epoly's two moves, a rotation, a
        # scale and two hides, stack_select's 20, stack_contexts' four Edit Meshes and four Edit Polys (two under a
        # UVW Map)
        self.assertEqual(len(compared), 8 + 6 + 20 + 8)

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
