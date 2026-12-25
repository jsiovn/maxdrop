# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of a CoronaLight of cylinder shape, a glowing mesh (maxdrop/convert/lights/corona.py corona_cylinder,
maxdrop/convert/scene/emitters.py _cylinder): made-up values and the fixture corona_lights. No Blender.

The expected radiances are those of docs/FORMAT.md, "Corona lights, measured". With an IES file it is a point light:
test_lights_corona_more.py.

    python -I -m unittest discover tests
"""
import importlib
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
from maxdrop_unit_tests import lights_support as support  # noqa: E402 (after the loader)
from maxdrop_unit_tests.lights_corona_support import cylinder, describe, K, light  # noqa: E402 (after the loader)

L, conv, tx, colors = support.L, support.conv, support.texmaps, support.colors
cfb = importlib.import_module(support._PKG + ".reader.cfb")
ies = importlib.import_module(support._PKG + ".convert.ies")
reader_scene = importlib.import_module(support._PKG + ".reader.scene")

FIXTURE = os.path.join(support.ROOT, "tests", "fixtures", "corona_lights.max")
UNITS = (L.CRN_DEFAULT, L.CRN_LM, L.CRN_CD, L.CRN_LX)
LINE = L.SHAPE % ("cylinder", L.CRN_CYLINDER_MESH)
SIDE = 2.0 * 0.05 * 16.0 * math.sin(math.pi / 16.0) * 0.4  # m^2, radius 50, height 400 mm, 16 corners
IES = b"IESNA:LM-63-2002\nTILT=NONE\n1 500 1 3 1 1 2 0 0 0\n%s 0\n0 45 90\n0\n100 50 0\n"


class Values(unittest.TestCase):
    def test_the_radiance_of_each_unit(self):
        """Measured, radius 50, height 400 mm, intensity 1000; pi L A is the flux of the unit."""
        self.assertAlmostEqual(SIDE / (math.pi * 0.1 * 0.4), 0.9936, delta=1e-4)
        for units, want, flux in zip(UNITS, (1000.0, 1000.0 / (K * math.pi * SIDE), 1000.0 / (K * SIDE),
                                             1000.0 / (K * math.pi)),
                                     (1000.0 * math.pi * SIDE, 1000.0 / K, math.pi * 1000.0 / K, 1000.0 * SIDE / K)):
            ed, issues = cylinder(width=50.0, height=400.0, units=units, intensity=1000.0)
            self.assertAlmostEqual(ed.radiance, want, delta=want * 1e-12)
            self.assertAlmostEqual(ed.area, SIDE, delta=1e-12)
            self.assertAlmostEqual(math.pi * ed.radiance * ed.area, flux, delta=flux * 1e-12)
            self.assertAlmostEqual(L.side_flux(units, 1000.0, ed.area), flux, delta=flux * 1e-12)
            self.assertEqual(issues, [LINE])

    def test_one_side_and_no_shadow(self):
        """Bright outside, as the faces point; it blocks no other light; both sides mean nothing on it."""
        for two_sided in (0, 1):
            ed, issues = cylinder(two_sided=two_sided)
            self.assertEqual((ed.double_sided, ed.flip, ed.occluder, ed.diffuse_rays, issues),
                             (False, False, False, True, [LINE]))

    def test_its_unit_is_never_v_rays(self):
        """Corona's lm and lx are V-Ray's lm and W by number: build/ would spread them over the evaluated mesh."""
        for units in UNITS:
            ed = cylinder(units=units)[0]
            self.assertNotIn(ed.units, L.SPREAD_UNITS)
            radiance = ed.radiance
            self.assertEqual(L.spread(ed, 7.0), ([], []))
            self.assertEqual(ed.radiance, radiance)

    def test_the_switches(self):
        ed = cylinder()[0]
        self.assertEqual((ed.on, ed.camera, ed.glossy_rays, ed.transmission_rays), (True,) * 4)
        for name, attr in (("on", "on"), ("visible", "camera"), ("reflections", "glossy_rays"),
                           ("refractions", "transmission_rays")):
            ed, issues = cylinder(**{name: 0})
            self.assertEqual([a for a in ("on", "camera", "glossy_rays", "transmission_rays") if not getattr(ed, a)],
                             [attr])
            self.assertEqual(issues, [LINE])

    def test_the_color(self):
        half = (0.5, 1.0, 0.25)
        self.assertEqual(cylinder(color=half)[0].color, half)
        for a, b in zip(cylinder(color=half, swatches=colors.GAMMA_OFF)[0].color, half):
            self.assertAlmostEqual(a, colors.srgb_to_linear(b))
        self.assertEqual(cylinder(color=half, color_mode=L.CRN_KELVIN, kelvin=3000.0)[0].color,
                         tx.corona_kelvin(3000.0))
        ed, issues = cylinder(color=half, color_mode=L.CRN_TEXMAP)
        self.assertEqual((ed.color, ed.texture, issues), (half, None, [LINE, L.CRN_NO_MAP]))

    def test_a_map(self):
        """One color is the light's, constants alone are left to build/, any other map is left out."""
        product = tx.Multiply(tx.Constant((0.0, 0.0, 0.5)), tx.Constant((1.0, 1.0, 0.5)))
        checker = tx.Mix(tx.Constant((0.0,) * 3), tx.Constant((1.0,) * 3), mask=tx.Checker())
        own = (0.5, 1.0, 0.25)
        for root, said, color, kept, lines in (
                (tx.Constant((0.1, 0.2, 0.3)), [], (0.1, 0.2, 0.3), False, []),
                (product, ["approximated"], own, True,
                 [L.CRN_MAP_ONE % "Softbox", L.CRN_MAP_ISSUE % ("Softbox", "approximated")]),
                (checker, [], own, False, [L.CRN_MAP_KEPT % ("Softbox", L.CRN_MAP_CYLINDER)]),
                (None, ["a", "b"], own, False, [L.CRN_MAP_KEPT % ("Softbox", "a; b")])):
            graph = None if root is None else tx.TextureGraphIR(root, tx.COLOR)
            ed, issues = cylinder(color=own, color_mode=L.CRN_TEXMAP, map=3,
                                  texture=lambda meters, graph=graph, said=said: ("Softbox", graph, list(said)))
            self.assertEqual((ed.color, issues), (color, [LINE] + lines))
            self.assertIs(ed.texture, graph if kept else None)

    def test_what_is_left_out(self):
        self.assertEqual(cylinder(directionality=0.5, caustics=0, listed=2, occlude=0)[1],
                         [LINE, L.CRN_DIRECTIONALITY % (0.5, "cylinder"), L.CRN_CAUSTICS,
                          L.CRN_LIST % ("exclude", 2, "s"), L.CRN_OCCLUDE])
        self.assertEqual(cylinder(directionality=0.5)[0].radiance, cylinder()[0].radiance)
        ed, issues = cylinder(units=7, color_mode=5)
        self.assertEqual((ed.radiance, ed.color), (1.0, (1.0, 1.0, 1.0)))
        self.assertEqual(issues, [L.CRN_UNKNOWN % ("intensity unit", 7, 0), L.CRN_UNKNOWN % ("color mode", 5, 0),
                                  LINE])

    def test_an_ies_file(self):
        """One that is read makes it a light; without a usable one it is the mesh, and why."""
        read, dark = ies.parse(IES % b"1 1"), ies.parse(IES % b"0 1")
        for more, why in ((dict(), L.CRN_IES_MISSING), (dict(photometry=dark), L.CRN_IES_BALLAST),
                          (dict(photometry_issue="no TILT line"), "no TILT line")):
            values = light(shape=L.CRN_CYLINDER, ies=True, file="a.ies", **more)
            self.assertTrue(L.is_corona_cylinder(values))
            self.assertEqual(cylinder(ies=True, file="a.ies", **more)[1], [LINE, L.CRN_IES % ("a.ies", why)])
        values = light(shape=L.CRN_CYLINDER, ies=True, file="a.ies", ies_name="a.ies", photometry=read)
        self.assertFalse(L.is_emitter(values))
        self.assertEqual(L.describe(1, "x", values, support.MM, colors.GAMMA_ON)[0].kind, L.POINT)
        values["ies"] = False  # the file is there, the switch off
        self.assertTrue(L.is_emitter(values))

    def test_only_it_is_no_light(self):
        self.assertEqual(describe(shape=L.CRN_CYLINDER), (None, [L.EMITTER]))
        for shape in (L.CRN_SPHERE, L.CRN_RECTANGLE, L.CRN_DISK):
            self.assertFalse(L.is_emitter(light(shape=shape)))

    def test_the_corners(self):
        """A file may hold any number: the side is round below 3, and the area is that of the corners built."""
        for segments, corners in ((3, 3), (16, 16), (1024, 1024), (1025, 1024), (2 ** 31 - 1, 1024), (2, 64), (0, 64),
                                  (-5, 64)):
            self.assertEqual(L.cylinder_corners(segments), corners)
            ed = cylinder(width=50.0, height=400.0, segments=segments)[0]
            self.assertAlmostEqual(ed.area, 0.1 * corners * math.sin(math.pi / corners) * 0.4, delta=1e-12)

    def test_values_out_of_range(self):
        ed, issues = cylinder(intensity=-2.0)
        self.assertEqual((ed.radiance, issues), (0.0, [L.NEGATIVE % ("intensity", -2.0), LINE]))
        for size in (dict(width=0.0), dict(height=0.0)):
            for units, word in ((L.CRN_LM, "lumens"), (L.CRN_CD, "candelas")):
                ed, issues = cylinder(units=units, **size)
                self.assertEqual((ed.radiance, issues), (0.0, [L.CRN_CYLINDER_FLAT % word, LINE]))
            self.assertEqual((cylinder(**size)[0].area, cylinder(**size)[1]), (0.0, [LINE]))
        ed, issues = cylinder(units=L.CRN_LM, width=1e-20, height=1e-20, intensity=3e38)
        self.assertEqual((ed.radiance, issues), (0.0, [L.OUT_OF_RANGE, LINE]))
        self.assertEqual(cylinder(intensity=math.nan)[0].radiance, 0.0)


