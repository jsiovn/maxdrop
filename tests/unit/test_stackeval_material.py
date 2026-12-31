# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/stackeval/material.py, the Material modifier: no Blender. The ID rule and its refusals on
synthetic modifiers, the object-level and selection behaviour on synthetic carriers, the context-free key; then every
fully evaluated node of stack_material against 3ds Max's own evaluated per-face material IDs
(tests/fixtures/stack_material.eval.jsonl: per triangle, 1-based), the animated one refused, the instanced pair sharing
one mesh.

    python -I -m unittest discover tests
"""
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
    conv, FakeLegacyBlock, material, material_modifier, mesh, numpy, reader_modifiers, ROOT, sidecar, stackeval,
    stackeval_base,
)

MATERIAL = os.path.join(ROOT, "tests", "fixtures", "stack_material.max")
SIDECAR = MATERIAL[:-4] + ".eval.jsonl"

# the nodes whose whole stack MaxDrop evaluates, so its per-face IDs equal 3ds Max's (the Off node's Material is
# disabled: its mesh is the base, which 3ds Max's disabled modifier also leaves alone)
FULLY_EVALUATED = ("FixtureMatPoly", "FixtureMatMesh", "FixtureMatPrim", "FixtureMatExtrude", "FixtureMatSel",
                   "FixtureMatTwo", "FixtureMatUVWAbove", "FixtureMatUVWBelow", "FixtureMatOff", "FixtureMatBig",
                   "FixtureMatInstA", "FixtureMatInstB")


def _carrier(kind=stackeval.EDITABLE_POLY, materials=(3, 1, 4, 1), selection=None):
    """A Carrier of a four-face mesh with the given base material IDs, at object level by default."""
    md = mesh([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [2, 0, 0], [2, 1, 0]],
              [[0, 1, 2, 3], [1, 4, 5, 2], [0, 1, 4], [3, 2, 5]])
    md.material_ids = numpy.asarray(materials, dtype=numpy.uint16)
    return stackeval.Carrier(md, None, True, kind, selection=selection)


@unittest.skipIf(numpy is None, "numpy missing")
class IdRule(unittest.TestCase):

    def test_stored_minus_one_clamped_to_uint16(self):
        for stored, want in ((1, 0), (2, 1), (12, 11), (300, 299), (0, 0), (65536, 65535), (70000, 65535), (-5, 0)):
            self.assertEqual(material.read_id(material_modifier(mat_id=stored)), want, stored)

    def test_refusals(self):
        with self.assertRaises(stackeval.Refused):  # no old block in slot 0
            material.read_id(material_modifier(legacy={}))
        with self.assertRaises(stackeval.Refused):  # parameter 0 not stored
            material.read_id(material_modifier(legacy={0: FakeLegacyBlock({})}))
        with self.assertRaises(stackeval.Refused):  # animated: a controller on parameter 0
            material.read_id(material_modifier(legacy={0: FakeLegacyBlock({}, {0: 0})}))
        with self.assertRaises(stackeval.Refused):  # not a whole number
            material.read_id(material_modifier(legacy={0: FakeLegacyBlock({0: 1.5})}))
        with self.assertRaises(stackeval.Refused):  # a bool is not a material ID
            material.read_id(material_modifier(legacy={0: FakeLegacyBlock({0: True})}))


@unittest.skipIf(numpy is None, "numpy missing")
class Evaluate(unittest.TestCase):

    def test_object_level_sets_every_face(self):
        carrier = _carrier(materials=(3, 1, 4, 1))
        before = numpy.array(carrier.data.material_ids)
        out, notes = material.evaluate(None, material_modifier(mat_id=2), carrier)
        self.assertEqual(notes, ())
        self.assertEqual(out.data.material_ids.tolist(), [1, 1, 1, 1])  # id 2 -> zero-based 1 on every face
        self.assertEqual(out.data.material_ids.dtype, numpy.uint16)
        self.assertTrue(numpy.array_equal(carrier.data.material_ids, before))  # the source array is not touched
        # everything but the IDs is carried through unchanged
        self.assertIs(out.data.loop_vertices, carrier.data.loop_vertices)
        self.assertIs(out.data.loop_starts, carrier.data.loop_starts)
        self.assertIs(out.data.smoothing_groups, carrier.data.smoothing_groups)
        self.assertEqual((out.order, out.kind, out.groups_native), (carrier.order, carrier.kind, carrier.groups_native))

    def test_every_applied_kind(self):
        for kind in material.APPLIED:
            out, _ = material.evaluate(None, material_modifier(mat_id=1), _carrier(kind=kind))
            self.assertEqual(out.data.material_ids.tolist(), [0, 0, 0, 0], kind)

    def test_kind_none_refused(self):
        with self.assertRaises(stackeval.Refused):
            material.evaluate(None, material_modifier(mat_id=1), _carrier(kind=None))

    def test_face_selection_sets_only_selected(self):
        mask = numpy.array([True, False, True, False])
        carrier = _carrier(materials=(3, 1, 4, 1), selection=stackeval_base.Selected(stackeval.FACE, mask))
        # a context whose box fits the two selected faces so base.selected() returns the mask
        ctx = _fitting_context(carrier.data, mask)
        out, _ = material.evaluate(None, material_modifier(mat_id=2, context=ctx), carrier)
        self.assertEqual(out.data.material_ids.tolist(), [1, 1, 1, 1])  # faces 0 and 2 -> 1; faces 1,3 kept 1
        # with distinct kept IDs the mask is visible
        carrier = _carrier(materials=(3, 7, 4, 8), selection=stackeval_base.Selected(stackeval.FACE, mask))
        out, _ = material.evaluate(None, material_modifier(mat_id=2, context=_fitting_context(carrier.data, mask)),
                                   carrier)
        self.assertEqual(out.data.material_ids.tolist(), [1, 7, 1, 8])

    def test_selection_refusals(self):
        carrier = _carrier(selection=stackeval_base.Unknown("passed up through something"))
        with self.assertRaises(stackeval.Refused):
            material.evaluate(None, material_modifier(mat_id=1), carrier)
        mask = numpy.array([True, True, False, False, False, False])  # a vertex-level selection on a face modifier
        carrier = _carrier(selection=stackeval_base.Selected(stackeval.VERTEX, mask))
        with self.assertRaises(stackeval.Refused):
            material.evaluate(None, material_modifier(mat_id=1), carrier)


@unittest.skipIf(numpy is None, "numpy missing")
class Key(unittest.TestCase):

    def test_context_free_and_by_id(self):
        a = reader_modifiers.Context(((2.0, 0, 0, 0), (0, 1.0, 0, 0), (0, 0, 1.0, 0), (5.0, 6.0, 7.0, 1.0)), None)
        b = reader_modifiers.Context(((1.0, 0, 0, 0), (0, 1.0, 0, 0), (0, 0, 1.0, 0), (0, 0, 0, 1.0)), None)
        # same modifier (index, id), two contexts -> one key
        self.assertEqual(material.key(material_modifier(mat_id=2, index=9, context=a)),
                         material.key(material_modifier(mat_id=2, index=9, context=b)))
        # different id -> different key; a refused modifier still gives a stable key
        self.assertNotEqual(material.key(material_modifier(mat_id=2, index=9)),
                            material.key(material_modifier(mat_id=3, index=9)))
        self.assertEqual(material.key(material_modifier(index=9, legacy={})), (9, None))

    def test_registry_uses_the_key(self):
        # stackeval.key_part (what the scene walk puts in the mesh key) must route through material.key, so one
        # Material at two contexts gives one mesh: the registration carries key=material.key. The two contexts here
        # are synthetic -- a real instanced or referenced Material was measured to share one context (module
        # docstring), which the default key shares too, so only this hand-built pair tells the key from the default.
        a = reader_modifiers.Context(((2.0, 0, 0, 0), (0, 1.0, 0, 0), (0, 0, 1.0, 0), (5.0, 6.0, 7.0, 1.0)), None)
        b = reader_modifiers.Context(((1.0, 0, 0, 0), (0, 1.0, 0, 0), (0, 0, 1.0, 0), (0, 0, 0, 1.0)), None)
        self.assertEqual(stackeval.key_part(material_modifier(mat_id=2, index=9, context=a)),
                         material.key(material_modifier(mat_id=2, index=9, context=a)))
        self.assertEqual(stackeval.key_part(material_modifier(mat_id=2, index=9, context=a)),
                         stackeval.key_part(material_modifier(mat_id=2, index=9, context=b)))


def _fitting_context(data, mask):
    """A reader Context whose box and matrix fit the faces mask selects (base._fitted's rule), so selected() accepts
    it: the box of the selected faces' vertices around their centre, translated by minus that centre."""
    picked = numpy.zeros(len(data.positions), dtype=bool)
    starts = numpy.asarray(data.loop_starts)
    totals = numpy.asarray(data.loop_totals)
    lv = numpy.asarray(data.loop_vertices)
    for f in numpy.flatnonzero(mask):
        picked[lv[starts[f]:starts[f] + totals[f]]] = True
    p = numpy.asarray(data.positions, dtype=float)[picked]
    lo, hi = p.min(axis=0), p.max(axis=0)
    centre = (lo + hi) / 2.0
    tm = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0),
          (float(-centre[0]), float(-centre[1]), float(-centre[2]), 1.0))
    box = ((float(lo[0] - centre[0]), float(lo[1] - centre[1]), float(lo[2] - centre[2])),
           (float(hi[0] - centre[0]), float(hi[1] - centre[1]), float(hi[2] - centre[2])))
    return reader_modifiers.Context(tm, box)


