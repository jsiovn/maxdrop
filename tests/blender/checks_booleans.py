# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks of the Booleans (build.booleans): the evaluated mesh of each against 3ds Max's result in the sidecar, the
operand objects, the faces' materials, and what a cancelled or failed import leaves."""
import json
import os
import types

import bpy
from mathutils import Matrix, Vector

from .core import build_scene, check, empty_scene, ROOT, world_of
from .nodes import _advance, _cancel_run, _state, described
from .tables import BOOLEANS

VERTEX = 5e-4  # scene units: every vertex of 3ds Max's result has one of Blender's this near
VOLUME = 1e-4  # of the volume, and of the area of the faces of one material ID
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "compounds_helpers.max")


def _sidecar(path):
    """{name: (vertices, triangles, the material ID of each)} of 3ds Max's results, the vertices in the node's space
    (the sidecar's are before the node's object offset)."""
    with open(path[:-4] + ".oracle.json", encoding="utf-8") as f:
        nodes = {o["name"]: o for o in json.load(f)["nodes"]}
    out = {}
    with open(path[:-4] + ".mesh.jsonl", encoding="utf-8") as f:
        for d in map(json.loads, f):
            if d["name"] in BOOLEANS:
                rows = nodes[d["name"]]["object_transform"]
                to_world = Matrix([[rows[3 * c + r] for c in range(4)] for r in range(3)] + [[0.0, 0.0, 0.0, 1.0]])
                out[d["name"]] = ([to_world @ Vector(v) for v in d["verts"]], [f["v"] for f in d["faces"]],
                                  [f["mat"] for f in d["faces"]])
    return out


def _measured(points, triangles, ids):
    """(volume, {ID: area}) of triangles."""
    volume, areas = 0.0, {}
    for t, k in zip(triangles, ids):
        a, b, c = (points[v] for v in t)
        volume += a.dot(b.cross(c)) / 6.0
        areas[k] = areas.get(k, 0.0) + (b - a).cross(c - a).length / 2.0
    return volume, areas


def _evaluated(ob, meters):
    """(vertices in the world in scene units, triangles, the slot number of each) of ob with its modifiers."""
    bpy.context.view_layer.update()
    evaluated = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        matrix = world_of(ob)
        return ([(matrix @ v.co) / meters for v in mesh.vertices], [tuple(t.vertices) for t in mesh.loop_triangles],
                [t.material_index for t in mesh.loop_triangles])
    finally:
        evaluated.to_mesh_clear()


def _off(ob, meters, wanted):
    """(how far the vertex of 3ds Max's result with none of ob's near is from the nearest, the volumes' difference as a
    part of 3ds Max's)."""
    points, triangles, ids = _evaluated(ob, meters)
    far = max(min((p - w).length for p in points) for w in wanted[0]) if points else float("inf")
    volume, want = _measured(points, triangles, ids)[0], _measured(*wanted)[0]
    return far, abs(volume - want) / abs(want)


def _within(off):
    return off[0] <= VERTEX and off[1] < VOLUME


def _operands(ob):
    return [m.object for m in ob.modifiers if m.type == 'BOOLEAN']


def _below(ob):
    """Every operand object below ob, theirs too."""
    return [o for operand in _operands(ob) for o in [operand] + _below(operand)]


