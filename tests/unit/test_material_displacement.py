# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The displacement slots of materials (convert/materials/displacement.py), without Blender: each slot of the fixtures
against the heights V-Ray 5.2 and Corona 12 render (<name>.heights.jsonl), V-Ray's settings, the switches, the pairings
of renderer and class that were not measured, constant maps, a file not found, the layers.

    python -I -m unittest discover tests
"""
import dataclasses
import glob
import importlib
import json
import math
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.convert_materials_support import (  # noqa: E402 (after the loader)
    _PKG, _corona, _map, _standard, _vray, _wrapper, cfb, classids, colors, FakeGraph, FakeMtl, FIXTURE_DIR, mat,
    reader_materials, reader_scene, Ref, texmaps,
)

assets = importlib.import_module(_PKG + ".reader.assets")
environment = importlib.import_module(_PKG + ".convert.environment")
pblock = importlib.import_module(_PKG + ".reader.pblock")
rule = importlib.import_module(_PKG + ".convert.materials.displacement")
textures = importlib.import_module(_PKG + ".convert.textures")

VRAY, CORONA = classids.VRAY_RENDERER, classids.CORONA_RENDERER
DECODED = [(g / 255.0) ** 2.2 for g in (0, 64, 128, 192, 255)]  # fixture_heights.png's bands, the gamma on 2.2
MM = 0.001  # the fixtures' unit
TOLERANCE = 0.05  # mm
UNEVEN = 2.0 / 1.5  # Corona on a node scaled 1, 1.5, 2: its scale along Z over the mean, not the rule's (FORMAT.md)
# the sides of each node's scaled box; the sub-material of a node that has a Multi/Sub-Object
BOXES = {"FixtureDVMtlSharedB": (20,) * 3, "FixtureDVMtlInstB": (20,) * 3, "FixtureDVMtlUneven": (10, 15, 20),
         "FixtureDVMtlPlane": (40, 40, 0)}
SUBS = {"FixtureDVMtlMulti": "FixtureDVMultiDisplacing", "FixtureDCMtlMulti": "FixtureDCMultiDisplacing"}
STILL = {"FixtureDVMtlOff", "FixtureDCMtlOff", "FixtureDCMtlBlack"}


def _path(name, ending=".max"):
    return os.path.join(FIXTURE_DIR, name + ending)


def _converted(name, files=True, **changed):
    """({node name: the IR its top renders with}, the converter) of fixture name with its own renderer; files: whether
    the images are looked up, a folder to do it in; changed: the renderer's settings to change."""
    with cfb.CompoundFile(_path(name)) as cf:
        s = reader_scene.Scene.from_file(cf)
        graph = reader_materials.MaterialGraph(s)
        beside = os.path.join(files, "scene.max") if isinstance(files, str) else _path(name)
        tex = texmaps.TexmapConverter(graph, assets.AssetTable.from_file(cf),
                                      textures=textures.TextureIndex(beside) if files else None)
        conv = mat.MaterialConverter(graph, texmaps=tex, meters=MM, displacing=dataclasses.replace(
            environment.displacing(s), **changed))
        irs = {}
        for i in s.walk():
            node = s.node(i)
            ir = conv.convert(node.material)
            if node.name in SUBS:
                subs = (conv.material_for(node.material, k) for k in range(2))
                ir = next(x for x in subs if x.name == SUBS[node.name])
            irs[node.name] = ir
        del s, graph, tex.graph, conv.graph
    return irs, conv


def _heights(name):
    with open(_path(name, ".heights.jsonl"), encoding="ascii") as f:
        return {r["node"]: r for r in map(json.loads, f)}


def _bands(ir, factor=1.0):
    """The move of an IR's displacement at each grey band in mm, a relative one times factor."""
    d = ir.displacement
    if d is None:
        return [0.0] * len(DECODED)
    return [(d.low + (d.high - d.low) * m) * factor / MM for m in DECODED]


