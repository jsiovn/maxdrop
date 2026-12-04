# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of the evaluation run (maxdrop/convert/scene/stack.py with maxdrop/convert/stackeval/): no Blender. Stub
classes in the registry: a refusal ends the run (one line per run key, the mesh as below it, the rest above it), a
class that moves positions out of single precision is a placeholder, a key part of its own keeps meshes apart; the
carriers walk.py makes per base; Smooth evaluated in stack_deform and refused above an Extrude.

    python -I -m unittest discover tests
"""
import os
import sys
import types
import unittest
from unittest import mock

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.stackeval_support import (  # noqa: E402 (after the loader)
    cfb, classids, conv, DEFORM, geometry, mesh, numpy, patching, reader_modifiers, reader_scene, ROOT,
    smooth_modifier, stackeval,
)

STUB = classids.ClassId(0x51AB0001, 0x51AB0002)  # a class no file holds
STUB_KEY = (classids.SC_OSMODIFIER, STUB)
SCENE = types.SimpleNamespace(entry=lambda i: types.SimpleNamespace(name="Stub"))  # every object a "Stub"
QUAD = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]


def _stub(index=7, slot=0):
    return smooth_modifier(index=index)._replace(class_id=STUB, slot=slot)


def _desc():
    return types.SimpleNamespace(meshes={}, issues=[])


@unittest.skipIf(numpy is None, "numpy missing")
class StubClasses(unittest.TestCase):

    def registered(self, evaluate, moves=False, key=None):
        return mock.patch.dict(stackeval.REGISTRY, {STUB_KEY: stackeval.Entry(evaluate, moves, key)})

    def test_a_refusal_ends_the_run_once_per_run_key(self):
        def refusing(_scene, _m, _carrier):
            raise stackeval.Refused("no")

        base = stackeval.of_base(mesh(QUAD, [[0, 1, 2, 3]]), stackeval.EDITABLE_POLY)
        above = smooth_modifier(index=8)
        run = (_stub(), above)
        with self.registered(refusing):
            desc, runs = _desc(), conv._Runs()
            got = [conv._mapped_mesh(SCENE, desc, runs, {}, (3, None), base, run, node, None, 1.0) for node in (0, 1)]
        self.assertIs(got[0], got[1])  # the second node reuses the run
        ran = got[0]
        self.assertEqual((ran.stop, ran.done, ran.key), (0, (), (3, None)))
        self.assertIs(ran.carrier, base)  # the mesh as it was below the refused modifier
        self.assertEqual(desc.issues, [(0, "modifiers: Stub not applied: no")])
        self.assertEqual(conv._rest(run, ran, ("top",)), run + ("top",))  # the rest of the run goes above it

    def test_each_node_names_its_own_modifiers_above_a_refusal(self):
        """stack_deform with Smooth refused: its six nodes keep the base mesh, each gets the refusal and its own
        line for what sits above (a UVW Map not evaluated, a TurboSmooth not converted)."""
        def refusing(_scene, _m, _carrier):
            raise stackeval.Refused("stub")

        with mock.patch.dict(stackeval.REGISTRY, {(classids.SC_OSMODIFIER, classids.SMOOTH):
                                                  stackeval.Entry(refusing)}):
            desc = conv.read(DEFORM)
        lines = sorted(r for _i, r in desc.issues if "Smooth not" in r or "above Smooth" in r)
        self.assertEqual(lines, ["modifiers: Smooth not applied: stub"] * 6
                         + ["modifiers: TurboSmooth above Smooth is not converted"] * 3
                         + ["uvw map: a UVW Map above Smooth is not evaluated"] * 3)
        for node in desc.nodes:
            if node.name.startswith("FixtureSmooth"):
                self.assertEqual((node.applied, node.converted), ((), ()), node.name)
                self.assertIn("Smooth", node.modifiers, node.name)
                self.assertEqual(len(desc.meshes[node.mesh].sharp_edges), 48, node.name)  # the base's groups

    def test_moved_positions_out_of_single_precision_are_not_built(self):
        def far(_scene, _m, carrier):
            d = carrier.data
            moved = geometry.MeshData(numpy.asarray(d.positions, dtype=numpy.float64) * 1e300, d.loop_vertices,
                                      d.loop_starts, d.smoothing_groups, d.material_ids, d.maps)
            return carrier._replace(data=moved), ()

        base = stackeval.of_base(mesh(QUAD, [[0, 1, 2, 3]]), stackeval.EDITABLE_POLY)
        for moves in (True, False):
            with self.registered(far, moves=moves):
                desc, runs, ranges = _desc(), conv._Runs(), {}
                got = [conv._mapped_mesh(SCENE, desc, runs, {}, (3, None), base, (_stub(),), node, None, 1.0, ranges)
                       for node in (0, 1)]
            if moves:
                self.assertEqual(got, [None, None])
                self.assertEqual([r for _i, r in desc.issues], ["geometry: not built: its points do not fit single "
                                                                "precision (Blender's meshes hold no larger value)"])
                self.assertEqual(ranges, {(3, None): True, (3, None, conv._part(_stub())): False})
            else:  # an entry that says it moves nothing is not checked again
                self.assertIsNotNone(got[0])
                self.assertEqual(desc.issues, [])

    def test_a_key_part_of_its_own_keeps_meshes_apart(self):
        def keep(_scene, _m, carrier):
            return carrier, ()

        base = stackeval.of_base(mesh(QUAD, [[0, 1, 2, 3]]), stackeval.EDITABLE_POLY)
        for key, meshes in ((None, 1), (lambda m: (m.index, m.slot), 2)):
            with self.registered(keep, key=key):
                desc, runs = _desc(), conv._Runs()
                for node, slot in ((0, 0), (1, 1)):  # one modifier object, two reference slots
                    ran = conv._mapped_mesh(SCENE, desc, runs, {}, (3, None), base, (_stub(slot=slot),), node, None,
                                            1.0)
                    conv._described(desc, ran, node, "n", None, 1.0)
            self.assertEqual(len(desc.meshes), meshes, key)

    def test_notes_are_named_once_per_modifier(self):
        def noting(_scene, _m, carrier):
            return carrier, ("a note",)

        base = stackeval.of_base(mesh(QUAD, [[0, 1, 2, 3]]), stackeval.EDITABLE_POLY)
        with self.registered(noting):
            desc, runs = _desc(), conv._Runs()
            for node, key in ((0, (3, None)), (1, (4, None))):  # two bases: two runs, one modifier
                conv._mapped_mesh(SCENE, desc, runs, {}, key, base, (_stub(),), node, None, 1.0)
        self.assertEqual(desc.issues, [(0, "modifiers: Stub: a note")])

    def test_a_dropped_base_lets_its_runs_go(self):
        runs = conv._Runs()
        base = stackeval.of_base(mesh(QUAD, [[0, 1, 2, 3]]), stackeval.EDITABLE_POLY)
        conv._mapped_mesh(SCENE, _desc(), runs, {}, (3, None), base, (), 0, None, 1.0)
        self.assertIn(3, runs.made)
        runs.drop(3)
        self.assertEqual(runs.made, {})


@unittest.skipIf(numpy is None, "numpy missing")
class Bases(unittest.TestCase):
    """The carrier walk.py makes once per base: its kind from the class, its order from it."""

    def carriers(self, name):
        out = {}
        with cfb.CompoundFile(os.path.join(ROOT, "tests", "fixtures", name)) as cf:
            sc = reader_scene.Scene.from_file(cf)
            desc = conv.SceneDescription(1.0)
            for i in sc.walk():
                st = sc.object_stack(sc.node(i).object)
                if st.base is not None:
                    c = conv._base_mesh(sc, desc, st.base, i, [0], None)
                    if c is not None:
                        out[sc.node(i).name] = (c.kind, c.order, c.groups_native)
        return out

    def test_kinds_and_orders(self):
        self.assertEqual(set(self.carriers("editable_mesh.max").values()),
                         {(stackeval.EDITABLE_MESH, stackeval.TRIANGLES, True)})
        self.assertEqual(set(self.carriers("stack_deform.max").values()),
                         {(stackeval.EDITABLE_POLY, stackeval.POLYGONS, True)})
        self.assertEqual(set(self.carriers("primitives.max").values()), {(stackeval.PRIMITIVE, None, True)})

    def test_smooth_above_an_extrude_is_refused(self):
        with cfb.CompoundFile(os.path.join(ROOT, "tests", "fixtures", "extrude.max")) as cf:
            sc = reader_scene.Scene.from_file(cf)
            stacks = reader_modifiers.Modifiers(sc)
            node = next(i for i in sc.walk() if sc.node(i).name == "FixtureExtRect")
            obj = sc.node(node).object
            base = sc.object_stack(obj).base
            ext = [m for m in stacks.object_stack(obj).modifiers if m.renders][0]
            desc = conv.SceneDescription(1.0)
            ran = conv._extruded(sc, desc, conv._Extrusions(sc, desc, {}, [0]), conv._Runs(), {}, base, ext,
                                 (smooth_modifier(),), node, None, 1.0)
        self.assertEqual((ran.stop, ran.done, ran.carrier.kind, ran.carrier.order), (0, (), stackeval.EXTRUSION,
                                                                                     None))
        refused = [r for _i, r in desc.issues if r.startswith("modifiers: ")]
        self.assertEqual(len(refused), 1)
        self.assertTrue(refused[0].endswith(" not applied: the mesh below is an extrusion (not measured)"), refused)

    def test_a_uvw_map_keeps_the_order(self):
        """The carrier a run of UVW Maps gives keeps the base's kind and order (uvwmap fixture: Editable Polys and
        primitives under UVW Maps)."""
        seen = []
        real = conv._described

        def described(desc, ran, *args, **kw):
            seen.append((ran.done != (), ran.carrier.kind, ran.carrier.order, ran.carrier.groups_native))
            return real(desc, ran, *args, **kw)

        with patching.patch_all(conv, "_described", described):
            conv.read(os.path.join(ROOT, "tests", "fixtures", "uvwmap.max"))
        mapped = {s[1:] for s in seen if s[0]}
        self.assertTrue(mapped)
        for kind, order, native in mapped:
            self.assertTrue(native)
            self.assertEqual(order, stackeval.POLYGONS if kind == stackeval.EDITABLE_POLY else
                             stackeval.TRIANGLES if kind == stackeval.EDITABLE_MESH else None, kind)

    def test_smooth_is_applied_in_stack_deform(self):
        desc = conv.read(DEFORM)
        smoothed = [n for n in desc.nodes if n.name.startswith("FixtureSmooth")]
        self.assertEqual(len(smoothed), 6)
        for node in smoothed:
            self.assertEqual(node.applied[0], "Smooth", node.name)
            self.assertEqual(node.modifiers, (), node.name)  # the UVW Map applied or the TurboSmooth converted
            self.assertTrue(node.applied[1:] == ("UVW Map",) or len(node.converted) == 1, node.name)


if __name__ == "__main__":
    unittest.main()
