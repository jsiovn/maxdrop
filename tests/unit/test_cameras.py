# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/cameras.py. No Blender.

Every camera of every fixture against its oracle: the horizontal field of view 3ds Max renders with (the oracle's
EvalCameraState, docs/ORACLE.md) within 0.05 degrees. The cameras fixture (tools/fixtures/cameras.ms) against what its
script sets: sensor, lens, shift, clipping, orthographic width, the render size and the scene camera (the oracle's
render camera). The exposure fixture (tools/fixtures/exposure.ms): each camera's exposure in stops (docs/FORMAT.md,
"In Blender"), f-number and depth of field. The rules against values 3ds Max and V-Ray computed while probing
(docs/FORMAT.md, "Cameras", "Exposure factor"); hand-made values, blocks and chunks for the issues and damaged input.
"""
import importlib
import math
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIXTURES = os.path.join(ROOT, "tests", "fixtures")

_PKG = "maxdrop_lights_test"  # the package lights_support.py makes: maxdrop/__init__.py (bpy) never runs
if _PKG not in sys.modules:
    _pkg = types.ModuleType(_PKG)
    _pkg.__path__ = [os.path.join(ROOT, "maxdrop")]
    sys.modules[_PKG] = _pkg
cameras = importlib.import_module(_PKG + ".convert.cameras")
report = importlib.import_module(_PKG + ".convert.report")
cfb = importlib.import_module(_PKG + ".reader.cfb")
classids = importlib.import_module(_PKG + ".reader.classids")
pblock = importlib.import_module(_PKG + ".reader.pblock")
scene_reader = importlib.import_module(_PKG + ".reader.scene")
try:
    import numpy  # noqa: F401  convert.scene needs it for meshes
    conv = importlib.import_module(_PKG + ".convert.scene")
except ImportError:
    conv = None
_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.convert_scene_support import _placed_oracle  # noqa: E402 (after the loader)

C = cameras
FOV_TOLERANCE = 0.05  # degrees


def physical(**changes):
    v = {C.CLASS: C.PHYSICAL, "ortho": False}
    v.update({name: default for name, (_pid, default) in C._PHYSICAL.items()})
    v.update(changes)
    return v


def vray(**changes):
    v = {C.CLASS: C.VRAY, "ortho": False, "breathing": 1.0, "white_balance": C._WHITE_BALANCE[1], "frame_rate": 30.0}
    v.update({name: default for name, (_pid, default) in C._VRAY.items()})
    v.update(changes)
    return v


def standard(family=C.FREE, **changes):
    v = {C.CLASS: family, "ortho": False, "clip": False}
    v.update({name: default for name, (_index, default) in C._OLD.items()})
    v.update(changes)
    return v


def degrees(values, mm=1.0, target=None):
    return math.degrees(C.horizontal_fov(values, mm, target))


class Rules(unittest.TestCase):
    """Fields of view 3ds Max 2020 reported (Physical's fov, EvalCameraState) while probing."""

    def test_physical_lens_breathing(self):
        self.assertAlmostEqual(degrees(physical()), 48.112, places=3)  # 40 mm at 5000 mm, breathing 1
        self.assertAlmostEqual(degrees(physical(breathing=0.5)), 48.2832, places=3)
        self.assertAlmostEqual(degrees(physical(breathing=0.0)), 48.4555, places=3)
        self.assertAlmostEqual(degrees(physical(target_distance=1000.0)), 46.7287, places=3)
        self.assertAlmostEqual(degrees(physical(target_distance=1000.0, zoom=1.5)), 32.1328, places=3)
        self.assertAlmostEqual(degrees(physical(specify_focus=1, focus=2000.0)), 47.595, places=3)

    def test_the_focus_distance_is_in_file_units(self):
        # 100 cm = 1000 mm: as 1000 in a millimeter scene
        self.assertAlmostEqual(degrees(physical(target_distance=100.0), mm=10.0), 46.7287, places=3)
        self.assertAlmostEqual(degrees(vray(target_distance=100.0), mm=10.0), 46.7287, places=3)

    def test_a_specified_fov_takes_no_zoom_or_breathing(self):
        self.assertAlmostEqual(degrees(physical(specify_fov=1, fov_degrees=70.0, zoom=1.5)), 70.0)
        self.assertAlmostEqual(degrees(vray(specify_fov=1, fov_degrees=60.0, zoom=1.5)), 60.0)

    def test_vray_renders_the_focused_image_distance(self):
        self.assertAlmostEqual(degrees(vray()), 39.5977, places=3)  # 40 mm at the default 200 mm
        self.assertAlmostEqual(degrees(vray(target_distance=1000.0)), 46.7287, places=3)
        self.assertAlmostEqual(degrees(vray(target_distance=100000.0)), 48.4383, places=3)

    def test_a_targeted_camera_focuses_at_its_target(self):
        values = physical(targeted=1, target_distance=2376.92, focal=24.0)
        self.assertAlmostEqual(degrees(values, target=2922.33), 73.2867, places=3)
        self.assertAlmostEqual(degrees(physical(targeted=0, target_distance=2922.33, focal=24.0), target=10.0),
                               73.2867, places=3)

    def test_a_focus_inside_the_focal_length_takes_no_breathing(self):
        issues = []
        fov = C.horizontal_fov(physical(target_distance=30.0), 1.0, None, issues)
        self.assertAlmostEqual(math.degrees(fov), 48.4555, places=3)
        self.assertEqual(issues, [C.NO_FOCUS % (30.0, 40.0)])

    def test_lens_sensor_and_shift(self):
        cd, issues = C.describe("k", "Cam", physical(specify_fov=1, fov_degrees=90.0, shift_x=0.1, shift_y=-0.15))
        self.assertEqual(issues, [])
        self.assertAlmostEqual(cd.lens, 18.0)
        self.assertEqual((cd.sensor, cd.shift_x, cd.shift_y, cd.kind), (36.0, -0.1, 0.15, C.PERSP))
        cd, _issues = C.describe("k", "Cam", standard(fov=math.radians(60.0)))
        self.assertAlmostEqual(cd.lens, 18.0 / math.tan(math.radians(30.0)))
        self.assertEqual((cd.sensor, cd.shift_x, cd.clip_start), (36.0, 0.0, None))

    def test_orthographic_width(self):
        cd, _issues = C.describe("k", "Cam", standard(fov=math.radians(45.0), ortho=True, target_distance=2500.0),
                                 meters=0.001)
        self.assertEqual(cd.kind, C.ORTHO)
        self.assertAlmostEqual(cd.ortho_scale, 2 * 2.5 * math.tan(math.radians(22.5)))
        cd, _issues = C.describe("k", "Cam", standard(C.TARGET, fov=math.radians(50.0), ortho=True), meters=0.001,
                                 target=4000.0)
        self.assertAlmostEqual(cd.ortho_scale, 8.0 * math.tan(math.radians(25.0)))
        self.assertTrue(C.uses_target(standard(ortho=True)))
        self.assertFalse(C.uses_target(standard()))
        self.assertTrue(C.uses_target(vray()))
        self.assertFalse(C.uses_target(vray(specify_fov=1, exposure=0)))
        self.assertFalse(C.uses_target(physical(specify_fov=1)))
        # a specified FOV still focuses at the target: the exposure and the depth of field take its distance
        self.assertTrue(C.uses_target(vray(specify_fov=1)))
        self.assertTrue(C.uses_target(physical(specify_fov=1, dof=1)))
        self.assertFalse(C.uses_target(vray(specify_focus=1, dof=1)))

    def test_clipping_in_meters(self):
        cd, _issues = C.describe("k", "Cam", standard(clip=True, near=120.0, far=4500.0), meters=0.001)
        self.assertAlmostEqual(cd.clip_start, 0.12)
        self.assertAlmostEqual(cd.clip_end, 4.5)
        cd, _issues = C.describe("k", "Cam", vray(clip=1, near=0.0, far=0.0))
        self.assertEqual(cd.clip_start, C.MIN_CLIP)
        self.assertGreater(cd.clip_end, cd.clip_start)

    def test_issues(self):
        _cd, issues = C.describe("k", "Cam", physical(dof=1, tilt_x=2.0, distortion=1))
        self.assertEqual(issues, [C.TILT % (2.0, 0.0), C.DISTORTION])
        _cd, issues = C.describe("k", "Cam", vray(exposure=0, distortion=0.0))
        self.assertEqual(issues, [])
        _cd, issues = C.describe("k", "Cam", vray(dof=1))
        self.assertEqual(issues, [])
        _cd, issues = C.describe("k", "Cam", standard(multipass=1))
        self.assertEqual(issues, [C.MULTIPASS])
        _cd, issues = C.describe("k", "Cam", vray(vignetting=1, vignetting_amount=0.5))
        self.assertEqual(issues, [C.VIGNETTING % 0.5])
        _cd, issues = C.describe("k", "Cam", vray(exposure=0, vignetting=1))  # not measured without the exposure
        self.assertEqual(issues, [C.VIGNETTING % 1.0])
        self.assertEqual(C.describe("k", "Cam", vray(vignetting=1, vignetting_amount=0.0))[1], [])
        tint = (1.0, 0.890094, 0.755618)  # preset 5
        _cd, issues = C.describe("k", "Cam", vray(white_balance=tint))
        self.assertEqual(issues, [C.WHITE_BALANCE % tint])
        # neutral within 1 %, or the exposure off: the white balance changes nothing
        self.assertEqual(C.describe("k", "Cam", vray(white_balance=(1.0, 1.0, 1.0)))[1], [])
        self.assertEqual(C.describe("k", "Cam", vray(white_balance=(0.995, 1.0, 1.0)))[1], [])
        self.assertEqual(C.describe("k", "Cam", vray(exposure=0, white_balance=tint))[1], [])
        self.assertEqual(C.describe("k", "Cam", vray(white_balance=(0.0, 1.0, 1.0)))[1],
                         [C.WHITE_BALANCE % (0.0, 1.0, 1.0)])

    def test_depth_of_field(self):
        cd = C.CameraDescription("k", "Cam")
        self.assertEqual((cd.exposure, cd.dof_distance, cd.fstop), (None, None, None))
        # the focus distance in meters: the specified one, else the target distance (a targeted camera's target)
        cd, _issues = C.describe("k", "Cam", physical(dof=1, f_number=2.8, specify_focus=1, focus=2500.0),
                                 meters=0.001)
        self.assertEqual((cd.dof_distance, cd.fstop), (2.5, 2.8))
        cd, _issues = C.describe("k", "Cam", physical(dof=1, targeted=1, target_distance=2376.92), meters=0.001,
                                 target=2922.33)
        self.assertAlmostEqual(cd.dof_distance, 2.92233)
        self.assertEqual(cd.fstop, 8.0)
        cd, _issues = C.describe("k", "Cam", vray(dof=1, f_number=4.0), meters=0.01)
        self.assertEqual((cd.dof_distance, cd.fstop), (2.0, 4.0))
        cd, _issues = C.describe("k", "Cam", physical(f_number=2.8))  # depth of field off: none
        self.assertEqual((cd.dof_distance, cd.fstop), (None, None))
        cd, issues = C.describe("k", "Cam", physical(dof=1, f_number=0.0))
        self.assertEqual((cd.dof_distance, cd.fstop, issues), (5000.0, None, [C.NO_FSTOP % 0.0]))
        cd, issues = C.describe("k", "Cam", physical(dof=1, specify_focus=1, focus=1e308), meters=10.0)
        self.assertEqual((cd.dof_distance, issues), (None, [C.NO_DOF % 1e308]))
        # focused at the lens or behind it: no depth of field (Blender would blur everything)
        for values, target in ((physical(dof=1, specify_focus=1, focus=0.0), None),
                               (vray(dof=1, specify_focus=1, focus=-50.0, exposure=0), None),
                               (physical(dof=1, targeted=0, target_distance=0.0), None),
                               (vray(dof=1, targeted=1, exposure=0), 0.0)):
            cd, issues = C.describe("k", "Cam", values, meters=0.001, target=target)
            focus = values["focus"] if values["specify_focus"] else C.focus_target(values, target)
            self.assertEqual((cd.dof_distance, cd.fstop), (None, None), values)
            self.assertEqual([x for x in issues if x != C.NO_FOCUS % (focus * 1.0, values["focal"])],
                             [C.NO_DOF % focus], values)  # the field of view names its own

    def test_out_of_range_values_are_kept_in_blenders_range(self):
        cd, issues = C.describe("k", "Cam", standard(fov=math.radians(179.9)))
        self.assertEqual(cd.lens, C.MIN_LENS)
        self.assertTrue(issues and issues[0].startswith("its field of view (179.9 degrees) needs a lens of "), issues)
        cd, _issues = C.describe("k", "Cam", standard(fov=math.radians(0.1)))  # past Blender's 5000 mm slider: kept
        self.assertAlmostEqual(cd.lens, 18.0 / math.tan(math.radians(0.05)), places=3)
        self.assertEqual(_issues, [])
        cd, issues = C.describe("k", "Cam", standard(fov=0.0))
        self.assertAlmostEqual(math.degrees(cd.fov), 45.0)
        self.assertEqual(len(issues), 1)
        cd, issues = C.describe("k", "Cam", physical(film=0.5, specify_fov=1, fov_degrees=40.0))
        self.assertEqual((cd.sensor, issues), (C.MIN_SENSOR, [C.SENSOR % (0.5, 1.0)]))
        cd, issues = C.describe("k", "Cam", physical(film=float("inf"), specify_fov=1, fov_degrees=40.0))
        self.assertEqual((cd.sensor, issues), (C.STANDARD_SENSOR, [C.SENSOR % (float("inf"), 36.0)]))
        cd, issues = C.describe("k", "Cam", physical(focal=0.0))  # no focal length: no division by zero
        self.assertAlmostEqual(math.degrees(cd.fov), 45.0)
        self.assertEqual(issues, [C.NO_LENS % (0.0, 1.0)])
        cd, issues = C.describe("k", "Cam", vray(zoom=-2.0))
        self.assertEqual((cd.exposure, issues), (stops(vray()), [C.NO_LENS % (40.0, -2.0)]))
        cd, issues = C.describe("k", "Cam", standard(C.TARGET, ortho=True))  # a target camera without its target
        self.assertEqual((cd.kind, cd.ortho_scale, issues), (C.ORTHO, 1.0, [C.NO_TARGET]))
        cd, issues = C.describe("k", "Cam", standard(ortho=True, target_distance=0.0))
        self.assertEqual((cd.kind, cd.ortho_scale, issues), (C.ORTHO, 1.0, [C.NO_WIDTH % (0.0,)]))


def stops(values, mm=1.0, target=None, issues=None):
    return C.exposure_stops(values, mm, target, issues)


class Exposure(unittest.TestCase):
    """V-Ray 5.2 renders of docs/FORMAT.md, "Exposure factor": log2 of the rendered ratio (exposure on / off, or the
    self-lit plane's pixel) is the camera's exposure in stops."""

    def test_the_calibration_floor(self):
        # meters: the free camera's specified FOV 60 degrees, focused at its target distance, 200 m
        floor = dict(specify_fov=1, fov_degrees=60.0, target_distance=200.0, targeted=0)
        rows = [(8, 200, 100, 0.0310753), (8, 200, 1600, 0.497205), (8, 30, 100, 0.207168), (8, 4, 100, 1.55376),
                (1.4, 200, 100, 1.0147), (5.6, 125, 200, 0.20294), (2.8, 30, 800, 13.529),
                (16, 200, 100, 0.00776881)]
        for n, shutter, iso, ratio in rows:
            self.assertAlmostEqual(stops(vray(f_number=n, shutter=shutter, iso=iso, **floor), mm=1000.0),
                                   math.log2(ratio), delta=0.001, msg=(n, shutter, iso))
        for ev, ratio in ((10.5, 0.274668), (9.0, 0.776881), (0.0, 397.755), (-2.0, 1591.01)):
            self.assertAlmostEqual(stops(vray(exposure=2, ev=ev, **floor), mm=1000.0), math.log2(ratio),
                                   delta=0.001, msg=ev)
        # millimeters: the same camera at its 200 mm target distance
        self.assertAlmostEqual(stops(vray(**floor)), math.log2(0.023266), delta=0.001)
        self.assertAlmostEqual(stops(vray(f_number=5.6, shutter=125, iso=200, **floor)), math.log2(0.151941),
                               delta=0.001)

    def test_the_lens(self):
        # the self-lit plane at the defaults 8, 200, 100 (millimeters): pixel = factor
        for focal, pixel in ((20.0, 0.0251788), (40.0, 0.0198944), (80.0, 0.0111906)):
            self.assertAlmostEqual(stops(vray(focal=focal, targeted=0)), math.log2(pixel), delta=0.001, msg=focal)
        self.assertAlmostEqual(stops(vray(specify_fov=1, fov_degrees=60.0, targeted=0)), math.log2(0.0232675),
                               delta=0.001)
        self.assertAlmostEqual(stops(vray(focal=17.9963, specify_focus=1, focus=1000.0)), math.log2(0.0299762),
                               delta=0.001)
        # targeted: its distance to the target, not the stored 200
        self.assertAlmostEqual(stops(vray(targeted=1), target=1000.0), math.log2(0.0286479), delta=0.001)
        self.assertAlmostEqual(stops(vray(targeted=1), target=5000.0), math.log2(0.0305896), delta=0.001)
        # 1000 mm as 100 cm
        self.assertAlmostEqual(stops(vray(targeted=0, target_distance=100.0), mm=10.0), math.log2(0.0286479),
                               delta=0.001)
        # zoom and the film width leave it as it is
        self.assertEqual(stops(vray(zoom=2.0, film=24.0)), stops(vray()))

    def test_none_without_an_exposure(self):
        self.assertIsNone(stops(vray(exposure=0)))
        self.assertIsNone(stops(physical()))
        self.assertIsNone(stops(standard()))
        cd, issues = C.describe("k", "Cam", physical(dof=1))
        self.assertEqual((cd.exposure, issues), (None, []))

    def test_values_that_give_no_exposure(self):
        for bad in (dict(f_number=0.0), dict(shutter=-200.0), dict(iso=0.0)):
            issues = []
            self.assertIsNone(stops(vray(**bad), issues=issues), bad)
            v = vray(**bad)
            self.assertEqual(issues, [C.NO_EXPOSURE % (v["f_number"], v["shutter"], v["iso"])])
        issues = []
        self.assertIsNone(stops(vray(exposure=3), issues=issues))
        self.assertEqual(issues, [C.EXPOSURE_MODE % 3])
        # past Blender's range: its end
        issues = []
        self.assertEqual(stops(vray(exposure=2, ev=-1e300), issues=issues), 32.0)
        self.assertEqual(issues, [C.EXPOSURE_CLAMPED % (8.63616 + 1e300, 32.0)])
        self.assertEqual(stops(vray(exposure=2, ev=1e308)), -32.0)
        self.assertEqual(stops(vray(f_number=1e-30)), 32.0)
        # no focus beyond the focal length: no lens term (not measured)
        self.assertAlmostEqual(stops(vray(target_distance=30.0, targeted=0)), math.log2(12.5 / math.pi / 128.0))
        self.assertAlmostEqual(stops(vray(target_distance=0.0, targeted=0)), math.log2(12.5 / math.pi / 128.0))
        self.assertAlmostEqual(stops(vray(specify_fov=1, fov_degrees=180.0)), math.log2(12.5 / math.pi / 128.0))
        cd, issues = C.describe("k", "Cam", vray(exposure=7))
        self.assertEqual((cd.exposure, issues), (None, [C.EXPOSURE_MODE % 7]))

    def test_the_camera_type(self):
        """The self-lit plane, focal 40 focused at its target 1000 mm away, 8 / 200 / 100 (maxdrop-em3.168): t is the
        type's exposure time; a cinematic or video camera ignores the shutter speed."""
        def at(**changes):
            return stops(vray(targeted=1, **changes), target=1000.0)
        self.assertAlmostEqual(at(), math.log2(0.0286479), delta=0.001)
        for changes, pixel in ((dict(camera_type=1), 0.095493), (dict(camera_type=1, shutter_angle=90.0), 0.0477465),
                               (dict(camera_type=1, frame_rate=60.0), 0.0477465),
                               (dict(camera_type=1, frame_rate=24.0), 0.119366),
                               (dict(camera_type=1, shutter=50.0), 0.095493),
                               (dict(camera_type=2), 0.190986), (dict(camera_type=2, latency=0.01), 0.248282),
                               (dict(camera_type=2, frame_rate=8.0), 0.716197),
                               (dict(camera_type=2, shutter=50.0, iso=375.0), 0.716197)):
            self.assertAlmostEqual(at(**changes), math.log2(pixel), delta=0.001, msg=changes)
        # mode 2 renders from the exposure value whatever the type
        for kind in (0, 1, 2, 9):
            issues = []
            self.assertAlmostEqual(stops(vray(targeted=1, exposure=2, ev=10.0, camera_type=kind), target=1000.0,
                                         issues=issues), math.log2(0.358098), delta=0.001, msg=kind)
            self.assertEqual(issues, [])

    def test_a_camera_type_that_gives_no_exposure(self):
        issues = []
        self.assertIsNone(stops(vray(camera_type=3), issues=issues))
        self.assertEqual(issues, [C.CAMERA_TYPE % 3])
        for bad, kind in ((dict(camera_type=1, shutter_angle=0.0), "cinematic"),
                          (dict(camera_type=1, frame_rate=0.0), "cinematic"),
                          (dict(camera_type=2, latency=-1.0), "video"), (dict(camera_type=2, iso=0.0), "video")):
            issues = []
            v = vray(**bad)
            self.assertIsNone(stops(v, issues=issues), bad)
            time = "shutter angle %g" % v["shutter_angle"] if kind == "cinematic" else "latency %g s" % v["latency"]
            self.assertEqual(issues, [C.NO_EXPOSURE_TIME % (v["f_number"], kind, v["frame_rate"], time, v["iso"])], bad)
        # the still camera's shutter speed does not count for the others, and theirs not for it
        self.assertIsNotNone(stops(vray(camera_type=1, shutter=0.0)))
        self.assertIsNotNone(stops(vray(shutter_angle=0.0, latency=-1.0)))
        cd, issues = C.describe("k", "Cam", vray(camera_type=-1))
        self.assertEqual((cd.exposure, issues), (None, [C.CAMERA_TYPE % -1]))


class _Chunk:
    def __init__(self, children=(), cid=0, payload=b""):
        self.id, self.children, self.payload = cid, list(children), payload
        self.container = bool(children) or not payload
        self.offset = 0

    @property
    def payload_size(self):
        return len(self.payload)

    def first(self, cid):
        return next((c for c in self.children if c.id == cid), None)

    def unpack(self, fmt, offset=0):
        import struct
        return struct.unpack_from(fmt, self.payload, offset)


class _Scene:
    def __init__(self, entries, refs=None, chunks=None):
        self.entries, self._refs, self._chunks = entries, refs or {}, chunks or {}
        self.classes = [e for e in entries if e is not None]
        self.ticks_per_frame = scene_reader.DEFAULT_TICKS_PER_FRAME

    def __len__(self):
        return len(self.entries)

    def entry(self, i):
        return self.entries[i]

    def refs(self, i):
        return self._refs.get(i, {})

    def chunk(self, i):
        return self._chunks.get(i, _Chunk())

    def is_a(self, i, superclass, class_id):
        e = self.entries[i]
        return e is not None and e.superclass == superclass and e.class_id == class_id

    def class_index(self, i):
        return self.entries[i].index if self.entries[i] is not None else -1


def _entry(superclass, class_id, index=0):
    return types.SimpleNamespace(superclass=superclass, class_id=class_id, index=index)


def _render_env(*leaves):
    import struct
    kids = [_Chunk(cid=cid, payload=struct.pack(fmt, v)) for cid, fmt, v in leaves]
    return _Chunk([_Chunk([_Chunk(kids, cid=C._RENDER_DATA)], cid=C._RENDER)])


class Malformed(unittest.TestCase):
    def test_not_a_camera_or_no_block_raises(self):
        box = _entry(classids.SC_GEOMOBJECT, classids.BOX)
        with self.assertRaises(C.CameraError):
            C.read_params(_Scene([box]), 0)
        for family in (classids.FREE_CAMERA, classids.PHYSICAL_CAMERA):
            cam = _entry(classids.SC_CAMERA, family)
            for refs in ({}, {0: 5}, {0: 1}):  # no slot 0, past the objects, not a parameter block
                with self.assertRaises(C.CameraError, msg=refs):
                    C.read_params(_Scene([cam, box], {0: refs}), 0)

    def test_render_settings(self):
        env = _entry(classids.SC_RENDER_ENVIRONMENT, classids.RENDER_ENVIRONMENT, 0)
        self.assertEqual(C.render_settings(_Scene([])), (None, []))
        rs, issues = C.render_settings(_Scene([env], chunks={0: _render_env(
            (C._WIDTH, "<i", 800), (C._HEIGHT, "<i", 450), (C._ASPECT, "<f", 1.5), (C._LOCKED_VIEW, "<i", 2))}))
        self.assertEqual((rs.width, rs.height, rs.pixel_aspect, rs.view, rs.index, issues), (800, 450, 1.5, 2, 0, []))
        rs, issues = C.render_settings(_Scene([env], chunks={0: _render_env(
            (C._WIDTH, "<i", -3), (C._HEIGHT, "<i", 450), (C._ASPECT, "<f", float("nan")),
            (C._LOCKED_VIEW, "<i", 99))}))
        self.assertEqual((rs.width, rs.height, rs.pixel_aspect, rs.view), (None, None, None, None))
        self.assertEqual(issues, [C.BAD_SIZE % "-3 x 450", C.BAD_ASPECT % float("nan")])
        rs, issues = C.render_settings(_Scene([env], chunks={0: _render_env(
            (C._WIDTH, "<i", 3), (C._HEIGHT, "<i", 450), (C._ASPECT, "<f", 250.0))}))  # Blender: 4.., 1..200
        self.assertEqual((rs.width, rs.pixel_aspect, issues), (None, None, [C.BAD_SIZE % "3 x 450",
                                                                            C.BAD_ASPECT % 250.0]))
        rs, issues = C.render_settings(_Scene([env], chunks={0: _render_env((C._WIDTH, "<i", 800))}))
        # not stored: the report says Blender's is kept
        self.assertEqual((rs.width, rs.height, rs.pixel_aspect, issues), (None, None, None, []))

    def test_render_camera(self):
        views = C.SavedViews([(2, None), (C.CAMERA_VIEW, 7), (C.CAMERA_VIEW, 9)], 0)
        settings = C.RenderSettings(10, 10, 1.0, None, 0)
        names = {5: "First"}
        self.assertEqual(C.render_camera(settings, views, []), (None, None, None))
        # the view was read and looks through no camera: a note, no issue
        self.assertEqual(C.render_camera(settings, views, [5, 7], names), (5, None, C.NOT_A_CAMERA % 1))
        self.assertEqual(C.render_camera(settings._replace(view=1), views, [5, 7], names), (7, None, None))
        self.assertEqual(C.render_camera(settings, views._replace(active=2), [5, 9], names), (9, None, None))
        # a camera node that was not built (an empty) is no scene camera: an issue
        self.assertEqual(C.render_camera(settings._replace(view=2), views, [5, 7], names),
                         (5, C.UNBUILT_VIEW % (3, "First"), None))
        # the views cannot be read: an issue
        self.assertEqual(C.render_camera(None, None, [5], names), (5, C.NO_VIEW % "First", None))
        self.assertEqual(C.render_camera(settings._replace(view=8), views, [5]), (5, C.NO_VIEW % "object 5", None))
        self.assertEqual(C.render_camera(settings, views._replace(active=None), [5], names),
                         (5, C.NO_VIEW % "First", None))
        damaged = C.SavedViews([], None, "bad chunk")
        self.assertEqual(C.render_camera(settings._replace(view=1), damaged, [5, 7], names),
                         (5, C.DAMAGED_VIEWS % ("bad chunk", "First"), None))
        self.assertIsNone(views.damaged)
        # the view's own record cannot be read (views_of: (None, None)): an issue, not a note
        self.assertEqual(C.render_camera(settings, views._replace(viewports=[(None, None)]), [5], names),
                         (5, C.BAD_VIEW % (1, "First"), None))

    def test_views_of_layout_tabs_and_of_a_flat_layout(self):
        import struct

        def viewport(k, kind, node=0):
            payload = struct.pack("<II", 0, kind) + bytes(68) + struct.pack("<i", node)
            return _Chunk(cid=C._VIEWPORT + k, payload=payload)

        def layout(active, *ports):
            return _Chunk(list(ports) + [_Chunk(cid=C._ACTIVE, payload=struct.pack("<i", active))], cid=C._LAYOUT)

        def index(value):  # 0x8240 before each layout: not its position (0 on every tab of corpus scene B)
            return _Chunk(cid=0x8240, payload=struct.pack("<i", value))

        other = layout(-1, viewport(0, 2), viewport(1, C.CAMERA_VIEW, 3))
        current = layout(0, viewport(0, C.CAMERA_VIEW, 42), viewport(1, 7))
        tabs = _Chunk([_Chunk(cid=C._CURRENT, payload=struct.pack("<i", 1)), index(0), other, index(0), current],
                      cid=C._LAYOUT_SET)
        self.assertEqual(C.views_of(_Chunk([tabs], cid=C._LAYOUTS)),
                         C.SavedViews([(C.CAMERA_VIEW, 42), (7, None)], 0))
        # a file saved as 3ds Max 2012: 0x2080 is the layout; an active index past the viewports
        flat = _Chunk([viewport(0, C.CAMERA_VIEW, 5), viewport(1, 4),
                       _Chunk(cid=C._ACTIVE, payload=struct.pack("<i", 9))], cid=C._LAYOUTS)
        self.assertEqual(C.views_of(flat), C.SavedViews([(C.CAMERA_VIEW, 5), (4, None)], None))
        tabs.children[0] = _Chunk(cid=C._CURRENT, payload=struct.pack("<i", 5))  # past the layouts
        self.assertIsNone(C.views_of(_Chunk([tabs], cid=C._LAYOUTS)))
        short = _Chunk([_Chunk(cid=C._VIEWPORT, payload=bytes(12))], cid=C._LAYOUTS)
        self.assertEqual(C.views_of(short), C.SavedViews([(None, None)], None))
        self.assertIsNone(C.views_of(None))

    def test_saved_views_of_a_file_without_them(self):
        class NoConfig:
            def exists(self, name):
                return False

        class Broken:
            def exists(self, name):
                return True

            def open(self, name, **kw):
                raise cfb.CfbError("damaged")
        class Garbage(Broken):  # a Config stream that is no chunk tree
            def open(self, name, **kw):
                return b"\x00\x20\xff\xff\xff\x7f"
        self.assertIsNone(C.saved_views(NoConfig()))
        # a damaged Config stream is told apart from a missing one
        self.assertEqual(C.saved_views(Broken()), C.SavedViews([], None, "damaged"))
        damaged = C.saved_views(Garbage())
        self.assertEqual((damaged.viewports, damaged.active), ([], None))
        self.assertTrue(damaged.damaged)


class _Block:
    def __init__(self, stored):
        self.stored, self.issues = stored, ()

    def get(self, pid, default=None):
        return self.stored.get(pid, default)

    def __contains__(self, pid):
        return pid in self.stored


class Params(unittest.TestCase):
    def test_animated_or_no_number_takes_the_default(self):
        cam = _entry(classids.SC_CAMERA, classids.PHYSICAL_CAMERA)
        stored = {5: pblock.Animated(2), 4: float("nan"), 39: True, 7: 1.25}  # focal, film, shift_x, zoom
        orig = C._block
        C._block = lambda scene, i, kind: _Block(stored)
        try:
            values, issues = C.read_params(_Scene([cam]), 0)
        finally:
            C._block = orig
        self.assertEqual((values["focal"], values["film"], values["shift_x"], values["zoom"]), (40.0, 36.0, 0.0, 1.25))
        # a bool is no number; a missing one that the framing needs is named, the others take their default quietly
        self.assertEqual(issues, [C.MISSING % ("film", 36.0), C.MISSING % ("focal", 40.0),
                                  C.MISSING % ("fov_degrees", 45.0), C.MISSING % ("shift_x", 0.0)])

    def test_a_standard_camera_without_a_value(self):
        cam = _entry(classids.SC_CAMERA, classids.FREE_CAMERA)
        orig = C._block
        C._block = lambda scene, i, kind: _Block({0: 0.5})
        try:
            values, issues = C.read_params(_Scene([cam]), 0)
        finally:
            C._block = orig
        self.assertEqual((values["fov"], values["ortho"], values["clip"]), (0.5, False, False))
        self.assertEqual(issues, [C.MISSING % (name, default) for name, (_i, default) in C._OLD.items()
                                  if name != "fov"])

    def test_a_vray_cameras_white_balance(self):
        cam = _entry(classids.SC_CAMERA, classids.VRAY_PHYSICAL_CAMERA)
        orig = C._block
        try:
            for stored, want, named in (({19: (1.0, 0.5, 0.25)}, (1.0, 0.5, 0.25), False),
                                        ({}, C._WHITE_BALANCE[1], False),
                                        ({19: pblock.Animated(3)}, C._WHITE_BALANCE[1], True),
                                        ({19: (1.0, float("inf"), 1.0)}, C._WHITE_BALANCE[1], True)):
                stored.update({0: 36.0, 1: 40.0, 48: 45.0, 3: 1.0})
                C._block = lambda scene, i, kind, stored=stored: _Block(stored)
                values, issues = C.read_params(_Scene([cam]), 0)
                self.assertEqual(values["white_balance"], want, stored)
                self.assertEqual(issues, [C.MISSING % ("white_balance", C._WHITE_BALANCE[1])] if named else [])
        finally:
            C._block = orig

    def test_a_vray_cameras_type_and_frame_rate(self):
        """Block 0 ids 13 type, 14 shutter angle, 15 latency (maxdrop-em3.168: saves that change one of them); the
        frame rate from the scene's ticks per frame."""
        cam = _entry(classids.SC_CAMERA, classids.VRAY_PHYSICAL_CAMERA)
        stored = {0: 36.0, 1: 40.0, 48: 45.0, 3: 1.0, 13: 1, 14: 90.0, 15: 0.01}
        sc = _Scene([cam])
        sc.ticks_per_frame = 200
        orig = C._block
        C._block = lambda scene, i, kind: _Block(stored)
        try:
            values, issues = C.read_params(sc, 0)
            self.assertEqual((values["camera_type"], values["shutter_angle"], values["latency"], values["frame_rate"],
                              issues), (1, 90.0, 0.01, 24.0, []))
            stored.update({13: pblock.Animated(1), 14: float("nan")})
            del stored[15]
            values, issues = C.read_params(_Scene([cam]), 0)
            self.assertEqual((values["camera_type"], values["shutter_angle"], values["latency"], values["frame_rate"]),
                             (0, 180.0, 0.0, 30.0))
            self.assertEqual(issues, [C.MISSING % ("camera_type", 0), C.MISSING % ("shutter_angle", 180.0)])
        finally:
            C._block = orig


class _T:
    """convert.scene's Transforms for _camera: world translations, a Look At target per node, offsets."""
    IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (0.0, 0.0, 0.0))

    def __init__(self, positions, targets, offsets=()):
        self.positions, self.targets, self.offsets = positions, targets, set(offsets)

    def world(self, i):
        return self.IDENTITY[:3] + (self.positions[i],)

    def look_at(self, i):
        t = self.targets.get(i)
        return None if t is None else types.SimpleNamespace(target=t)

    def offset(self, i):
        return ((2.0, 0.0, 0.0),) + self.IDENTITY[1:] if i in self.offsets else conv.controllers.IDENTITY