class Measured(unittest.TestCase):
    def _check(self, name, irs, want, node, factor):
        got, record = _bands(irs[node], factor), want[node]
        for g, w in zip(got, record.get("bands") or [record["move"]] * len(DECODED)):
            self.assertAlmostEqual(g, w, delta=TOLERANCE, msg="%s: %r, %r" % (node, got, record))

    def test_vray(self):
        """Relative, a height times the diagonal of the object's box / 10; absolute, the same in the scene's units."""
        want, checked = _heights("displacement_vray"), 0
        for relative in (True, False):
            irs, conv = _converted("displacement_vray", relative=relative)
            for node in want:
                if not node.startswith("FixtureDVMtl"):
                    continue
                with self.subTest(node, relative=relative):
                    checked += 1
                    d = irs[node].displacement
                    self.assertEqual(d is None, node in STILL)
                    if d is not None:
                        self.assertEqual((d.clamp, d.relative, d.map.amount), (True, relative, 1.0))
                        self.assertEqual("displacement" in irs[node].textures, not d.uniform)
                        self.assertEqual(d.uniform, node == "FixtureDVMtlConst")
                    diagonal = math.sqrt(sum(x * x for x in BOXES.get(node, (10,) * 3)))
                    self._check("displacement_vray", irs, want, node, diagonal / 10.0 * (MM if relative else 1.0))
            self.assertEqual([r for _i, r in conv.stats.issues],
                             [rule.ISSUE % ("VRayMtl", "FixtureDVMtlConstMtl", rule.CONSTANT)])
            self.assertFalse(conv.stats.undisplaced)
        self.assertEqual(checked, 2 * 12)

    def test_corona(self):
        irs, conv = _converted("displacement_corona")
        want, checked = _heights("displacement_corona"), 0
        for node, record in want.items():
            if not node.startswith("FixtureDCMtl"):
                continue
            with self.subTest(node):
                checked += 1
                d = irs[node].displacement
                self.assertEqual(d is None, node in STILL)
                if d is not None:
                    self.assertEqual((d.clamp, d.relative, d.map.amount), (False, False, 1.0))
                if "not_measured" not in record:
                    self._check("displacement_corona", irs, want, node, UNEVEN if node == "FixtureDCMtlUneven" else 1.0)
        self.assertEqual(checked, 12)
        self.assertEqual(sorted(r for _i, r in conv.stats.issues), sorted([
            rule.ISSUE % ("CoronaLegacyMtl", "FixtureDCMtlConstMtl", rule.CONSTANT),
            rule.ISSUE % ("CoronaLegacyMtl", "FixtureDCMtlBlackMtl", rule.BLACK),
            rule.ISSUE % ("CoronaPhysicalMtl", "FixtureDCMtlWaterMtl", rule.WATER)]))
        self.assertFalse(conv.stats.undisplaced)

    def test_the_graph(self):
        """The map as a data input reads it, its image found beside the scene and counted."""
        irs, conv = _converted("displacement_vray")
        g = irs["FixtureDVMtlPlane"].textures["displacement"]
        self.assertEqual((type(g.root), g.kind, g.root.name), (texmaps.Image, texmaps.DATA, "fixture_heights.png"))
        self.assertEqual(sum(conv.texmaps.textures.report.found.values()), 1)

    def test_the_amount_of_the_renderer(self):
        irs, _conv = _converted("displacement_vray", amount=2.0)
        self.assertAlmostEqual(irs["FixtureDVMtlPlane"].displacement.high, 1.0)
        self.assertAlmostEqual(irs["FixtureDVMtlConst"].displacement.high, 1.0)

    def test_the_switches_of_the_renderer(self):
        for changed, why in (({"on": False}, rule.SWITCHED_OFF), ({"override": False}, rule.NOT_OVERRIDDEN),
                             ({"on": False, "override": False}, rule.SWITCHED_OFF)):
            with self.subTest(why):
                irs, conv = _converted("displacement_vray", **changed)
                self.assertFalse([n for n, ir in irs.items() if ir.displacement is not None])
                self.assertEqual({r: set(c) for r, c in conv.stats.undisplaced.items()},
                                 {why: {"VRayMtl", "VRayLightMtl", "Physical Material", "Standard"}})
                self.assertEqual(conv.stats.issues, [])

    def test_a_file_not_found(self):
        with tempfile.TemporaryDirectory() as empty:
            irs, conv = _converted("displacement_vray", files=empty)
            irs_c, conv_c = _converted("displacement_corona", files=empty)
        self.assertEqual({n for n, ir in irs.items() if ir.displacement is not None}, {"FixtureDVMtlConst"})
        self.assertNotIn("displacement", irs["FixtureDVMtlPlane"].textures)
        self.assertIn(rule.ISSUE % ("VRayMtl", "FixtureDVMtlPlaneMtl", rule.NOT_FOUND % "fixture_heights.png"),
                      irs["FixtureDVMtlPlane"].issues)
        self.assertEqual(conv.texmaps.textures.report.missing, ["fixture_heights.png"])
        self.assertIsNone(irs_c["FixtureDCMtlWater"].displacement)
        self.assertFalse([r for _i, r in conv_c.stats.issues if rule.WATER in r])  # nothing stays to be cut
        irs, _conv = _converted("displacement_vray", files=False)  # not looked for: kept
        self.assertIsNotNone(irs["FixtureDVMtlPlane"].displacement)

    def test_every_other_fixture_as_before(self):
        """Told the renderer, a converter gives what it gave without, but for the displacements and their counter."""
        seen = 0
        for path in sorted(glob.glob(os.path.join(FIXTURE_DIR, "*.max"))):
            name = os.path.basename(path)[:-4]
            if name.startswith("displacement_"):
                continue
            with self.subTest(name), cfb.CompoundFile(path) as cf:
                s = reader_scene.Scene.from_file(cf)
                found = []
                for displacing in (None, environment.displacing(s)):
                    graph = reader_materials.MaterialGraph(s)
                    conv = mat.MaterialConverter(graph, texmaps=texmaps.TexmapConverter(graph, assets.AssetTable.
                                                 from_file(cf)), displacing=displacing)
                    tops = dict.fromkeys(s.node(i).material for i in s.walk())
                    irs = [conv.convert(i) for i in tops]
                    self.assertFalse([ir for ir in irs if ir is not None and ir.displacement is not None])
                    found.append((irs, conv.stats.issues))
                    seen += len(irs)
                self.assertEqual(found[0], found[1])
                del s, graph, conv
        self.assertGreater(seen, 100)


