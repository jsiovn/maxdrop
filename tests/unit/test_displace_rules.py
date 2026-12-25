# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The displacement modifiers through maxdrop/convert, without Blender: the stack above one (scene/stack.py) against
the evaluated meshes of <name>.eval.jsonl, and the line each gets.

    python -I -m unittest discover tests
"""
import collections
import importlib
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
from maxdrop_unit_tests.convert_scene_support import (  # noqa: E402 (after the loader)
    _described, _PKG, cfb, numpy, reader_scene, ROOT,
)

rules = importlib.import_module(_PKG + ".convert.modifiers")

VRAY = ("displacement_vray", "displacement_vray_dense")
CORONA = ("displacement_corona", "displacement_corona_dense")
SWITCHED_OFF = {"FixtureDVOff", "FixtureDCOffRender"}


def _path(name, ending=".max"):
    return os.path.join(ROOT, "tests", "fixtures", name + ending)


def _lines(name, kind):
    with open(_path(name, ".%s.jsonl" % kind), encoding="ascii") as f:
        return [json.loads(line) for line in f]


@unittest.skipIf(numpy is None, "numpy not installed")
class Stack(unittest.TestCase):
    def test_the_mesh_above_one(self):
        """An FFD above a displacement modifier deforms the mesh without the displacement, as 3ds Max's stack does."""
        for name, node in (("displacement_vray", "FixtureDVFFD"), ("displacement_corona", "FixtureDCFFD")):
            desc = _described(_path(name))
            want = next(r["eval"] for r in _lines(name, "eval") if r["name"] == node)
            n = next(n for n in desc.nodes if n.name == node)
            md = desc.meshes[n.mesh]
            self.assertEqual(n.applied, ("FFD 2x2x2",))
            self.assertLess(numpy.abs(md.positions / desc.meters - numpy.array(want["verts"])).max(), 1e-4, node)
            self.assertEqual(md.loop_vertices.reshape(-1, 3).tolist(), want["faces"], node)

    def test_a_smoother_above_one_is_converted(self):
        for name, nodes in (("displacement_vray", {"FixtureDVTurbo", "FixtureDVRelTurbo"}),
                            ("displacement_corona", {"FixtureDCTurbo"})):
            desc = _described(_path(name))
            smoothed = [n for n in desc.nodes if n.converted]
            self.assertEqual({n.name for n in smoothed}, nodes)
            for n in smoothed:
                self.assertEqual([m.kind for m in n.converted], [rules.SUBSURF])
                md = desc.meshes[n.mesh]
                self.assertEqual(len(md.loop_starts), 6, n.name)  # the box's triangles joined

    def test_one_line_per_node(self):
        """Every modifier that counts is named once, V-Ray's that is off in renders too; one that is off is only
        listed."""
        for name in VRAY + CORONA + ("proxies", "modifier_switches"):
            desc = _described(_path(name))
            lines = collections.Counter(i for i, x in desc.issues if "DisplacementMod is not applied: " in x)
            held = [n for n in desc.nodes if any("DisplacementMod" in m for m in n.modifiers)]
            self.assertTrue(held)
            self.assertLessEqual(max(lines.values()), 1)
            silent = {n.name for n in held if n.index not in lines}
            self.assertEqual(silent, {n.name for n in held} & (SWITCHED_OFF | {
                "FixtureSwCoronaOff", "FixtureSwCoronaOffRenders"}), name)

    def test_the_option_that_ignores_modifiers(self):
        for name in ("displacement_vray", "displacement_corona"):
            with cfb.CompoundFile(_path(name)) as cf:
                desc = importlib.import_module(_PKG + ".convert.scene").describe(
                    reader_scene.Scene.from_file(cf), convert_modifiers=False)
                del cf
            self.assertFalse([x for _i, x in desc.issues if "DisplacementMod" in x])
            self.assertTrue(any("DisplacementMod" in m for n in desc.nodes for m in n.modifiers))


if __name__ == "__main__":
    unittest.main()
