# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks of the named selection sets (build.collections): their collections and members, that they change nothing of
what an import shows, their names, and what a cancelled or failed import leaves."""
import contextlib
import json
import os
from unittest import mock

import bpy

from .core import check, empty_scene, objects_of, ROOT
from .nodes import _advance, _cancel_run, _state

PROPERTY = "maxdrop_selection_set"
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
FIXTURE = os.path.join(FIXTURES, "compounds_helpers.max")


def is_set(col):
    """Whether a collection is a named selection set's, or the parent of an import's."""
    return PROPERTY in col


def _imported(path, sets=None):
    """The scene description the operator built of path into an emptied scene; sets(desc) -> the selection sets it is
    given in place of the file's."""
    empty_scene()
    with _reading(sets) as read:
        result = bpy.ops.import_scene.maxdrop(filepath=path)
    bpy.context.view_layer.update()
    if result != {'FINISHED'}:
        raise RuntimeError("%s: %s" % (os.path.basename(path), result))
    return read[-1]


@contextlib.contextmanager
def _reading(sets=None):
    """The scene descriptions pipeline._read_scene gives meanwhile, their selection sets replaced by sets(desc)."""
    from maxdrop import pipeline
    original, read = pipeline._read_scene, []

    def reading(*args, **kwargs):
        got = original(*args, **kwargs)
        if sets is not None:
            got.desc.selection_sets = sets(got.desc)
        read.append(got.desc)
        return got

    with mock.patch.object(pipeline, "_read_scene", reading):
        yield read


def _every_node(desc):
    from maxdrop.convert import scene as convert_scene
    return [convert_scene.SelectionSetDescription("Every Node", tuple(n.index for n in desc.nodes))]


def _shown():
    """({object name: what an artist sees of it}, the names of the evaluated instances): of every object, the helper
    ones too, whether it is in the view layer, visible, hidden there, disabled in the viewport and in renders,
    selectable, and its collections but the sets'."""
    view_layer, out = bpy.context.view_layer, {}
    for ob in bpy.data.objects:
        inside = ob.name in view_layer.objects
        if inside:
            ob.select_set(True)
        out[ob.name] = (inside, ob.visible_get(), ob.hide_get(), ob.hide_viewport, ob.hide_render,
                        inside and ob.select_get(), [c.name for c in ob.users_collection if not is_set(c)])
        if inside:
            ob.select_set(False)
    instances = sorted(i.object.name for i in bpy.context.evaluated_depsgraph_get().object_instances)
    return out, instances


def _parents(root):
    return [c for c in root.children if is_set(c)]


def _layer_collections(lc):
    yield lc
    for child in lc.children:
        yield from _layer_collections(child)


def _excluded(cols):
    """Whether each collection is in the view layer, excluded."""
    found = {lc.collection: lc.exclude for lc in _layer_collections(bpy.context.view_layer.layer_collection)}
    return [found.get(c) for c in cols]


def check_selection_sets():
    """compounds_helpers: its two sets, against the names, members and order 3ds Max gave (params.jsonl)."""
    with open(FIXTURE[:-4] + ".params.jsonl", encoding="ascii") as f:
        want = [(d["set"], d["members"]) for d in map(json.loads, f) if "set" in d]
    _imported(FIXTURE)
    root = bpy.data.collections["compounds_helpers"]
    parents = _parents(root)
    check("selection sets: one collection Selection Sets below the file's, after its layers'",
          [(c.name, c[PROPERTY]) for c in parents] == [("Selection Sets", "")] and root.children[-1] == parents[0]
          and not parents[0].objects, str([(c.name, c[PROPERTY]) for c in parents]))
    sets = list(parents[0].children)
    got = [(c[PROPERTY], [ob.name for ob in c.objects]) for c in sets]
    check("selection sets: a collection per set, its exact name, its members alone in their order",
          got == want and [c.name for c in sets] == [name for name, _members in want], str(got))
    top = bpy.data.objects["FixturePointTop"]
    homes = [c.name for c in top.users_collection]
    check("selection sets: FixturePointTop is in its layer's collection and in both sets",
          sorted(homes) == ["0", "FixtureSetOne", "FixtureSetTwo"], str(homes))
    check("selection sets: the parent and the sets are excluded from the view layer",
          _excluded(parents + sets) == [True] * 3, str(_excluded(parents + sets)))
    body = bpy.data.texts["MaxDrop Report"].as_string().split("\n")
    check("selection sets: the report counts them", "Selection sets: 2" in body, "\n".join(body[:8]))
    shown = _shown()
    _imported(FIXTURE, lambda _desc: [])
    without = _shown()
    check("selection sets: every object is shown, hidden and rendered as without the sets",
          shown == without, str(_changes(shown, without)))
    check("selection sets: no collection of them without a set",
          not any(is_set(c) for c in bpy.data.collections)
          and "Selection sets" not in bpy.data.texts["MaxDrop Report"].as_string())


def _changes(a, b):
    """The objects of two _shown() that differ, with both rows."""
    return [(k, a[0].get(k), b[0].get(k)) for k in sorted(set(a[0]) | set(b[0])) if a[0].get(k) != b[0].get(k)]


