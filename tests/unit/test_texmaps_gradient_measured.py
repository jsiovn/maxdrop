# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/texmaps/ on the Gradient map against 3ds Max 2020's renderMap samples of the gradients
fixture (gamma off: tiled with an offset, and with noise) and the gradients_gamma fixture (gamma on), no Blender
(maxdrop-em3.169).

    python -I -m unittest discover tests
"""
import os
import sys
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.texmaps_support import Fixture, tx  # noqa: E402 (after the loader)
from maxdrop_unit_tests.texmaps_gradient_support import deviation, samples  # noqa: E402

WORST = 2 / 255  # what a converted Gradient may differ from 3ds Max on any cell
# FixtureGradientNoise (noise amount 0.5, the other noise parameters as created) against the Gradient without noise
# MaxDrop draws: the noise moves the colors along the ramp by up to this much on a cell, this much on the mean cell
NOISE_WORST, NOISE_MEAN = 0.4450, 0.0934


class _Measured(unittest.TestCase):
    fixture = None

    def setUp(self):
        self.f = Fixture(self.fixture)
        self.samples = samples(self.fixture)

    def tearDown(self):
        self.f.close()

    def ramp(self, name, decoded):
        """The Color Ramp of map name, under the gamma-off Decode when decoded."""
        root = self.f.irs[name].textures["base_color"].root
        if decoded:
            self.assertIsInstance(root, tx.Decode, name)
            self.assertFalse(root.mean, name)
            root = root.input
        self.assertIsInstance(root, tx.ColorRamp, name)
        return root

    def stats(self):
        return (self.f.tex.stats.unsupported, self.f.tex.stats.peeled, self.f.tex.stats.approximated)


class TiledAndNoisy(_Measured):
    """gradients (gamma off): a tiled linear and a tiled radial Gradient (U / V tiling 2, an offset each) and one with
    noise. The tiled ones are exact: the UV turned, offset and tiled as every UVGen's (checker_uv), then wrapped to
    the tile (fract); of the candidates (the offset's sign, before or after the tiling; fract, mirror or clamp) only
    that fits the linear one (the radial one is symmetric: mirror fits it too)."""

    fixture = "gradients"

    def test_tiled(self):
        for name, kind, tiling, offset in (("FixtureGradientTiledLinear", tx.GRADIENT_LINEAR, (2.0, 2.0), (0.37, 0.13)),
                                           ("FixtureGradientTiledRadial", tx.GRADIENT_RADIAL, (2.0, 2.0), (-0.12, 0.38))):
            with self.subTest(name):
                ramp = self.ramp(name, decoded=True)
                self.assertEqual(ramp.input.kind, kind)
                for ours, theirs in zip(ramp.input.mapping.tiling + ramp.input.mapping.offset, tiling + offset):
                    self.assertAlmostEqual(ours, theirs, 6)
                worst, _mean = deviation(ramp, self.samples[name])
                self.assertLessEqual(worst, WORST, "the worst cell")

    def test_noise(self):
        """The noise is a line, the Gradient drawn without it: NOISE_WORST / NOISE_MEAN from 3ds Max's samples."""
        name = "FixtureGradientNoise"
        self.assertIn("Gradient %r: noise amount 0.5 not converted" % name, [r for _i, r in self.f.tex.stats.issues])
        worst, mean = deviation(self.ramp(name, decoded=True), self.samples[name])
        self.assertAlmostEqual(worst, NOISE_WORST, 3)
        self.assertAlmostEqual(mean, NOISE_MEAN, 3)

    def test_counts(self):
        for counter in self.stats():
            self.assertNotIn("Gradient", counter)
        self.assertEqual([r for _i, r in self.f.tex.stats.issues if r.startswith("Gradient '")],
                         ["Gradient 'FixtureGradientNoise': noise amount 0.5 not converted"])


class GammaOn(_Measured):
    """gradients_gamma (gamma on 2.2): the Gradient interpolates its swatches as stored, which with the gamma on are
    the linear colors MaxDrop's swatch rule gives (no Decode): exact. Interpolated decoded and encoded again it would
    be 51.7 / 255 off on the worst cell, decoded after the interpolation 73.2 / 255. The control of three 128 swatches
    reads 0.502 on every cell, as a 128 swatch renders with the gamma on."""

    fixture = "gradients_gamma"

    def test_control(self):
        for _u, _v, *rgb in self.samples["FixtureGradientGammaFlat"]:
            for c in rgb:
                self.assertAlmostEqual(c, 128 / 255, 5)
        ramp = self.ramp("FixtureGradientGammaFlat", decoded=False)
        self.assertLessEqual(deviation(ramp, self.samples["FixtureGradientGammaFlat"])[0], WORST)

    def test_ramp(self):
        ramp = self.ramp("FixtureGradientGammaRamp", decoded=False)
        self.assertAlmostEqual(ramp.stops[1][0], 0.4, 6)
        self.assertLessEqual(deviation(ramp, self.samples["FixtureGradientGammaRamp"])[0], WORST, "the worst cell")

    def test_counts(self):
        for counter in self.stats():
            self.assertNotIn("Gradient", counter)
        self.assertFalse([r for _i, r in self.f.tex.stats.issues if r.startswith("Gradient '")])


if __name__ == "__main__":
    unittest.main()
