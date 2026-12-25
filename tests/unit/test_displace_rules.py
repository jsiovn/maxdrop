# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The displacement modifiers through maxdrop/convert, without Blender: the stack above one (scene/stack.py) against
the evaluated meshes of <name>.eval.jsonl, and the rule (displace.py) against the heights V-Ray 5.2 and Corona 12
render (<name>.heights.jsonl), the placement of its map, the relative box and the density.

    python -I -m unittest discover tests
"""
import collections
import importlib
import json
import math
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
    _described, _PKG, cfb, conv, numpy, patching, reader_scene, ROOT, textures,
)

assets = importlib.import_module(_PKG + ".reader.assets")
classids = importlib.import_module(_PKG + ".reader.classids")
controllers = importlib.import_module(_PKG + ".reader.controllers")
displace = importlib.import_module(_PKG + ".convert.displace")
materials = importlib.import_module(_PKG + ".convert.materials")
reader_materials = importlib.import_module(_PKG + ".reader.materials")
reader_modifiers = importlib.import_module(_PKG + ".reader.modifiers")
rules = importlib.import_module(_PKG + ".convert.modifiers")
texmaps = importlib.import_module(_PKG + ".convert.texmaps")

VRAY = ("displacement_vray", "displacement_vray_dense")
CORONA = ("displacement_corona", "displacement_corona_dense")
GREYS = (0, 64, 128, 192, 255)  # fixture_heights.png's bands
TOLERANCE = 0.05  # mm, the fixtures' unit
METERS = 0.001
# nodes the rule gives no move for
REASONS = {"FixtureDVObjectMtl": displace.MATERIAL_MAP, "FixtureDVNoMap": displace.NO_MAP,
           "FixtureDVVector": displace.VECTOR, "FixtureDCObjectMtl": displace.MATERIAL_MAP,
           "FixtureDCObjectMtlNone": displace.MATERIAL_MAP, "FixtureDCNoMap": displace.NO_MAP}
# and whose map is none: a Checker, a VRayColor, a CoronaColor
NO_IMAGE = {"FixtureDVControl", "FixtureDVChecker", "FixtureDCControl", "FixtureDCWelded", "FixtureDCChecker",
            "FixtureDCConstGrey", "FixtureDCConstBlack"}
SWITCHED_OFF = {"FixtureDVOff", "FixtureDCOffRender"}
WATER = {"FixtureDVWater", "FixtureDCWater"}
UNEVEN = "FixtureDVUneven"  # scaled 1, 1.5, 2: the mean is right nowhere on its top, which moves along Z

Case = collections.namedtuple("Case", "node world facts graph diagonal")


def _path(name, ending=".max"):
    return os.path.join(ROOT, "tests", "fixtures", name + ending)


def _lines(name, kind):
    with open(_path(name, ".%s.jsonl" % kind), encoding="ascii") as f:
        return [json.loads(line) for line in f]


def _cases(name):
    """{node name: Case} of the nodes of fixture name with a displacement modifier: its Facts, what the texture-map
    rules make of its map, the diagonal of its box."""
    desc = _described(_path(name))
    out = {}
    with cfb.CompoundFile(_path(name)) as cf:
        s = reader_scene.Scene.from_file(cf)
        stacks, t = reader_modifiers.Modifiers(s), controllers.Transforms(s)
        tex = texmaps.TexmapConverter(reader_materials.MaterialGraph(s), assets.AssetTable.from_file(cf),
                                      textures=textures.TextureIndex(_path(name)))
        renderer = classids.VRAY_RENDERER if name in VRAY else classids.CORONA_RENDERER
        for n in desc.nodes:
            node = s.node(n.index)
            found = stacks.object_stack(node.object).modifiers if node.object is not None else ()
            if not any(displace.is_displacement(m) for m in found):
                continue
            facts = displace.of_stack(s, found, renderer)
            texmap = facts[0].texmap if facts else None
            graph = tex.convert(materials.MapRef(texmap), texmaps.DATA) if texmap is not None else None
            md = desc.meshes[n.mesh]
            out[n.name] = Case(n, n.world, facts, graph, displace.box_diagonal(
                md.positions, desc.meters, controllers.IDENTITY, t.object_world(n.index)))
        del cf
    return desc, out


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
                desc = conv.describe(reader_scene.Scene.from_file(cf), convert_modifiers=False)
                del cf
            self.assertFalse([x for _i, x in desc.issues if "DisplacementMod" in x])
            self.assertTrue(any("DisplacementMod" in m for n in desc.nodes for m in n.modifiers))

    def test_a_curve(self):
        """No fixture has one on a shape: its reason is that the object stays a curve, whatever the modifier says."""
        facts = _facts(reason=displace.NO_MAP, class_name="VRayDisplacementMod")
        with patching.patch_all(conv.walk, "_displacements", return_value=(facts,)):
            desc = _described(_path("stack_contexts"))
        lines = {i: x for i, x in desc.issues if "DisplacementMod" in x}
        curves = [n.index for n in desc.nodes if n.kind == conv.CURVE and n.modifiers]
        self.assertTrue(curves)
        self.assertEqual({lines[i] for i in curves}, {displace.NOT_APPLIED % ("VRayDisplacementMod", displace.ON_CURVE)})


@unittest.skipIf(numpy is None, "numpy not installed")
class Rule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.descs, cls.cases, cls.heights = {}, {}, {}
        for name in VRAY + CORONA:
            cls.descs[name], found = _cases(name)
            cls.cases.update(found)
            cls.heights.update({r["node"]: r for r in _lines(name, "heights")})

    def _move(self, node):
        c = self.cases[node]
        return displace.move(c.facts[0], displace.scales(c.world), c.diagonal, METERS)

    def _heights(self, node):
        """How far the top of node moves along Z in mm by a Displace modifier, per grey band."""
        c, move = self.cases[node], self._move(node)
        up = c.world[2][2]  # no fixture turns a node but about Z
        if c.facts[0].span == 0.0:
            return [move.strength * (1.0 - move.mid_level) * up / METERS] * len(GREYS)
        p = displace.placed(c.facts[0], c.graph)
        out = []
        for g in GREYS:
            value = (g / 255.0) ** p.gamma
            if move.limits:
                value = min(max(value, move.limits[0]), move.limits[1])
            out.append((value - move.mid_level) * move.strength * up / METERS)
        return out

    def test_every_modifier(self):
        """Each node of the fixtures: no Facts, a reason, or the measured heights."""
        self.assertEqual(len(self.cases), 27 + 1 + 20 + 1)
        measured = 0
        for node, c in self.cases.items():
            with self.subTest(node):
                if node in SWITCHED_OFF:
                    self.assertEqual(c.facts, ())
                    continue
                (facts,) = c.facts
                self.assertEqual(facts.reason, REASONS.get(node))
                self.assertEqual(displace.WATER_NOTE in facts.notes, node in WATER)
                if facts.reason is not None:
                    continue
                if node in NO_IMAGE:
                    self.assertEqual(displace.placed(facts, c.graph), displace.NOT_ONE_IMAGE)
                    continue
                move = self._move(node)
                self.assertEqual(displace.UNEVEN_NOTE in move.notes, node == UNEVEN)
                got, want = self._heights(node), self.heights[node]
                if node == UNEVEN:
                    got = [g * 1.5 / 2.0 for g in got]  # the mean of its scales over the one along Z
                want = want.get("bands") or ([want["move"]] * len(GREYS) if "move" in want else None)
                if want is not None:
                    measured += 1
                    for g, w in zip(got, want):
                        self.assertAlmostEqual(g, w, delta=TOLERANCE, msg="%r, %r" % (got, want))
        self.assertGreaterEqual(measured, 29)

    def test_the_roles(self):
        """What the material's side needs: whose map each modifier displaces by."""
        for node, c in self.cases.items():
            if c.facts:
                self.assertEqual(c.facts[0].role, displace.MATERIAL if "ObjectMtl" in node else
                                 displace.MAPLESS if "NoMap" in node else displace.OWN, node)

    def test_the_2d_type(self):
        """It reads the modifier's channel under the map's own tiling, and clamps nothing."""
        facts = self.cases["FixtureDVType0Channel"].facts[0]
        p = displace.placed(facts, self.cases["FixtureDVType0Channel"].graph)
        self.assertEqual((p.channel, p.scale, p.offset, p.extension), (2, (2.0, 2.0), (-0.5, -0.5), 'REPEAT'))
        self.assertIsNone(self.cases["FixtureDVType0Range"].facts[0].limits)
        self.assertEqual(self.cases["FixtureDVRange"].facts[0].limits, (0.25, 0.75))

    def test_the_edge_length_of_corona(self):
        self.assertEqual(self.cases["FixtureDCWorld"].facts[0].edge, 0.5)
        self.assertIsNone(self.cases["FixtureDCScreen"].facts[0].edge)

    def test_another_renderer(self):
        with cfb.CompoundFile(_path("proxies")) as cf:
            s = reader_scene.Scene.from_file(cf)
            stacks = reader_modifiers.Modifiers(s)
            nodes = {n.name: n for n in s.nodes()}
            for node, own in (("FixtureDispVRay", classids.VRAY_RENDERER), ("FixtureDispCorona",
                                                                           classids.CORONA_RENDERER)):
                found = stacks.stack(nodes[node]).modifiers
                (facts,) = displace.of_stack(s, found, None)
                self.assertIn("alone displaces with it", facts.reason)
                self.assertIsNone(facts.role)
                (facts,) = displace.of_stack(s, found, own)
                self.assertEqual(facts.reason, displace.MATERIAL_MAP if node == "FixtureDispVRay" else None)
                several = displace.of_stack(s, found * 2, own)
                self.assertEqual([f.reason for f in several], [facts.reason or displace.SEVERAL] * 2)
            del cf


