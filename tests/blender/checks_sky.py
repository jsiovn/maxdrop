# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The Sky Texture node compat.sky_texture makes, on the Blender that runs the tests."""
import math

import bpy

from .core import check, close


def check_sky_texture():
    """compat.sky_texture on a World's tree: each model it can be asked for is the one this version has, without a note,
    with every value of the measurement (docs/FORMAT.md, "Blender's Sky Texture, measured") in place of the version's
    default, and its sun over -X +Y; a sun below the horizon is on it for Preetham and Hosek / Wilkie. For each model
    taken out of the node's own list, the one that stands in is in the list, the node takes it and the note names
    both."""
    from maxdrop import compat
    from maxdrop.build import sky
    new = bpy.app.version >= (5, 0, 0)
    haze, other_haze = ("aerosol_density", "dust_density") if new else ("dust_density", "aerosol_density")
    physical = "SINGLE_SCATTERING" if new else "NISHITA"
    world = bpy.data.worlds.new("SkyTexture")
    try:
        tree = compat.node_tree(world)
        plain = tree.nodes.new("ShaderNodeTexSky")
        models = [item.identifier for item in plain.bl_rna.properties["sky_type"].enum_items]
        check("sky texture: this version's haze", hasattr(plain, haze) and not hasattr(plain, other_haze))
        check("sky texture: every model of this version is known to the helper and measured",
              set(models) <= set(compat._SKY_NAMES) and all(sky.irradiance(m, 45) > 0.0 for m in models), str(models))
        for wanted, expected in (("PREETHAM", "PREETHAM"), ("HOSEK_WILKIE", "HOSEK_WILKIE"),
                                 (compat.SKY_PHYSICAL, physical)):
            node, used, notes = compat.sky_texture(tree, wanted, (-1.0, math.sqrt(3.0), 2.0 / math.sqrt(3.0)), 3.5, 0.6)
            label = "sky texture (%s)" % wanted.lower()
            check(label + ": the model, no note", (used, node.sky_type, notes) == (expected, expected, []),
                  "%s %s %s" % (used, node.sky_type, notes))
            check(label + ": the sun 30 degrees up, 30 from +Y toward -X, no disc",
                  close((node.sun_elevation, node.sun_rotation), (math.pi / 6, -math.pi / 6), 1e-6) and
                  close(node.sun_direction, (-math.sqrt(3.0) / 4, 0.75, 0.5), 1e-6) and node.sun_disc is False,
                  "%s %s %s" % (node.sun_elevation, node.sun_rotation, tuple(node.sun_direction)))
            values = {"altitude": 0.0, "air_density": 1.0, haze: 1.0, "ozone_density": 1.0, "sun_intensity": 1.0,
                      "sun_size": plain.sun_size}
            values.update({"turbidity": plain.turbidity, "ground_albedo": plain.ground_albedo} if used == physical else
                          {"turbidity": 3.5, "ground_albedo": 0.6})
            check(label + ": the values it was measured at",
                  all(math.isclose(getattr(node, name), value, abs_tol=1e-6) for name, value in values.items()),
                  str({name: getattr(node, name) for name in values}))
            low, _, notes = compat.sky_texture(tree, wanted, (-1.0, 0.0, -1.0))
            z, count = (-math.sqrt(0.5), 0) if used == physical else (0.0, 1)
            check(label + ": a sun 45 degrees below the horizon toward -X",
                  close((low.sun_elevation, low.sun_rotation), (-math.pi / 4, -math.pi / 2), 1e-6) and
                  close(low.sun_direction, (-math.sqrt(1.0 - z * z), 0.0, z), 1e-6) and len(notes) == count,
                  "%s %s %s %s" % (low.sun_elevation, low.sun_rotation, tuple(low.sun_direction), notes))
            left = [m for m in models if m != wanted and (wanted != compat.SKY_PHYSICAL or m not in sky.PHYSICAL)]
            used, note = compat.sky_type(wanted, left)
            node.sky_type = used
            check(label + ": without it another model of this version, said in a note",
                  used in left and node.sky_type == used and "its %s sky is used" % compat._SKY_NAMES[used] in note,
                  "%s %s" % (used, note))
    finally:
        bpy.data.worlds.remove(world)
