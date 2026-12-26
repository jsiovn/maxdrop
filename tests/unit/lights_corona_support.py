# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What the tests of a CoronaLight share (test_lights_corona.py, test_lights_corona_cylinder.py,
test_lights_corona_more.py): its values."""
from . import lights_support as support

L, colors = support.L, support.colors
K = 683.0
DEFAULTS = {name: default for name, (_block, _pid, default) in L._CORONA_PARAMS.items()}


def light(**changes):
    v = {L.CLASS: L.CORONA, "file": None, "map": None, "ies": False, "listed": 0, "texture": None}
    v.update(DEFAULTS)
    v.update(changes)
    return v


def describe(scale=1.0, meters=support.MM, swatches=colors.GAMMA_ON, **changes):
    return L.describe(1, "x", light(**changes), meters, swatches, scale)


def cylinder(meters=support.MM, swatches=colors.GAMMA_ON, **changes):
    """(EmitterDescription, issues) of a CoronaLight of cylinder shape."""
    return L.corona_cylinder(1, "x", light(shape=L.CRN_CYLINDER, **changes), meters, swatches)
