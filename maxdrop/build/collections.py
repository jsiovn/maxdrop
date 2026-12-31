# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The collections of an import: one named after the file, below it one per 3ds Max layer, nested like the layers, and
one per named selection set.

    cols = make(desc, parent, "scene")  # parent: the collection the file's collection goes into
    built = objects.build(desc, cols.root, cols, view_layer)
    link_sets(cols, built.objects)      # the selection sets' members, after build.modifiers.add
    finish(cols, view_layer)            # the layers' visibility, once the objects are in

cols.of(node) is the collection of a node's object: its layer's, or the file's collection when the node has no
layer. A layer hidden in 3ds Max is excluded in the view layer (LayerCollection.exclude), which also leaves out
the layers below it, as 3ds Max hides them; a frozen one gets hide_select. A layer that does not render gets no
hide_render: in 3ds Max it hides only its own By Layer nodes, which carry that in their own flag. finish() comes
after the objects are linked: an object of an excluded collection is not in the view layer, and hiding it there
(Object.hide_set) would fail.

A selection set's collection holds the objects of its members beside their layers' collections. The sets are below one
collection, SETS_NAME, excluded like a hidden layer: a member of a hidden layer would come back into the view layer
through an included one. Blender makes a collection's name unique in the file and cuts it, so SET_PROPERTY keeps the
set's own name ("" on SETS_NAME's collection).
"""
import bpy

SETS_NAME = "Selection Sets"
SET_PROPERTY = "maxdrop_selection_set"


class Collections:
    """root the file's collection, layers {layer object index: Collection}, sets [(a selection set's Collection, the
    node indices of its members)], excluded the collections to exclude, made every collection, a parent first."""
    __slots__ = ("root", "layers", "sets", "excluded", "made")

    def __init__(self, name):
        self.layers, self.sets, self.excluded, self.made = {}, [], [], []
        self.root = self.new(name)

    def new(self, name):
        col = bpy.data.collections.new(name)
        self.made.append(col)
        return col

    def of(self, node):
        return self.layers.get(node.layer, self.root)

    def remove(self):
        """Remove the collections; their objects stay."""
        for col in reversed(self.made):
            bpy.data.collections.remove(col)


def make(desc, parent, name):
    """The file's collection, linked to parent, with a child collection per layer of desc (parents first), then those of
    its selection sets, without their members. When it fails, the collections it made are removed again before the
    exception goes on."""
    cols = Collections(name)
    try:
        parent.children.link(cols.root)
        for layer in desc.layers:
            col = cols.new(layer.name)
            cols.layers.get(layer.parent, cols.root).children.link(col)
            cols.layers[layer.index] = col
            col.hide_select = layer.frozen
            if layer.hidden:
                cols.excluded.append(col)
        if desc.selection_sets:
            _make_sets(cols, desc.selection_sets)
    except BaseException:
        cols.remove()
        raise
    return cols


def _make_sets(cols, sets):
    parent = cols.new(SETS_NAME)
    cols.root.children.link(parent)
    parent[SET_PROPERTY] = ""
    cols.excluded.append(parent)
    for s in sets:
        col = cols.new(s.name)
        parent.children.link(col)
        col[SET_PROPERTY] = s.name
        cols.sets.append((col, s.members))


def link_sets(cols, objects):
    """Link the members' objects (objects: {node index: Object}) into their sets' collections. Not before the modifiers
    are added: their helper objects go into every collection the object is in."""
    for col, members in cols.sets:
        for i in members:
            col.objects.link(objects[i])


def layer_collection(view_layer, collection):
    """The LayerCollection of collection in view_layer, None when the view layer does not hold it."""
    stack = [view_layer.layer_collection]
    while stack:
        lc = stack.pop()
        if lc.collection == collection:
            return lc
        stack.extend(lc.children)
    return None


def finish(cols, view_layer):
    """Exclude the hidden layers' collections and the selection sets' from view_layer."""
    for col in cols.excluded:
        lc = layer_collection(view_layer, col)
        if lc is not None:
            lc.exclude = True
