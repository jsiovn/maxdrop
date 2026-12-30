# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks of a VRaySun's exclude or include list as light linking: sun_lists as imported, rendered against V-Ray's
render of the same file, saved and opened again, cancelled, undone and failed imports."""
import contextlib
import os
import shutil
import tempfile
from unittest import mock

import bpy

from .checks_builder_inputs import _render_mean
from .core import check, empty_scene, ROOT
from .nodes import _advance, _cancel_run, _state
from .tables import SUN_LISTS

FIXTURES = os.path.join(ROOT, "tests", "fixtures")
FIXTURE = os.path.join(FIXTURES, "sun_lists.max")
# V-Ray 5.2's render of the fixture, one sun on at a time (docs/FORMAT.md, "A sun's exclude list"): what is lit of the
# floor under the plate, the plate, the open floor, the post
LIT = {"FixtureSunPlain": (0, 1, 1, 1), "FixtureSunShadow": (1, 1, 1, 1), "FixtureSunLight": (0, 0, 1, 1),
       "FixtureSunBoth": (1, 0, 1, 0), "FixtureSunOnly": (0, 0, 0, 1), "FixtureSunCast": (1, 1, 1, 1),
       "FixtureSunNone": (0, 0, 0, 0), "FixtureSunGone": (0, 1, 1, 1)}
SPOTS = ((0.1, 0.1, 0.5), (0.1, 0.1, 1.5), (-1.5, 0.0, 0.5), (1.5, 0.0, 0.7))  # a camera's place over each, meters


def is_list(col):
    """Whether a collection is the one of a sun's list."""
    return col.name in {"%s %s" % (k, "Include" if v[0] else "Exclude") for k, v in SUN_LISTS.items() if v}


def _linked(ob):
    """The light linking of ob as a row of SUN_LISTS, None without; the light's own object alone is an empty set."""
    link = ob.light_linking
    cols = [link.receiver_collection, link.blocker_collection]
    used = [c for c in cols if c is not None]
    if not used:
        return None
    states = {m.light_linking.link_state for m in used[0].collection_objects}
    names = {o.name for o in used[0].objects}
    if len(set(used)) != 1 or len(states) != 1:
        return "%s %s" % (used, states)
    return states == {'INCLUDE'}, cols[0] is not None, cols[1] is not None, names - {ob.name}


def _rows():
    return {name: _linked(bpy.data.objects[name]) for name in SUN_LISTS}


def check_light_links():
    """sun_lists: each list as the sun's light linking, in a collection no scene shows; the report's line where EEVEE
    ignores it; the same after a save and a reload; V-Ray's render in Cycles, on 4.5 and 5.x in EEVEE too."""
    from maxdrop import compat
    empty_scene()
    bpy.ops.import_scene.maxdrop(filepath=FIXTURE)
    check("light links: each sun's list", _rows() == SUN_LISTS, str(_rows()))
    cols = [c for c in bpy.data.collections if is_list(c)]
    shown = set(bpy.context.scene.collection.children_recursive)
    check("light links: one collection per list, named after its sun, in no scene",
          len(cols) == sum(map(bool, SUN_LISTS.values())) and not shown & set(cols),
          str([c.name for c in cols]))
    body = bpy.data.texts["MaxDrop Report"].as_string()
    check("light links: the report names EEVEE where it ignores them",
          ("light linking: lights with an exclude or include list: 6." in body) == (not compat.eevee_light_linking()),
          body[:900])
    scratch = tempfile.mkdtemp(prefix="maxdrop-light-links-")
    try:
        _check_render(scratch)
        path = os.path.join(scratch, "links.blend")
        bpy.data.libraries.write(path, {bpy.context.scene}, fake_user=False)
        empty_scene()
        with bpy.data.libraries.load(path) as (there, here):
            here.objects = [n for n in there.objects if n in SUN_LISTS]
        check("light links: kept in a saved file", _rows() == SUN_LISTS, str(_rows()))
    finally:
        empty_scene()
        shutil.rmtree(scratch, ignore_errors=True)