def _rt(p):
    return round(float(p[0]), 3), round(float(p[1]), 3), round(float(p[2]), 3)


def _poly_vertex_sets(md, meters):
    """Per MaxDrop polygon, the frozenset of its rounded object-space vertex positions."""
    pos = numpy.asarray(md.positions, dtype=float) / meters
    starts = numpy.asarray(md.loop_starts, dtype=int)
    totals = numpy.asarray(md.loop_totals, dtype=int)
    lv = numpy.asarray(md.loop_vertices, dtype=int)
    return [frozenset(_rt(pos[v]) for v in lv[s:s + t]) for s, t in zip(starts, totals)]


@unittest.skipIf(numpy is None, "numpy missing")
class Fixture(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.desc = conv.read(MATERIAL)
        cls.records = sidecar(SIDECAR)
        cls.by_name = {n.name: n for n in cls.desc.nodes}

    def test_every_face_id_equals_3ds_max(self):
        compared = []
        for name in FULLY_EVALUATED:
            node = self.by_name[name]
            self.assertEqual(node.kind, conv.MESH, name)
            md = self.desc.meshes[node.mesh]
            sets = _poly_vertex_sets(md, self.desc.meters)
            theirs = self.records[name]["eval"]
            verts = numpy.asarray(theirs["verts"], dtype=float)
            for tri, want in zip(theirs["faces"], theirs["mat"]):
                corners = frozenset(_rt(verts[i]) for i in tri)
                faces = [f for f, s in enumerate(sets) if corners <= s]
                self.assertEqual(len(faces), 1, "%s: triangle %s on %d faces" % (name, tri, len(faces)))
                self.assertEqual(int(md.material_indices[faces[0]]), want - 1,
                                 "%s: face %d id %d, 3ds Max %d" % (name, faces[0], md.material_indices[faces[0]], want))
            compared.append(name)
        self.assertEqual(sorted(compared), sorted(FULLY_EVALUATED))

    def test_material_applied_except_when_off(self):
        for name in FULLY_EVALUATED:
            applied = "Material" in self.by_name[name].applied
            self.assertEqual(applied, name != "FixtureMatOff", name)

    def test_instances_share_one_mesh(self):
        self.assertEqual(self.by_name["FixtureMatInstA"].mesh, self.by_name["FixtureMatInstB"].mesh)

    def test_material_applied_under_a_converted_modifier(self):
        # the bead's headline: a Material below a TurboSmooth is applied to the base mesh (every face its ID), and the
        # TurboSmooth above it is kept as a Blender modifier (a SUBSURF in converted), not dropped
        node = self.by_name["FixtureMatUnderTurbo"]
        self.assertIn("Material", node.applied)
        self.assertTrue(any(c.kind == "SUBSURF" for c in node.converted), node.converted)
        md = self.desc.meshes[node.mesh]
        want = {m - 1 for m in self.records["FixtureMatUnderTurbo"]["eval"]["mat"]}  # 3ds Max's IDs, zero-based
        self.assertEqual(set(md.material_indices.tolist()), want)  # the Material applied to every base face

    def test_animated_id_refused_base_ids_kept(self):
        node = self.by_name["FixtureMatAnim"]
        self.assertNotIn("Material", node.applied)
        md = self.desc.meshes[node.mesh]
        # 3ds Max applied the controller's frame-0 value (all 1); MaxDrop refused, so the base IDs stay, which differ
        self.assertNotEqual(set(md.material_indices.tolist()), {0})
        texts = [t for i, t in self.desc.issues if i == node.index]
        self.assertTrue(any("Material not applied: its material ID is animated" in t for t in texts), texts)


if __name__ == "__main__":
    unittest.main()
