# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/stackeval/noise.py, the Noise modifier approximated: no Blender. The noise itself (0 at
whole coordinates, its period, its bound, the hash of its tables, the seed, the octave weights); every guard on
synthetic modifiers; stack_noise against 3ds Max's own result (tests/fixtures/stack_noise.eval.jsonl: below, probed)
exactly where no pattern is in it and by statistics over the seeds 0 .. 511 where it is, never vertex by vertex; the
run (the UVW Map above a Noise applied, a TurboSmooth above one converted, the approximation line once per Noise).

    python -I -m unittest discover tests
"""
import collections
import json
import math
import os
import re
import sys
import types
import unittest
from unittest import mock

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.stackeval_support import (  # noqa: E402 (after the loader)
    cfb, classids, conv, geometry, IDENTITY, mesh, numpy, reader_modifiers, reader_scene, ROOT, stackeval,
)

noise = stackeval.noise

NOISE = os.path.join(ROOT, "tests", "fixtures", "stack_noise.max")
BASIC = os.path.join(ROOT, "tests", "fixtures", "stack_basic.max")
TABLE_HASH = "3d06bcd9e7818b307c7b09801804146621af15fa6326a7d16d522f0b75dd4138"
LINE = "modifiers: Noise: " + noise.APPROXIMATED
SEEDS = range(512)
# stack_noise's cases as tools/fixtures/stack_noise.ms sets them: strength, scale, seed, fractal, gizmo + center
XYZ = (4.0, 3.0, 5.0)
CASES = {"FixtureNoiseZ": ((0.0, 0.0, 5.0), 7.0, 0, None, (0, 0, 0)),
         "FixtureNoiseXYZ": (XYZ, 7.0, 0, None, (0, 0, 0)),
         "FixtureNoiseSeed": (XYZ, 7.0, 7, None, (0, 0, 0)),
         "FixtureNoiseScale": (XYZ, 13.0, 0, None, (0, 0, 0)),
         "FixtureNoiseFractal": (XYZ, 7.0, 0, (0.3, 4), (0, 0, 0)),
         "FixtureNoiseGizmo": (XYZ, 7.0, 0, None, (3, -2, 4)),
         "FixtureNoiseCenter": (XYZ, 7.0, 0, None, (2, 1, -3)),
         "FixtureNoiseUVW": (XYZ, 7.0, 0, None, (0, 0, 0))}
# the margins of the bead's Verify: a 3ds Max statistic inside MaxDrop's band over the seeds, 0.9 x its lowest to
# 1.1 x its highest; over the 22 case axes, MaxDrop's mean within these of 3ds Max's
LOW, HIGH = 0.9, 1.1
OVERALL = {"rms": 0.25, "magnitude": 0.25, "roughness": 0.15}


class FakeLegacy:
    """An old ParamBlock stand-in: values by index, controller(i) the slot of a parameter a controller holds."""

    def __init__(self, values, animated=(noise.P_PHASE,)):
        self.values, self.animated = values, tuple(animated)

    def get(self, i, default=None):
        return default if i in self.animated else self.values.get(i, default)

    def controller(self, i):
        return self.animated.index(i) if i in self.animated else None


def block(**changes):
    """stack_noise's FixtureNoiseXYZ block (the phase a controller), with changes by parameter name."""
    values = {noise.P_SEED: 0, noise.P_SCALE: 7.0, noise.P_FRACTAL: 0, noise.P_ROUGHNESS: 0.0, noise.P_ITERATIONS: 6.0,
              noise.P_ANIMATE: 0, noise.P_FREQUENCY: 0.25, noise.P_STRENGTH: XYZ}
    animated = changes.pop("animated", (noise.P_PHASE,))
    for name, v in changes.items():
        k = getattr(noise, "P_" + name.upper())
        if v is None:
            values.pop(k)
        else:
            values[k] = v
    return FakeLegacy(values, animated)