@unittest.skipIf(conv is None, "convert.scene needs numpy")
class Scene(unittest.TestCase):
    def described(self, meters=support.MM, **changes):
        """The fixture with the cylinder's values changed: (description, its node)."""
        with cfb.CompoundFile(FIXTURE) as cf:
            scene = reader_scene.Scene.from_file(cf)
        real = L.read_params

        def read(sc, base, *args):
            values, issues = real(sc, base, *args)
            if values.get("shape") == L.CRN_CYLINDER:
                values.update(changes)
            return values, issues
        with mock.patch.object(L, "read_params", read):
            desc = conv.describe(scene, meters)
        return desc, next(n for n in desc.nodes if n.name == "FixtureCrnCyl")

    def test_the_fixtures(self):
        """Radius 4, height 40 mm, 16 segments, intensity 5: the side from the light along +Z, a corner on +X, no
        ends, every face's normal away from the axis."""
        import numpy
        desc, node = self.described()
        self.assertEqual((node.kind, node.light, node.converted), (conv.MESH, None, ()))
        ed, md = desc.emitters[node.emitter], desc.meshes[node.mesh]
        self.assertEqual((ed.radiance, ed.users, md.users), (5.0, [node.index], [node.index]))
        p = numpy.asarray(md.positions, dtype=float)
        self.assertEqual((p.shape, md.loop_totals.tolist(), md.dropped_faces, md.uv_layers), ((32, 3), [4] * 16, 0, []))
        numpy.testing.assert_allclose(numpy.hypot(p[:, 0], p[:, 1]), 0.004, atol=1e-8)
        numpy.testing.assert_allclose(sorted(p[:, 2]), [0.0] * 16 + [0.04] * 16, atol=1e-8)
        numpy.testing.assert_allclose(p[0], (0.004, 0.0, 0.0), atol=1e-9)
        corners = p[md.loop_vertices].reshape(16, 4, 3)
        normals = numpy.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 1])
        middles = corners.mean(axis=1)
        self.assertTrue((numpy.einsum("ij,ij->i", normals[:, :2], middles[:, :2]) > 0).all())
        numpy.testing.assert_allclose(normals[:, 2], 0.0, atol=1e-12)
        self.assertEqual(len(md.sharp_edges), 0)
        area = conv.mesh_area(md.positions, md.loop_vertices, md.loop_starts, md.loop_totals)
        self.assertAlmostEqual(ed.area, area, delta=area * 1e-6)
        self.assertEqual([t for i, t in desc.issues if i == node.index], ["light: " + LINE])
        self.assertNotIn("CoronaLight", desc.placeholders)

    def test_every_node_shares_one(self):
        """The node walked twice, as an instance: one mesh, one emitter, its lines named once; the corners built are
        those asked for."""
        with cfb.CompoundFile(FIXTURE) as cf:
            scene = reader_scene.Scene.from_file(cf)
        i = next(i for i in scene.node_indices if scene.node(i).name == "FixtureCrnCyl")
        order = scene.walk()
        scene.walk = lambda: list(order) + [i]
        desc = conv.describe(scene, support.MM)
        self.assertEqual([ed.users for ed in desc.emitters.values()], [[i, i]])
        self.assertEqual([md.users for key, md in desc.meshes.items() if key[0] == conv.EMITTER], [[i, i]])
        self.assertEqual([t for n, t in desc.issues if n == i], ["light: " + LINE])
        desc, node = self.described(segments=2 ** 31 - 1)
        self.assertEqual(len(desc.meshes[node.mesh].loop_totals), L.MAX_CORNERS)

    def test_one_that_cannot_be_made_costs_itself(self):
        def refused(desc, node, word):
            self.assertEqual((node.kind, node.mesh, node.emitter, desc.emitters), (conv.EMPTY, None, None, {}))
            self.assertFalse(any(key[0] == conv.EMITTER for key in desc.meshes))
            said, = (t for i, t in desc.issues if i == node.index)
            self.assertTrue(said.startswith("light: not built: ") and word in said, said)
            self.assertNotIn("CoronaLight", desc.placeholders)
        refused(*self.described(meters=1000.0, height=3e38), "single precision")
        with support.patching.patch_all(conv, "MAX_BUILT_CORNERS", 0):
            refused(*self.described(), "budget")

    def test_a_file_that_is_read_leaves_a_light(self):
        desc, node = self.described(ies=True, file="a.ies", ies_name="a.ies", photometry=ies.parse(IES % b"1 1"))
        self.assertEqual((node.kind, desc.emitters), (conv.LIGHT, {}))
        self.assertEqual(desc.lights[node.light].kind, L.POINT)


if __name__ == "__main__":
    unittest.main()
