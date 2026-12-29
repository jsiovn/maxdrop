# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of what an import makes of a Particle Flow, no Blender: the rule that knows its nodes
(reader.classids.is_particle_flow) against the oracle of every fixture; the particle_flow fixture's description and
report (the floor alone, 13 nodes counted by class); scenes built from bytes: a node with a child, with a modifier,
instances, a damaged record, a layer of its own.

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
from maxdrop_unit_tests.controllers_support import classids  # noqa: E402 (after the loader)
from maxdrop_unit_tests.convert_scene_support import _name, _oracle, FIXTURES  # noqa: E402 (after the loader)

NODES = ["FixtureSource", "FixtureEngine", "FixtureSource->FixtureSource", "FixtureRender", "FixtureEvent",
         "FixtureBirth", "FixturePositionIcon", "FixtureSpeed", "FixtureRotation", "FixtureShape", "FixtureDisplay",
         "FixtureSource->FixtureEvent", "FixtureView"]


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


if __name__ == "__main__":
    unittest.main()
