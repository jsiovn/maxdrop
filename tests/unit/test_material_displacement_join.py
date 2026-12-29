# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""convert/materials/displacement.py join(), without Blender: one height for the objects of a material against the
heights V-Ray 5.2 renders (<name>.heights.jsonl), what the build gets of its users, the lines of an object that has a
displacement modifier too.

    python -I -m unittest discover tests
"""
import dataclasses
import importlib
import itertools
import json
import math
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
from maxdrop_unit_tests.convert_scene_support import (  # noqa: E402 (after the loader)
    _PKG, cfb, conv as scenes, numpy, reader_scene, ROOT, textures,
)

assets = importlib.import_module(_PKG + ".reader.assets")
classids = importlib.import_module(_PKG + ".reader.classids")
displace = importlib.import_module(_PKG + ".convert.displace")
environment = importlib.import_module(_PKG + ".convert.environment")
mat = importlib.import_module(_PKG + ".convert.materials")
reader_materials = importlib.import_module(_PKG + ".reader.materials")
rule = importlib.import_module(_PKG + ".convert.materials.displacement")
rules = importlib.import_module(_PKG + ".convert.modifiers")
texmaps = importlib.import_module(_PKG + ".convert.texmaps")

MM = 0.001  # the fixtures' unit
TOLERANCE = 0.05  # mm
DECODED = [(g / 255.0) ** 2.2 for g in (0, 64, 128, 192, 255)]
ROOT3 = math.sqrt(3.0)
VRAY, CORONA = classids.VRAY_RENDERER, classids.CORONA_RENDERER


def _path(name, ending=".max"):
    return os.path.join(ROOT, "tests", "fixtures", name + ending)


def _joined(name, change=None, wire=False, **settings):
    """(SceneDescription, {node name: [the displacing IRs of its slots]}, material lines, {node name: lines}) of fixture
    name, its materials joined; change(desc, slots): what is done before; wire: with its displacement modifiers built;
    settings: the renderer's to change."""
    with cfb.CompoundFile(_path(name)) as cf:
        s = reader_scene.Scene.from_file(cf)
        table, files = assets.AssetTable.from_file(cf), textures.TextureIndex(_path(name))
        desc = scenes.describe(s, MM)
        displacing = dataclasses.replace(environment.displacing(s), **settings)
        if wire:
            displace.wire(s, desc, table, files.share(), displacing.renderer)
        graph = reader_materials.MaterialGraph(s)
        conv = mat.MaterialConverter(graph, texmaps=texmaps.TexmapConverter(graph, table, textures=files), meters=MM,
                                     displacing=displacing)
        slots = mat.assign(desc, mat.node_materials(s, desc), conv)
        if change is not None:
            change(desc, slots)
        lines, on_nodes = rule.join(s, desc, slots, displacing)
        del s, graph, conv
    names, irs = {n.index: n.name for n in desc.nodes}, {}
    for plan in slots.values():
        for u, node in enumerate(plan.users):
            irs[names[node]] = [x[u] for x in plan.slots if x[u] is not None and x[u].displacement is not None]
    found = {}
    for i, x in on_nodes:
        found.setdefault(names[i], []).append(x)
    return desc, irs, [x for _i, x in lines], found


