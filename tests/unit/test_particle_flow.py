# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of what an import makes of a Particle Flow, no Blender: the rule that knows its nodes
(reader.classids.is_particle_flow) against the oracle of every fixture; the particle_flow fixture's description and
report (the floor alone, 13 nodes counted by class); scenes built from bytes: a node with a child, with a modifier,
instances, a damaged record, a layer of its own.

    python -I -m unittest discover tests
"""
import importlib
import os
import struct
import sys
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.controllers_support import (  # noqa: E402 (after the loader)
    _CLASSES, _PKG, Build, C_NODE, class_entry, classdir, classids, leaf, node, refs34, scene,
)
from maxdrop_unit_tests.convert_scene_support import (  # noqa: E402 (after the loader)
    _name, _oracle, _placed, conv, FIXTURES, numpy, ROOT,
)
report = importlib.import_module(_PKG + ".convert.report")

NODES = ["FixtureSource", "FixtureEngine", "FixtureSource->FixtureSource", "FixtureRender", "FixtureEvent",
         "FixtureBirth", "FixturePositionIcon", "FixtureSpeed", "FixtureRotation", "FixtureShape", "FixtureDisplay",
         "FixtureSource->FixtureEvent", "FixtureView"]
BY_CLASS = {"PF Source": 1, "PFEngine": 1, "ParticleGroup": 2, "Event": 1, "Particle View": 1, "RenderParticles": 1,
            "Birth": 1, "Position Icon": 1, "Speed": 1, "Rotation": 1, "ShapeStandard": 1, "DisplayParticles": 1}


class Rule(unittest.TestCase):
    def test_the_nodes_of_every_oracle(self):
        """The 13 nodes of particle_flow, by the class 3ds Max gives of the object below their modifiers; no node of
        another fixture."""
        caught = {}
        for path in FIXTURES:
            names = [n["name"] for n in _oracle(path)["nodes"] if n["base_class_id"] is not None and
                     classids.is_particle_flow(n["base_superclass"], tuple(int(x, 16) for x in n["base_class_id"]))]
            if names:
                caught[_name(path)] = names
        self.assertEqual(caught, {"particle_flow": NODES})

    def test_the_superclass_counts(self):
        """An object of the flow that is no node has the family's ClassIDs under superclass 0x200."""
        for part in classids.PARTICLE_FLOW_PARTS:
            cid = (0x74F93B02, part)
            for superclass, want in ((classids.SC_HELPER, True), (classids.SC_GEOMOBJECT, True),
                                     (classids.SC_REF_TARGET, False), (classids.SC_OSMODIFIER, False)):
                with self.subTest(part="0x%08X" % part, superclass="0x%X" % superclass):
                    self.assertIs(classids.is_particle_flow(superclass, cid), want)

    def test_the_source(self):
        source = classids.PF_SOURCE
        self.assertTrue(classids.is_particle_flow(classids.SC_GEOMOBJECT, source))
        self.assertFalse(classids.is_particle_flow(classids.SC_HELPER, source))
        self.assertFalse(classids.is_particle_flow(classids.SC_GEOMOBJECT, (source.a, 1)))

    def test_other_classes(self):
        for (superclass, cid), name in classids.CLASSES.items():
            with self.subTest(name=name):
                self.assertIs(classids.is_particle_flow(superclass, cid), cid == classids.PF_SOURCE)


@unittest.skipIf(numpy is None, "numpy missing")
class Fixture(unittest.TestCase):
    """particle_flow: a floor and the 13 nodes of the standard flow."""

    @classmethod
    def setUpClass(cls):
        cls.desc = conv.read(os.path.join(ROOT, "tests", "fixtures", "particle_flow.max"))

    def test_the_floor_alone_is_described(self):
        desc = self.desc
        self.assertEqual(dict(desc.placeholders), {})
        self.assertEqual([(n.name, n.kind) for n in desc.nodes], [("FixtureFloor", conv.MESH)])
        self.assertEqual((desc.issues, dict(desc.unknown_controllers)), ([], {}))
        self.assertEqual([la.name for la in desc.layers], ["0"])

    def test_the_flow_is_counted_by_class(self):
        self.assertEqual(dict(self.desc.particle_flow), BY_CLASS)

    def test_the_report(self):
        rep = report.gather(self.desc, source="particle_flow.max")
        self.assertEqual((rep.nodes, rep.objects_built, rep.left_out), (14, 1, 13))
        lines = rep.text().split("\n")
        self.assertIn("Nodes read: 14", lines)
        self.assertEqual(lines[lines.index("Not converted:") + 1:], [
            "  Particle Flow nodes not placed (a flow is not evaluated), by class: ParticleGroup 2, Birth 1, "
            "DisplayParticles 1, Event 1, PF Source 1, PFEngine 1, Particle View 1, Position Icon 1, "
            "RenderParticles 1, Rotation 1, ShapeStandard 1, Speed 1"])
        self.assertEqual(rep.summary(), ("WARNING", "Imported particle_flow.max: 1 object, 1 mesh; 13 Particle Flow "
                                                    "nodes not placed. See the text MaxDrop Report."))


# The classes of the scenes built here, after those of controllers_support: name -> class index.
_MORE = [("Event", 0x74F93B03, 0x1EB34300, 0x50), ("Force", 0x74F93B0C, 0x1EB34200, 0x50),
         ("Dummy", 0x00876234, 0, 0x50), ("Some Modifier", 0x12345678, 0x9ABCDEF0, 0x810),
         ("Base Layer", 0x7E9858FE, 0x1DBA1DF0, 0x10F0)]
