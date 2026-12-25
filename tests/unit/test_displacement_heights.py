# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The measured displacement of <name>.heights.jsonl (tools/fixtures/displacement_heights.ms, V-Ray 5.2 and Corona 12): a
record per node of the fixture, in its form, and the rules docs/FORMAT.md, "Displacement, measured", takes from the
numbers.

    python -I -m unittest discover tests
"""
import json
import math
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VRAY = ("displacement_vray", "displacement_vray_dense")
CORONA = ("displacement_corona", "displacement_corona_dense")
GREYS = (0, 64, 128, 192, 255)  # fixture_heights.png's bands
DECODED = [(g / 255.0) ** 2.2 for g in GREYS]  # the fixtures are saved with the gamma on 2.2
CONTROLS = ("FixtureDVControl", "FixtureDCControl")  # a white map at 5
UNEVEN = 2.0 / ((1.0 + 1.5 + 2.0) / 3.0)  # a node scaled 1, 1.5, 2 in Corona: its Z scale / the mean of the three
TOLERANCE = 0.005


def _lines(name, kind):
    with open(os.path.join(ROOT, "tests", "fixtures", "%s.%s.jsonl" % (name, kind)), encoding="ascii") as f:
        return [json.loads(line) for line in f]


def _oracle(name):
    with open(os.path.join(ROOT, "tests", "fixtures", name + ".oracle.json"), encoding="ascii") as f:
        return json.load(f)


def _diagonal(*sizes):
    return math.sqrt(sum(s * s for s in sizes))


class Heights(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = {name: _lines(name, "heights") for name in VRAY + CORONA}
        cls.by_node = {r["node"]: r for records in cls.records.values() for r in records}

    def _bands(self, node, want):
        got = self.by_node[node]["bands"]
        for g, w in zip(got, want):
            self.assertAlmostEqual(g, w, delta=TOLERANCE, msg="%s: %r, %r" % (node, got, want))

    def test_a_record_per_node(self):
        for name, records in self.records.items():
            self.assertEqual([r["node"] for r in records], [n["name"] for n in _oracle(name)["nodes"]])
            for r in records:
                (kind,) = set(r) - {"node"}
                if kind == "bands":
                    self.assertEqual(len(r[kind]), len(GREYS), r["node"])
                    self.assertEqual(sorted(r[kind]), r[kind], r["node"])  # lighter is higher
                elif kind == "not_measured":
                    self.assertTrue(r[kind], r["node"])
                else:
                    self.assertEqual(kind, "move")
                    self.assertIsInstance(r[kind], (int, float))

    def test_the_control(self):
        for node in CONTROLS:
            self.assertAlmostEqual(self.by_node[node]["move"], 5.0, delta=0.03, msg=node)

    def test_modifiers(self):
        """The modifier's own map: d = amount x m + shift, m decoded and clamped to the range but by the 2D type, times
        the diagonal of the object's scaled box / 10 with relativeToBBox (the parameters are 3ds Max's own)."""
        boxes = {"FixtureDVRel20": 20.0, "FixtureDVRelScaled": 20.0, "FixtureDVSharedB": 20.0}
        checked = 0
        for name in VRAY:
            for record in _lines(name, "params"):
                node, p = record["name"], {q[1]: q[3] for q in record["params"]}
                measured = self.by_node[node]
                if record["map_class"] != "Bitmaptexture" or "bands" not in measured:
                    continue
                low, high = (p["texmap_min"], p["texmap_max"]) if p["type"] != 0 else (0.0, 1.0)
                factor = _diagonal(*[boxes.get(node, 10.0)] * 3) / 10.0 if p["relativeToBBox"] else 1.0
                self._bands(node, [(p["amount"] * min(max(m, low), high) + p["shift"]) * factor for m in DECODED])
                checked += 1
        self.assertEqual(checked, 17)

    def test_the_material_through_the_modifier(self):
        self._bands("FixtureDVObjectMtl", [4.0 * 0.5 * m for m in DECODED])
        for node in ("FixtureDVNoMap", "FixtureDVOff", "FixtureDVMtlOff"):
            self.assertEqual(self.by_node[node]["move"], 0, node)
        self.assertEqual(self.by_node["FixtureDVZero"]["move"], 2)

    def test_material_slots(self):
        """A slot at half of full: m x 0.5 x the diagonal of the node's scaled box / 10."""
        sizes = {"SharedA": (10, 10, 10), "SharedB": (20, 20, 20), "InstA": (10, 10, 10), "InstB": (20, 20, 20),
                 "Uneven": (10, 15, 20), "Plane": (40, 40, 0), "Standard": (10, 10, 10), "Physical": (10, 10, 10),
                 "Light": (10, 10, 10), "Multi": (10, 10, 10)}
        for name, size in sizes.items():
            self._bands("FixtureDVMtl" + name, [0.5 * m * _diagonal(*size) / 10.0 for m in DECODED])
        # a constant grey of 0.5 at full: not decoded
        self.assertAlmostEqual(self.by_node["FixtureDVMtlConst"]["move"], 0.5 * _diagonal(10, 10, 10) / 10.0,
                               delta=TOLERANCE)

    def test_corona_modifiers(self):
        """d = levelMin + (levelMax - levelMin) x m for every CoronaDisplacementMod with an image, its own or with mapSource
        0 the material's, whatever the material's levels and the size of its subdivision."""
        checked = 0
        for name in CORONA:
            for record in _lines(name, "params"):
                node, p = record["name"], {q[1]: q[3] for q in record["params"]}
                if "bands" not in self.by_node[node]:
                    continue
                factor = UNEVEN if node == "FixtureDCUneven" else 1.0
                self._bands(node, [(p["levelMin"] + (p["levelMax"] - p["levelMin"]) * m) * factor for m in DECODED])
                checked += 1
        self.assertEqual(checked, 11)

    def test_corona_moves(self):
        want = {"Welded": 5.0 / math.sqrt(3.0),  # the mean normal of the three sides at a corner
                "Equal": 2.0, "ConstGrey": 1.0 + 3.0 * 0.5, "MtlConst": 1.0 + 3.0 * 0.5,  # the color as it is
                "ConstBlack": 0.0, "MtlBlack": 0.0,  # not the minimum of 1: a black CoronaColor is no map
                "ObjectMtlNone": 0.0, "NoMap": 0.0, "OffRender": 0.0, "MtlOff": 0.0}
        for name, move in want.items():
            self.assertAlmostEqual(self.by_node["FixtureDC" + name]["move"], move, delta=TOLERANCE, msg=name)

    def test_corona_material_slots(self):
        """The same rule with the material's levels, -0.5 to 2; a Physical Material at 2 moves by 2 x m."""
        for name in ("Physical", "Legacy", "Multi", "SharedA", "SharedB", "Plane"):
            self._bands("FixtureDCMtl" + name, [-0.5 + 2.5 * m for m in DECODED])
        self._bands("FixtureDCMtlUneven", [(-0.5 + 2.5 * m) * UNEVEN for m in DECODED])
        self._bands("FixtureDCMtlStdPhysical", [2.0 * m for m in DECODED])


if __name__ == "__main__":
    unittest.main()