@unittest.skipIf(conv is None, "numpy missing")
class SceneHook(unittest.TestCase):
    """convert.scene._camera: the reasons, issues and keys of the nodes of one camera object (0)."""

    def hook(self, read, t, nodes):
        desc = conv.SceneDescription(0.001)
        unseen, params = {}, {}
        sc = _Scene([_entry(classids.SC_CAMERA, classids.PHYSICAL_CAMERA)])
        orig = C.read_params
        C.read_params = read
        try:
            keys = [conv._camera(sc, t, desc, unseen, params, 0, node, "n%d" % node, 0.001, 1.0) for node in nodes]
        finally:
            C.read_params = orig
        return desc, keys

    def test_a_damaged_camera_is_named_on_every_node(self):
        def read(scene, i):
            raise C.CameraError("damaged")
        desc, keys = self.hook(read, _T({}, {}), [10, 11])
        self.assertEqual(keys, [None, None])
        self.assertEqual(desc.issues, [(10, "camera: not built: parameters cannot be read: damaged"),
                                       (11, "camera: not built: parameters cannot be read: damaged")])
        self.assertEqual((desc.cameras, dict(desc.placeholders)), ({}, {}))

    def test_instances_share_a_camera_unless_their_target_distances_differ(self):
        positions = {10: (0.0, 0.0, 0.0), 11: (5.0, 0.0, 0.0), 12: (9.0, 0.0, 0.0), 20: (0.0, 3000.0, 0.0),
                     21: (5.0, 3000.0, 0.0), 22: (9.0, 5000.0, 0.0)}
        t = _T(positions, {10: 20, 11: 21, 12: 22})
        desc, keys = self.hook(lambda scene, i: (physical(targeted=1), ["read"]), t, [10, 11, 12])
        self.assertEqual(keys, [(0, 3000.0), (0, 3000.0), (0, 5000.0)])
        self.assertEqual([desc.cameras[k].users for k in sorted(desc.cameras)], [[10, 11], [12]])
        self.assertEqual(desc.issues, [(10, "camera: read")])
        # a specified FOV does not depend on the target: one camera
        desc, keys = self.hook(lambda scene, i: (physical(targeted=1, specify_fov=1), []), t, [10, 11, 12])
        self.assertEqual(keys, [(0, None)] * 3)
        # unless its depth of field or exposure is focused at the target
        desc, keys = self.hook(lambda scene, i: (physical(targeted=1, specify_fov=1, dof=1), []), t, [10, 11, 12])
        self.assertEqual(keys, [(0, 3000.0), (0, 3000.0), (0, 5000.0)])
        self.assertEqual([desc.cameras[k].dof_distance for k in sorted(desc.cameras)], [3.0, 5.0])
        # a VRayPhysicalCamera's exposure focused at its target, with a specified FOV and no depth of field
        desc, keys = self.hook(lambda scene, i: (vray(targeted=1, specify_fov=1, fov_degrees=60.0), []), t,
                               [10, 11, 12])
        self.assertEqual(keys, [(0, 3000.0), (0, 3000.0), (0, 5000.0)])
        near, far = (desc.cameras[k] for k in sorted(desc.cameras))
        self.assertEqual((near.dof_distance, far.dof_distance), (None, None))
        self.assertAlmostEqual(near.exposure, stops(vray(targeted=1, specify_fov=1, fov_degrees=60.0), target=3000.0))
        self.assertLess(near.exposure, far.exposure)

    def test_an_object_offset_is_named(self):
        t = _T({10: (0.0, 0.0, 0.0)}, {}, offsets=[10])
        desc, keys = self.hook(lambda scene, i: (physical(), []), t, [10])
        self.assertEqual(keys, [(0, None)])
        self.assertEqual(desc.issues, [(10, "camera: " + conv.OFFSET)])