def check_selection_sets_flags():
    """A set of every node of a file whose layers or nodes are hidden, frozen or do not render: none comes back into the
    view layer, none can be selected that could not. Of compounds_helpers: its Booleans' operands are in no set."""
    for name, out, held in (("layers_nested", {"FixtureUnderHiddenParent", "FixtureDeepNested"},
                             {"FixtureUnderFrozenParent"}),
                            ("layers_more", {"FixtureOnHiddenLayer"}, None), ("layers_flags", set(), None),
                            ("compounds_helpers", set(), None)):
        path = os.path.join(FIXTURES, name + ".max")
        _imported(path, lambda _desc: [])
        without = _shown()
        desc = _imported(path, _every_node)
        shown = _shown()
        objects = objects_of(desc)
        parent = _parents(bpy.data.collections[name])[0]
        check("selection sets: %s: a set of every node changes nothing of what is shown" % name, shown == without and
              list(parent.children[0].objects) == objects, str(_changes(shown, without)))
        check("selection sets: %s: the members of a hidden layer stay out of the view layer" % name,
              {ob.name for ob in objects if not shown[0][ob.name][0]} == out, str(shown[0]))
        if held is not None:
            got = {k for k, v in shown[0].items() if v[0] and not v[5]}
            check("selection sets: %s: a member of a frozen layer cannot be selected" % name, got == held, str(got))
        if name == "layers_nested":
            lc = bpy.context.view_layer.layer_collection.children[name].children[parent.name]
            lc.children[0].exclude = False
            ticked = _shown()[0]
            got = {k for k, v in ticked.items() if v != shown[0][k]}
            check("selection sets: layers_nested: ticking the set alone brings back the members of a hidden layer and "
                  "makes those of a frozen one selectable, as SUPPORT.md says", lc.exclude and got == out | held
                  and all(ticked[k][0] and ticked[k][1] and ticked[k][5] for k in got), str(ticked))
        if name == "layers_flags":
            row = shown[0]["FixtureHidden"], shown[0]["FixtureNoRender"]
            check("selection sets: layers_flags: a hidden member stays hidden, one that does not render does not",
                  row[0][1:4] == (False, True, True) and row[1][4], str(row))


def check_selection_sets_names():
    """Blender makes a collection's name unique and cuts it; the property keeps the set's own."""
    from maxdrop.convert import scene as convert_scene
    names = ["0", "Twin", "Twin", "\u4e2d" * 255, "Selection Sets"]

    def sets(desc):
        first = desc.nodes[0].index
        return [convert_scene.SelectionSetDescription(n, (first,) if k else ()) for k, n in enumerate(names)]

    empty_scene()
    with _reading(sets):
        for _ in range(2):
            bpy.ops.import_scene.maxdrop(filepath=FIXTURE)
    roots = [bpy.data.collections[n] for n in ("compounds_helpers", "compounds_helpers.001")]
    parents = [_parents(root) for root in roots]
    got = [[(c[PROPERTY], len(c.objects)) for c in p.children] for ps in parents for p in ps]
    check("selection sets: two imports, each its own parent and sets by their exact names, an empty one kept",
          got == [[(n, int(k > 0)) for k, n in enumerate(names)]] * 2, ascii(got))
    given = [c.name for c in parents[0][0].children]
    check("selection sets: a set named as a layer or another set gets the suffix, the layer keeps its name",
          roots[0].children[0].name == "0" and given[:3] == ["0.001", "Twin", "Twin.001"]
          and parents[0][0].name == "Selection Sets" and given[4] == "Selection Sets.001"
          and names[3].startswith(given[3]) and given[3], ascii(given))


def check_selection_sets_cleanup():
    """No collection stays of an import that is cancelled, undone, or fails: after the members are linked, or while the
    sets' collections are made."""
    from maxdrop.build import collections as build_collections
    empty_scene()
    before = _state()

    def made():
        return sum(map(is_set, bpy.data.collections))

    run = _cancel_run([FIXTURE, os.path.join(FIXTURES, "primitives.max")])
    steps = run.steps()
    held = _advance(steps, lambda: len(run._made) == 1 and len(bpy.data.collections) > 5)
    seen = made()
    steps.close()
    check("selection sets: cancelled in the next file's build: their collections are gone",
          held and seen == 3 and not bpy.data.collections and _state() == before,
          "%d made | %s | %s" % (seen, _state(), [c.name for c in bpy.data.collections]))

    run = _cancel_run([FIXTURE])
    ended, seen = not _advance(run.steps(), lambda: False), made()
    run.undo()
    check("selection sets: undo() removes their collections", ended and seen == 3 and not bpy.data.collections
          and _state() == before, "%d made | %s" % (seen, [c.name for c in bpy.data.collections]))

    original, seen = build_collections.finish, []

    def failing(cols, view_layer):
        original(cols, view_layer)
        seen.append([len(c.objects) for c in bpy.data.collections if is_set(c)])
        raise RuntimeError("maxdrop test: build fails")

    with mock.patch.object(build_collections, "finish", failing), contextlib.suppress(RuntimeError):
        bpy.ops.import_scene.maxdrop(filepath=FIXTURE)
    check("selection sets: a build that fails after them leaves no collection", len(seen) == 1
          and sorted(seen[0]) == [0, 2, 3] and not bpy.data.collections and not bpy.data.objects,
          "%s | %s" % (seen, [c.name for c in bpy.data.collections]))

    def unnamed(desc):  # the second set's name is refused by Blender
        return [s._replace(name=n) for s, n in zip(desc.selection_sets, ("good", None))]

    with _reading(unnamed) as read, contextlib.suppress(RuntimeError):
        bpy.ops.import_scene.maxdrop(filepath=FIXTURE)
    check("selection sets: one that fails while they are made leaves no collection", len(read) == 1
          and not bpy.data.collections and not bpy.data.objects, str([c.name for c in bpy.data.collections]))
    empty_scene()