@unittest.skipIf(numpy is None, "numpy not installed")
class Measured(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.desc, cls.irs, cls.lines, cls.on_nodes = _joined("displacement_vray")
        with open(_path("displacement_vray", ".heights.jsonl"), encoding="ascii") as f:
            cls.heights = {r["node"]: r for r in map(json.loads, f)}

    def _d(self, node):
        (ir,) = self.irs[node]
        self.assertFalse(ir.displacement.relative)
        return ir.displacement

    def _moves(self, node):
        """How far the top of node moves along Z in mm, per grey band."""
        d = self._d(node)
        up = next(n for n in self.desc.nodes if n.name == node).world[2][2] if d.space == mat.OBJECT else 1.0
        return [(d.low + (d.high - d.low) * m) * up / MM for m in DECODED]

    def test_against_the_render(self):
        """Every material whose objects move alike in one of the two spaces: the measured height on each band."""
        for name, space in (("InstA", mat.OBJECT), ("InstB", mat.OBJECT), ("Uneven", mat.WORLD), ("Plane", mat.OBJECT),
                            ("Standard", mat.OBJECT), ("Physical", mat.OBJECT), ("Light", mat.OBJECT),
                            ("Multi", mat.OBJECT), ("Const", mat.OBJECT)):
            node = "FixtureDVMtl" + name
            with self.subTest(node):
                self.assertEqual(self._d(node).space, space)
                want = self.heights[node]
                for g, w in zip(self._moves(node), want.get("bands") or [want["move"]] * len(DECODED)):
                    self.assertAlmostEqual(g, w, delta=TOLERANCE)

    def test_instances_of_two_scales(self):
        """One height in object space, which each instance's scale makes the measured one."""
        d = self._d("FixtureDVMtlInstA")
        self.assertIs(d, self._d("FixtureDVMtlInstB"))
        self.assertAlmostEqual(d.high / MM, 0.5 * ROOT3, places=5)
        self.assertEqual((d.low, d.users.count, d.users.scales), (0.0, 2, (1.0, 2.0)))
        self.assertAlmostEqual(d.users.largest / MM, ROOT3, places=5)

    def test_objects_of_two_sizes(self):
        """The median in world space, a line with their count and range."""
        d = self._d("FixtureDVMtlSharedA")
        self.assertIs(d, self._d("FixtureDVMtlSharedB"))
        self.assertEqual((d.space, d.users.count), (mat.WORLD, 2))
        self.assertAlmostEqual(d.high / MM, 0.75 * ROOT3, places=5)
        self.assertAlmostEqual(d.users.largest / MM, ROOT3, places=5)
        self.assertEqual(self.lines, [rule.ISSUE % ("VRayMtl", "FixtureDVMtlShared", rule.RANGE % (
            2, 0.5 * ROOT3, ROOT3, 0.75 * ROOT3))])

    def test_the_coarsest_edge(self):
        """The plane's 64 x 64 squares of 0.625; the boxes of 12 triangles, two edges of 10 and one of the diagonal."""
        self.assertAlmostEqual(self._d("FixtureDVMtlPlane").users.edge / MM, 40.0 / 64, places=5)
        box = (2 + math.sqrt(2.0)) / 3 * 10.0
        self.assertAlmostEqual(self._d("FixtureDVMtlInstA").users.edge / MM, 2.0 * box, places=3)
        self.assertAlmostEqual(self._d("FixtureDVMtlSharedA").users.edge / MM, 2.0 * box, places=3)

    def test_an_absolute_amount(self):
        """In world space whatever the size: no line."""
        _desc, irs, lines, _on = _joined("displacement_vray", relative=False)
        d = irs["FixtureDVMtlSharedA"][0].displacement
        self.assertEqual((d.space, d.users.count, lines), (mat.WORLD, 2, []))
        self.assertAlmostEqual(d.high / MM, 0.5)
        self.assertAlmostEqual(d.users.largest / MM, 0.5)

    def test_corona(self):
        """Its levels in world space; a line where an uneven scale changes them."""
        _desc, irs, lines, _on = _joined("displacement_corona")
        d = irs["FixtureDCMtlSharedA"][0].displacement
        self.assertEqual((d.space, d.users.count), (mat.WORLD, 2))
        self.assertAlmostEqual(d.low / MM, -0.5)
        self.assertAlmostEqual(d.high / MM, 2.0)
        self.assertAlmostEqual(d.users.largest / MM, 2.0)
        self.assertEqual(lines, [rule.ISSUE % ("CoronaLegacyMtl", "FixtureDCMtlUnevenMtl", rule.UNEVEN % (1, 1))])

    def test_the_modifiers(self):
        """A modifier that takes the material's map with other heights, one without a map; the wired ones of the
        fixtures sit on materials that do not displace."""
        self.assertEqual({k: len(v) for k, v in self.on_nodes.items()}, {"FixtureDVObjectMtl": 1, "FixtureDVNoMap": 1})
        self.assertEqual(self.on_nodes["FixtureDVNoMap"], [rule.ON_NODE % ("VRayDisplacementMod", rule.MAPLESS)])
        self.assertEqual(self.on_nodes["FixtureDVObjectMtl"], [rule.ON_NODE % ("VRayDisplacementMod", rule.NUMBERS % (
            0.0, 4.0 * 0.5, 0.0, 0.5 * ROOT3))])
        _desc, _irs, _lines, on_nodes = _joined("displacement_corona", wire=True)
        self.assertEqual(on_nodes, {
            "FixtureDCNoMap": [rule.ON_NODE % ("CoronaDisplacementMod", rule.MAPLESS)],
            "FixtureDCObjectMtl": [rule.ON_NODE % ("CoronaDisplacementMod", rule.NUMBERS % (-1.0, 3.0, -0.5, 2.0))]})


def _node(index, mesh, scale=(1.0, 1.0, 1.0), converted=(), displacements=(), world=None):
    world = world or tuple(tuple(scale[r] if r == c else 0.0 for c in range(4)) if r < 3 else (0.0, 0.0, 0.0, 1.0)
                           for r in range(4))
    return types.SimpleNamespace(index=index, name="N%d" % index, mesh=mesh, world=world, converted=converted,
                                 displacements=displacements)


class _Mesh(types.SimpleNamespace):
    __hash__ = object.__hash__  # as a MeshDescription


def _mesh(size=10.0):
    """A square of that side in scene units, one face."""
    p = numpy.array([[0, 0, 0], [size, 0, 0], [size, size, 0], [0, size, 0]], dtype=numpy.float32) * MM
    return _Mesh(positions=p, loop_vertices=numpy.arange(4), loop_starts=numpy.array([0]),
                 loop_totals=numpy.array([4]), uv_layers=[("UVMap", None)])


@unittest.skipIf(numpy is None, "numpy not installed")
class Join(unittest.TestCase):
    """On descriptions made here: squares, their diagonal the side x the square root of 2, a slot at 1 of full."""
    ROOT2 = math.sqrt(2.0)

    def _join(self, nodes, meshes, d=None, renderer=VRAY, offset=None, curves=None, booleans=None, **settings):
        """(the joined Displacement, material lines, node lines) of one material on nodes."""
        ir = mat.MaterialIR(7, "M", "VRayMtl", displacement=d or mat.Displacement(mat.MapRef(9), 0.0, 1.0, True, True))
        if not ir.displacement.uniform:
            ir.textures["displacement"] = texmaps.TextureGraphIR(texmaps.Image(1, "a.png"), texmaps.DATA)
        slots = mat.Slots()
        for key in meshes:
            users = [n.index for n in nodes if n.mesh == key]
            slots[key] = mat.MeshSlots(users, [[ir] * len(users), [None] * len(users)], None)
        for key, users in (curves or {}).items():
            slots.curves[key] = mat.MeshSlots(users, [[ir] * len(users)], None)
        by_index = {n.index: n for n in nodes}
        identity = tuple(tuple(float(r == c) for c in range(4)) for r in range(4))
        turn = offset or identity
        transforms = types.SimpleNamespace(
            offset=lambda i: turn,
            object_world=lambda i: numpy.array(turn) @ numpy.array(by_index[i].world).T)  # the reader's: rows
        desc = types.SimpleNamespace(nodes=nodes, meshes=meshes, meters=MM, booleans=booleans or {})
        with mock.patch.object(rule.controllers, "Transforms", lambda scene: transforms):
            lines, on_nodes = rule.join(None, desc, slots, mat.Displacing(renderer, **settings))
        self.assertEqual("displacement" in ir.textures, ir.displacement is not None and not ir.displacement.uniform)
        return ir.displacement, [x for _i, x in lines], on_nodes

    def test_the_first_case_that_fits(self):
        """Object space for an even scale; world space where the moves agree though the scales do not; the median."""
        small, large = _mesh(10.0), _mesh(20.0)
        d, lines, _on = self._join([_node(1, "a"), _node(2, "a", (3.0,) * 3)], {"a": small})
        self.assertEqual((d.space, lines), (mat.OBJECT, []))
        self.assertAlmostEqual(d.high / MM, self.ROOT2, places=5)
        d, lines, _on = self._join([_node(1, "a", (2.0,) * 3), _node(2, "b")], {"a": small, "b": large})
        self.assertEqual((d.space, lines), (mat.WORLD, []))
        self.assertAlmostEqual(d.high / MM, 2.0 * self.ROOT2, places=5)
        d, lines, _on = self._join([_node(1, "a", (1.0, 1.0, 2.0))], {"a": small})
        self.assertEqual((d.space, lines), (mat.WORLD, []))
        self.assertAlmostEqual(d.high / MM, self.ROOT2, places=5)
        d, lines, _on = self._join([_node(1, "a"), _node(2, "b"), _node(3, "b", (2.0,) * 3)], {"a": small, "b": large})
        self.assertEqual((d.space, len(lines)), (mat.WORLD, 1))
        self.assertAlmostEqual(d.high / MM, 2.0 * self.ROOT2, places=5)
        self.assertIn("its 3 objects move by 1.414 to 5.657 units", lines[0])

    def test_within_one_percent(self):
        for size, space, count in ((10.09, mat.OBJECT, 0), (10.2, mat.WORLD, 1)):
            d, lines, _on = self._join([_node(1, "a"), _node(2, "b")], {"a": _mesh(10.0), "b": _mesh(size)})
            self.assertEqual((d.space, len(lines)), (space, count), size)

    def test_a_turned_pivot(self):
        """The box in the object's own axes: a square baked under a pivot turned 45 degrees has its diagonal."""
        c = math.sqrt(0.5)
        turn = ((c, c, 0.0, 0.0), (-c, c, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (5.0, 6.0, 7.0, 1.0))
        md = _mesh(10.0)
        md.positions = ((md.positions / MM) @ numpy.array(turn)[:3, :3] + numpy.array(turn)[3, :3]) * MM
        d, _lines, _on = self._join([_node(1, "a")], {"a": md}, offset=turn)
        self.assertAlmostEqual(d.high / MM, self.ROOT2, places=5)  # not 2: the box of the turned square

    def test_what_the_build_gets(self):
        """The longest move and the coarsest mesh of any object, a smoother's viewport levels halving its edge."""
        smooth = types.SimpleNamespace(kind=rules.SUBSURF, index=5, settings=(("levels", 2), ("render_levels", 4)))
        nodes = [_node(1, "a", (4.0,) * 3, (smooth,)), _node(2, "a", (2.0, 2.0, 2.0))]
        d, _lines, _on = self._join(nodes, {"a": _mesh(10.0)}, mat.Displacement(mat.MapRef(9), -3.0, 1.0, False, True))
        self.assertEqual((d.users.count, d.users.scales), (2, (2.0, 4.0)))
        self.assertAlmostEqual(d.users.edge / MM, 20.0, places=4)  # 40 / 4 and 20
        self.assertAlmostEqual(d.users.largest / MM, 3.0 * 4.0 * self.ROOT2, places=4)
        self.assertAlmostEqual(d.low / d.high, -3.0)

    def test_a_shear(self):
        """Equal axis lengths at no right angle are no even scale: world space, the edges measured under it."""
        c = math.sqrt(0.5)
        world = ((1.0, c, 0.0, 0.0), (0.0, c, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0))
        d, _lines, _on = self._join([_node(1, "a", world=world)], {"a": _mesh(10.0)})
        self.assertEqual(d.space, mat.WORLD)
        self.assertAlmostEqual(d.users.edge / MM, 10.0, places=4)

    def test_nothing_to_measure(self):
        """A curve alone, a flat scale, a mesh without a size: a relative one is dropped, an absolute one
        stays; no line, no error."""
        point, absolute = _mesh(0.0), mat.Displacement(mat.MapRef(9), 0.0, 1.0 * MM)
        for nodes, meshes, curves in (([_node(1, None)], {}, {"c": [1]}),
                                      ([_node(1, "a", (1.0, 1.0, 0.0))], {"a": _mesh()}, None),
                                      ([_node(1, "a")], {"a": point}, None)):
            self.assertEqual(self._join(nodes, meshes, curves=curves), (None, [], []))
            d, lines, _on = self._join(nodes, meshes, absolute, curves=curves)
            self.assertEqual((d.low, d.high, lines), (0.0, MM, []))
            self.assertEqual(d.users is None, "a" not in meshes or meshes["a"] is not point)
        self.assertEqual(self._join([], {"a": _mesh()})[1:], ([], []))  # a mesh without an object
        d, _lines, _on = self._join([_node(1, "a"), _node(2, None)], {"a": _mesh()}, curves={"c": [2]})
        self.assertEqual(d.users.count, 1)

    def test_a_size_no_number_holds(self):
        """A move beyond Blender's numbers: dropped with a line; a scale that is not a number: no user."""
        huge = mat.Displacement(mat.MapRef(9), 0.0, 1e29, True, True)
        self.assertEqual(self._join([_node(1, "a", (1e6,) * 3)], {"a": _mesh()}, huge), (
            None, [rule.ISSUE % ("VRayMtl", "M", rule.NO_HEIGHT)], []))
        for at in range(3):
            scale = [1.0] * 3
            scale[at] = math.nan
            d, _lines, _on = self._join([_node(1, "a", scale)], {"a": _mesh()},
                                        mat.Displacement(mat.MapRef(9), 0.0, 1.0 * MM))
            self.assertIsNone(d.users)

    def test_the_operands_of_a_boolean(self):
        """Its faces are Blender's, of every operand: their edges and UV maps count with those of its own mesh."""
        own, acting = _mesh(10.0), _mesh(40.0)
        acting.uv_layers = []
        d, _lines, _on = self._join([_node(1, "a")], {"a": own},
                                    booleans={1: scenes.BooleanDescription("UNION", own, acting)})
        self.assertAlmostEqual(d.users.edge / MM, 25.0, places=4)
        self.assertEqual(d.users.unmapped, (1,))
        d, _lines, _on = self._join([_node(1, "a")], {"a": own}, booleans={1: "a reason"})
        self.assertAlmostEqual(d.users.edge / MM, 10.0, places=4)
        self.assertEqual(d.users.unmapped, ())

    def test_a_vrayplane_beside_an_object(self):
        """Its square has a size of MaxDrop's own and no UVs: the others get the heights, the space, the users and the
        lines they get without it."""
        key = scenes.PLANE, 2
        square = _mesh(100.0 / MM)
        square.uv_layers = []
        for relative, low in itertools.product((True, False), (0.0, 1.0)):  # low 1: a map of one color
            with self.subTest(relative=relative, uniform=low == 1.0):
                d = mat.Displacement(mat.MapRef(9), low * MM, MM, True, relative)
                alone = self._join([_node(1, "a")], {"a": _mesh()}, d)
                self.assertEqual((alone[0].users.count, alone[0].users.unmapped), (1, ()))
                self.assertEqual(self._join([_node(1, "a"), _node(2, key)], {"a": _mesh(), key: square}, d), alone)

    def test_a_vrayplane_alone(self):
        """No object to measure, as a curve: a relative one is dropped, an absolute one stays."""
        key, absolute = (scenes.PLANE, 1), mat.Displacement(mat.MapRef(9), 0.0, MM)
        self.assertEqual(self._join([_node(1, key)], {key: _mesh()}), (None, [], []))
        self.assertEqual(self._join([_node(1, key)], {key: _mesh()}, absolute), (absolute, [], []))

    def test_the_vrayplanes_of_a_scene(self):
        """The same on the mesh keys describe() makes: FixtureBox alone and with the scene's two VRayPlanes."""
        joined = []
        with cfb.CompoundFile(_path("compounds_helpers")) as cf:
            s = reader_scene.Scene.from_file(cf)
            desc = scenes.describe(s, MM)
            for names in ({"FixtureBox"}, {"FixtureBox", "FixtureVRayPlane", "FixtureVRayPlaneBare"}):
                ir = mat.MaterialIR(7, "M", "VRayMtl",
                                    displacement=mat.Displacement(mat.MapRef(9), 0.0, 1.0, True, True))
                ir.textures["displacement"] = texmaps.TextureGraphIR(texmaps.Image(1, "a.png"), texmaps.DATA)
                slots = mat.Slots()
                for n in desc.nodes:
                    if n.name in names:
                        slots[n.mesh] = mat.MeshSlots([n.index], [[ir]], None)
                self.assertEqual(len(slots), len(names))
                joined.append((rule.join(s, desc, slots, mat.Displacing(VRAY)), ir.displacement))
            del s
        self.assertEqual(joined[0][1].users.count, 1)
        self.assertEqual(joined[1], joined[0])

    def test_turned_instances_are_measured_once(self):
        """The lengths of their axes differ in the last bits."""
        nodes = []
        for i in range(50):
            c, s = 1.3 * math.cos(i), 1.3 * math.sin(i)
            nodes.append(_node(i, "a", world=((c, -s, 0.0, 0.0), (s, c, 0.0, 0.0), (0.0, 0.0, 1.3, 0.0),
                                              (0.0, 0.0, 0.0, 1.0))))
        self.assertGreater(len({displace.scales(n.world) for n in nodes}), 1)
        with mock.patch.object(displace, "box_diagonal", wraps=displace.box_diagonal) as box, \
                mock.patch.object(displace, "mean_edge", wraps=displace.mean_edge) as edge:
            d, _lines, _on = self._join(nodes, {"a": _mesh()})
        self.assertEqual((d.space, d.users.count, box.call_count, edge.call_count), (mat.OBJECT, 50, 1, 1))

    def test_a_material_that_does_not_displace(self):
        ir = mat.MaterialIR(7, "M", "VRayMtl")
        slots = mat.Slots()
        slots["a"] = mat.MeshSlots([1], [[ir], [None]], None)
        desc = types.SimpleNamespace(nodes=[_node(1, "a", displacements=(object(),))], meshes={"a": _mesh()}, meters=MM)
        self.assertEqual(rule.join(None, desc, slots, mat.Displacing(VRAY)), ([], []))

    def test_a_modifier_beside_the_material(self):
        """A line per modifier that counts: built, refused, without a map, with the material's map; none for another
        renderer's."""
        def facts(role, **changed):
            return displace.Facts(3, "D", "VRayDisplacementMod", True, role, None, 0.0, 1.0, (0.0, 1.0), 5, None, False,
                                  True, None, ())._replace(**changed)
        built = types.SimpleNamespace(kind=rules.DISPLACE, index=3)
        moved = self.ROOT2
        for f, converted, text in (
                (facts(displace.OWN), (built,), rule.BOTH), (facts(displace.OWN), (), rule.REFUSED),
                (facts(displace.MAPLESS), (), rule.MAPLESS), (facts(None), (), None),
                (facts(displace.MATERIAL), (), rule.NUMBERS % (0.0, 1.0, 0.0, moved)),
                (facts(displace.MATERIAL, span=moved), (), None),
                (facts(displace.MATERIAL, relative=True), (), None),
                (facts(displace.MATERIAL, span=moved, base=1.0), (), rule.NUMBERS % (1.0, 1.0 + moved, 0.0, moved))):
            with self.subTest(f):
                self.assertEqual(self._lines(f, converted), [] if text is None else [text])

    def _lines(self, f, converted=(), *args, **settings):
        """What is said of one object with the modifier of Facts f, without its head."""
        node = _node(1, "a", converted=converted, displacements=(f,))
        head = rule.ON_NODE % (f.class_name, "")
        _d, _said, on_nodes = self._join([node], {"a": _mesh()}, *args, **settings)
        self.assertTrue(all(i == 1 and x.startswith(head) for i, x in on_nodes))
        return [x[len(head):] for _i, x in on_nodes]

    def test_a_modifier_with_the_materials_map(self):
        """The heights of both compared where V-Ray's were measured (3D, the whole range), at the renderer's amount
        and in scene units too; Corona's levels at the value of a constant map."""
        def facts(limits=(0.0, 1.0), base=0.0, span=1.0):
            return displace.Facts(3, "D", "VRayDisplacementMod", True, displace.MATERIAL, None, base, span, limits, 5, None,
                                  False, True, None, ())
        for limits, what in ((None, rule.FLAT), ((0.25, 0.75), rule.LIMITED)):
            self.assertEqual(self._lines(facts(limits, span=self.ROOT2)), [rule.UNMEASURED % what])
        half = mat.Displacement(mat.MapRef(9), 0.0, 2.0 * 0.5 * MM, True)  # the renderer's amount 2, the slot at 0.5
        self.assertEqual(self._lines(facts(span=2.0), (), half, amount=2.0), [])  # 2 x 0.5
        self.assertEqual(self._lines(facts(span=4.0), (), half, amount=2.0), [rule.NUMBERS % (0.0, 2.0, 0.0, 1.0)])
        grey = mat.Displacement(mat.MapRef(9), 2.5 * MM, 2.5 * MM, constant=0.5)  # 1 to 4
        self.assertEqual(self._lines(facts(None, 1.0, 3.0), (), grey, CORONA), [])
        self.assertEqual(self._lines(facts(None, 1.0, 5.0), (), grey, CORONA), [rule.NUMBERS % (3.5, 3.5, 2.5, 2.5)])

    def test_uv_maps_that_are_not_there(self):
        """The map channels a map reads, and those of them an object's mesh has no UV map for: all without UV maps."""
        image, noise = texmaps.Image(1, "a.png"), texmaps.Noise(texmaps.Coordinates())
        third = dataclasses.replace(image, mapping=texmaps.Mapping(channel=3))
        vertex = dataclasses.replace(image, mapping=texmaps.Mapping(channel=0))
        laid = texmaps.Noise(texmaps.Coordinates(texmaps.EXPLICIT, 2))
        mix = texmaps.Mix(texmaps.Mix(image, third, 0.5), texmaps.Mix(noise, laid, 0.5), 0.5)
        for root, want in ((image, {1}), (vertex, {1}), (noise, set()), (laid, {2}), (mix, {1, 2, 3})):
            self.assertEqual(texmaps.channels(root), want)
        one = types.SimpleNamespace(uv_layers=[("UVMap", None)])
        both = types.SimpleNamespace(uv_layers=[("UVMap", None), ("UVChannel_3", None)])
        for root, meshes, want in ((mix, [one, both], (2, 3)), (mix, [both], (2,)), (image, [one, both], ()),
                                   (mix, [], (1, 2, 3)), (noise, [], ())):
            self.assertEqual(rule._unmapped(root, meshes), want)

    def test_drop(self):
        ir = mat.MaterialIR(7, "M", "VRayMtl", displacement=mat.Displacement(mat.MapRef(9), 0.0, 1.0))
        ir.textures["displacement"] = object()
        slots = mat.Slots()
        slots["a"] = mat.MeshSlots([1], [[ir], [None]], None)
        rule.drop(slots)
        self.assertEqual((ir.displacement, ir.textures), (None, {}))


if __name__ == "__main__":
    unittest.main()