def _facts(**changed):
    f = displace.Facts(1, "D", "VRayDisplacementMod", True, displace.OWN, None, 0.0, 1.0, (0.0, 1.0), 5, None, False,
                       True, None, ())
    return f._replace(**changed)


def _graph(root=None, approximated=False, **mapping):
    image = root or texmaps.Image(5, "a.png", mapping=texmaps.Mapping(**mapping))
    return texmaps.TextureGraphIR(image, texmaps.DATA, approximated)


class Numbers(unittest.TestCase):
    def test_a_uniform_move(self):
        """Without a span no value of a map counts: no division, no texture."""
        m = displace.move(_facts(base=2.0, span=0.0), (2.0, 2.0, 2.0), None, 0.001)
        self.assertEqual((m.strength, m.mid_level, m.limits), (0.001, 0.0, None))

    def test_the_scale_of_the_node(self):
        m = displace.move(_facts(base=1.0, span=4.0), (2.0, 2.0, 2.0), None, 0.001)
        self.assertEqual((m.strength, m.mid_level), (0.002, -0.25))
        self.assertEqual(displace.move(_facts(), (0.0, 0.0, 0.0)), displace.NO_SCALE)
        self.assertEqual(displace.move(_facts(span=1e35), (1.0, 1.0, 1.0)), displace.NO_SCALE)
        self.assertEqual(displace.move(_facts(base=1e25, span=1e-25), (1.0, 1.0, 1.0)), displace.NO_SCALE)
        self.assertEqual(displace.move(_facts(relative=True), (1.0, 1.0, 1.0), 0.0), displace.NOTHING)
        self.assertEqual(displace.move(_facts(world=False), (1.0, 1.5, 2.0)).notes, ())  # Corona's own rule

    def test_a_placement(self):
        """x = 0.5 + tiling x (uv - 0.5 - offset), as texmaps.placed_uv."""
        mapping = dict(tiling=(2.0, 0.5), offset=(0.25, -0.1))
        p = displace.placed(_facts(), _graph(**mapping))
        for uv in ((0.0, 0.0), (0.3, 0.9), (1.7, -2.0)):
            want = texmaps.placed_uv(texmaps.Mapping(**mapping), *uv)
            for got, w in zip((s * x + o for s, x, o in zip(p.scale, uv, p.offset)), want):
                self.assertAlmostEqual(got, w)
        self.assertEqual((p.extension, p.channel, p.gamma), ('REPEAT', 1, 2.2))
        self.assertEqual(displace.placed(_facts(channel=3), _graph(tile=(False, False), channel=2))[1::3], (3, 'CLIP'))

    def test_the_decode(self):
        for change, want in ((dict(), 2.2), (dict(colorspace=texmaps.NON_COLOR, gamma=1.0), 1.0),
                             (dict(colorspace=texmaps.LINEAR, gamma=1.8), 1.8)):
            self.assertEqual(displace.placed(_facts(), _graph(texmaps.Image(5, "a.png", **change))).gamma, want)

    def test_coordinates_a_texture_cannot_express(self):
        for mapping in (dict(angle=(0.0, 0.0, 0.5)), dict(mirror=(True, False)), dict(tile=(True, False)),
                        dict(axis=1), dict(source=texmaps.WORLD_XYZ), dict(environment=True), dict(real_world=True),
                        dict(tiling=(20.5, 1.0)), dict(tiling=(25.0, 1.0), tile=(False, False)),
                        dict(tiling=(math.inf, 1.0))):
            self.assertEqual(displace.placed(_facts(), _graph(**mapping)), displace.COORDINATES, mapping)
        crop = texmaps.Image(5, "a.png", crop=texmaps.Crop(0.0, 0.0, 0.5, 0.5))
        self.assertEqual(displace.placed(_facts(), _graph(crop)), displace.COORDINATES)

    def test_a_map_that_is_not_one_image(self):
        image = texmaps.Image(5, "a.png")
        for graph in (None, _graph(texmaps.Constant(1.0)), _graph(approximated=True), _graph(texmaps.Invert(image)),
                      _graph(texmaps.Image(5, "a.png", output=texmaps.TexOutput(invert=True))),
                      _graph(texmaps.Image(5, "a.png", alpha=True))):
            self.assertEqual(displace.placed(_facts(), graph), displace.NOT_ONE_IMAGE)

    @unittest.skipIf(numpy is None, "numpy not installed")
    def test_the_box_of_a_turned_pivot(self):
        """The box is in the object's own axes: a pivot turned by 45 degrees, baked into the mesh, does not widen it."""
        half = math.sqrt(0.5)
        offset = ((half, half, 0.0, 0.0), (-half, half, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (3.0, 4.0, 5.0, 1.0))
        box = numpy.array([(x, y, z) for x in (0, 10) for y in (0, 20) for z in (0, 20)], dtype=numpy.float64)
        baked = (box @ numpy.array(offset)[:3, :3] + numpy.array(offset)[3, :3]) * 0.001
        self.assertAlmostEqual(displace.box_diagonal(baked, 0.001, offset, offset), 30.0, places=6)
        node = numpy.diag((2.0, 2.0, 2.0, 1.0))
        self.assertAlmostEqual(displace.box_diagonal(baked, 0.001, offset, numpy.array(offset) @ node), 60.0, places=6)
        self.assertEqual(displace.box_diagonal(baked[:0], 0.001, None, offset), 0.0)


class Density(unittest.TestCase):
    def test_a_dense_mesh(self):
        """67,315 faces: none in the viewport, at render one for quads and two for triangles."""
        for sides, render in ((4, 1), (3, 2)):
            corners = 67315 * sides
            self.assertEqual((displace.levels(corners, displace.OBJECT_VIEWPORT),
                              displace.levels(corners, displace.OBJECT_RENDER)), (0, render))

    def test_a_coarse_mesh(self):
        self.assertEqual((displace.levels(36, displace.OBJECT_VIEWPORT), displace.levels(36, displace.OBJECT_RENDER)),
                         (6, 8))
        self.assertEqual(displace.levels(0, displace.OBJECT_RENDER), displace.MAX_LEVELS)

    def test_an_edge_length(self):
        """No level once the mean edge is at most the length."""
        got = [displace.levels(4, displace.OBJECT_RENDER, 10.0, stop) for stop in (None, 20.0, 10.0, 5.0, 0.5)]
        self.assertEqual(got, [10, 0, 0, 1, 5])

    def test_a_scene_of_coarse_objects(self):
        """2,000 boxes of 12 triangles stay inside both totals, the largest lowered first."""
        for alone, limit in ((6, displace.SCENE_VIEWPORT), (8, displace.SCENE_RENDER)):
            items = [(36, alone)] * 2000
            found, lowered = displace.spread(items, limit)
            total = sum(36 * 4 ** n for n in found)
            self.assertLessEqual(total, limit)
            self.assertGreater(total, limit // 4)
            self.assertLessEqual(max(found) - min(found), 1)
            self.assertEqual(lowered, 2000)
        self.assertEqual(displace.spread([(36, 6), (100000, 0)], displace.SCENE_VIEWPORT), ([6, 0], 0))
        self.assertEqual(displace.spread([(5000000, 0), (4, 3)], displace.SCENE_VIEWPORT), ([0, 0], 1))
        self.assertEqual(displace.spread([(1000, 2), (4, 3)], 5000), ([1, 3], 1))
        self.assertEqual(displace.spread([], 1), ([], 0))

    def test_above_the_converted_modifiers(self):
        def modifier(kind, **settings):
            return rules.ModifierDescription(1, kind, "", "", True, tuple(settings.items()), None, None)
        found = (modifier(rules.SUBSURF, levels=1, render_levels=2), modifier(rules.SOLIDIFY), modifier(rules.MIRROR))
        self.assertEqual(displace.above(found, 10, 8.0, "levels"), (240, 4.0))
        self.assertEqual(displace.above(found, 10, 8.0, "render_levels"), (960, 2.0))

    @unittest.skipIf(numpy is None, "numpy not installed")
    def test_the_mean_edge(self):
        desc = _described(_path("displacement_corona"))
        n = next(n for n in desc.nodes if n.name == "FixtureDCUneven")
        # a box of 10 scaled 1, 1.5, 2: per side of two triangles four edges and its diagonal twice
        sides = [(10.0, 15.0), (10.0, 20.0), (15.0, 20.0)]
        want = sum(2 * a + 2 * b + 2 * math.hypot(a, b) for a, b in sides) / 18.0
        self.assertAlmostEqual(displace.mean_edge(desc.meshes[n.mesh], n.world, desc.meters), want, places=4)


if __name__ == "__main__":
    unittest.main()