def modifier(legacy=None, tm=IDENTITY, context=True, index=23):
    """A reader Modifier of class Noise: legacy (slot 2: block() by default; False: none), the context tm."""
    ctx = reader_modifiers.Context(tm, ((-1.0, -1.0, -1.0), (1.0, 1.0, 1.0))) if context else None
    legacy = {} if legacy is False else {noise.SLOT_BLOCK: block() if legacy is None else legacy}
    return reader_modifiers.Modifier(index, classids.NOISE_MODIFIER, classids.SC_OSMODIFIER, "Noise", True, True, True,
                                     ctx, {}, legacy, {0: 3, 1: 4, 2: 5}, 3, 100, False, 0)


GRID = [(x * 2.5 - 9.0, y * 3.25 - 8.0, z * 1.75 + 0.5) for x in range(6) for y in range(6) for z in range(6)]


def carrier():
    return stackeval.of_base(mesh(GRID, [[0, 1, 7], [7, 6, 0]]), stackeval.EDITABLE_POLY)


def at_rest(scene, m):
    return IDENTITY, ()


def no_center(scene, m):
    return (0.0, 0.0, 0.0), ()


def stats(d, edges):
    """(mean, RMS, largest magnitude, roughness: the RMS of d's difference along edges over the RMS) of d (V,)."""
    rms = math.sqrt(float(numpy.mean(d * d)))
    step = d[edges[:, 0]] - d[edges[:, 1]]
    return float(numpy.mean(d)), rms, float(numpy.abs(d).max()), math.sqrt(float(numpy.mean(step * step))) / rms


def edges_of(faces):
    f = numpy.asarray(faces, dtype=numpy.int64).reshape(-1, 3)
    return numpy.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])


@unittest.skipIf(numpy is None, "numpy missing")
class Noise3(unittest.TestCase):

    def test_zero_at_whole_coordinates(self):
        k = numpy.arange(-700, 700, 7, dtype=numpy.float64)
        x, y, z = numpy.meshgrid(k, k[::3], k[::5], indexing="ij")
        self.assertEqual(float(numpy.abs(noise.noise3(x.ravel(), y.ravel(), z.ravel())).max()), 0.0)

    def test_period_512_on_each_axis(self):
        rng = numpy.random.default_rng(1)
        p = rng.uniform(-50.0, 50.0, size=(3, 2000))
        base = noise.noise3(*p)
        for axis in range(3):
            q = p.copy()
            q[axis] += 512.0
            self.assertLess(float(numpy.abs(noise.noise3(*q) - base).max()), 1e-9, axis)
            q[axis] -= 1024.0
            self.assertLess(float(numpy.abs(noise.noise3(*q) - base).max()), 1e-9, axis)

    def test_within_minus_one_and_one(self):
        rng = numpy.random.default_rng(2)
        v = noise.noise3(*rng.uniform(-600.0, 600.0, size=(3, 200000)))
        self.assertLess(float(numpy.abs(v).max()), 1.0)
        self.assertGreater(float(numpy.abs(v).max()), 0.3)  # not a flat field

    def test_the_tables(self):
        perm, gradients = noise.tables()
        self.assertEqual(sorted(perm), list(range(noise.PERIOD)))
        self.assertEqual(len(gradients), noise.PERIOD)
        self.assertLess(max(abs(math.sqrt(sum(c * c for c in g)) - 1.0) for g in gradients), 1e-12)
        self.assertEqual(noise.table_hash(), TABLE_HASH)  # the same shape on every version of MaxDrop

    def test_the_seed(self):
        p = numpy.asarray(GRID, dtype=numpy.float32)
        a = noise.displace(p, XYZ, 7.0, 0)
        self.assertEqual(a.tobytes(), noise.displace(p, XYZ, 7.0, 0).tobytes())
        self.assertFalse(numpy.array_equal(a, noise.displace(p, XYZ, 7.0, 7)))
        self.assertEqual(a.tobytes(), noise.displace(p, XYZ, 7.0, 512).tobytes())
        self.assertEqual(a.tobytes(), noise.displace(p, XYZ, 7.0, -512).tobytes())
        self.assertEqual(noise.phase(3), float(noise.tables()[0][3]))

    def test_an_offset_is_the_rule_at_p_minus_it(self):
        p = numpy.asarray(GRID, dtype=numpy.float64)
        for offset in ((3.0, -2.0, 4.0), (2.0, 1.0, -3.0)):
            self.assertLess(float(numpy.abs(noise.field(p, 7.0, 0, None, offset)
                                            - noise.field(p - offset, 7.0, 0)).max()), 1e-12)

    def test_the_octave_weights(self):
        p = numpy.asarray(GRID, dtype=numpy.float64)
        seen = []

        def constant(x, y, z):
            seen.append((x, y, z))
            return numpy.ones_like(x)

        with mock.patch.object(noise, "noise3", constant):
            d = noise.field(p, 7.0, 5, (0.3, 4), axes=(0,))
        self.assertLess(float(numpy.abs(d[:, 0] - sum(2.0 ** (-i * 0.7) for i in range(4))).max()), 1e-12)
        self.assertEqual(float(numpy.abs(d[:, 1:]).max()), 0.0)
        s = p / 7.0 + 0.5
        for i, (x, y, z) in enumerate(seen):  # the third input is scaled too
            self.assertEqual((x.tolist(), y.tolist(), z.tolist()),
                             ((2.0 ** i * s[:, 1]).tolist(), (2.0 ** i * s[:, 2]).tolist(),
                              [2.0 ** i * noise.phase(5)] * len(p)))
        with mock.patch.object(noise, "noise3", constant):
            self.assertEqual(float(numpy.abs(noise.field(p, 7.0, 5, (1.0, 6)) - 6.0).max()), 0.0)  # equal weights
        self.assertEqual(noise.field(p, 7.0, 5, (0.3, 1)).tobytes(), noise.field(p, 7.0, 5).tobytes())

    def test_an_axis_without_strength_keeps_its_bits(self):
        p = numpy.asarray(GRID, dtype=numpy.float32)
        p[0] = (-0.0, -0.0, -0.0)
        out = noise.displace(p, (0.0, 2.0, 0.0), 7.0, 0)
        self.assertEqual(out[:, [0, 2]].tobytes(), p[:, [0, 2]].tobytes())
        self.assertFalse(numpy.array_equal(out[:, 1], p[:, 1]))


