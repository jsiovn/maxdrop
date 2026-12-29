# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/texmaps/ on maps with Use Real-World Scale, no Blender: the realworld_maps fixture against
the colors V-Ray 5.2 draws (realworld_maps.measured.jsonl: docs/FORMAT.md, "Real-world scale, measured"), and which maps
stay placed about the tile's center (maxdrop-0nh.17).

    python -I -m unittest discover tests
"""
import collections
import dataclasses
import importlib
import json
import math
import os
import struct
import sys
import types
import unittest
import zlib

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.texmaps_support import (  # noqa: E402 (after the loader)
    _cbitmap, _tex, Checks, classids, DEG, FakeChunk, FakeGraph, FakeMap, FakeOld, Fixture, FIXTURE_DIR, G1, mat,
    pblock, _table, reader_materials, tx, UVGEN_OBJECT,
)

try:
    import numpy
except ImportError:
    numpy = None

SIDECAR = os.path.join(FIXTURE_DIR, "realworld_maps.measured.jsonl")
LINES = 42
LINE = "%s %r: real-world scale, its tiling in scene units not converted"
ONCE = "%s %r: drawn once: black outside the image, where the renderer may show the material's own color"
OUTSIDE = {"FixtureRWBoxOn": 120, "FixtureRWBoxOff": 200, "FixtureRWPolyOn": 200, "FixtureRWPolyOff": 200}
SIZE_X, SIZE_Y = 200.0, 100.0  # of the boxes' tops
XS, YS = [5.25 + 10.0 * i for i in range(20)], [94.75 - 10.0 * j for j in range(10)]  # the sidecar's points
LETTERS = {(0, 0, 0): "K", (1, 0, 0): "R", (0, 1, 0): "G", (1, 1, 0): "Y", (0, 0, 1): "B", (1, 0, 1): "M",
           (0, 1, 1): "C", (1, 1, 1): "W"}


def _picture():
    """fixture_dome.png as rows of letters, the top one first (8 bit RGB, no row filter)."""
    with open(os.path.join(FIXTURE_DIR, "fixture_dome.png"), "rb") as f:
        data = f.read()
    (width, height), at, packed = struct.unpack_from(">II", data, 16), 8, b""
    while at < len(data):
        size, kind = struct.unpack_from(">I4s", data, at)
        packed += data[at + 8:at + 8 + size] if kind == b"IDAT" else b""
        at += 12 + size
    raw, stride = zlib.decompress(packed), 1 + 3 * width
    rows = [raw[k * stride:(k + 1) * stride] for k in range(height)]
    assert not any(row[0] for row in rows), "a filtered row"
    return ["".join(LETTERS[tuple(int(c > 127) for c in row[1 + 3 * i:4 + 3 * i])] for i in range(width))
            for row in rows]


def _axis(x, tile, mirror):
    """Where an image is read on an axis placed at x, 0 to 1; None outside a map that is not repeated."""
    if mirror:
        return 1.0 - abs(2.0 * x % 2.0 - 1.0)
    if tile:
        return x % 1.0
    return x if 0.0 <= x < 1.0 else None


def _letter(root, u, v, picture):
    """The color V-Ray draws at UV (u, v) of a surface with the converted map root on it, as a letter; None outside a
    map that is drawn once."""
    if isinstance(root, tx.Mix):  # a Checker of black and white
        return "KW"[int(tx.checker_value(root.mask, u, v))]
    m = root.mapping
    x, y = (_axis(c, *how) for c, how in zip(tx.placed_uv(m, u, v), zip(m.tile, m.mirror)))
    if x is None or y is None:
        return None
    return picture[int((1.0 - y) * len(picture)) if y > 0.0 else -1][int(x * len(picture[0]))]


def _tops(path):
    """{node name: UV of the point (x, y) of its top, in file units from its lower left corner} of the scene."""
    conv = importlib.import_module("maxdrop_convert_test.convert.scene")
    desc, tops = conv.read(path), {}
    for node in desc.nodes:
        md = desc.meshes[node.mesh]
        points = numpy.asarray(md.positions, dtype=numpy.float64) / desc.meters
        top = points[:, 2].max()
        loops = next(range(s, s + n) for s, n in zip(md.loop_starts, md.loop_totals)
                     if all(abs(points[md.loop_vertices[k], 2] - top) < 1e-3 for k in range(s, s + n)))
        corners = numpy.array([points[md.loop_vertices[k], :2] for k in loops])
        corners -= corners.min(axis=0)
        uvs = numpy.asarray(md.uv_layers[0][1], dtype=numpy.float64)[list(loops)]
        affine, _rest, rank, _s = numpy.linalg.lstsq(numpy.c_[corners, numpy.ones(len(corners))], uvs, rcond=None)
        assert rank == 3, node.name
        tops[node.name] = lambda x, y, a=affine: tuple(numpy.array((x, y, 1.0)) @ a)
    return tops


@unittest.skipIf(numpy is None, "numpy not installed")
class Measured(unittest.TestCase):
    """Every line of the sidecar: MaxDrop's own UVs of the box, the map's Mapping as converted, placed_uv, the color."""

    def setUp(self):
        self.f = Fixture("realworld_maps")
        self.addCleanup(self.f.close)
        tops, picture = _tops(os.path.join(FIXTURE_DIR, "realworld_maps.max")), _picture()
        with open(SIDECAR, encoding="utf-8") as f:
            self.lines = [json.loads(line) for line in f]
        self.assertEqual(len(self.lines), LINES)
        for line in self.lines:
            root, uv = self.f.irs[line["name"]].textures["base_color"].root, tops[line["box"]]
            line["drawn"] = lambda x, y, root=root, uv=uv: _letter(root, *uv(x, y), picture)

    def test_the_colors_v_ray_draws(self):
        for line in self.lines:
            with self.subTest(line["name"], box=line["box"]):
                got = [[line["drawn"](x, y) for x in XS] for y in YS]
                off = sum(a not in (b, None) for ours, theirs in zip(got, line["rows"]) for a, b in zip(ours, theirs))
                self.assertEqual((off, [len(r) for r in line["rows"]]), (0, [len(XS)] * len(YS)), "points off, of 200")

    def test_outside_a_map_drawn_once(self):
        """V-Ray shows the material's own color there, white; MaxDrop's nodes black, which the line says."""
        for line in self.lines:
            with self.subTest(line["name"], box=line["box"]):
                theirs = [b for y, row in zip(YS, line["rows"]) for x, b in zip(XS, row) if line["drawn"](x, y) is None]
                self.assertEqual(theirs, ["W"] * (OUTSIDE[line["box"]] if line["name"] == "FixtureRWBitmapOnce" else 0))
        root = self.f.irs["FixtureRWBitmapOnce"].textures["base_color"]
        self.assertEqual(root.issues, (ONCE % ("Bitmap", "FixtureRWBitmapOnce"),))

    def test_where_the_colors_change(self):
        """Every half unit along the sidecar's two lines, 600 samples: finer than its points, on which a Checker's
        squares lie the same about the tile's center. A sample may fall on the edge of a turned cell."""
        for line in self.lines:
            with self.subTest(line["name"], box=line["box"]):
                off = sum((line["drawn"](x, 12.75) or "W") != c for x, c in _halves(line["u"], SIZE_X))
                off += sum((line["drawn"](17.25, y) or "W") != c for y, c in _halves(line["v"], SIZE_Y))
                self.assertLessEqual(off, 1 if line["name"] == "FixtureRWCoronaPlain" else 0, "samples off, of 600")

    def test_no_other_line(self):
        once = [ONCE % ("Bitmap", "FixtureRWBitmapOnce")]
        self.assertEqual([r for _i, r in self.f.tex.stats.issues if "real-world" in r or "once" in r], once)
        self.assertEqual([r for ir in self.f.irs.values() for g in ir.textures.values() for r in g.issues], once)