def check_booleans(path, desc, obs, meters):
    """compounds_helpers as imported (desc its description, obs its objects): each older Boolean's evaluated mesh within
    the bound of 3ds Max's result, its operand objects hidden, beside it and moved with it; the result is the same with
    the operands shown, and out of the bound with another operation."""
    results, by_name = _sidecar(path), {ob.name: ob for ob in obs}
    check("booleans: each is described", sorted(results) == sorted(BOOLEANS) and
          sorted(BOOLEANS) == sorted(n.name for n in desc.nodes if n.index in desc.booleans and n.mesh is not None),
          str(sorted(results)))
    for name, operations in BOOLEANS.items():
        label, ob = "booleans/" + name, by_name[name]
        kinds = [(m.type, m.operation, m.solver) for o in [ob] + _below(ob) for m in o.modifiers]
        check(label + ": its modifiers, the operands' own after them", kinds == [
            ('BOOLEAN', op, 'EXACT') for op in operations], str(kinds))
        off = _off(ob, meters, results[name])
        check(label + ": 3ds Max's result", _within(off), "vertex %.2g units, volume %.2g" % off)
        below = _below(ob)
        check(label + ": its operand objects: named after it, no node, hidden, in its collections",
              all(o.name.startswith(name + " Operand") and o.get("maxdrop_helper") == "operand" and o.hide_viewport
                  and o.hide_render and list(o.users_collection) == list(ob.users_collection) and o not in obs
                  for o in below), str([o.name for o in below]))
        check(label + ": parented without a transform of their own",
              all(o.parent == up and o.matrix_basis == Matrix() and o.matrix_parent_inverse == Matrix()
                  for up in [ob] + below for o in _operands(up)))
        for o in below:
            o.hide_viewport = False
        shown = _off(ob, meters, results[name])
        for o in below:
            o.hide_viewport = True
        check(label + ": the same with its operands shown", _within(shown) and abs(shown[0] - off[0]) < 1e-6 and
              abs(shown[1] - off[1]) < 1e-6, "vertex %.2g units, volume %.2g" % shown)
        basis = ob.matrix_basis.copy()
        move = Matrix.Translation(Vector((3.0, -2.0, 1.0)) * meters) @ Matrix.Rotation(0.7, 4, 'Z')
        ob.matrix_basis = move @ basis
        turned = Matrix.Translation(Vector((3.0, -2.0, 1.0))) @ Matrix.Rotation(0.7, 4, 'Z')
        moved = _off(ob, meters, ([turned @ v for v in results[name][0]],) + results[name][1:])
        follow = all((world_of(o).translation - world_of(ob).translation).length < 1e-6 for o in below)
        ob.matrix_basis = basis
        check(label + ": moved and turned, its operands with it", _within(moved) and follow,
              "vertex %.2g units, volume %.2g" % moved)
    ob = by_name["FixtureBoolSubtract"]
    ob.modifiers[0].operation = 'UNION'
    off = _off(ob, meters, results[ob.name])
    ob.modifiers[0].operation = 'DIFFERENCE'
    check("booleans: a union in place of FixtureBoolSubtract's difference is out of the bound", off[1] >= VOLUME,
          "vertex %.2g units, volume %.2g" % off)