@unittest.skipIf(numpy is None, "numpy missing")
class Guards(unittest.TestCase):

    def evaluate(self, m, c=None, gizmo=at_rest, center=no_center):
        with mock.patch.object(noise, "gizmo", gizmo), mock.patch.object(noise, "center", center):
            return noise.evaluate(None, m, carrier() if c is None else c)

    def refused(self, pattern, m, **kw):
        with self.assertRaisesRegex(stackeval.Refused, pattern):
            self.evaluate(m, **kw)

    def test_applied(self):
        c = carrier()
        out, notes = self.evaluate(modifier(), c)
        self.assertEqual(notes, (noise.APPROXIMATED,))
        self.assertEqual(out.data.positions.tobytes(), noise.displace(c.data.positions, XYZ, 7.0, 0).tobytes())
        for name in ("loop_vertices", "loop_starts", "smoothing_groups", "material_ids", "maps"):
            self.assertIs(getattr(out.data, name), getattr(c.data, name), name)
        self.assertEqual(out._replace(data=c.data), c)

    def test_the_gizmo_and_the_center_move_the_pattern(self):
        c = carrier()
        moved = IDENTITY[:3] + ((3.0, -2.0, 4.0, 1.0),)
        out, _notes = self.evaluate(modifier(), c, gizmo=lambda s, m: (moved, ("gizmo: a note",)))
        self.assertEqual(out.data.positions.tobytes(),
                         noise.displace(c.data.positions, XYZ, 7.0, 0, None, (3.0, -2.0, 4.0)).tobytes())
        self.assertEqual(_notes, ("gizmo: a note", noise.APPROXIMATED))
        out, _notes = self.evaluate(modifier(), c, center=lambda s, m: ((2.0, 1.0, -3.0), ()))
        self.assertEqual(out.data.positions.tobytes(),
                         noise.displace(c.data.positions, XYZ, 7.0, 0, None, (2.0, 1.0, -3.0)).tobytes())

    def test_no_strength_passes_the_mesh(self):
        c = carrier()
        for legacy in (block(strength=(0.0, 0.0, 0.0)), block(strength=(0.0, -0.0, 0.0), animate=1)):
            self.assertEqual(self.evaluate(modifier(legacy), c), (c, ()))

    def test_the_phase_may_be_animated(self):
        self.evaluate(modifier(block(animated=(noise.P_PHASE,))))
        self.evaluate(modifier(block(animated=())))

    def test_refused(self):
        turned = ((0.0, 1.0, 0.0, 0.0), (-1.0, 0.0, 0.0, 0.0)) + IDENTITY[2:]
        scaled = ((1.5, 0.0, 0.0, 0.0),) + IDENTITY[1:]
        moved = IDENTITY[:3] + ((1.0, 0.0, 0.0, 1.0),)
        cases = [
            (r"^Animate Noise is not evaluated$", modifier(block(animate=1)), {}),
            (r"^Animate Noise 2 is not known$", modifier(block(animate=2)), {}),
            (r"^fractal 2 is not known$", modifier(block(fractal=2)), {}),
            (r"^parameter 1 is animated \(a controller\)$", modifier(block(animated=(1, 7))), {}),
            (r"^parameter 6 is animated \(a controller\)$", modifier(block(animated=(6,))), {}),
            (r"^parameter 8 is animated \(a controller\)$", modifier(block(animated=(8,))), {}),
            (r"^its gizmo is turned or scaled \(not measured\)$", modifier(), {"gizmo": lambda s, m: (turned, ())}),
            (r"^its gizmo is turned or scaled \(not measured\)$", modifier(), {"gizmo": lambda s, m: (scaled, ())}),
            (r"^its gizmo and its center are both moved \(not measured\)$", modifier(),
             {"gizmo": lambda s, m: (moved, ()), "center": lambda s, m: ((0.0, 0.0, 1.0), ())}),
            (r"^no modifier context$", modifier(context=False), {}),
            (r"^its modifier context is not the identity \(not measured\)$", modifier(tm=moved), {}),
            (r"^2\.5 iterations \(not measured\)$", modifier(block(fractal=1, iterations=2.5)), {}),
            (r"^0 iterations \(not measured\)$", modifier(block(fractal=1, iterations=0.0)), {}),
            (r"^11 iterations \(not measured\)$", modifier(block(fractal=1, iterations=11.0)), {}),
            (r"^a roughness of -0\.1$", modifier(block(fractal=1, roughness=-0.1)), {}),
            (r"^a roughness of 1\.5$", modifier(block(fractal=1, roughness=1.5)), {}),
            (r"^a scale of 0$", modifier(block(scale=0.0)), {}),
            (r"^a scale of -7$", modifier(block(scale=-7.0)), {}),
            (r"^no parameter block \(reference slot 2\)$", modifier(False), {}),
            (r"^parameter 8 \(strength\) is not stored$", modifier(block(strength=None)), {}),
            (r"^parameter 8 \(strength\) is not finite$", modifier(block(strength=(1.0, math.nan, 0.0))), {}),
            (r"^parameter 8 \(strength\) is not a point: 5\.0$", modifier(block(strength=5.0)), {}),
            (r"^parameter 1 \(scale\) is not finite$", modifier(block(scale=math.inf)), {}),
            (r"^parameter 1 \(scale\) is not stored$", modifier(block(scale=None)), {}),
            (r"^parameter 0 \(seed\) is not an integer: 1\.5$", modifier(block(seed=1.5)), {}),
            (r"^parameter 0 \(seed\) is not an integer: True$", modifier(block(seed=True)), {}),
            (r"^parameter 5 \(Animate Noise\) is not stored$", modifier(block(animate=None)), {}),
            (r"^parameter 3 \(roughness\) is not a number: 'x'$", modifier(block(fractal=1, roughness="x")), {}),
            (r"^a noise coordinate is not finite$", modifier(block(scale=1e-310)), {}),
            (r"^a displaced vertex is not finite$", modifier(block(strength=(1e308, 0.0, 0.0))), {}),
            (r"^no gizmo \(reference slot 0\)$", modifier()._replace(refs={}), {"gizmo": noise.gizmo}),
        ]
        for pattern, m, kw in cases:
            with self.subTest(pattern):
                self.refused(pattern, m, **kw)

    def test_fractal_off_ignores_roughness_and_iterations(self):
        self.evaluate(modifier(block(roughness=7.0, iterations=2.5)))

    def test_a_sub_object_selection_below(self):
        c = carrier()
        picked = numpy.zeros(len(c.data.positions), dtype=bool)
        picked[:4] = True
        for sel in (stackeval.Selected(stackeval.VERTEX, picked), stackeval.Unknown("why")):
            with self.subTest(type(sel).__name__):
                self.refused(r"^%s is not evaluated \(not measured\)$" % re.escape(stackeval.SUB_OBJECT), modifier(),
                             c=c._replace(selection=sel))