DAMAGED = "a damaged entry"


class Settings(unittest.TestCase):
    def _read(self, name, changed={}):
        """displacing() of fixture name, {parameter id: value, or DAMAGED} changed in the renderer's blocks, which hold
        every one of the four."""
        real = environment._renderer_block

        def block(*args):
            b = real(*args)
            if args[2:] not in (environment.SWITCHES, environment.DISPLACEMENT):
                return b  # the environment's overrides
            params = dict(b._params)
            self.assertLessEqual({153} if args[2:] == environment.SWITCHES else {192, 233, 234}, set(params))
            for pid in set(changed) & set(params):
                damaged = changed[pid] is DAMAGED
                params[pid] = params[pid]._replace(values=None if damaged else (changed[pid],),
                                                   error=DAMAGED if damaged else params[pid].error)
            return pblock.ParamBlock2(b.block_id, b.version, b.owner, params)
        with cfb.CompoundFile(_path(name)) as cf, mock.patch.object(environment, "_renderer_block", block):
            s = reader_scene.Scene.from_file(cf)
            found = environment.displacing(s)
            del s
        return found

    def test_as_saved(self):
        self.assertEqual(self._read("displacement_vray"), mat.Displacing(VRAY))
        self.assertEqual(self._read("displacement_corona"), mat.Displacing(CORONA))
        self.assertNotIn(self._read("modifier_pivot").renderer, (VRAY, CORONA))

    def test_each_is_read(self):
        self.assertEqual(self._read("displacement_vray", {153: 0}), mat.Displacing(VRAY, on=False))
        self.assertEqual(self._read("displacement_vray", {192: 0}), mat.Displacing(VRAY, override=False))
        self.assertEqual(self._read("displacement_vray", {233: 2.5}), mat.Displacing(VRAY, amount=2.5))
        self.assertEqual(self._read("displacement_vray", {234: 0}), mat.Displacing(VRAY, relative=False))

    def test_what_cannot_be_read(self):
        """As in a new scene, a note where a value is damaged; the first material it matters to names it."""
        found = self._read("displacement_vray", {233: float("nan")})
        self.assertEqual((found.amount, len(found.notes)), (1.0, 1))
        for pid in (153, 192, 233, 234):
            self.assertEqual(self._read("displacement_vray", {pid: DAMAGED}), mat.Displacing(
                VRAY, notes=(environment.DISPLACING_UNREAD % DAMAGED,)))
        with mock.patch.object(environment, "_renderer_block", return_value=None), \
                cfb.CompoundFile(_path("displacement_vray")) as cf:
            s = reader_scene.Scene.from_file(cf)
            self.assertEqual(environment.displacing(s), mat.Displacing(VRAY))
            del s
        conv = _conv(found, _vray(0, "A", b4={106: Ref(9)}), _vray(1, "B", b4={106: Ref(9)}), _map(9))
        conv.convert(0), conv.convert(1)
        self.assertEqual(conv.stats.issues, [(0, rule.ISSUE % ("VRayMtl", "A", found.notes[0]))])


