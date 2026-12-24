# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Blender lights from convert.lights LightDescriptions.

    light = make_light(ld, strength, texts)   # a Light datablock: AREA (RECTANGLE or DISK), POINT, SPOT or SUN
    set_object(ob, ld)                        # the flags of one object of it: off, invisible, ray visibility

One Light per LightDescription: the nodes of one light object share it. Its energy is the description's power in
watts (a sun's strength in W/m^2) times strength, the import's Light Strength (the calibration against V-Ray is in
docs/FORMAT.md, "VRayLight" and "Standard and photometric lights"). A spot gets its cone and radius, a sun its
angle, an area light its spread when the description has one (a VRayLight's directional; Blender's default, the whole
hemisphere, otherwise; Cycles only: EEVEE ignores it, measured on 4.2, 4.5 and 5.2).
Light.diffuse_factor and specular_factor take the affect diffuse / specular contributions (EEVEE only), use_shadow
the description's shadow switch (Cycles and EEVEE, the same on 4.2 and 5.2). Per object:
a light that is off is hidden in the viewport and in renders; the camera sees the light unless it is invisible
(Blender makes a light object unseen by the camera, V-Ray the other way round); diffuse, glossy and transmission
rays see it as the description says (Object.visible_camera / visible_diffuse / visible_glossy / visible_transmission,
the same on 4.2 and 5.2).
A light with a profile (an IES file, convert.lights: a POINT light) gets a node tree (compat.light_nodes): an IES
Texture node in internal mode, its Text the profile's text, into the Strength of the Emission; its Vector the
profile's lookup times Texture Coordinate > Normal (the node's own default when unlinked, measured: the direction of
the shaded point in the light's local frame), one Vector Math dot product per row into a Combine XYZ, so that it
reads the file where 3ds Max does and the nodes of the light keep sharing it; a profile that a flat face or a
cylinder's side sheds (Profile.face, a CoronaLight's) is weighted by that Normal too (_face), as is a cylinder's light
without a file (LightDescription.face). EEVEE ignores a light's
nodes and draws the plain light (measured: docs/FORMAT.md, "The IES Texture node in Blender, measured"), so its energy
is the description's watts (the flux it sheds) and the node's Strength input, which Cycles multiplies in, carries the
rest of its power over those watts, divided by the gain at which Blender 4.x reads the file (compat.ies_gain). One Text
per file: texts, a dict the build keeps ({(file name, text): Text}), gives it to every light of that file.
Those watts are small for a narrow beam, and EEVEE culls a light where its estimate of the light's influence falls
below the scene's light threshold (0.01 by default: a narrow file's light of 2.5 W went dark about 2 m away), so a
profile light gets a custom distance of PROFILE_REACH instead (Light.use_custom_distance; Cycles ignores it,
measured on 4.2 and 5.2).
A light with a texture (convert.lights: a CoronaLight's map, on an area light) gets its graph drawn by the materials'
own nodes into the Color of its Emission. Texture Coordinate > UV runs from 0 to 1 along the light's local X and Y over
its face, a disk's too (measured on 4.2, 4.5 and 5.2; one value over a whole point light), whatever map channel the map
asks for. Light.color multiplies what the nodes give, so it turns white, which is what EEVEE draws. A graph of
constants may need no nodes: Light.color is what it works out to. One whose image does not load leaves the light its
color, a line on the console.
"""
import math
import traceback

import bpy

from .. import compat
from ..convert.lights.ids import FACE_FLAT
from .materials.builder import MaterialBuilder
from .materials.sockets import COLOR, _in
from .materials.tree import _Tree

PROFILE_REACH = 100.0  # m: EEVEE's cutoff for a light with a profile, past any room


def make_light(ld, strength=1.0, texts=None):
    """A Light named after the description's first node; texts: the build's Texts of IES files (a new dict when
    None)."""
    light = bpy.data.lights.new(ld.name, ld.kind)
    if ld.kind == 'AREA':
        light.shape = ld.shape
        light.size = ld.size
        if ld.shape == 'RECTANGLE':
            light.size_y = ld.size_y
        if ld.spread is not None:
            light.spread = ld.spread
    elif ld.kind == 'SUN':
        light.angle = ld.angle
    else:
        light.shadow_soft_size = ld.radius
        if ld.kind == 'SPOT':
            light.spot_size = ld.spot_size
            light.spot_blend = ld.spot_blend
    light.energy = ld.power * strength
    if ld.profile is not None:
        light.energy = ld.watts * strength
        tree, emission, _output = compat.light_nodes(light)
        node = tree.nodes.new("ShaderNodeTexIES")
        node.mode = 'INTERNAL'
        node.ies = _text(ld.profile, {} if texts is None else texts)
        gain = compat.ies_gain(ld.profile.photometry.horizontal)
        node.inputs["Strength"].default_value = ld.power / (ld.watts * gain) if ld.watts else 0.0
        shed = node.outputs[0]  # Fac on 4.x, Factor on 5.x
        if ld.profile.face is not None:
            shed = _face(tree, ld.profile.face, shed)
        tree.links.new(shed, emission.inputs["Strength"])
        _lookup(tree, ld.profile.lookup, node.inputs["Vector"])
        light.use_custom_distance = True
        light.cutoff_distance = PROFILE_REACH
    elif ld.face is not None:
        tree, emission, _output = compat.light_nodes(light)
        tree.links.new(_face(tree, ld.face), emission.inputs["Strength"])
    light.color = ld.color
    if ld.texture is not None:
        light.color = _paint(light, ld.texture) or ld.color
    light.diffuse_factor = ld.diffuse
    light.specular_factor = ld.specular
    light.use_shadow = ld.shadow
    return light


class _LightTree(_Tree):
    """The nodes of a texture graph in a light's tree: a material's tree without a material."""

    def __init__(self, builder, light, tree):  # not _Tree's: it would clear the tree and add a Principled BSDF
        self.builder, self.label = builder, "light %s" % light.name
        self.nodes, self.links = tree.nodes, tree.links
        self.memo, self.uvs, self.texture_nodes = {}, {}, {}
        self.clip_masks, self.clipped = {}, {}
        self.columns, self.row = {}, 0.0

    def uv(self, channel, depth):
        return super().uv(1, depth)

    def texture_node(self, img, depth):
        tex = super().texture_node(img, depth)
        vector = _in(tex, "Vector")
        if not vector.is_linked:
            self.links.new(self.uv(1, depth + 1), vector)
        return tex


def _paint(light, graph):
    """Draw graph, a convert.texmaps TextureGraphIR, into the Color of light's Emission. What Light.color then is:
    white, the color the graph works out to without nodes, or None when an image does not load or drawing fails (one map
    never costs the scene); without nodes the light's tree, and the file's images, are as they were."""
    tree, emission, _output = compat.light_nodes(light)
    nodes = {n.as_pointer() for n in tree.nodes}
    images = {i.as_pointer() for i in bpy.data.images}
    builder = MaterialBuilder()  # its images are in the file: the materials' builder reuses them
    try:
        drawn = _LightTree(builder, light, tree).graph(graph.root, COLOR, 0)
    except Exception:
        print("MaxDrop: texture of light %s not built:\n%s" % (light.name, traceback.format_exc()), end="")
        drawn = None
    for label, reason in builder.issues():
        print("MaxDrop: %s: %s" % (label, reason))
    if isinstance(drawn, bpy.types.NodeSocket):
        tree.links.new(drawn, emission.inputs["Color"])
        return 1.0, 1.0, 1.0
    for node in [n for n in tree.nodes if n.as_pointer() not in nodes]:
        tree.nodes.remove(node)
    for image in [i for i in bpy.data.images if i.as_pointer() not in images and not i.users]:
        bpy.data.images.remove(image)
    return drawn if isinstance(drawn, tuple) and not builder.issues() else None


def _lookup(tree, rows, socket):
    """Texture Coordinate > Normal times the matrix rows into socket: a dot product per row, a Combine XYZ."""
    normal = tree.nodes.new("ShaderNodeTexCoord").outputs["Normal"]
    combine = tree.nodes.new("ShaderNodeCombineXYZ")
    for row, axis in zip(rows, ("X", "Y", "Z")):
        dot = tree.nodes.new("ShaderNodeVectorMath")
        dot.operation = 'DOT_PRODUCT'
        dot.inputs[1].default_value = row
        tree.links.new(normal, dot.inputs[0])
        tree.links.new(dot.outputs["Value"], combine.inputs[axis])
    tree.links.new(combine.outputs["Vector"], socket)


def _face(tree, face, candelas=None):
    """What a surface of convert.lights' FACE_FLAT or FACE_SIDE sheds in each direction, 4 |z| of the light's local
    direction or 4 / pi times its distance from the axis (1 on average), times the candelas of an IES Texture if any."""
    flat = face == FACE_FLAT
    part = tree.nodes.new("ShaderNodeVectorMath")
    part.operation = 'MULTIPLY'
    part.inputs[1].default_value = (0.0, 0.0, 1.0) if flat else (1.0, 1.0, 0.0)
    tree.links.new(tree.nodes.new("ShaderNodeTexCoord").outputs["Normal"], part.inputs[0])
    length = tree.nodes.new("ShaderNodeVectorMath")
    length.operation = 'LENGTH'
    tree.links.new(part.outputs["Vector"], length.inputs[0])
    out = length.outputs["Value"]
    for factor in (4.0 if flat else 4.0 / math.pi, candelas):
        if factor is None:
            continue
        times = tree.nodes.new("ShaderNodeMath")
        times.operation = 'MULTIPLY'
        tree.links.new(out, times.inputs[0])
        if isinstance(factor, float):
            times.inputs[1].default_value = factor
        else:
            tree.links.new(factor, times.inputs[1])
        out = times.outputs[0]
    return out


def _text(profile, texts):
    """The Text of profile's file in texts, made once. A NUL would end the Text (a C string): it becomes a space."""
    key = (profile.file, profile.text)
    text = texts.get(key)
    if text is None:
        text = texts[key] = bpy.data.texts.new(profile.file or "IES")
        text.from_string(profile.text.replace("\0", " "))
    return text


def set_object(ob, ld):
    """The per-object flags of an object of ld's light."""
    if not ld.on:
        ob.hide_viewport = True
        ob.hide_render = True
    ob.visible_camera = not ld.invisible  # a Blender light object starts unseen by the camera, a V-Ray light seen
    ob.visible_diffuse = ld.diffuse_rays
    ob.visible_glossy = ld.glossy_rays
    ob.visible_transmission = ld.transmission_rays