def _stack_noise():
    """{node name: (the Noise's reader Modifier, the base's reader MeshData, noise.evaluate's (Carrier, notes))} of
    stack_noise, evaluated while the file is open (the evaluator reads the scene)."""
    out = {}
    with cfb.CompoundFile(NOISE) as cf:
        sc = reader_scene.Scene.from_file(cf)
        stacks = reader_modifiers.Modifiers(sc)
        for i in sc.walk():
            node = sc.node(i)
            st = stacks.stack(node)
            m = next(m for m in st.modifiers if m.class_id == classids.NOISE_MODIFIER)
            data = geometry.read_mesh(sc, st.base)
            out[node.name] = (m, data, noise.evaluate(sc, m, stackeval.of_base(data, stackeval.EDITABLE_POLY)))
    return out


@unittest.skipIf(numpy is None, "numpy missing")
@unittest.skipUnless(os.path.exists(NOISE), "no stack_noise")
class StackNoise(unittest.TestCase):
    """stack_noise against its sidecar: 3ds Max's d = (probed - below) / strength per axis, MaxDrop's the same."""

    @classmethod
    def setUpClass(cls):
        with open(NOISE[:-4] + ".eval.jsonl", encoding="ascii") as f:
            cls.side = {r["name"]: r for r in map(json.loads, f) if r}
        cls.nodes = _stack_noise()
        cls.edges = edges_of(cls.side["FixtureNoiseXYZ"]["below"]["faces"])
        cls.sweep = {}  # case name -> (seeds, V, 3) d of MaxDrop's rule on 3ds Max's below vertices

        for name, (_st, scale, _seed, fractal, offset) in CASES.items():
            below = numpy.asarray(cls.side[name]["below"]["verts"], dtype=numpy.float64)
            cls.sweep[name] = numpy.stack([noise.field(below, scale, s, fractal, offset) for s in SEEDS])

    def theirs(self, name):
        r = self.side[name]
        st = numpy.asarray(CASES[name][0])
        d = numpy.asarray(r["probed"]["verts"], dtype=numpy.float64) - numpy.asarray(r["below"]["verts"])
        return numpy.divide(d, st, out=numpy.zeros_like(d), where=st != 0)

    def case_axes(self):
        for name, case in CASES.items():
            for axis in range(3):
                if case[0][axis]:
                    yield name, axis

    def test_the_parameters_as_the_script_sets_them(self):
        for name, (m, _data, _result) in self.nodes.items():
            st, scale, seed, fractal, _offset = CASES[name]
            got = noise.params(m)
            self.assertEqual(got[:3], (st, scale, seed), name)
            if fractal is None:
                self.assertIsNone(got[3], name)
            else:  # the roughness a single-precision 0.3
                self.assertEqual((round(got[3][0], 6), got[3][1]), fractal, name)

    def test_the_base_is_3ds_max_below(self):
        for name, (_m, data, _result) in self.nodes.items():
            below = numpy.asarray(self.side[name]["below"]["verts"], dtype=numpy.float64)
            self.assertLess(float(numpy.abs(numpy.asarray(data.positions, dtype=numpy.float64) - below).max()), 1e-4,
                            name)

    def test_the_file_s_gizmo_and_center_reach_the_rule(self):
        """Each node equals the rule with its own parameters and the offset its gizmo or center holds in the file
        (FixtureNoiseGizmo [3, -2, 4], FixtureNoiseCenter [2, 1, -3]), and differs from the rule without it."""
        for name, (_m, data, (out, _notes)) in self.nodes.items():
            st, scale, seed, fractal, offset = CASES[name]
            if fractal is not None:
                fractal = (noise.params(_m)[3][0], fractal[1])  # the stored single-precision roughness
            self.assertEqual(out.data.positions.tobytes(),
                             noise.displace(data.positions, st, scale, seed, fractal, offset).tobytes(), name)
            if any(offset):
                self.assertNotEqual(out.data.positions.tobytes(),
                                    noise.displace(data.positions, st, scale, seed, fractal).tobytes(), name)

    def test_approximated(self):
        for name, (_m, _data, (_carrier, notes)) in self.nodes.items():
            self.assertEqual(notes, (noise.APPROXIMATED,), name)

    def test_an_axis_without_strength_keeps_its_bits(self):
        _m, data, (out, _notes) = self.nodes["FixtureNoiseZ"]
        self.assertEqual(out.data.positions[:, :2].tobytes(), data.positions[:, :2].tobytes())
        theirs = self.side["FixtureNoiseZ"]
        self.assertEqual([v[:2] for v in theirs["probed"]["verts"]], [v[:2] for v in theirs["below"]["verts"]])

    def test_the_vertices_an_axis_reads_alike_move_alike(self):
        below = numpy.asarray(self.side["FixtureNoiseXYZ"]["below"]["verts"], dtype=numpy.float64)
        for name, axis in self.case_axes():
            _m, data, (out, _notes) = self.nodes[name]
            ours = (numpy.asarray(out.data.positions, dtype=numpy.float64)[:, axis]
                    - numpy.asarray(data.positions, dtype=numpy.float64)[:, axis]) / CASES[name][0][axis]
            theirs = self.theirs(name)[:, axis]
            groups = collections.defaultdict(list)
            for k, v in enumerate(below):
                groups[tuple(numpy.round(v[list(noise._READS[axis])], 3))].append(k)
            with self.subTest(name=name, axis=axis):
                self.assertEqual(len(groups), 25)
                for members in groups.values():
                    self.assertLessEqual(float(numpy.ptp(theirs[members])), 3e-6)
                    self.assertLessEqual(float(numpy.ptp(ours[members])), 1e-5)

    def test_under_a_uvw_map_as_without(self):
        self.assertEqual(self.nodes["FixtureNoiseUVW"][2][0].data.positions.tobytes(),
                         self.nodes["FixtureNoiseXYZ"][2][0].data.positions.tobytes())
        r = self.side["FixtureNoiseUVW"]
        self.assertEqual(r["eval"]["verts"], r["probed"]["verts"])  # in 3ds Max too: the UVW Map moves nothing

    def test_faces_groups_ids_and_maps_stay(self):
        for name, (_m, data, (out, _notes)) in self.nodes.items():
            for field in ("loop_vertices", "loop_starts", "smoothing_groups", "material_ids", "maps"):
                self.assertIs(getattr(out.data, field), getattr(data, field), (name, field))

    def test_each_statistic_inside_the_seeds_band(self):
        for name, axis in self.case_axes():
            theirs = stats(self.theirs(name)[:, axis], self.edges)
            ours = numpy.array([stats(d[:, axis], self.edges) for d in self.sweep[name]])
            lo, hi = ours.min(axis=0), ours.max(axis=0)
            with self.subTest(name=name, axis=axis, theirs=theirs, low=lo.tolist(), high=hi.tolist()):
                self.assertLessEqual(abs(theirs[0]), HIGH * float(numpy.abs(ours[:, 0]).max()))
                for k in (1, 2, 3):
                    self.assertTrue(LOW * lo[k] <= theirs[k] <= HIGH * hi[k], k)

    def test_the_means_over_every_case_axis(self):
        theirs, ours = collections.defaultdict(list), collections.defaultdict(list)
        for name, axis in self.case_axes():
            t = stats(self.theirs(name)[:, axis], self.edges)
            o = numpy.array([stats(d[:, axis], self.edges) for d in self.sweep[name]])
            for k, key in ((1, "rms"), (2, "magnitude"), (3, "roughness")):
                theirs[key].append(t[k])
                ours[key].append(float(o[:, k].mean()))
        self.assertEqual(len(theirs["rms"]), 22)
        for key, margin in OVERALL.items():
            t, o = sum(theirs[key]) / 22, sum(ours[key]) / 22
            with self.subTest(key, theirs=t, ours=o):
                self.assertLessEqual(abs(o / t - 1.0), margin)

    def test_the_fractal_falloff(self):
        """FixtureNoiseFractal's RMS over FixtureNoiseXYZ's per axis (3ds Max: 0.94, 0.94, 1.02) inside MaxDrop's
        band over the seeds."""
        plain, fractal = self.theirs("FixtureNoiseXYZ"), self.theirs("FixtureNoiseFractal")
        for axis in range(3):
            theirs = stats(fractal[:, axis], self.edges)[1] / stats(plain[:, axis], self.edges)[1]
            ours = [stats(f[:, axis], self.edges)[1] / stats(p[:, axis], self.edges)[1]
                    for f, p in zip(self.sweep["FixtureNoiseFractal"], self.sweep["FixtureNoiseXYZ"])]
            with self.subTest(axis=axis, theirs=theirs, low=min(ours), high=max(ours)):
                self.assertTrue(LOW * min(ours) <= theirs <= HIGH * max(ours))

    def test_the_scale(self):
        """The median roughness at scale 13 over that at scale 7 (3ds Max's one pattern: 0.71, 0.71, 0.57)."""
        for axis in range(3):
            rough = [numpy.median([stats(d[:, axis], self.edges)[3] for d in self.sweep[name]])
                     for name in ("FixtureNoiseScale", "FixtureNoiseXYZ")]
            with self.subTest(axis=axis, ratio=rough[0] / rough[1]):
                self.assertTrue(0.55 <= rough[0] / rough[1] <= 0.85)