def _halves(changes, size):
    """(place, letter) every half unit up to size, from 0.25, of the sidecar's [place, letter] of each change."""
    for i in range(int(2 * size)):
        x = 0.25 + i / 2.0
        yield x, [letter for place, letter in changes if place < x][-1]


def _uvgen(real=True, old=None, **chunk):
    """(the Placement part, the chunk map of its scene) of a UVGen of size 80 x 50, offset 10, 7: real, the switch; old,
    further entries of its ParamBlock; chunk, its leaves axis, kind (the mapping type), source and channel."""
    ids = {"axis": 0x9003, "kind": 0x9005, "source": 0x9006, "channel": 0x900B}
    leaves = [FakeChunk(0x9002, struct.pack("<I", 0x40000003 | (0x08000000 if real else 0)))]
    leaves += [FakeChunk(ids[k], struct.pack("<I", v)) for k, v in chunk.items()]
    values = {tx.UV_U_TILING: 1 / 80, tx.UV_V_TILING: 1 / 50, tx.UV_U_OFFSET: 10.0, tx.UV_V_OFFSET: 7.0, **(old or {})}
    part = reader_materials.Part(UVGEN_OBJECT, classids.STD_UVGEN, classids.SC_UVGEN, {}, {0: FakeOld(values)})
    return part, {UVGEN_OBJECT: FakeChunk(0x0009, children=leaves)}