def _check_render(scratch):
    from maxdrop import compat
    scene = bpy.context.scene
    settings = ((scene.render, ("engine", "filepath")), (scene.view_settings, ("view_transform",)),
                (scene.render.image_settings, ("file_format",)),
                (scene.cycles, ("samples", "use_denoising", "max_bounces")))
    saved = scene.world, [(o, a, getattr(o, a)) for o, names in settings for a in names]
    try:
        scene.world = None
        scene.render.resolution_x = scene.render.resolution_y = 8
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = 'OPEN_EXR'
        scene.view_settings.view_transform = 'Standard'
        scene.view_settings.exposure = 0.0
        scene.cycles.samples, scene.cycles.use_denoising, scene.cycles.max_bounces = 16, False, 0
        white = bpy.data.materials.new("Links")
        tree = compat.node_tree(white)
        tree.nodes.clear()
        diffuse = tree.nodes.new("ShaderNodeBsdfDiffuse")
        diffuse.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        tree.links.new(diffuse.outputs[0], tree.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
        for mesh in bpy.data.meshes:
            mesh.materials.append(white)
            mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))  # smooth: maxdrop-0nh.43
        cams = []
        for k, spot in enumerate(SPOTS):
            data = bpy.data.cameras.new("Links%d" % k)
            data.angle, data.clip_start = 0.1, 0.01  # EEVEE of 4.x loses the plate's shadow in so narrow an ORTHO view
            cams.append(bpy.data.objects.new("Links%d" % k, data))
            cams[-1].location = spot  # looking down
            scene.collection.objects.link(cams[-1])
        eevee = 'BLENDER_EEVEE' if bpy.app.version >= (5, 0, 0) else 'BLENDER_EEVEE_NEXT'
        for engine in ('CYCLES', eevee) if compat.eevee_light_linking() else ('CYCLES',):
            scene.render.engine = engine
            got = {}
            for name in SUN_LISTS:
                for other in SUN_LISTS:
                    bpy.data.objects[other].hide_render = other != name
                got[name] = [_render_mean(scene, cam, os.path.join(scratch, "spot.exr")) for cam in cams]
            full = got["FixtureSunPlain"][2]  # the open floor under the sun without a list
            check("light links: %s lights and shadows what V-Ray does" % engine, full > 1.0 and all(
                abs(v / full - lit) < 0.02 for name, row in got.items() for v, lit in zip(row, LIT[name])),
                str({k: [round(v / full, 3) if full else v for v in row] for k, row in got.items()}))
    finally:
        scene.world = saved[0]
        for o, a, value in saved[1]:
            setattr(o, a, value)


def check_light_links_cleanup():
    """No collection of a list stays of an import that is cancelled, undone, or fails after they are made."""
    from maxdrop.build import light_links
    empty_scene()
    before = _state()

    def made():
        return sum(map(is_list, bpy.data.collections))

    run = _cancel_run([FIXTURE, os.path.join(FIXTURES, "primitives.max")])
    steps = run.steps()
    held = _advance(steps, lambda: len(run._made) == 1 and len(bpy.data.collections) > 8)
    seen = made()
    steps.close()
    check("light links: cancelled in the next file's build: their collections are gone",
          held and seen == 6 and not bpy.data.collections and _state() == before, "%d %s" % (seen, _state()))
    run = _cancel_run([FIXTURE])
    ended, seen = not _advance(run.steps(), lambda: False), made()
    run.undo()
    check("light links: undo() removes their collections", ended and seen == 6 and not bpy.data.collections
          and _state() == before, "%d %s" % (seen, _state()))
    original, seen = light_links.link, []

    def failing(*args):
        original(*args)
        seen.append(made())
        raise RuntimeError("maxdrop test: build fails")

    with mock.patch.object(light_links, "link", failing), contextlib.suppress(RuntimeError):
        bpy.ops.import_scene.maxdrop(filepath=FIXTURE)
    check("light links: a build that fails after them leaves no collection", seen == [6]
          and not bpy.data.collections and not bpy.data.objects, str(seen))
    empty_scene()