def check_boolean_materials(modules):
    """compounds_helpers with a material per face ID on its Booleans: each face of the evaluated mesh has the material
    of the operand it comes from, by the area per ID of 3ds Max's result. A smoother of the node goes above its Boolean
    modifier; two nodes of one Boolean, the second hidden and frozen."""
    from maxdrop.build import modifiers as build_modifiers
    from maxdrop.convert import materials as convert_materials, modifiers as modifier_rules
    empty_scene()
    desc = described(FIXTURE)
    smoothed = next(n for n in desc.nodes if n.name == "FixtureBoolSubtract")
    irs = {k: types.SimpleNamespace(index=1000 + k, name="Id%d" % (k + 1), displacement=None, shadow_catcher=False)
           for k in (3, 1, 2)}
    conv = types.SimpleNamespace(material_for=lambda index, k: irs.get(k) if index == 1 else None)
    slots = convert_materials.assign(desc, {n.index: 1 for n in desc.nodes if n.name in BOOLEANS}, conv)
    _cols, built, _view_layer = build_scene(desc, "boolean_materials", modules, slots=slots,
                                            material=lambda ir: bpy.data.materials.new(ir.name))
    build_modifiers.add(desc, built, None)
    results = _sidecar(FIXTURE)
    for node in desc.nodes:
        if node.name not in BOOLEANS:
            continue
        ob = built.objects[node.index]
        points, triangles, numbers = _evaluated(ob, desc.meters)
        names = [s.material and s.material.name for s in ob.material_slots]
        got = _measured(points, triangles, [names[k] if k < len(names) else "past the slots" for k in numbers])[1]
        want = {"Id%d" % k: a for k, a in _measured(*results[node.name])[1].items()}
        check("booleans/%s: each face on the material of its operand" % node.name,
              set(got) == set(want) and all(abs(got[k] - a) < VOLUME * a for k, a in want.items()),
              "%s vs %s" % (got, want))
    empty_scene()
    # the Union's object under a second node, hidden and frozen
    shared, union = (next(n for n in desc.nodes if n.name == name) for name in ("FixtureBoolIntersect",
                                                                                 "FixtureBoolUnion"))
    desc.booleans[shared.index], shared.mesh = desc.booleans[union.index], union.mesh
    shared.hidden = shared.frozen = True
    smoothed.converted = (modifier_rules.ModifierDescription(
        0, modifier_rules.SUBSURF, "Round", "TurboSmooth", True, (("levels", 1), ("render_levels", 1)), None, None),)
    _cols, built, _view_layer = build_scene(desc, "boolean_smoothed", modules)
    build_modifiers.add(desc, built, None)
    ob = built.objects[smoothed.index]
    boxes = len(_evaluated(ob, desc.meters)[0]), len(_sidecar(FIXTURE)[smoothed.name][0])
    check("booleans: a converted modifier of the node above its Boolean modifier",
          [m.type for m in ob.modifiers] == ['BOOLEAN', 'SUBSURF'] and boxes[0] > boxes[1],
          "%s %s" % ([m.type for m in ob.modifiers], boxes))
    first, second = built.objects[union.index], built.objects[shared.index]
    a, b = _operands(first)[0], _operands(second)[0]
    check("booleans: two nodes of one Boolean: one mesh, one operand mesh, an operand object each",
          first.data == second.data and a.data == b.data and a != b and a.parent == first and b.parent == second)
    check("booleans: the operand of a frozen node is not selectable either", (a.hide_select, b.hide_select) == (
        False, True), "%s %s" % (a.hide_select, b.hide_select))
    second.hide_viewport = False
    second.hide_set(False)
    sizes = [_measured(*_evaluated(o, desc.meters))[0] for o in (first, second)]
    check("booleans: a node hidden in 3ds Max, shown again: the same solid", abs(sizes[0] - sizes[1]) <
          VOLUME * abs(sizes[0]), str(sizes))


def check_boolean_cleanup():
    """The operand objects of compounds_helpers go with the rest: closed while a second file is built, undone after a
    finished run, and when the build fails after they were made."""
    from maxdrop.build import collections as build_collections
    empty_scene()
    before, want = _state(), sum(map(len, BOOLEANS.values()))

    def operands():
        return sum(1 for ob in bpy.data.objects if ob.get("maxdrop_helper") == "operand")

    run = _cancel_run([FIXTURE, os.path.join(os.path.dirname(FIXTURE), "primitives.max")])
    steps = run.steps()
    held = _advance(steps, lambda: len(run._made) == 1 and len(bpy.data.objects) > len(BOOLEANS) + want)
    made = operands()
    steps.close()
    check("booleans: cancelled in the next file's build: the operand objects are gone",
          held and made == want and _state() == before, "%d made | %s | %s" % (made, _state(), before))

    run = _cancel_run([FIXTURE])
    steps = run.steps()
    ended = not _advance(steps, lambda: False)
    made = operands()
    run.undo()
    check("booleans: undo() removes the operand objects", ended and made == want and _state() == before,
          "%d made | %s | %s" % (made, _state(), before))

    original, seen = build_collections.finish, []

    def failing(*_args):
        seen.append(operands())
        raise RuntimeError("maxdrop test: build fails")

    build_collections.finish = failing
    try:
        try:
            bpy.ops.import_scene.maxdrop(filepath=FIXTURE)
        except RuntimeError:
            pass
    finally:
        build_collections.finish = original
    check("booleans: a build that fails after them removes the operand objects", seen == [want] and
          _state()[0] == before[0], "%s made | %s | %s" % (seen, _state(), before))
