# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/tonemap.py, the exposure of Corona's tone mapping: the chains of the fixtures corona_lights
and corona_environment, changed one parameter at a time, against the Corona 12 renders of docs/FORMAT.md ("Corona
lights, measured"); what describe() asks it and which exposure the scene gets. No Blender.

    python -I -m unittest discover tests
"""
import contextlib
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
T = importlib.import_module(support._PKG + ".convert.tonemap")
report = importlib.import_module(support._PKG + ".convert.report")
walk = importlib.import_module(support._PKG + ".convert.scene.walk")
cfb = importlib.import_module(support._PKG + ".reader.cfb")
pblock = importlib.import_module(support._PKG + ".reader.pblock")
reader_scene = importlib.import_module(support._PKG + ".reader.scene")

FIXTURES = os.path.join(support.ROOT, "tests", "fixtures")
RENDERER, SIMPLE, PHOTOGRAPHIC, WHITE, TINT, CONTRAST, SATURATION, ACES, REINHARD, FILMIC = (
    0, 1002, 1014, 1010, 1004, 1000, 1007, 1019, 1006, 1003)  # the ids of the blocks
DEFAULTS = {(WHITE, 333): 6500.0, (TINT, 891): 0.0, (CONTRAST, 339): 1.0, (SATURATION, 348): 0.0}
SIMPLE_SOURCE, PHOTOGRAPHIC_SOURCE = "Corona's Simple Exposure", "Corona's Photographic Exposure"
REINHARD_LINE = T.LEFT_OUT % "Reinhard (highlight compression 2.5)"


def _open(name):
    with cfb.CompoundFile(os.path.join(FIXTURES, name + ".max")) as cf:
        return reader_scene.Scene.from_file(cf)


@contextlib.contextmanager
def _held(changes):
    """The parameters of blocks changed: {(block id, parameter id): a value, a function of the Param, None (not
    stored)}."""
    param = pblock.ParamBlock2.param

    def changed(block, pid):
        p = param(block, pid)
        if (block.block_id, pid) not in changes:
            return p
        new = changes[block.block_id, pid]
        return new if new is None else new(p) if callable(new) else p._replace(values=(new,))

    with mock.patch.object(pblock.ParamBlock2, "param", changed):
        yield


def _damaged(p):
    return p._replace(values=None, raw=b"", error="cut")


class Chain(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lights, cls.day = _open("corona_lights"), _open("corona_environment")

    def read(self, changes=None, scene=None, **asked):
        scene = scene or self.lights
        env = E.read(scene)[0]
        with _held({**(DEFAULTS if scene is self.lights else {}), **(changes or {})}):
            return T.read(scene, env, **asked)

    def day_read(self, changes=None, **asked):
        return self.read(changes, self.day, **asked)

    def object_of(self, scene, class_id):
        return next(i for i in range(len(scene)) if scene.is_a(i, classids.SC_REF_TARGET, class_id))

    def test_the_fixtures(self):
        exposure, issues = T.read(self.lights, E.read(self.lights)[0])
        self.assertEqual((exposure, issues), ((1.5, SIMPLE_SOURCE), [T.LEFT_OUT % (
            "White Balance 5000 K, Green-Magenta Tint 0.1, Contrast 2, Saturation 0.3")]))
        exposure, issues = self.day_read()
        self.assertAlmostEqual(exposure.stops, math.log2(0.58078), places=4)
        self.assertEqual((exposure.source, issues), (PHOTOGRAPHIC_SOURCE, [REINHARD_LINE]))

    def test_the_chain_is_the_oracle_s(self):
        """The oracle lists the operators last to first."""
        for name, scene in (("corona_lights", self.lights), ("corona_environment", self.day)):
            with open(os.path.join(FIXTURES, name + ".oracle.json"), encoding="ascii") as f:
                want = [tuple(op["class_id"]) for op in json.load(f)["renderer"]["operators"]]
            block = E._renderer_block(scene, E.read(scene)[0].renderer_index, 0, 0)
            found, broken = T._chain(scene, T._link(block, T.PIPELINE, ""))
            self.assertEqual([tuple("0x%08x" % x for x in op.class_id) for op in found[::-1]],
                             [tuple(x.lower() for x in pair) for pair in want], name)
            self.assertIsNone(broken)

    def test_a_new_scene_s_chain_gives_no_line(self):
        self.assertEqual(self.read({(SIMPLE, 340): 0.0}), ((0.0, SIMPLE_SOURCE), []))

    def test_the_renders_of_corona_12(self):
        """Pixel / 0.5 of docs/FORMAT.md's table."""
        for iso, f_stop, shutter, factor in ((100, 16, 50, 0.044466), (200, 16, 50, 0.088932), (100, 8, 50, 0.17786),
                                             (100, 5.6, 50, 0.36299), (100, 16, 25, 0.088932),
                                             (400, 5.6, 125, 0.58078)):
            exposure, _issues = self.day_read({(RENDERER, T.ISO): float(iso), (RENDERER, T.F_STOP): float(f_stop),
                                               (RENDERER, T.SHUTTER): float(shutter)})
            self.assertAlmostEqual(2.0 ** exposure.stops / factor, 1.0, delta=2e-4, msg=str((iso, f_stop, shutter)))

    def test_two_exposures_add_their_stops(self):
        """Photographic Exposure at 100, 16, 50, then Simple Exposure +1: 0.088932 (docs/FORMAT.md)."""
        simple = _open("corona_lights")
        at = self.object_of(simple, classids.CORONA_WHITE_BALANCE)
        entry = simple.entry(at)
        photographic = types.SimpleNamespace(superclass=entry.superclass, name="PhotographicExposureOperatorPlugin",
                                             class_id=classids.CORONA_PHOTOGRAPHIC_EXPOSURE)
        real = simple.entry
        with mock.patch.object(simple, "entry", lambda i: photographic if i == at else real(i)):
            exposure, issues = self.read({(SIMPLE, 340): 1.0, (RENDERER, T.ISO): 100.0, (RENDERER, T.F_STOP): 16.0,
                                          (RENDERER, T.SHUTTER): 50.0}, simple)
        self.assertAlmostEqual(2.0 ** exposure.stops, 0.088932, places=5)
        self.assertEqual(exposure.source, "Corona's Simple Exposure and Photographic Exposure")
        self.assertEqual(len(issues), 1)  # the operators this scene changes

    def test_an_operator_that_is_off_is_absent(self):
        self.assertEqual(self.read({(SIMPLE, T.SWITCH): 0}), (None, []))
        self.assertEqual(self.read({(CONTRAST, 339): 3.0, (CONTRAST, T.SWITCH): 0}), ((1.5, SIMPLE_SOURCE), []))
        self.assertEqual(self.day_read({(FILMIC, T.SWITCH): 1})[1], [T.LEFT_OUT % (
            "Filmic (highlight compression 0.3, rich shadows 0.2), Reinhard (highlight compression 2.5)")])

    def test_tone_mapping_off_another_renderer_no_environment(self):
        self.assertEqual(self.read({(RENDERER, T.ENABLED): 0, (CONTRAST, 339): 3.0}), (None, []))
        env = E.read(self.lights)[0]
        self.assertEqual(T.read(self.lights, env._replace(renderer=classids.VRAY_RENDERER)), (None, []))
        self.assertEqual(T.read(self.lights, None), (None, []))

    def test_an_empty_chain(self):
        self.assertEqual(self.read({(RENDERER, T.PIPELINE): pblock.Reference(None)}), (None, []))

    def test_a_loop_and_a_chain_past_the_limit(self):
        last = self.object_of(self.lights, classids.CORONA_ACES_OT)
        self.assertEqual(self.read({(SIMPLE, T.PREVIOUS): pblock.Reference(last)}),
                         (None, [T.BROKEN % "AcesOtOperatorPlugin comes twice"]))
        own = self.object_of(self.lights, classids.CORONA_SIMPLE_EXPOSURE)
        self.assertEqual(self.read({(SIMPLE, T.PREVIOUS): pblock.Reference(own)}),
                         (None, [T.BROKEN % "SimpleExposureOperatorPlugin comes twice"]))
        with mock.patch.object(T, "MAX_OPERATORS", 5):
            self.assertEqual(self.read(), (None, [T.BROKEN % "more than 5 operators"]))
        with mock.patch.object(T, "MAX_OPERATORS", 6):
            self.assertEqual(self.read(), ((1.5, SIMPLE_SOURCE), []))

    def test_a_chain_that_cannot_be_read(self):
        """No exposure: an operator lost behind the break may be one. What was read is still named."""
        why = T.NO_LINK % "ContrastOperatorPlugin"
        for link in (_damaged, None, lambda p: p._replace(type=T.FLOAT)):
            self.assertEqual(self.read({(CONTRAST, T.PREVIOUS): link, (SATURATION, 348): 0.5}),
                             (None, [T.BROKEN % why, T.LEFT_OUT % "Saturation 0.5"]))
        node = next(i for i in range(len(self.lights)) if self.lights.is_a(i, classids.SC_BASENODE, classids.NODE))
        self.assertEqual(self.read({(CONTRAST, T.PREVIOUS): pblock.Reference(node)}),
                         (None, [T.BROKEN % ("object %d is no operator" % node)]))
        self.assertEqual(self.read({(RENDERER, T.PIPELINE): _damaged}),
                         (None, [T.UNREAD % T.ELSEWHERE % "tone-mapping operators"]))

    def test_a_reference_lost_behind_a_damaged_entry(self):
        block = pblock.ParamBlock2(1000, 1, 0, {T.PREVIOUS: pblock.Param(
            T.PREVIOUS, T.TARGET, 0, (pblock.Reference(None),), None, None)},
            ["block references and controllers after parameter 339 unresolved"])
        with self.assertRaisesRegex(T.ChunkError, "lost"):
            T._link(block, T.PREVIOUS, "lost")

    def test_an_index_outside_the_file(self):
        """The reader gives an empty reference and an issue: not the start of the chain."""
        real = pblock.ParamBlock2.from_chunk

        def outside(*args):
            block = real(*args)
            if block.block_id == SIMPLE:
                block.issues = (*block.issues, "parameter 10001: object index 9999 outside the 99 objects")
            return block

        with mock.patch.object(pblock.ParamBlock2, "from_chunk", outside):
            self.assertEqual(self.read(), (None, [T.BROKEN % T.NO_LINK % "SimpleExposureOperatorPlugin"]))

    def test_another_corona(self):
        """Parameters that are not there, or of another type."""
        for changes, what in (({(RENDERER, T.ENABLED): None}, "tone mapping switch"),
                              ({(RENDERER, T.ENABLED): lambda p: p._replace(type=T.FLOAT)}, "tone mapping switch"),
                              ({(RENDERER, T.PIPELINE): None}, "tone-mapping operators")):
            self.assertEqual(self.read(changes), (None, [T.UNREAD % T.ELSEWHERE % what]))
        with mock.patch.object(E, "_renderer_block", lambda *_args: None):
            self.assertEqual(self.read(), (None, [T.UNREAD % T.ELSEWHERE % "settings"]))

    def test_an_operator_that_cannot_be_read(self):
        """An exposure: none at all. Another one: its line, and the exposure."""
        self.assertEqual(self.read({(SIMPLE, 340): _damaged}),
                         (None, [T.OPERATOR % ("Simple Exposure", "the simple exposure: cut")]))
        self.assertEqual(self.read({(SIMPLE, 340): math.nan}),
                         (None, [T.OPERATOR % ("Simple Exposure", "the simple exposure is not a number")]))
        self.assertEqual(self.read({(CONTRAST, 339): _damaged}), (
            (1.5, SIMPLE_SOURCE), [T.OPERATOR % ("Contrast", "the contrast: cut")]))
        self.assertEqual(self.read({(SIMPLE, T.SWITCH): None}),
                         (None, [T.OPERATOR % ("Simple Exposure", T.ELSEWHERE % "switch")]))

    def test_an_operator_of_another_class(self):
        curves = self.object_of(self.lights, classids.CORONA_CONTRAST)
        real = self.lights.entry

        def entry(i):
            return types.SimpleNamespace(superclass=classids.SC_REF_TARGET, class_id=(1, 2), name="CurvesPlugin") \
                if i == curves else real(i)

        with mock.patch.object(self.lights, "entry", entry):
            self.assertEqual(self.read(), ((1.5, SIMPLE_SOURCE), [T.LEFT_OUT % "CurvesPlugin"]))

    def test_animated_values(self):
        """At frame 0, a line; a controller that is missing or of another kind: no exposure."""
        animated = {(SIMPLE, 340): pblock.Animated(3)}
        with mock.patch.object(T.controllers, "parameter_value", lambda _scene, i: (float(i), [])), \
                mock.patch.object(E, "_keys", lambda *_args: 2):
            self.assertEqual(self.read(animated), ((3.0, SIMPLE_SOURCE), [E.ANIMATED % "simple exposure"]))
        with mock.patch.object(T.controllers, "parameter_value", lambda *_args: ((1.0, 0.0, 0.0), [])):
            self.assertEqual(self.read(animated), (None, [T.OPERATOR % (
                "Simple Exposure", "the simple exposure: a controller of another kind")]))
        self.assertEqual(self.read({(SIMPLE, 340): pblock.Animated(None)}), (None, [T.OPERATOR % (
            "Simple Exposure", "the simple exposure: " + E.NO_CONTROLLER)]))

    def test_out_of_blender_s_range(self):
        self.assertEqual(self.read({(SIMPLE, 340): 40.0}), ((32.0, SIMPLE_SOURCE), [T.CLAMPED % (40.0, 32.0)]))
        self.assertEqual(self.read({(SIMPLE, 340): -1e30}), ((-32.0, SIMPLE_SOURCE), [T.CLAMPED % (-1e30, -32.0)]))

    def test_photographic_values_that_give_none(self):
        for pid, value, shown in ((T.ISO, 0.0, (0.0, "5.6", "0.008 s")), (T.F_STOP, -1.0, (400.0, "-1", "0.008 s")),
                                  (T.SHUTTER, 0.0, (400.0, "5.6", "not known"))):
            self.assertEqual(self.day_read({(RENDERER, pid): value}),
                             (None, [REINHARD_LINE, T.NO_EXPOSURE % T.NO_VALUES % shown]))

    def test_under_a_standard_camera_the_renderer_s_values(self):
        for family in (C.FREE, C.TARGET):
            self.assertEqual(self.day_read(camera={C.CLASS: family}), self.day_read())

    def test_under_a_physical_camera(self):
        """The renderer's ISO with the camera's f-number and time: 0.14822 at 100, f/8 and half a frame of 30, twice
        that at ISO 200, 16 times at f/2 (docs/FORMAT.md, "Where Photographic Exposure takes its values from")."""
        for iso, n, time, factor in ((100.0, 8.0, 0.5 / 30.0, 0.14822), (200.0, 8.0, 0.5 / 30.0, 0.29644),
                                     (100.0, 2.0, 0.5 / 30.0, 16 * 0.14822), (100.0, 8.0, 0.001, 0.0088932)):
            camera = {C.CLASS: C.PHYSICAL, "exposure_f_number": n, "exposure_time": time}
            exposure, issues = self.day_read({(RENDERER, T.ISO): iso}, camera=camera)
            self.assertAlmostEqual(2.0 ** exposure.stops / factor, 1.0, delta=2e-4)
            self.assertEqual(issues, [REINHARD_LINE])
        for n, time, shown in ((8.0, None, ("8", "not known")), (None, 0.01, ("not known", "0.01 s"))):  # animated
            self.assertEqual(self.day_read(camera={C.CLASS: C.PHYSICAL, "exposure_f_number": n, "exposure_time": time}),
                             (None, [REINHARD_LINE, T.NO_EXPOSURE % T.NO_VALUES % ((400.0,) + shown)]))

    def test_under_a_camera_that_is_not_built(self):
        """A CoronaCam has values of its own, and can override the tone mapping: Simple Exposure has a line."""
        self.assertEqual(self.day_read(unbuilt=True), (None, [REINHARD_LINE, T.NO_EXPOSURE % T.UNBUILT]))
        self.assertEqual(self.read(unbuilt=True), ((1.5, SIMPLE_SOURCE), [T.OVERRIDE]))
        self.assertEqual(self.read(unbuilt=True, own=True), ((1.5, SIMPLE_SOURCE), []))

    def test_under_a_v_ray_camera(self):
        """Without an exposure of its own: not measured. With one Corona's needs no line."""
        exposure, issues = self.day_read(camera={C.CLASS: C.VRAY})
        self.assertEqual((exposure, issues), (self.day_read()[0], [T.VRAY_CAMERA, REINHARD_LINE]))
        self.assertEqual(self.day_read(camera={C.CLASS: C.VRAY}, own=True), self.day_read())
        self.assertEqual(self.day_read(unbuilt=True, own=True), (None, [REINHARD_LINE]))
        for changes in ({(RENDERER, T.ENABLED): None}, {(RENDERER, T.PIPELINE): None}, {(WHITE, T.PREVIOUS): None}):
            self.assertEqual(self.read(changes, own=True), (None, []))


class PhysicalTime(unittest.TestCase):
    """A Physical camera's exposure time: seconds with the shutter units 0 and 1, frames over the frame rate with 2 and
    3 (docs/FORMAT.md)."""

    def test_units(self):
        scene = types.SimpleNamespace(ticks_per_frame=reader_scene.TICKS_PER_SECOND / 24.0)
        for held, want in (({}, 0.5 / 24.0), ({12: 0, 13: 0.02}, 0.02), ({12: 1, 13: 0.02}, 0.02),
                           ({12: 2, 15: 0.25}, 0.25 / 24.0), ({12: 3, 13: 0.02, 15: 0.25}, 0.25 / 24.0),
                           ({12: 0}, 0.001), ({12: 9}, None), ({12: pblock.Animated(1)}, None),
                           ({15: pblock.Animated(1)}, None), ({12: 0, 13: math.nan}, None)):
            block = pblock.ParamBlock2(0, 1, 0, {pid: pblock.Param(pid, 0, 0, (v,), None, None)
                                                 for pid, v in held.items()})
            got = C._physical_time(block, scene)
            if want is None:
                self.assertIsNone(got, held)
            else:
                self.assertAlmostEqual(got, want, places=12, msg=str(held))

    def test_a_damaged_value_is_not_the_default(self):
        """Neither the f-number nor a part of the shutter."""
        scene = types.SimpleNamespace(ticks_per_frame=reader_scene.TICKS_PER_SECOND / 24.0)
        for pid in (6, 12, 15):
            block = pblock.ParamBlock2(0, 1, 0, {pid: pblock.Param(pid, 0, 0, None, None, "cut")}, [])
            self.assertIsNone(C._known(block, C._PHYSICAL["f_number"]) if pid == 6 else C._physical_time(block, scene),
                              pid)

    def test_the_fixture(self):
        """exposure_control's two Physical cameras: 0.01 s, and as made half a frame."""
        scene = _open("exposure_control")
        times = [C.read_params(scene, i)[0]["exposure_time"] for i in range(len(scene))
                 if C.camera_class(scene, i) == C.PHYSICAL]
        self.assertEqual([C._known(pblock.ParamBlock2(0, 1, 0, {} if v is None else {
            6: pblock.Param(6, 0, 0, (v,), None, None)}, []), C._PHYSICAL["f_number"])
            for v in (None, 2.0, pblock.Animated(1), math.nan)], [8.0, 2.0, None, None])
        self.assertEqual([round(x, 7) for x in sorted(times)],
                         [0.01, round(0.5 * scene.ticks_per_frame / reader_scene.TICKS_PER_SECOND, 7)])


@unittest.skipIf(conv is None, "numpy missing")
class Described(unittest.TestCase):
    """What describe() asks for and which exposure the scene gets."""

    @classmethod
    def setUpClass(cls):
        cls.cameras = _open("cameras")

    def asked(self, view):
        """(camera family, unbuilt, own) describe() hands to read() with the only viewport seeing view."""
        seen = []

        def read(scene, env, camera, unbuilt, own):
            seen.append((camera and camera[C.CLASS], unbuilt, own))
            return None, ["a line"]

        with mock.patch.object(walk.tonemap, "read", read):
            desc = conv.describe(self.cameras, 0.001, views=view and C.SavedViews([view] * 2, 1))
        self.assertIn((conv.TONE_MAPPING, "a line"), desc.issues)
        return seen[0]

    def test_the_camera_of_the_view(self):
        nodes = {self.cameras.node(i).name: i for i in self.cameras.walk()}
        first = next(self.cameras.node(i).name for i in self.cameras.walk() if self.cameras.object_stack(
            self.cameras.node(i).object) and C.camera_class(self.cameras, self.cameras.node(i).object))
        self.assertEqual(first, "CamFree")
        see = C.CAMERA_VIEW
        for view, want in (((see, nodes["CamPhysical"]), (C.PHYSICAL, False, False)),
                           ((see, nodes["CamVRay"]), (C.VRAY, False, True)),
                           ((see, nodes["CamTarget"]), (C.TARGET, False, False)),
                           ((see, 999999), (C.FREE, True, False)), ((see, None), (C.FREE, True, False)),
                           ((7, None), (C.FREE, False, False)), ((None, None), (C.FREE, False, False)),
                           (None, (C.FREE, False, False))):
            self.assertEqual(self.asked(view), want, view)

    def test_a_first_camera_that_is_physical(self):
        """No view stored: the scene camera is the first, and its values are used."""
        with mock.patch.object(walk.tonemap, "read", return_value=(None, [])) as read:
            conv.describe(_open("exposure_control"), 0.001)
        _scene, _env, camera, unbuilt, own = read.call_args[0]
        self.assertEqual((camera[C.CLASS], unbuilt, own), (C.PHYSICAL, False, False))
        self.assertIsNotNone(camera["exposure_time"])

    def test_which_exposure_the_scene_gets(self):
        desc = conv.read(os.path.join(FIXTURES, "corona_lights.max"))
        self.assertEqual((desc.camera_exposure, desc.view_exposure), (None, 1.5))
        desc.exposure = desc.exposure._replace(stops=0.0)
        self.assertIsNone(desc.view_exposure)  # no camera, nothing set in Corona: the scene's is kept
        for own, want in ((None, 0.0), (-2.0, -2.0), (0.0, 0.0)):
            cd = C.CameraDescription("k", "Cam", exposure=own)
            cd.users.append(desc.nodes[0].index)
            desc.cameras, desc.camera = {"k": cd}, desc.nodes[0].index
            self.assertEqual(desc.view_exposure, want)
        desc.exposure = None
        self.assertEqual(desc.view_exposure, 0.0)

    def test_the_report_names_the_source(self):
        desc = conv.read(os.path.join(FIXTURES, "corona_lights.max"))

        def line():
            return next(x for x in report.gather(desc).text().split("\n") if x.startswith("Render size: "))

        start = "Render size: 640 x 480%s; scene camera: %s; exposure: "
        nobody = start % (report.NOT_APPLIED, "none")
        self.assertEqual(line(), nobody + "1.5 (Corona's Simple Exposure)")
        corona, desc.exposure = desc.exposure, desc.exposure._replace(stops=0.0)
        self.assertEqual(line(), nobody + "0 (Corona's Simple Exposure)" + report.NO_STOPS)
        desc.exposure = corona
        for node, own in zip(desc.nodes, (None, None, 0.5)):  # the scene camera, one without an exposure, one with
            cd = desc.cameras[node.index] = C.CameraDescription(node.index, node.name, exposure=own)
            cd.users.append(node.index)
        desc.camera, other = desc.nodes[0].index, desc.nodes[2].name
        seen = start % ("", desc.nodes[0].name)
        others = "; other cameras' exposures, not applied: %s 0.5" % other
        self.assertEqual(line(), seen + "1.5 (Corona's Simple Exposure)" + others)
        desc.cameras[desc.camera].exposure = -2.0
        self.assertEqual(line(), seen + "-2 (its own, in place of Corona's Simple Exposure)" + others)
        desc.render = None  # not stored
        desc.camera, desc.cameras = None, {}
        self.assertIn("Render size: %s; scene camera: none; exposure: 1.5 (Corona's Simple Exposure)"
                      % report.NO_RENDER_SIZE, report.gather(desc).text())


if __name__ == "__main__":
    unittest.main()