def _oracle(name):
    return _placed_oracle(os.path.join(FIXTURES, name + ".max"))


@unittest.skipIf(conv is None, "numpy missing")
class Fixtures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {}
        for name in sorted(os.listdir(FIXTURES)):
            if name.endswith(".max"):
                oracle = _oracle(name[:-4])
                if any(n["camera"] for n in oracle["nodes"]):
                    cls.cases[name[:-4]] = (conv.read(os.path.join(FIXTURES, name)), oracle)

    def test_every_camera_has_the_oracles_fov(self):
        self.assertEqual(sorted(self.cases), ["cameras", "controllers", "exposure", "exposure_control", "exposure_vray",
                                              "lookat"])
        for name, (desc, oracle) in self.cases.items():
            for node, o in zip(desc.nodes, oracle["nodes"]):
                if o["camera"] is None:
                    self.assertNotEqual(node.kind, conv.CAMERA, node.name)
                    continue
                self.assertEqual(node.kind, conv.CAMERA, node.name)
                cd = desc.cameras[node.camera]
                self.assertLess(abs(math.degrees(cd.fov) - o["camera"]["fov"]), FOV_TOLERANCE,
                                "%s %s: %g vs %g" % (name, node.name, math.degrees(cd.fov), o["camera"]["fov"]))
                # Blender's horizontal FOV with sensor fit HORIZONTAL
                self.assertAlmostEqual(math.degrees(2 * math.atan(cd.sensor / (2 * cd.lens))), o["camera"]["fov"],
                                       delta=FOV_TOLERANCE)
                self.assertEqual(cd.kind == C.ORTHO, o["camera"]["ortho"], node.name)
                if o["camera"]["manual_clip"]:
                    self.assertAlmostEqual(cd.clip_start, o["camera"]["hither"] * desc.meters, places=6)
                    self.assertAlmostEqual(cd.clip_end, o["camera"]["yon"] * desc.meters, places=6)
                else:
                    self.assertIsNone(cd.clip_start, node.name)

    def test_cameras_fixture(self):
        desc, oracle = self.cases["cameras"]
        by_name = {n.name: desc.cameras[n.camera] for n in desc.nodes if n.kind == conv.CAMERA}
        want = {  # sensor, shift_x, shift_y (from tools/fixtures/cameras.ms)
            "CamFree": (36.0, 0.0, 0.0), "CamPhysShift": (36.0, -0.1, 0.15), "CamVRayShift": (36.0, -0.1, -0.25),
            "CamVRayTarget": (30.0, 0.0, 0.0), "CamPhysical": (36.0, 0.0, 0.0), "CamVRay": (36.0, 0.0, 0.0)}
        for name, (sensor, sx, sy) in want.items():
            cd = by_name[name]
            self.assertAlmostEqual(cd.sensor, sensor, places=5, msg=name)
            self.assertAlmostEqual(cd.shift_x, sx, places=6, msg=name)
            self.assertAlmostEqual(cd.shift_y, sy, places=6, msg=name)
        self.assertAlmostEqual(by_name["CamFreeOrtho"].ortho_scale, 5.0 * math.tan(math.radians(22.5)), places=6)
        self.assertAlmostEqual(by_name["CamTargetOrtho"].ortho_scale,
                               2 * math.hypot(4.0, 0.01) * math.tan(math.radians(25.0)), places=6)
        self.assertEqual((by_name["CamVRayShift"].clip_start, by_name["CamVRayShift"].clip_end), (0.2, 6.0))
        self.assertEqual(len(desc.cameras), 11)
        r = oracle["render"]
        self.assertEqual((desc.render.width, desc.render.height, desc.render.pixel_aspect, desc.render.view),
                         (r["width"], r["height"], r["pixel_aspect"], 1))
        handle = {n["name"]: n["handle"] for n in oracle["nodes"]}
        scene_camera = next(n.name for n in desc.nodes if n.index == desc.camera)
        self.assertEqual((scene_camera, handle[scene_camera]), ("CamTarget", r["camera"]))
        with cfb.CompoundFile(os.path.join(FIXTURES, "cameras.max")) as cf:
            views = C.saved_views(cf)
        names = {n.index: n.name for n in desc.nodes}
        self.assertEqual([(kind, names.get(node)) for kind, node in views.viewports[:2]],
                         [(C.CAMERA_VIEW, "CamFree"), (C.CAMERA_VIEW, "CamTarget")])
        self.assertEqual(views.active, 0)

    def test_lookat_scene_camera_is_the_first(self):
        desc, oracle = self.cases["lookat"]
        self.assertIsNone(oracle["render"]["camera"])
        self.assertEqual(next(n.name for n in desc.nodes if n.index == desc.camera), "FixtureCam")
        self.assertEqual(len(desc.cameras), 4)
        # saved with a Perspective viewport active: nothing is left out, the render line says why
        self.assertEqual(desc.camera_note, C.NOT_A_CAMERA % 4)
        self.assertFalse([r for _i, r in desc.issues if r.startswith("camera: ")])
        rep = report.gather(desc, source="lookat.max")
        self.assertIn("; scene camera: FixtureCam, the first camera: the view 3ds Max renders (viewport 4) looks "
                      "through no camera", rep.text())

    def test_report(self):
        desc, _oracle = self.cases["cameras"]
        lines = report.gather(desc, source="cameras.max").text().split("\n")
        self.assertIn("Objects built: 17, meshes: 1, cameras: 11", lines)
        # CamTarget has no exposure; the three VRayPhysicalCameras at their defaults have theirs
        self.assertIn("Render size: 800 x 450; scene camera: CamTarget; other cameras' exposures, not applied: "
                      "CamVRay -5.04832, CamVRayShift -5.05154, CamVRayTarget -5.02898", lines)

    def test_exposure_fixture(self):
        """tools/fixtures/exposure.ms: the render view locked on FixtureExpPhysical, the oracle's render camera (its
        issue lines are in ISSUES of tests/unit/convert_scene_tables_support.py); each camera's exposure (docs/FORMAT.md, "In
        Blender": V-Ray renders of the fixture give them within 0.7 %) and f-number, the values its script sets."""
        desc, oracle = self.cases["exposure"]
        handle = {n["name"]: n["handle"] for n in oracle["nodes"]}
        scene_camera = next(n.name for n in desc.nodes if n.index == desc.camera)
        self.assertEqual((scene_camera, handle[scene_camera]), ("FixtureExpPhysical", oracle["render"]["camera"]))
        self.assertIsNone(desc.camera_note)
        self.assertEqual(len(desc.cameras), 6)
        want = {  # stops (None: no exposure), f-number, depth of field (meters, f-stop)
            "FixtureExpPhysical": (-2.3308, 5.6, None), "FixtureExpOff": (None, 2.8, None),
            "FixtureExpValue": (-2.5076, 4.0, None), "FixtureExpTint": (-5.6515, 8.0, None),
            "FixtureExpStored": (-5.0076, 8.0, None), "FixturePhysDof": (None, 2.8, (2.5, 2.8))}
        with cfb.CompoundFile(os.path.join(FIXTURES, "exposure.max")) as cf:
            sc = scene_reader.Scene.from_file(cf)
        cams = {n.name: n for n in desc.nodes if n.kind == conv.CAMERA}
        self.assertEqual(sorted(cams), sorted(want))
        for name, (exposure, f_number, dof) in want.items():
            cd = desc.cameras[cams[name].camera]
            values, _issues = C.read_params(sc, cams[name].camera[0])
            self.assertAlmostEqual(values["f_number"], f_number, places=5, msg=name)
            if exposure is None:
                self.assertIsNone(cd.exposure, name)
            else:
                self.assertAlmostEqual(cd.exposure, exposure, delta=0.01, msg=name)
            if dof is None:
                self.assertEqual((cd.dof_distance, cd.fstop), (None, None), name)
            else:
                self.assertAlmostEqual(cd.dof_distance, dof[0], places=6, msg=name)
                self.assertAlmostEqual(cd.fstop, dof[1], places=5, msg=name)
        lines = report.gather(desc, source="exposure.max").text().split("\n")
        self.assertIn("Render size: 800 x 450; scene camera: FixtureExpPhysical; exposure: -2.33083; other cameras' "
                      "exposures, not applied: FixtureExpOff none, FixtureExpValue -2.50764, FixtureExpTint -5.6515, "
                      "FixtureExpStored -5.00764, FixturePhysDof none", lines)

    def test_depth_of_field_in_the_cameras_fixture(self):
        desc, _oracle = self.cases["cameras"]
        by_name = {n.name: desc.cameras[n.camera] for n in desc.nodes if n.kind == conv.CAMERA}
        on = {name: (cd.dof_distance, cd.fstop) for name, cd in by_name.items() if cd.dof_distance is not None}
        # both focused at their distance to their target node (CamPhysShift's stored target distance is 2376.92)
        self.assertEqual(sorted(on), ["CamPhysShift", "CamVRayShift"])
        self.assertAlmostEqual(on["CamPhysShift"][0], 2.92232784, places=6)
        self.assertAlmostEqual(on["CamVRayShift"][0], 2.51793566, places=6)
        self.assertEqual((on["CamPhysShift"][1], on["CamVRayShift"][1]), (8.0, 8.0))


if __name__ == "__main__":
    unittest.main()