_Class = collections.namedtuple("_Class", "name class_id params")
BITMAP = _Class("Bitmap", classids.BITMAP_TEX, {13: pblock.Asset(G1)})
VRAY = _Class("VRayBitmap", classids.VRAY_BITMAP, {0: pblock.Asset(G1)})
CHECKER = _Class("Checker", classids.CHECKER, {})
GRADIENT = _Class("Gradient", classids.GRADIENT, {})


def _scene(cls, params=None, **uvgen):
    """A graph of one map of class cls, object 1, on _uvgen(uvgen)."""
    m = FakeMap(1, cls.class_id, {**cls.params, **(params or {})}, cls=cls.name, name="m")
    part, chunk_map = _uvgen(**uvgen)
    m.parts = {0: part}
    return FakeGraph(m, chunk_map=chunk_map)


def _converted(cls, params=None, **uvgen):
    """(the Mapping, the issues) of the map of _scene()."""
    g = tx.TexmapConverter(_scene(cls, params, **uvgen), _table()).convert(mat.MapRef(1), tx.COLOR)
    leaf = g.root.mask if isinstance(g.root, tx.Mix) else g.root
    while not hasattr(leaf, "mapping"):  # a Gradient's: under the ColorRamp, and a Decode with the gamma off
        leaf = leaf.input
    return leaf.mapping, list(g.issues)


