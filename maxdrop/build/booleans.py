# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Blender's Boolean modifiers of the nodes whose 3ds Max object is a Boolean (convert.scene.booleans).

    add(desc, built)                    # after build.objects.build(desc, ...), before any other modifier

The node's object has the mesh of the operand it carries; each operation becomes a Boolean modifier, those of an operand
that is carried first, with an object of its own for what acts on it: a child of the node's object with no transform of
its own (the places are in the meshes), named after it, in its collections, hidden from the viewport and the render,
which does not change what the modifier does. An operand that is a Boolean itself has its own modifiers and operand
objects. They are no nodes: HELPER_PROPERTY says OPERAND, and they are in built.helpers.

The solver is EXACT, the one that Blender 4.2, 4.5 and 5.2 all have by that name; how close it comes to 3ds Max's
results is in docs/FORMAT.md, "Compound objects". A face the modifier takes from the other object keeps the number of
its slot there: convert.materials.assign gives the meshes of one Boolean the same slots.
"""
import bpy

from ..convert import scene as convert_scene
from .objects import HELPER_PROPERTY

OPERAND = "operand"
SOLVER = 'EXACT'


def add(desc, built):
    """The Boolean modifiers and operand objects of every node of desc that has a BooleanDescription."""
    for node in desc.nodes:
        d, ob = desc.booleans.get(node.index), built.objects.get(node.index)
        if ob is not None and isinstance(d, convert_scene.BooleanDescription):
            _modifiers(built, ob, d.modifiers()[1])


def _modifiers(built, ob, operations):
    for operation, acting in operations:
        md, inner = acting.modifiers() if isinstance(acting, convert_scene.BooleanDescription) else (acting, ())
        operand = _operand(ob, built.meshes[md.key])
        built.helpers.append(operand)
        _modifiers(built, operand, inner)
        mod = ob.modifiers.new("Boolean", 'BOOLEAN')
        mod.solver, mod.operation, mod.object = SOLVER, operation, operand


def _operand(ob, mesh):
    operand = bpy.data.objects.new(ob.name + " Operand", mesh)
    operand[HELPER_PROPERTY] = OPERAND
    for col in ob.users_collection:
        col.objects.link(operand)
    operand.parent = ob  # matrix_parent_inverse stays the identity
    operand.hide_render = operand.hide_viewport = True
    operand.hide_select = ob.hide_select
    return operand