def _conv(displacing, *objects, texmaps=None):
    return mat.MaterialConverter(FakeGraph(*objects), swatches=colors.GAMMA_ON, meters=MM, texmaps=texmaps,
                                 displacing=displacing)


class FakeTexmaps:
    """A TexmapConverter stand-in whose every map is the graph root (None: converts to nothing)."""
    textures = None

    def __init__(self, root):
        self.root = root

    def convert(self, ref, kind, value=None, shaded=True):
        return None if self.root is None else texmaps.TextureGraphIR(self.root, kind, False, ())


CLASSES = {  # class -> (material at index 0 with the map 9, a height of 3 where the class has one, water level on)
    "VRayMtl": lambda: _vray(0, b4={106: Ref(9), 206: 300.0}),
    "VRayLightMtl": lambda: _wrapper(0, classids.VRAY_LIGHT_MTL, {9: Ref(9), 10: 3.0}),
    "Physical Material": lambda: _wrapper(0, classids.PHYSICAL_MTL, {132: Ref(9), 232: 3.0}),
    "CoronaPhysicalMtl": lambda: _corona(0, classids.CORONA_PHYSICAL_MTL, p325=Ref(9), p322=3.0, p323=1),
    "CoronaLegacyMtl": lambda: _corona(0, classids.CORONA_LEGACY_MTL, p154=Ref(9), p208=3.0, p316=1),
    "Standard": lambda: _standard(0, classids.BLINN_SHADER, {}, maps={11: (Ref(9), 1, 3.0)}),
    "VRayFastSSS2": lambda: _wrapper(0, classids.VRAY_FAST_SSS2, {69: Ref(9)}),
    "VRayCarPaintMtl": lambda: _wrapper(0, classids.VRAY_CAR_PAINT_MTL, {62: Ref(9)}),
    "VRayCarPaintMtl2": lambda: _wrapper(0, classids.VRAY_CAR_PAINT_MTL2, {61: Ref(9)}),
}
SWITCH = {"VRayMtl": (4, 156), "VRayLightMtl": (0, 11), "Physical Material": (0, 182), "CoronaPhysicalMtl": (0, 326),
          "CoronaLegacyMtl": (0, 174)}
