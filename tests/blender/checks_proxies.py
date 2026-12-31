# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""proxy_voxels and corona_proxy imported: the objects that show one proxy file share its mesh, each with its own
materials; the sharp edges of a .cgeo; the import option Proxies; a damaged proxy file in a scene pack."""
import json
import os
import shutil
import tempfile
import zipfile

import bpy

from .core import check, empty_scene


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
    check_proxy_option(path)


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


def check_proxy_option(path):
    """proxy_voxels imported again with each choice of the option Proxies: the same objects are meshes, with 'PREVIEW'
    of the faces of their files' previews, with 'ALL' of the default import's; the report's line for the scene with
    'PREVIEW' alone. Leaves the scene empty."""
    from maxdrop.reader import vrmesh
    prop = bpy.ops.import_scene.maxdrop.get_rna_type().properties.get("proxies")
    check("option Proxies: an enum of three items, Up to the Budget its default",
          prop is not None and prop.name == "Proxies" and prop.default == 'BUDGET'
          and [(i.identifier, i.name, i.value) for i in prop.enum_items] == [
              ('PREVIEW', "Preview Meshes", 0), ('BUDGET', "Up to the Budget", 1), ('ALL', "All", 2)])
    faces, lines = {}, {}
    for choice in (None, 'BUDGET', 'ALL', 'PREVIEW'):
        empty_scene()
        result = bpy.ops.import_scene.maxdrop(filepath=path, **({} if choice is None else {"proxies": choice}))
        faces[choice] = {ob.name[len("FixtureVox"):]: len(ob.data.polygons) for ob in bpy.data.objects
                         if ob.type == 'MESH' and ob.name != "FixtureVoxSource"} if result == {'FINISHED'} else None
        body = bpy.data.texts["MaxDrop Report"].as_string()
        lines[choice] = [line.strip() for line in body.splitlines() if "proxies:" in line or "proxy:" in line]
    empty_scene()
    of = {name: len(vrmesh.read(os.path.join(os.path.dirname(path), name + ".vrmesh"), preview=True).data.loop_starts)
          for name in ("proxy_voxels", "proxy_frames", "proxy_cut")}
    previews = {name: of["proxy_frames" if name.startswith("Frames") else "proxy_cut" if name == "Cut"
                         else "proxy_voxels"] for name in faces[None] or ()}
    check("option Proxies: All and Up to the Budget import proxy_voxels as the default does",
          len(faces[None] or ()) == 8 and faces['ALL'] == faces[None] == faces['BUDGET']
          and lines['ALL'] == lines[None] == lines['BUDGET'], "%s %s" % (faces, lines))
    check("option Proxies: Preview Meshes gives the same objects the faces of their files' previews",
          faces['PREVIEW'] == previews != faces[None], "%s %s" % (faces['PREVIEW'], previews))
    added = [line for line in lines['PREVIEW'] if line not in lines[None]]
    check("option Proxies: with Preview Meshes one line more in the report, with the number of files",
          len(lines['PREVIEW']) == len(lines[None]) + 1 and len(added) == 1
          and "the preview mesh is built for 3 files" in added[0], str(lines['PREVIEW']))


def check_damaged_in_pack(max_path):
    """proxies.max and its .vrmesh in a .zip, one byte of the .vrmesh changed: the scene is imported, the objects that
    show the file are empties, the report names the file and the reason."""
    empty_scene()
    scratch = tempfile.mkdtemp(prefix="maxdrop-pack-damaged-")
    try:
        pack = os.path.join(scratch, "pack.zip")
        with zipfile.ZipFile(pack, "w", zipfile.ZIP_STORED) as z:
            z.write(max_path, "pack/proxies.max")
            z.write(max_path[:-4] + ".vrmesh", "pack/proxies/proxies.vrmesh")
        with open(max_path[:-4] + ".vrmesh", "rb") as f:
            proxy = f.read()
        with open(pack, "rb") as f:
            data = f.read()
        with open(pack, "wb") as f:
            f.write(data.replace(proxy, proxy[:-1] + bytes([proxy[-1] ^ 0x55])))
        result = bpy.ops.import_scene.maxdrop(filepath=pack)
        text = bpy.data.texts.get("MaxDrop Report")
        body = text.as_string() if text is not None else ""
        types = {n: getattr(bpy.data.objects.get(n), "type", None) for n in ("FixtureProxy", "FixtureProxyFlip")}
        reason = "probably damaged, its data cannot be unpacked"
        check("damaged proxy in a pack: the scene imported, its proxies empties, no file of it",
              result == {'FINISHED'} and set(types.values()) == {'EMPTY'}
              and any(ob.type == 'MESH' for ob in bpy.data.objects)
              and sorted(os.listdir(os.path.join(scratch, "pack"))) == [".maxdrop-pack.json", "proxies.max"],
              "%s %s %s" % (result, types, sorted(os.listdir(scratch))))
        check("damaged proxy in a pack: the report names the file and the reason",
              "\n  Refused: 1: pack/proxies/proxies.vrmesh (%s)\n" % reason in body
              and "\n    proxies.vrmesh: in the archive, refused: %s\n" % reason in body, body[-600:])
    finally:
        empty_scene()
        shutil.rmtree(scratch, ignore_errors=True)