class Switch(Checks):
    """Which maps the rule places, and what stays as it was: about the tile's center, with the line."""

    def test_placed_about_the_uv_origin(self):
        """(x, y) = S R ((u, v) - offset): the offset first, then W about the UV origin, the tiling last."""
        c, s = math.cos(30.0 * DEG), math.sin(30.0 * DEG)
        du, dv = 63.0 - 10.0, 21.0 - 7.0
        want = ((c * du - s * dv) / 80, (s * du + c * dv) / 50)
        for cls in (BITMAP, VRAY, CHECKER):
            with self.subTest(cls.name):
                mapping, issues = _converted(cls, old={tx.UV_W_ANGLE: 30.0 * DEG})
                self.assertEqual((mapping.pivot, mapping.real_world, issues), (tx.UV_ORIGIN, True, []))
                self.close(tx.placed_uv(mapping, 63.0, 21.0), want)
        g = _tex(_cbitmap(1, p105=(80.0, 50.0, 1.0), p106=(10.0, 7.0, 0.0), p114=1, p129=30.0 * DEG)).convert(
            mat.MapRef(1), tx.COLOR)
        self.assertEqual((g.root.mapping.pivot, g.root.mapping.real_world, g.issues), (tx.UV_ORIGIN, True, ()))
        self.close(g.root.mapping.tiling, (1 / 80, 1 / 50))
        self.close(tx.placed_uv(g.root.mapping, 63.0, 21.0), want)

    def test_what_is_not_measured_stays(self):
        """A U or V angle, another plane, other coordinates than a map channel's (channel 0: the vertex colors) or
        environment mapping, and a Gradient: placed as without the switch, and the line."""
        cases = [(BITMAP, dict(old={tx.UV_U_ANGLE: 0.2})), (BITMAP, dict(old={tx.UV_V_ANGLE: 0.2})),
                 (BITMAP, dict(axis=1)), (BITMAP, dict(axis=2)), (BITMAP, dict(axis=7)), (BITMAP, dict(kind=1)),
                 (BITMAP, dict(source=tx.OBJECT_XYZ)), (BITMAP, dict(source=tx.VERTEX_COLOR)),
                 (BITMAP, dict(source=tx.WORLD_XYZ)), (BITMAP, dict(source=9)), (BITMAP, dict(channel=0)),
                 (VRAY, dict(old={tx.UV_U_ANGLE: 0.2})), (CHECKER, dict(old={tx.UV_V_ANGLE: 0.2})),
                 (CHECKER, dict(axis=1)), (CHECKER, dict(channel=0)), (GRADIENT, dict()),
                 (GRADIENT, dict(old={tx.UV_W_ANGLE: 0.2}))]
        for cls, uvgen in cases:
            with self.subTest(cls.name, **uvgen):
                mapping, issues = _converted(cls, **uvgen)
                before, others = _converted(cls, real=False, **uvgen)
                self.assertEqual(sorted(issues), sorted(others + [LINE % (cls.name, "m")]))
                self.assertEqual((mapping.pivot, mapping.real_world), (tx.TILE_CENTER, True))
                self.close(tx.placed_uv(mapping, 63.0, 21.0), tx.placed_uv(before, 63.0, 21.0))

    def test_which_images_are_drawn_once(self):
        """An image with an axis neither tiled nor mirrored that is all a base color draws: a line, also without the
        switch. None for one that repeats, has no surface UVs (environment mapping) or drives another input."""
        def lines(graph, slot="base_color", amount=1.0):
            ir = mat.MaterialIR(0, "m", "test")
            setattr(ir, slot, mat.Input((0.5,) * 3 if slot == "base_color" else 0.5, mat.MapRef(1, amount=amount)))
            tex = tx.TexmapConverter(graph, _table())
            issues = [r for r in tx.texture_graphs(ir, tex)[slot].issues if "once" in r]
            self.assertEqual([r for _i, r in tex.stats.issues if "once" in r], issues, "the report's")
            return issues

        def bitmap(flags, cls=BITMAP, **uvgen):
            graph = _scene(cls, real=False, **uvgen)
            graph.scene.chunk(UVGEN_OBJECT).children[0] = FakeChunk(0x9002, struct.pack("<I", flags))
            return graph
        want = [ONCE % ("Bitmap", "m")]
        self.assertEqual([lines(bitmap(flags)) for flags in (0, 1, 2, 6 - 2)], [want] * 4)
        self.assertEqual([lines(bitmap(flags)) for flags in (3, 1 | 8, 2 | 4, 4 | 8)], [[]] * 4)
        self.assertEqual(lines(bitmap(0), amount=0.5), want, "mixed with the color")
        self.assertEqual(lines(bitmap(0, VRAY)), [ONCE % ("VRayBitmap", "m")])
        self.assertEqual(lines(bitmap(0, kind=1)), [], "environment mapping")
        self.assertEqual(lines(bitmap(0), "roughness"), [], "a number")
        self.assertEqual(lines(FakeGraph(_cbitmap(1, p108=0))), [ONCE % ("CoronaBitmap", "map")])

    def test_a_vray_bitmap_of_an_environment_type_stays(self):
        mapping, issues = _converted(VRAY, params={tx.VB_MAP_TYPE: 2})
        self.assertEqual((mapping.pivot, mapping.environment, mapping.real_world), (tx.TILE_CENTER, True, True))
        self.assertEqual(issues, ["VRayBitmap 'm': environment mapping (type 2), drawn with the UVs"])

    def test_a_materials_displacement_slot_as_its_color(self):
        """The slot itself is not measured; about another point the relief would leave the picture."""
        ir = mat.MaterialIR(0, "m", "test", base_color=mat.Input((0.5,) * 3, mat.MapRef(1)))
        ir.displacement = mat.Displacement(mat.MapRef(1), 0.0, 1.0, True, True, False)
        graphs = tx.texture_graphs(ir, tx.TexmapConverter(_scene(BITMAP, old={tx.UV_W_ANGLE: 0.5}), _table()))
        color, relief = (graphs[k] for k in ("base_color", "displacement"))
        self.assertEqual((color.root.mapping, color.issues), (relief.root.mapping, relief.issues))
        self.assertEqual((relief.root.mapping.pivot, relief.issues), (tx.UV_ORIGIN, ()))

    def test_on_a_dome(self):
        """No turn by the offset, a length there, as before; a dome's own lines alone where the converter takes the
        map for a surface's, its line too for a Bitmap in environment mapping."""
        lights = importlib.import_module("maxdrop_convert_test.convert.lights")
        corona = FakeGraph(_cbitmap(1, p105=(80.0, 50.0, 1.0), p106=(10.0, 7.0, 0.0), p114=1))
        placement = lights.DOME_PLACEMENT % "a.png"
        cases = ((_scene(BITMAP), math.pi / 2.0, [lights.DOME_PROJECTION % ("a.png", "texture"), placement]),
                 (_scene(BITMAP, kind=1), math.pi / 2.0, [
                     LINE % ("Bitmap", "m"), lights.DOME_PROJECTION % ("a.png", "an unknown environment mapping"),
                     placement]),
                 (corona, 0.0, [lights.DOME_CORONA % "a.png"]))
        for graph, turn, lines in cases:
            with self.subTest(lines[0]):
                g = tx.TexmapConverter(graph, _table()).convert(mat.MapRef(1), tx.COLOR)
                g = dataclasses.replace(g, root=dataclasses.replace(g.root, found="a.png"))
                dome, issues = lights.dome_texture(g, graph, lights.DomeDescription(1, "d"))
                self.assertEqual((dome.turn, issues), (turn, lines))

    def test_a_corona_bitmaps_size(self):
        """A size that has no inverse is drawn as before, as a tiling about the tile's center, with the line."""
        nan, inf = float("nan"), float("inf")
        cases = (((0.0, 50.0, 1.0), (0.0, 50.0)), ((80.0, 0.0, 1.0), (80.0, 0.0)), ((nan, 50.0, 1.0), (1.0, 1.0)),
                 ((80.0, inf, 1.0), (1.0, 1.0)), ((1e-40, 50.0, 1.0), (1e-40, 50.0)), (None, (1.0, 1.0)))
        for size, tiling in cases:
            with self.subTest(size=size):
                stored = {} if size is None else {"p105": size}
                g = _tex(_cbitmap(1, p114=1, **stored)).convert(mat.MapRef(1), tx.COLOR)
                m = g.root.mapping
                self.assertEqual((m.tiling, m.pivot, m.real_world), (tiling, tx.TILE_CENTER, True))
                self.assertEqual(g.issues, (LINE % ("CoronaBitmap", "map"),))
        g = _tex(_cbitmap(1, p114=1, p105=(-80.0, 50.0, 1.0))).convert(mat.MapRef(1), tx.COLOR)
        self.close(g.root.mapping.tiling, (-1 / 80, 1 / 50))
        self.assertEqual((g.root.mapping.pivot, g.issues), (tx.UV_ORIGIN, ()))
        g = _tex(_cbitmap(1, p114=1, p105=(80.0, 50.0, 1.0), p103=0)).convert(mat.MapRef(1), tx.COLOR)
        self.assertEqual((g.root.mapping.tiling, g.root.mapping.pivot), ((80.0, 50.0), tx.TILE_CENTER), "channel 0")
        self.assertIn(LINE % ("CoronaBitmap", "map"), g.issues)


if __name__ == "__main__":
    unittest.main()