READ_BY = {VRAY: {"VRayMtl", "VRayLightMtl", "Physical Material", "Standard"},
           CORONA: {"Physical Material", "CoronaPhysicalMtl", "CoronaLegacyMtl"}}


class Slots(unittest.TestCase):
    def test_each_renderer_and_class(self):
        for renderer in (VRAY, CORONA, classids.SCANLINE_RENDERER, None):
            for name, make in CLASSES.items():
                with self.subTest(name, renderer=renderer):
                    conv = _conv(mat.Displacing(renderer), make(), _map(9))
                    d = conv.convert(0).displacement
                    if name in READ_BY.get(renderer, ()):
                        relative = renderer == VRAY
                        self.assertEqual(d, mat.Displacement(mat.MapRef(9), 0.0, 3.0 if relative else 3.0 * MM,
                                                             relative, relative, name.startswith("Corona")))
                        self.assertFalse(conv.stats.undisplaced)
                        self.assertEqual(len(conv.stats.issues), name.startswith("Corona"))  # the water level
                    else:
                        self.assertIsNone(d)
                        self.assertEqual(conv.stats.undisplaced, {rule.OTHER_RENDERER: {name: 1}})
                        self.assertEqual(conv.stats.issues, [])

    def test_the_switch_and_an_empty_slot(self):
        """Nothing is said of a slot without a map, which every material as created has switched on."""
        for renderer, names in READ_BY.items():
            for name in names:
                with self.subTest(name, renderer=renderer):
                    if name == "Standard":
                        off = _standard(0, classids.BLINN_SHADER, {}, maps={11: (Ref(9), 0, 3.0)})
                        empty = _standard(0, classids.BLINN_SHADER, {}, maps={11: (Ref(None), 1, 3.0)})
                    else:
                        off, empty = CLASSES[name](), FakeMtl(0, CLASSES[name]().class_id, "E")
                        block, pid = SWITCH[name]
                        off.block(block)._params[pid] = 0
                    for m in (off, empty):
                        conv = _conv(mat.Displacing(renderer), m, _map(9))
                        self.assertIsNone(conv.convert(0).displacement)
                        self.assertEqual((conv.stats.issues, dict(conv.stats.undisplaced)), ([], {}))

    def test_the_other_shaders(self):
        """A Standard with a shader whose displacement channel no fixture shows filled: a line."""
        for sid, slots in mat.STD_SLOTS.items():
            if sid == classids.BLINN_SHADER:
                continue
            m = _standard(0, sid, {}, maps={slots.displacement: (Ref(9), 1, 3.0)})
            conv = _conv(mat.Displacing(VRAY), m, _map(9))
            self.assertIsNone(conv.convert(0).displacement)
            self.assertEqual([r for _i, r in conv.stats.issues], [
                rule.ISSUE % ("Standard", "S", rule.SHADER % classids.name_of(classids.SC_SHADER, sid))])

    def test_a_negative_amount(self):
        conv = _conv(mat.Displacing(VRAY), _standard(0, classids.BLINN_SHADER, {}, maps={11: (Ref(9), 1, -0.5)}),
                     _vray(1, b4={106: Ref(9), 206: -50.0}), _map(9))
        for i in (0, 1):
            d = conv.convert(i).displacement
            self.assertEqual((d.low, d.high, d.map.amount), (0.0, -0.5, 1.0))

    def test_no_height(self):
        """An amount of 0 moves nothing, as in the renderer: no line. One too large is no number of Blender's."""
        for amount, lines in ((0.0, []), (1e35, [rule.ISSUE % ("VRayMtl", "V", rule.NO_HEIGHT)])):
            conv = _conv(mat.Displacing(VRAY), _vray(0, b4={106: Ref(9), 206: amount}), _map(9))
            self.assertIsNone(conv.convert(0).displacement)
            self.assertEqual([r for _i, r in conv.stats.issues], lines)

    def _settled(self, renderer, root, low, high, map_class=classids.BITMAP_TEX):
        m = _corona(0, classids.CORONA_LEGACY_MTL, p154=Ref(9), p207=low, p208=high) if renderer == CORONA else \
            _vray(0, b4={106: Ref(9), 206: high * 100.0})
        conv = _conv(mat.Displacing(renderer, relative=False), m, _map(9, map_class), texmaps=FakeTexmaps(root))
        ir = conv.convert(0)
        d = ir.displacement
        return (None if d is None else (round(d.low / MM, 6), round(d.high / MM, 6)), "displacement" in ir.textures,
                [r.rsplit("displacement: ", 1)[1] for _i, r in conv.stats.issues])

    def test_a_constant_map(self):
        """A uniform move by the value as stored, clamped by V-Ray alone, for the renderer's own color map; any other
        map that comes to one color was not measured."""
        C, own_v, own_c = texmaps.Constant, classids.VRAY_COLOR, classids.CORONA_COLOR
        self.assertEqual(self._settled(CORONA, C(0.5), 1, 4, own_c), ((2.5, 2.5), False, [rule.CONSTANT]))
        self.assertEqual(self._settled(CORONA, C((2.0,) * 3), 1, 4, own_c), ((7.0, 7.0), False, [rule.CONSTANT]))
        self.assertEqual(self._settled(CORONA, C(0.0), 1, 4, own_c), (None, False, [rule.BLACK]))
        self.assertEqual(self._settled(CORONA, C(0.0), 2, 2, own_c), (None, False, [rule.BLACK]))
        self.assertEqual(self._settled(VRAY, C(2.0), 0, 3, own_v), ((3.0, 3.0), False, [rule.CONSTANT]))
        self.assertEqual(self._settled(VRAY, C(0.0), 0, 3, own_v), (None, False, [rule.NOTHING]))
        for renderer, other in ((VRAY, own_c), (CORONA, own_v), (VRAY, classids.OUTPUT_MAP), (VRAY, classids.BITMAP_TEX)):
            for value in (0.0, 0.5):
                found = self._settled(renderer, C(value), 1, 4, other)
                self.assertEqual(found, (None, False, [rule.OTHER_COLOR % classids.name_of(classids.SC_TEXMAP, other)]))

    def test_equal_levels(self):
        """The map does not matter: a uniform move, also where it converts to nothing."""
        image = texmaps.Image(9, "a.png")
        self.assertEqual(self._settled(CORONA, image, 2, 2), ((2.0, 2.0), False, []))
        self.assertEqual(self._settled(CORONA, None, 2, 2), ((2.0, 2.0), False, []))
        self.assertEqual(self._settled(CORONA, image, 0, 0), (None, False, []))
        self.assertEqual(self._settled(CORONA, image, 1, 2), ((1.0, 2.0), True, []))
        self.assertEqual(self._settled(CORONA, None, 1, 2), (None, False, [rule.NO_MAP]))

    def test_the_layers(self):
        """The base's displacement stays with the layered material, a layer's or a back's is a line."""
        base, coat = _vray(1, "Base", b4={106: Ref(9), 206: 100.0}), _vray(2, "Coat", b4={106: Ref(9), 206: 50.0})
        blend = FakeMtl(0, classids.VRAY_BLEND_MTL, "Blend", {0: {0: Ref(1), 1: [Ref(2)], 6: [1]}})
        sided = FakeMtl(0, classids.VRAY_2SIDED_MTL, "Sided", {0: {0: Ref(1), 1: Ref(2), 3: 1}})
        for m, item in ((blend, "coat object 2"), (sided, "back material")):
            with self.subTest(m.name):
                conv = _conv(mat.Displacing(VRAY), m, base, coat, _map(9))
                ir = conv.convert(0)
                self.assertEqual((ir.name, ir.displacement.high), (m.name, 1.0))
                self.assertEqual(conv.stats.issues, [(0, rule.LAYER % (m.name, item))])


if __name__ == "__main__":
    unittest.main()
