# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The switches of modifiers that keep them one container down (modifier_switches), through maxdrop/convert: an Edit
Poly that moves a corner by [2, 3, 4] is applied when it renders and left out when it does not. The reader is compared
with the oracle in tests/unit/test_modifiers.py.

    python -I -m unittest discover tests
"""
import importlib
import os
import sys
import types
import unittest

try:
    import numpy
except ImportError:
    numpy = None

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.parity_support import _oracle, _PKG, ROOT  # noqa: E402 (after the loader)

PATH = os.path.join(ROOT, "tests", "fixtures", "modifier_switches.max")
# the box's top in 3ds Max's render: 24 with the corner moved, 20 without
TOPS = {"Named": 24.0, "Off": 20.0, "OffViews": 24.0, "OffRenders": 20.0}


@unittest.skipIf(numpy is None, "numpy missing")
class Switches(unittest.TestCase):
    def test_an_edit_poly_that_does_not_render_is_left_out(self):
        desc = importlib.import_module(_PKG + ".convert.scene").read(PATH)
        nodes = {n.name: n for n in desc.nodes}
        for which, top in TOPS.items():
            node = nodes["FixtureSwEPoly" + which]
            mesh = desc.meshes[node.mesh]
            self.assertAlmostEqual(float(mesh.positions[:, 2].max()) / desc.meters, top, places=4, msg=which)
            self.assertEqual((node.applied, node.modifiers), ((("Edit Poly",), ()) if top > 20.0 else
                                                              ((), ("Edit Poly",))), which)

    def test_the_oracle_shows_each_switch(self):
        """The fixture holds what the parity test compares: per class a name and each switch off alone."""
        found = {}
        for n in _oracle(PATH)["nodes"]:
            (m,) = n["modifiers"]
            found[n["name"][len("FixtureSw"):]] = (m["name"], m["enabled"], m["enabled_in_views"],
                                                   m["enabled_in_renders"])
        for kind, shown in (("EPoly", "Edit Poly"), ("Corona", "CoronaDisplacementMod")):
            self.assertEqual([found[kind + w] for w in TOPS], [
                ("FixtureSwName", True, True, True), (shown, False, True, True), (shown, True, False, True),
                (shown, True, True, False)])


if __name__ == "__main__":
    unittest.main()
