# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""placed(): the nodes of an oracle an import places, for the tests that pair them one to one with the nodes of a scene
description or with Blender's objects.

    oracle["nodes"] = placed(oracle["nodes"], classids.is_particle_flow)   # where the oracle is loaded, before any zip

The oracle lists every node of the file. Those of a Particle Flow are only counted (maxdrop/convert/scene/), but one
with a child node. Plain Python, no Blender; the rule is passed in, as each harness loads the add-on its own way.
"""


def placed(nodes, is_particle_flow):
    parents = {n["parent"] for n in nodes}

    def caught(n):
        cid = n["base_class_id"]
        return cid is not None and is_particle_flow(n["base_superclass"], tuple(int(x, 16) for x in cid))
    return [n for n in nodes if n["handle"] in parents or not caught(n)]
