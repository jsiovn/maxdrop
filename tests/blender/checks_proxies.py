# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""proxy_voxels imported: the objects that show one .vrmesh share its mesh, each with its own materials."""
import json

import bpy

from .core import check


def check_proxies(path):
    obs = bpy.data.objects
    single, others = obs["FixtureVoxProxy"], [obs["FixtureVoxProxy" + k] for k in ("A", "B", "AInst")]
    flipped = obs["FixtureVoxProxyFlip"]
    check("proxy_voxels: four objects of one file share its mesh, the flipped one has its own",
          single.data.users == 4 and all(ob.data == single.data for ob in others) and flipped.data != single.data,
          "%d users" % single.data.users)
    with open(path[:-4] + ".mesh.jsonl", encoding="utf-8") as f:
        ids = next([face["mat"] for face in d["faces"]] for d in map(json.loads, f)
                   if d["name"] == single.name and "verts" in d)

    def drawn(ob):
        slots = [slot.material for slot in ob.material_slots]
        return [slots[p.material_index] and slots[p.material_index].name for p in ob.data.polygons]
    got = drawn(single)
    check("proxy_voxels: FixtureVoxProxy's Multi/Sub-Object material by the IDs of 3ds Max's faces",
          len(set(ids)) == 3 and got == ["FixtureVoxSub%d" % k for k in ids], str(sorted(set(map(str, got)))))
    check("proxy_voxels: the instance keeps its own material on the shared mesh",
          set(drawn(obs["FixtureVoxProxyAInst"])) == {"FixtureVoxMtl"}, str(set(drawn(obs["FixtureVoxProxyAInst"]))))