@unittest.skipIf(numpy is None, "numpy missing")
@unittest.skipUnless(os.path.exists(NOISE), "no stack_noise")
class TheRun(unittest.TestCase):

    def test_stack_noise(self):
        desc = conv.read(NOISE)
        nodes = {n.name: n for n in desc.nodes}
        self.assertEqual(sorted(nodes), sorted(CASES))
        for name, node in nodes.items():
            with self.subTest(name):
                self.assertEqual(node.applied, ("Noise", "UVW Map") if name == "FixtureNoiseUVW" else ("Noise",))
                self.assertEqual((node.modifiers, node.converted), ((), ()))
                self.assertEqual([r for i, r in desc.issues if i == node.index], [LINE])

    @unittest.skipUnless(os.path.exists(BASIC), "no stack_basic")
    def test_a_turbosmooth_above_a_noise_is_converted(self):
        """stack_basic's FixtureTurbo (a UVW Map under a TurboSmooth) with its UVW Map swapped for the shared Noise
        of FixtureSharedA under an identity context: a stack no fixture has."""
        with cfb.CompoundFile(BASIC) as cf:
            sc = reader_scene.Scene.from_file(cf)
            stacks = reader_modifiers.Modifiers(sc)
            shared = next(m for i in sc.walk() for m in stacks.stack(sc.node(i)).modifiers
                          if m.class_id == classids.NOISE_MODIFIER)
        shared = shared._replace(context=shared.context._replace(tm=IDENTITY))
        real = reader_modifiers.Modifiers.object_stack

        def swapped(self, i):
            st = real(self, i)
            kinds = [m.class_id for m in st.modifiers]
            if kinds == [classids.UVW_MAP, classids.TURBOSMOOTH]:
                return st._replace(modifiers=(shared,) + st.modifiers[1:])
            return st

        with mock.patch.object(reader_modifiers.Modifiers, "object_stack", swapped):
            desc = conv.read(BASIC)
        node = next(n for n in desc.nodes if n.name == "FixtureTurbo")
        # node.modifiers still names the UVW Map: the node's own list is read past the swapped stack
        self.assertEqual((node.applied, [c.name for c in node.converted]), (("Noise",), ["TurboSmooth"]))
        self.assertEqual([r for i, r in desc.issues if i == node.index], [LINE])


if __name__ == "__main__":
    unittest.main()
