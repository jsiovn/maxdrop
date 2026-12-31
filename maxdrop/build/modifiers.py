# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Blender modifiers on the built objects, from the convert.modifiers ModifierDescriptions of a SceneDescription.

    add(desc, built, builder)           # after build.objects.build(desc, ...): every node.converted on its object

The Boolean modifiers of a node that is a Boolean in 3ds Max come first (build.booleans), below its converted ones.
Each node's converted modifiers are added in their order (3ds Max's, bottom first, but a Symmetry convert.scene moves
below a Shell whose rim lies on its plane), named as in 3ds Max, with their settings; a setting this Blender lacks
is skipped and counted in the result. A Mirror whose plane is not the object's own gets an empty as its mirror
object: a child of the object (identity parent inverse, so it follows the
object), placed at the description's frame (a shear kept in its parent inverse, as build.objects keeps a node's),
in the object's collection, hidden and frozen with the object, not rendered. It is no node and no root: not in
built.objects or built.helpers. A mesh whose description asks for creases (a converted smoother separates by
smoothing groups) gets crease_edge 1.0 on its sharp edges, the generic attribute Blender 4.0 and later read for edge
creases; not on its open edges (one face): those are sharp only for a Shell's rim (convert.scene), and a crease on a
boundary would change how Subdivision Surface rounds it.

A displacement modifier (convert.displace) becomes a Displace, the last of its object's, right above a simple
subdivision of its own when it has a density: one description, one or two modifiers. Its texture reads the image that
builder (a build.materials.MaterialBuilder) loads; one that does not load, or a UV map the mesh had no room for, leaves
the modifier out: the description then says so as if it had not been converted, for the report.
"""
import dataclasses
import traceback

import bpy
from mathutils import Matrix

from ..convert import displace as rule, modifiers as rules, scene as convert_scene, texmaps
from . import booleans, displace
from .objects import HELPER_PROPERTY, _keep_shear

MIRROR_HELPER = "mirror"
CREASE_ATTRIBUTE = "crease_edge"
EMPTY_SIZE = 0.25
DENSITY = " Density"  # after a displacement modifier's name: the subdivision below its Displace


def _crease(mesh):
    import numpy
    sharp = mesh.attributes.get("sharp_edge")
    flags = numpy.zeros(len(mesh.edges), dtype=bool)
    if sharp is not None and len(flags):
        sharp.data.foreach_get("value", flags)
        if flags.any():
            edge_of_loop = numpy.empty(len(mesh.loops), dtype=numpy.int32)
            mesh.loops.foreach_get("edge_index", edge_of_loop)
            flags &= numpy.bincount(edge_of_loop, minlength=len(flags)) != 1
    crease = mesh.attributes.get(CREASE_ATTRIBUTE)
    if crease is None:
        crease = mesh.attributes.new(CREASE_ATTRIBUTE, 'FLOAT', 'EDGE')
    crease.data.foreach_set("value", flags.astype(numpy.float32))


def _mirror_object(ob, frame):
    empty = bpy.data.objects.new(ob.name + " Mirror", None)
    empty.empty_display_type = 'ARROWS'
    empty.empty_display_size = EMPTY_SIZE
    empty[HELPER_PROPERTY] = MIRROR_HELPER
    for col in ob.users_collection:
        col.objects.link(empty)
    empty.parent = ob
    empty.matrix_parent_inverse = Matrix.Identity(4)
    empty.matrix_basis = Matrix(frame)
    rows = tuple(tuple(frame[c][r] for c in range(4)) for r in range(4))  # sheared() reads row vectors
    if convert_scene.sheared(rows):
        _keep_shear(empty, frame)
    empty.hide_render = True
    empty.hide_viewport = ob.hide_viewport
    empty.hide_select = ob.hide_select
    return empty


class _Displacements:
    """The Displace modifiers of one import: textures, one per image and settings; grey, whether an image is one a color
    ramp reads right (build.displace.is_grey, which reads every pixel)."""

    def __init__(self, desc, builder):
        self.desc, self.builder, self.textures, self.grey = desc, builder, {}, {}

    def add(self, node, ob, md):
        """md's modifiers on ob, the Displace returned; None, and md taken back from node.converted, when its texture
        cannot be made."""
        d, tex = md.displace, None
        if d is not None and d.image is not None:
            try:
                tex = self._texture(node, ob, md, d)
            except Exception as e:  # a texture never costs the import
                print("MaxDrop: displacement texture of %s not made:\n%s" % (ob.name, traceback.format_exc()), end="")
                tex = rule.NOT_MADE % (type(e).__name__, e)
            if isinstance(tex, str):
                node.converted = tuple(m for m in node.converted if m is not md)
                node.modifiers += (md.class_name,)
                self.desc.issues.append((node.index, rule.NOT_APPLIED % (md.class_name, tex)))
                return None
        if d is not None and d.density is not None:
            sub = displace.densify(ob, md.name + DENSITY, *d.density)
            sub.show_viewport = md.show_viewport
        return displace.displace(ob, md.name, 0.0, 0.0, tex, d.uv_layer if d is not None else "")

    def _texture(self, node, ob, md, d):
        """The Texture of Displace d, or why there is none."""
        if ob.data.uv_layers.get(d.uv_layer) is None:
            return rule.NO_UVS % d.channel
        # Non-Color: a 16-bit or float image comes through its color space, an 8-bit one is read as stored in any
        image = self.builder.image(dataclasses.replace(d.image, colorspace=texmaps.NON_COLOR), ob.name)
        if image is None or not image.size[0]:
            if d.image.name not in self.desc.textures_missing:
                self.desc.textures_missing.append(d.image.name)
            return rule.NOT_LOADED % d.image.name
        gamma, limits = d.gamma, d.limits
        if limits and not (image.is_float or limits[0] > 0.0 or limits[1] < 1.0):
            limits = None  # an 8-bit image is within them
        if gamma != 1.0 or limits:
            if image.size[0] * image.size[1] > displace.GREY_PIXELS:
                return rule.TOO_LARGE % tuple(image.size)
            if image not in self.grey:
                self.grey[image] = displace.is_grey(image)
            if not self.grey[image]:
                self.desc.issues.append((node.index, rule.NOTE % (md.class_name, rule.COLOR_NOTE)))
                gamma, limits = 1.0, None
        return displace.texture(image, self.textures, d.scale, d.offset, d.extension, gamma, limits)


def add(desc, built, builder):
    """Add every node's converted modifiers to its object in built (a build.objects.Built), above its Boolean modifiers;
    the number of settings skipped because this Blender has no such attribute."""
    booleans.add(desc, built)
    skipped, displacements = 0, _Displacements(desc, builder)
    for node in desc.nodes:
        ob = built.objects.get(node.index) if node.converted else None
        if ob is None:
            continue
        for md in node.converted:
            mod = displacements.add(node, ob, md) if md.kind == rules.DISPLACE else ob.modifiers.new(md.name, md.kind)
            if mod is None:
                continue
            for attr, value in md.settings:
                if hasattr(mod, attr):
                    setattr(mod, attr, value)
                else:
                    skipped += 1
            mod.show_viewport = md.show_viewport
            if md.mirror is not None:
                mod.mirror_object = _mirror_object(ob, md.mirror)
    for key, md in desc.meshes.items():
        mesh = built.meshes.get(key)
        if md.creases and mesh is not None:
            _crease(mesh)
    return skipped
