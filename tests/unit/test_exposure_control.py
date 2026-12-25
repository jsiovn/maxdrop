# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/exposure.py, the exposure of the scene's exposure control: the fixtures exposure_control and
exposure_vray as saved and with their blocks changed, against the V-Ray 5.2 renders of docs/FORMAT.md ("Exposure
control, measured") and of exposure_vray.measured.jsonl; what gives no exposure and its line; the scene's exposure and
the report. No Blender.

    python -I -m unittest discover tests
"""
import importlib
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
from maxdrop_unit_tests import lights_support as support  # noqa: E402 (after the loader)

conv, classids = support.conv, support.classids
C = importlib.import_module(support._PKG + ".convert.cameras")
E = importlib.import_module(support._PKG + ".convert.environment")
X = importlib.import_module(support._PKG + ".convert.exposure")
report = importlib.import_module(support._PKG + ".convert.report")
cfb = importlib.import_module(support._PKG + ".reader.cfb")
pblock = importlib.import_module(support._PKG + ".reader.pblock")
reader_scene = importlib.import_module(support._PKG + ".reader.scene")

NAME = "Physical Camera Exposure Control"
MANUAL, TARGET = "FixtureCtlManual", "FixtureCtlTarget"
BALANCE = "camera: " + X.WHITE_BALANCE % "4000 K"  # FixtureCtlManual's own
MISSING, DAMAGED = object(), object()


def _changed(block, changes):
    """block with parameters changed: {id: a value, MISSING (not stored) or DAMAGED}."""
    held = {p.id: p for p in block}
    for pid, value in changes.items():
        if value is MISSING:
            held.pop(pid, None)
        else:
            old = held.get(pid) or pblock.Param(pid, 0, 0, (0,), None, None)
            held[pid] = old._replace(values=None, error="cut") if value is DAMAGED else old._replace(values=(value,))
    return pblock.ParamBlock2(block.block_id, block.version, block.owner, held, block.issues)


@unittest.skipIf(conv is None, "numpy missing")
class Fixture(unittest.TestCase):
    """What the tests of one fixture share."""
    FILE = None

    @classmethod
    def setUpClass(cls):
        if cls.FILE is None:
            raise unittest.SkipTest("the base of the others")
        with cfb.CompoundFile(os.path.join(support.ROOT, "tests", "fixtures", cls.FILE + ".max")) as cf:
            cls.scene, cls.views = reader_scene.Scene.from_file(cf), C.saved_views(cf)
        cls.env = E.read(cls.scene)[0]
        cls.control = cls.scene.refs(cls.env.index)[X.SLOT]

    def described(self, control=None, camera=None, views=None, family=C.PHYSICAL, **env):
        """The SceneDescription with the parameters of the control's block and of every camera's of that family changed,
        and the fields env of the Environment."""
        real_block, real_camera = E._renderer_block, C._block

        def block_of(scene, i, slot, block_id):
            block = real_block(scene, i, slot, block_id)
            return _changed(block, control) if control and i == self.control and block is not None else block

        def camera_block(scene, i, kind):
            block = real_camera(scene, i, kind)
            return _changed(block, camera) if camera and C.camera_class(scene, i) == family else block

        with mock.patch.object(E, "_renderer_block", block_of), mock.patch.object(C, "_block", camera_block), \
                mock.patch.object(E, "read", lambda _scene: (self.env._replace(**env), [])):
            return conv.describe(self.scene, 0.001, views=views or self.views)

    def exposures(self, desc):
        names = {n.index: n.name for n in desc.nodes}
        return {names[cd.users[0]]: cd.exposure for cd in desc.cameras.values()}

    def lines(self, desc):
        """The report's lines on exposures: those of the control and of the cameras."""
        names = {n.index: n.name for n in desc.nodes}
        return [(names.get(i, i), x) for i, x in desc.issues if i == conv.EXPOSURE_CONTROL or x.startswith("camera: ")]

    def of_control(self, line, *args):
        return conv.EXPOSURE_CONTROL, X.OF % (self.scene.entry(self.control).name, line % args if args else line)

    def check_none(self, desc, line, own=None):
        """No exposure from the control: one line, the scene's exposure left alone, own the cameras' that have one."""
        self.assertEqual({k: v for k, v in self.exposures(desc).items() if v is not None}, own or {})
        self.assertEqual({cd.exposure_source for cd in desc.cameras.values()}, {""})
        self.assertEqual((desc.view_exposure, self.lines(desc)), (None, [line]))

    def entry(self, **changes):
        """The control with another class: a patch of the scene."""
        real, old = self.scene.entry, self.scene.entry(self.control)
        fake = types.SimpleNamespace(**{"superclass": old.superclass, "class_id": old.class_id, "name": old.name,
                                        **changes})
        return mock.patch.object(self.scene, "entry", lambda i: fake if i == self.control else real(i))

    def inactive(self):
        """The control switched off: the RenderEnvironment has the chunk 0x4000."""
        real, chunk = self.scene.chunk, self.scene.chunk(self.env.index)
        off = types.SimpleNamespace(container=True, first=lambda cid: chunk if cid == 0x4000 else chunk.first(cid))
        return mock.patch.object(self.scene, "chunk", lambda i: off if i == self.env.index else real(i))


class PhysicalCameraControl(Fixture):
    FILE = "exposure_control"

    def test_the_fixture(self):
        """The factors V-Ray 5.2 renders with the background at 128 grey."""
        desc = self.described()
        found = self.exposures(desc)
        for name, stops, factor in ((TARGET, 3.5402, 11.634), (MANUAL, 0.8964, 1.8614)):
            self.assertAlmostEqual(found[name], stops, delta=1e-3)
            self.assertAlmostEqual(2.0 ** found[name] / factor, 1.0, delta=1e-3)
        self.assertEqual(desc.view_exposure, found[MANUAL])
        self.assertEqual({cd.exposure_source for cd in desc.cameras.values()}, {NAME})
        self.assertEqual(self.lines(desc), [(MANUAL, BALANCE)])

    def test_the_report(self):
        text = report.gather(self.described()).text().split("\n")
        self.assertIn("Render size: 640 x 480; scene camera: %s; exposure: 0.896406 (%s); other cameras' exposures, "
                      "not applied: %s 3.54026" % (MANUAL, NAME, TARGET), text)

    def test_the_renders_of_a_physical_camera(self):
        """The rows of docs/FORMAT.md's table: the pixel over that without a control, 0.9986; the defaults of a new
        camera, no compensation."""
        new = {6: 8.0, 12: 3, 13: 0.001, 15: 0.5, 22: 1, 23: 6000.0, 24: 6.0}
        iso200 = {22: 0, 23: 200.0}
        for control, camera, pixel in (
                ({}, {}, 8.2150), ({7: 9.0}, {}, 8.2150), ({8: 1.0}, {}, 16.430), ({}, {24: 9.0}, 1.0269),
                ({}, {24: 9.0, 6: 2.8}, 1.0269), ({}, {24: 9.0, 12: 0, 13: 0.01}, 1.0269),
                ({}, {23: 200.0}, 8.2150),  # an ISO beside gain type 1 changes nothing
                ({}, iso200, 0.27384), ({}, {**iso200, 6: 4.0}, 1.0954), ({}, {**iso200, 15: 0.25}, 0.13692),
                ({}, {**iso200, 12: 0, 13: 0.01}, 0.16431), ({}, {**iso200, 12: 1, 13: 0.01}, 0.16431),
                ({}, {**iso200, 24: 1.0}, 0.27384),  # nor does an exposure value beside gain type 0
                ({8: 1.0}, iso200, 0.54768), ({6: 1, 7: 9.0}, {}, 1.0269), ({6: 1, 7: 9.0, 8: 1.0}, {}, 1.0269)):
            with self.subTest(control=control, camera=camera):
                desc = self.described({7: 6.0, 8: 0.0, **control}, {**new, **camera})
                for stops in self.exposures(desc).values():
                    self.assertAlmostEqual(2.0 ** stops * 0.9986 / pixel, 1.0, delta=1e-3)

    def test_the_other_cameras(self):
        """The global value, 9.5, for all but a VRayPhysicalCamera whose exposure is on."""
        for values, want in (({C.CLASS: C.FREE}, True), ({C.CLASS: C.TARGET}, True),
                             ({C.CLASS: C.VRAY, "exposure": 0}, True), ({C.CLASS: C.VRAY, "exposure": 1}, False),
                             ({C.CLASS: C.VRAY, "exposure": 2}, False), ({C.CLASS: C.VRAY, "exposure": 7}, False)):
            for own in (None, -2.0):
                cd = C.CameraDescription(("base", None), "Cam", exposure=own)
                cd.users.append(5)
                self.assertEqual(X.expose(self.scene, self.env, [cd], {"base": values}, True), ([], []))
                self.assertEqual((cd.exposure, cd.exposure_source),
                                 (math.log2(526.49) - 9.5, NAME) if want else (own, ""), values)

    def test_out_of_blender_s_range(self):
        stops = math.log2(526.49) + 60.0
        desc = self.described({6: 1, 7: -60.0})
        self.assertEqual(set(self.exposures(desc).values()), {32.0})
        self.assertIn((TARGET, "camera: " + C.EXPOSURE_CLAMPED % (stops, 32.0)), self.lines(desc))

    def test_a_control_that_is_not_active(self):
        with self.inactive():
            desc = self.described()
        self.assertEqual((self.exposures(desc), desc.view_exposure, self.lines(desc)),
                         ({MANUAL: None, TARGET: None}, None, []))

    def test_no_control_or_no_environment(self):
        real = self.scene.refs
        without = {k: v for k, v in real(self.env.index).items() if k != X.SLOT}
        with mock.patch.object(self.scene, "refs", lambda i: without if i == self.env.index else real(i)):
            self.assertEqual(X.expose(self.scene, self.env, [], {}, True), ([], []))
        self.assertEqual(X.expose(self.scene, None, [], {}, True), ([], []))

    def test_another_control(self):
        """Active: its line. Not active: nothing, but for Logarithmic, which works all the same."""
        log = {"class_id": classids.ClassId(0x58B4684B, 0x507F76E9), "name": "Logarithmic Exposure Control"}
        for changes, also in (({"class_id": classids.ClassId(0x55897318, 0x34DB21AC), "name": "Linear"}, False),
                              (log, True), ({"superclass": classids.SC_REF_TARGET}, False)):
            line = conv.EXPOSURE_CONTROL, X.OF % (changes.get("name", NAME), X.NOT_IMPORTED)
            with self.entry(**changes):
                self.check_none(self.described(), line)
                with self.inactive():
                    self.assertEqual(self.lines(self.described()), [line] if also else [])

    def test_another_renderer(self):
        for renderer, name, why in ((classids.SCANLINE_RENDERER, "Scanline Renderer", X.SCANLINE),
                                    (classids.CORONA_RENDERER, "Corona", X.RENDERER % "Corona"),
                                    (classids.ClassId(1, 2), "Arnold", X.RENDERER % "Arnold"),
                                    (None, "", X.RENDERER % "not known")):
            with self.subTest(name), mock.patch("%s.convert.tonemap.read" % support._PKG, return_value=(None, [])):
                self.check_none(self.described(renderer=renderer, renderer_name=name),
                                self.of_control(X.NO_EXPOSURE, why))

    def test_a_view_through_no_camera(self):
        """Nor one through a camera that is not imported, or a view that is not stored."""
        for views in (C.SavedViews([(7, None)], 0), C.SavedViews([(C.CAMERA_VIEW, 999999)], 0),
                      C.SavedViews([(C.CAMERA_VIEW, None)], 0), C.SavedViews([(None, None)], 0),
                      C.SavedViews([], None, "cut")):
            desc = self.described(views=C.SavedViews(views.viewports * 2, views.active, views.damaged))
            desc.issues = [(i, x) for i, x in desc.issues if i == conv.EXPOSURE_CONTROL]  # not the view's own
            self.check_none(desc, self.of_control(X.NO_EXPOSURE, X.VIEW))

    def test_another_physical_scale(self):
        for changes, why in (({4: 0}, X.RGB_SCALE), ({5: 3000.0}, X.OTHER_SCALE % 3000),
                             ({4: 2}, X.UNKNOWN % ("type of physical scale", 2))):
            self.check_none(self.described(changes), self.of_control(X.NO_EXPOSURE, why))

    def test_a_parameter_of_the_control_that_cannot_be_used(self):
        for value in (pblock.Animated(3), math.nan, (1.0, 0.0, 0.0), MISSING, DAMAGED):
            for pid, what, more in ((4, "type of physical scale", {}), (5, "physical scale", {}),
                                    (6, "choice of the exposure value", {}), (8, "exposure compensation", {}),
                                    (7, "global exposure value", {6: 1})):
                with self.subTest(value=value, pid=pid):
                    self.check_none(self.described({pid: value, **more}),
                                    self.of_control(X.NO_EXPOSURE, X.NO_NUMBER % what))
        self.check_none(self.described({6: 2}),
                        self.of_control(X.NO_EXPOSURE, X.UNKNOWN % ("choice of the exposure value", 2)))
        self.assertIsNotNone(self.described({7: pblock.Animated(3)}).view_exposure)  # no camera here gets it

    def test_a_parameter_that_only_some_cameras_need(self):
        """The compensation is for a Physical camera's own value: a Free camera keeps the global one, and the line says
        so whichever comes first."""
        own = {C.CLASS: C.PHYSICAL, "exposure_gain": 1, "exposure_value": 6.0, "balance": (0, 0, 6500.0, None),
               "edges": (0, 1.0)}
        block = _changed(E._renderer_block(self.scene, self.control, 0, 0), {8: pblock.Animated(3)})
        for order in (("free", "own"), ("own", "free")):
            cds = [C.CameraDescription((key, None), key) for key in order]
            for i, cd in enumerate(cds):
                cd.users.append(i)
            with mock.patch.object(E, "_renderer_block", return_value=block):
                got = X.expose(self.scene, self.env, cds, {"free": {C.CLASS: C.FREE}, "own": own}, True)
            self.assertEqual(got, ([], [X.OF % (NAME, X.SOME % X.NO_NUMBER % "exposure compensation")]))
            self.assertEqual({cd.name: (cd.exposure, cd.exposure_source) for cd in cds},
                             {"free": (math.log2(526.49) - 9.5, NAME), "own": (None, "")})

    def test_a_parameter_of_the_camera_that_cannot_be_used(self):
        """Each camera's line, the scene's exposure left alone."""
        manual = {22: 0, 12: 0, 13: 0.01, 23: 100.0, 6: 8.0}
        for changes, why in (
                ({22: 1, 24: pblock.Animated(3)}, X.NO_NUMBER % "exposure value"),
                ({22: pblock.Animated(3)}, X.NO_NUMBER % "exposure gain type"),
                ({22: 5}, X.NO_NUMBER % "exposure gain type"),
                ({**manual, 6: pblock.Animated(3)}, X.NO_NUMBER % "f-number"),
                ({**manual, 13: math.nan}, X.NO_NUMBER % "exposure time"),
                ({**manual, 12: 9}, X.NO_NUMBER % "exposure time"), ({**manual, 23: MISSING}, X.NO_NUMBER % "ISO"),
                ({**manual, 23: DAMAGED}, X.NO_NUMBER % "ISO"), ({22: 1, 24: DAMAGED}, X.NO_NUMBER % "exposure value"),
                ({**manual, 23: 0.0}, X.NO_VALUE % (8, 0.01, 0)), ({**manual, 13: -1.0}, X.NO_VALUE % (8, -1, 100))):
            with self.subTest(changes=changes):
                desc = self.described(camera=changes)
                self.assertEqual((self.exposures(desc), desc.view_exposure), ({MANUAL: None, TARGET: None}, None))
                lines = [x for x in self.lines(desc) if "f_number" not in x[1]]  # depth of field's: read_params
                self.assertEqual(lines, [(name, "camera: " + X.NO_EXPOSURE % why) for name in (MANUAL, TARGET)])

    def test_a_control_that_cannot_be_read(self):
        with mock.patch.object(X.environment, "_renderer_block", return_value=None):
            self.assertEqual(X.expose(self.scene, self.env, [], {}, True),
                             ([], [X.OF % (NAME, X.NO_EXPOSURE % X.ELSEWHERE)]))
        with mock.patch.object(X.environment, "_renderer_block", side_effect=X.ChunkError("cut")):
            self.assertEqual(X.expose(self.scene, self.env, [], {}, True), ([], [X.UNREAD % "cut"]))
        with mock.patch.object(self.scene, "entry", return_value=None):
            self.assertEqual(X.expose(self.scene, self.env, [], {}, True),
                             ([], [X.UNREAD % ("object %d has no class" % self.control)]))

    def test_the_white_balance(self):
        """Whose counts: the camera's own; under the global value the control's for a camera of type custom or
        illuminant 3."""
        own = [(name, "camera: " + X.WHITE_BALANCE % "%s") for name in (MANUAL, TARGET)]
        day, warm = {25: 0, 26: 0}, {12: 1, 15: 3000.0}
        for control, camera, shown in (
                ({}, day, None), (warm, day, None), ({6: 1, **warm}, day, None),
                ({}, {25: 1, 27: 6500.0}, None), ({}, {25: 0, 26: 4}, "illuminant 4"),
                ({}, {25: 1, 27: pblock.Animated(3)}, "not known"), ({}, {25: 9}, "not known"),
                ({}, {25: 2, 28: (1.0, 1.0, 1.0, 1.0)}, None), ({}, {25: 2, 28: math.nan}, "not known"),
                ({}, {25: 1, 27: DAMAGED}, "not known"),
                ({}, {25: 2, 28: (0.8, 0.6, 0.4, 1.0)}, "color 0.8, 0.6, 0.4"),
                (warm, {25: 0, 26: 3}, "illuminant 3"), ({6: 1, **warm}, {25: 1, 27: 5000.0}, "5000 K")):
            with self.subTest(control=control, camera=camera):
                desc = self.described(control, camera)
                self.assertIsNotNone(desc.view_exposure)
                self.assertEqual(self.lines(desc), [(n, x % shown) for n, x in own] if shown else [])
        for camera in ({25: 2}, {25: 0, 26: 3}):
            self.assertEqual(self.lines(self.described({6: 1, **warm}, camera)),
                             [self.of_control(X.WHITE_BALANCE, "3000 K")])
        for values, line in (({C.CLASS: C.FREE}, True), ({C.CLASS: C.VRAY, "exposure": 0}, True),
                             ({C.CLASS: C.VRAY, "exposure": 1}, False)):
            cd = C.CameraDescription(("base", None), "Cam")
            cd.users.append(5)
            block = _changed(E._renderer_block(self.scene, self.control, 0, 0), warm)
            with mock.patch.object(E, "_renderer_block", return_value=block):
                self.assertEqual(X.expose(self.scene, self.env, [cd], {"base": values}, True),
                                 ([], [X.OF % (NAME, X.WHITE_BALANCE % "3000 K")] if line else []))

    def test_vignetting(self):
        day = {25: 0, 26: 0}
        own = [(name, "camera: " + C.VIGNETTING % 0.5) for name in (MANUAL, TARGET)]
        for control, camera, want in (
                ({18: 1}, {}, []), ({}, {29: 1, 30: 0.5}, own), ({}, {29: 1, 30: 0.0}, []), ({}, {30: 0.5}, []),
                ({6: 1}, {29: 1}, []), ({6: 1, 18: 1, 19: 0.5}, {}, [self.of_control(C.VIGNETTING, 0.5)]),
                ({6: 1, 18: pblock.Animated(3)}, {}, [self.of_control(X.VIGNETTING)]),
                ({}, {29: 1, 30: pblock.Animated(3)}, [(n, "camera: " + X.VIGNETTING) for n in (MANUAL, TARGET)])):
            with self.subTest(control=control, camera=camera):
                self.assertEqual(self.lines(self.described(control, {**day, **camera})), want)


class VRayControl(Fixture):
    """The active view looks through FixtureVEFree; the control is in mode 105, FixtureVEPicked in 51."""
    FILE = "exposure_vray"
    FREE, PHYSICAL, PICK, OFF = "FixtureVEFree", "FixtureVEPhysical", "FixtureVEPicked", "FixtureVEOff"
    BALANCE = X.WHITE_BALANCE % "color 1, 0.8, 0.6"  # the control's own

    def factors(self, desc, factor):
        """The scene camera's and the Physical camera's exposure is factor within 0.1 %, FixtureVEOff has none."""
        found = self.exposures(desc)
        for name in (self.FREE, self.PHYSICAL):
            self.assertAlmostEqual(2.0 ** found[name] / factor, 1.0, delta=1e-3, msg=name)
        self.assertIsNone(found[self.OFF])
        self.assertEqual(desc.view_exposure, found[self.FREE])
        self.assertEqual([cd.exposure_source for cd in desc.cameras.values()],
                         ["VRay Exposure Control" if name in (self.FREE, self.PHYSICAL) else "" for name in found])
        return found

    def alone(self, desc, *lines):
        """The picked camera's exposure is its own, the control's lines these."""
        self.assertAlmostEqual(self.exposures(desc)[self.PICK], math.log2(0.63662), places=4)
        self.assertEqual(self.lines(desc), [self.of_control(x) for x in lines])

    def refused(self, desc, why, vray=True):
        """No exposure from the control, one line of its own; vray: the VRayPhysicalCameras are as saved."""
        found = self.exposures(desc)
        self.assertEqual((found[self.FREE], found[self.PHYSICAL], desc.view_exposure), (None,) * 3)
        if vray:
            self.assertAlmostEqual(found[self.PICK], math.log2(0.63662), places=4)
            self.assertIsNone(found[self.OFF])
        self.assertEqual({cd.exposure_source for cd in desc.cameras.values()}, {""})
        self.assertIn(self.of_control(X.NO_EXPOSURE, why), self.lines(desc))
        self.assertEqual(len([x for x in self.lines(desc) if x[0] == conv.EXPOSURE_CONTROL]), 1)

    def test_the_renders_of_v_ray(self):
        """Each mode's factor in the sidecar, the mean of its channels; the picked camera's white balance is
        neutral."""
        path = os.path.join(support.ROOT, "tests", "fixtures", self.FILE + ".measured.jsonl")
        with open(path, encoding="ascii") as f:
            factors = {r["mode"]: r["factor"] for r in map(json.loads, f)}
        self.assertEqual(sorted(factors), [105, 106, 107])
        for mode, factor in factors.items():
            with self.subTest(mode):
                desc = self.described({50: mode})
                self.factors(desc, factor)
                self.alone(desc, *([] if mode == 105 else [self.BALANCE]))

    def test_the_report(self):
        text = report.gather(self.described()).text()
        self.assertIn("; scene camera: FixtureVEFree; exposure: -0.651496 (VRay Exposure Control); other cameras' "
                      "exposures, not applied: FixtureVEOff none\n", text)

    def test_other_values(self):
        """The rows of docs/FORMAT.md: a new control (0.031085), and mode 106 at the exposure values tried."""
        new = {50: 107, 1: 200.0, 2: 8.0, 3: 100.0, 54: (0.775568, 0.922032, 1.0)}
        desc = self.described(new)
        self.factors(desc, 0.031085)
        self.alone(desc, X.WHITE_BALANCE % "color 0.775568, 0.922032, 1")
        for ev in (-6.0, 0.0, 3.0, 12.0):
            self.factors(self.described({50: 106, 52: ev}), 0.093897 * 2.0 ** -ev)

    def test_a_physical_camera_s_own_value_does_not_count(self):
        for changes in ({24: 12.0}, {22: 0, 23: 100.0}, {24: pblock.Animated(3)}, {25: 1, 27: 4000.0}, {29: 1}):
            desc = self.described(camera=changes)
            self.factors(desc, 0.63662)
            self.alone(desc)

    def test_a_v_ray_camera_in_the_view(self):
        """Its own exposure when that is on, none when it is off."""
        nodes = {self.scene.node(i).name: i for i in self.scene.walk()}
        for name, want in ((self.PICK, math.log2(0.63662)), (self.OFF, None)):
            desc = self.described(views=C.SavedViews([(C.CAMERA_VIEW, nodes[name])], 0))
            self.assertEqual(desc.camera, nodes[name])
            if want is None:
                self.assertIsNone(desc.view_exposure)
            else:
                self.assertAlmostEqual(desc.view_exposure, want, places=4)

    def test_the_other_cameras(self):
        """The control's for a Free and a Target camera, never for a VRayPhysicalCamera."""
        block = _changed(E._renderer_block(self.scene, self.control, 0, 1), {50: 106, 52: 0.0, 54: (1.0, 1.0, 1.0)})
        for values, want in (({C.CLASS: C.FREE}, True), ({C.CLASS: C.TARGET}, True),
                             ({C.CLASS: C.VRAY, "exposure": 0}, False), ({C.CLASS: C.VRAY, "exposure": 1}, False)):
            cd = C.CameraDescription(("base", None), "Cam")
            cd.users.append(5)
            with mock.patch.object(E, "_renderer_block", return_value=block):
                self.assertEqual(X.expose(self.scene, self.env, [cd], {"base": values}, True), ([], []))
            self.assertEqual((cd.exposure, cd.exposure_source),
                             (math.log2(0.093897), "VRay Exposure Control") if want else (None, ""), values)

    def test_no_camera_picked(self):
        """The default pixel of mode 107, whatever the control's own settings."""
        desc = self.described({51: pblock.Reference(None)})
        self.factors(desc, 0.031085)
        self.alone(desc, self.BALANCE)

    def test_the_picked_camera_s_settings(self):
        """Its exposure mode and lens count, its white balance is a line, its vignetting none of the control's."""
        lens = (1.0 - 40.0 / 200.0) ** 2
        desc = self.described(camera={10: 2, 56: 9.0}, family=C.VRAY)
        self.assertAlmostEqual(2.0 ** desc.view_exposure, 1250.0 / math.pi * 2.0 ** -9.0 * lens, places=5)
        desc = self.described(camera={10: 0}, family=C.VRAY)
        self.assertEqual((set(self.exposures(desc).values()), desc.view_exposure, self.lines(desc)), ({None}, None, []))
        tinted = self.described(camera={10: 1, 19: (0.8, 0.6, 0.4), 11: 1}, family=C.VRAY)
        self.assertEqual([x for x in self.lines(tinted) if x[0] == conv.EXPOSURE_CONTROL],
                         [self.of_control(X.WHITE_BALANCE, "color 0.8, 0.6, 0.4")])

    def test_a_picked_camera_that_gives_none(self):
        nodes = {self.scene.node(i).name: i for i in self.scene.walk()}
        for name in (self.FREE, self.PHYSICAL, "FixtureVEBox"):
            self.refused(self.described({51: pblock.Reference(nodes[name])}), X.PICK_OTHER)
        self.refused(self.described({51: pblock.Reference(999999)}), X.PICK_OTHER)
        for value in (MISSING, DAMAGED, pblock.Animated(3)):
            self.refused(self.described({51: value}), X.PICK_UNREAD)
        for kind in (C.CINEMATIC, C.VIDEO):
            self.refused(self.described(camera={10: 2, 13: kind}, family=C.VRAY), X.PICK_MOVING, vray=False)
        for changes in ({10: 1, 2: 0.0}, {10: 7}, {10: 1, 13: 9}):
            self.refused(self.described(camera=changes, family=C.VRAY), X.PICK_NONE, vray=False)

    def test_a_picked_camera_lost_in_a_damaged_block(self):
        real = E._renderer_block

        def lost(*args):
            block = real(*args)
            if args[1] == self.control:
                block = _changed(block, {51: pblock.Reference(None)})
                block.issues = ("parameter 51: object index 9999 outside the 99 objects",)
            return block

        with mock.patch.object(E, "_renderer_block", lost):
            self.refused(conv.describe(self.scene, 0.001, views=self.views), X.PICK_UNREAD)

    def test_another_mode(self):
        for mode in (0, 104, 108, 109, 110):
            self.refused(self.described({50: mode}), X.MODE % mode)

    def test_a_parameter_that_cannot_be_used(self):
        for value in (pblock.Animated(3), math.nan, MISSING, DAMAGED):
            for pid, what, mode in ((50, "mode", None), (52, "exposure value", 106), (1, "shutter speed", 107),
                                    (2, "f-number", 107), (3, "ISO", 107)):
                with self.subTest(value=value, pid=pid):
                    self.refused(self.described({**({50: mode} if mode else {}), pid: value}), X.NO_NUMBER % what)
            desc = self.described({50: 106, 54: value})
            self.assertIsNotNone(desc.view_exposure)
            self.assertEqual(self.lines(desc), [self.of_control(X.WHITE_BALANCE, "not known")])
        self.refused(self.described({50: 107, 3: 0.0}), X.NO_SETTINGS % (0, 60, 5.6))

    def test_out_of_blender_s_range(self):
        desc = self.described({50: 106, 52: 50.0, 54: (1.0, 1.0, 1.0)})
        self.assertEqual(desc.view_exposure, -32.0)
        clamped = "camera: " + C.EXPOSURE_CLAMPED % (math.log2(0.093897) - 50.0, -32.0)
        self.assertEqual(self.lines(desc), [(name, clamped) for name in (self.FREE, self.PHYSICAL)])

    def test_another_renderer_or_view(self):
        with mock.patch("%s.convert.tonemap.read" % support._PKG, return_value=(None, [])):
            self.refused(self.described(renderer=classids.CORONA_RENDERER, renderer_name="Corona"),
                         X.RENDERER % "Corona")
            self.refused(self.described(renderer=classids.SCANLINE_RENDERER, renderer_name="Scanline Renderer"),
                         X.RENDERER % "Scanline Renderer")
        self.refused(self.described(views=C.SavedViews([(7, None)], 0)), X.VIEW)

    def test_a_control_that_is_not_active(self):
        with self.inactive():
            desc = self.described()
        self.assertEqual((desc.view_exposure, self.lines(desc)), (None, []))


if __name__ == "__main__":
    unittest.main()