C = {name: len(_CLASSES) + k for k, (name, _a, _b, _s) in enumerate(_MORE)}
DIRECTORY = classdir.ClassDirectory.parse(b"".join(
    [class_entry(*c) for c in _CLASSES] + [class_entry(a, b, s, name) for name, a, b, s in _MORE]))


class Flow(Build):
    """A synthetic scene with objects of _MORE."""

    def object(self, name):
        return self.add(node(C[name], refs34()))

    def modified(self, base):
        """The derived object of a modifier above object base."""
        return self.add(node(scene.DERIVED_OBJECT, refs34(self.object("Some Modifier"), base)))

    def layer(self, name):
        return self.add(node(C["Base Layer"], leaf(0x1010, name.encode("utf-8")), leaf(0x1090, b"\0")))

    def place(self, name, base, parent=0, pos=(0, 0, 0), layer=None, damaged=False):
        """A node over object base, at pos from its parent; damaged: its render flags cut short."""
        pairs = [(0, self.simple_prs(pos)), (1, base)] + ([(6, layer)] if layer is not None else [])
        flat = [v for pair in pairs for v in pair]
        return self.add(node(C_NODE, leaf(0x2035, struct.pack("<I%di" % len(flat), 16, *flat)),
                             leaf(0x0960, struct.pack("<iI", parent, 0x800)), leaf(0x0962, name.encode("utf-16-le")),
                             *([leaf(0x099C, b"\0")] if damaged else [])))

    def describe(self):
        return conv.describe(scene.Scene(node(0x2025, *self.objects), DIRECTORY))


@unittest.skipIf(numpy is None, "numpy missing")
class Bytes(unittest.TestCase):
    """What no fixture has."""

    def test_a_node_with_a_child_is_placed(self):
        """An empty and a placeholder, as any class without a rule, so its child keeps its place."""
        b = Flow()
        event = b.place("event", b.object("Event"), pos=(10, 0, 0))
        child = b.place("child", b.object("Dummy"), parent=event, pos=(0, 5, 0))
        desc = b.describe()
        self.assertEqual([(n.index, n.parent, n.kind, n.class_name) for n in desc.nodes],
                         [(event, None, conv.EMPTY, "Event"), (child, event, conv.EMPTY, "Dummy")])
        self.assertEqual([[row[3] for row in n.world[:3]] for n in desc.nodes], [[10, 0, 0], [10, 5, 0]])
        self.assertEqual((dict(desc.placeholders), dict(desc.particle_flow)), ({"Event": 1}, {}))

    def test_a_child_that_is_only_counted_keeps_its_parent_too(self):
        """Any child counts, in the walk and in the oracle's nodes the harnesses pair with."""
        b = Flow()
        event = b.place("event", b.object("Event"))
        b.place("force", b.object("Force"), parent=event)
        desc = b.describe()
        self.assertEqual([(n.index, n.kind) for n in desc.nodes], [(event, conv.EMPTY)])
        self.assertEqual((dict(desc.placeholders), dict(desc.particle_flow)), ({"Event": 1}, {"Force": 1}))
        rows = [{"handle": k, "parent": parent, "base_superclass": 0x50, "base_class_id": ["0x74f93b03", "0x1eb34300"]}
                for k, parent in ((1, None), (2, 1), (3, None))] + [
                    {"handle": 4, "parent": None, "base_superclass": None, "base_class_id": None}]
        self.assertEqual([n["handle"] for n in _placed.placed(rows, classids.is_particle_flow)], [1, 4])

    def test_a_node_with_a_modifier_is_caught(self):
        """The object at the bottom of the stack counts, not the node's own; the modifier is reported nowhere."""
        b = Flow()
        b.place("event", b.modified(b.object("Event")))
        kept = b.place("dummy", b.modified(b.object("Dummy")))
        desc = b.describe()
        self.assertEqual([(n.index, n.modifiers) for n in desc.nodes], [(kept, ("Some Modifier",))])
        self.assertEqual((dict(desc.placeholders), dict(desc.particle_flow)), ({}, {"Event": 1}))
        self.assertEqual(dict(report.gather(desc).modifiers), {"Some Modifier": 1})

    def test_nodes_are_counted_not_objects(self):
        """Three nodes of one operator, one of them placed for its child."""
        b = Flow()
        force = b.object("Force")
        b.place("force", force)
        placed = b.place("force", force)
        child = b.place("child", b.object("Dummy"), parent=placed)
        b.place("force", force)
        desc = b.describe()
        self.assertEqual([n.index for n in desc.nodes], [placed, child])
        self.assertEqual((dict(desc.placeholders), dict(desc.particle_flow)), ({"Force": 1}, {"Force": 2}))
        self.assertEqual(report.gather(desc).nodes, 4)

    def test_a_damaged_node_stays_an_empty_with_its_issue(self):
        b = Flow()
        event = b.object("Event")
        b.place("event", event)
        bad = b.place("bad", event, damaged=True)
        desc = b.describe()
        self.assertEqual([n.index for n in desc.nodes], [bad])
        self.assertEqual([i for i, reason in desc.issues if reason.startswith("node: ")], [bad])
        self.assertEqual((sum(desc.placeholders.values()), dict(desc.particle_flow)), (1, {"Event": 1}))

    def test_a_layer_of_its_own_is_left_out(self):
        b = Flow()
        flow, helpers = b.layer("flow"), b.layer("helpers")
        b.place("event", b.object("Event"), layer=flow)
        b.place("dummy", b.object("Dummy"), layer=helpers)
        self.assertEqual([la.name for la in b.describe().layers], ["helpers"])


if __name__ == "__main__":
    unittest.main()
