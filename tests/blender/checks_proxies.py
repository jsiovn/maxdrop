# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""proxy_voxels and corona_proxy imported: the objects that show one proxy file share its mesh, each with its own
materials; the sharp edges of a .cgeo."""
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


def check_corona_proxies(path):
    """corona_proxy: one .cgeo at three sizes, its sharp edges from the normals of the sidecar's source mesh."""
    obs = bpy.data.objects
    single, others = obs["FixtureGeoProxy"], [obs["FixtureGeo" + k] for k in ("Anim", "Pair", "PairInst")]
    forced = [obs["FixtureGeo" + k] for k in ("Inches", "Millimeters")]
    check("corona_proxy: four objects of one file and unit share its mesh, the two of a forced unit have their own",
          single.data.users == 4 and all(ob.data == single.data for ob in others)
          and len({ob.data.name for ob in [single] + forced}) == 3, "%d users" % single.data.users)
    with open(path[:-4] + ".mesh.jsonl", encoding="utf-8") as f:
        faces = next(d["faces"] for d in map(json.loads, f) if d["name"] == "FixtureGeoSource" and "verts" in d)
    ends, want = {}, set()
    for face in faces:
        normal = dict(zip(face["v"], face["n"]))
        for k in range(3):
            edge = tuple(sorted((face["v"][k], face["v"][(k + 1) % 3])))
            here = normal[edge[0]] + normal[edge[1]]
            if any(abs(x - y) > 1e-5 for x, y in zip(here, ends.setdefault(edge, here))):
                want.add(edge)
    for ob in [single] + forced:
        flags = ob.data.attributes["sharp_edge"].data
        got = {tuple(sorted(e.vertices)) for e in ob.data.edges if flags[e.index].value}
        check("corona_proxy: %s's sharp edges are those of the file's normals" % ob.name, want and got == want,
              str(sorted(got ^ want)))
