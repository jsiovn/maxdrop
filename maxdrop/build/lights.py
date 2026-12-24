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
reads the file where 3ds Max does and the nodes of the light keep sharing it. EEVEE ignores a light's nodes and
draws the plain light (measured: docs/FORMAT.md, "The IES Texture node in Blender, measured"), so its energy is the
description's watts (the flux it sheds) and the node's Strength input, which Cycles multiplies in, carries the rest
of its power over those watts, divided by the gain at which Blender 4.x reads the file (compat.ies_gain). One Text
per file: texts, a dict the build keeps ({(file name, text): Text}), gives it to every light of that file.
Those watts are small for a narrow beam, and EEVEE culls a light where its estimate of the light's influence falls
below the scene's light threshold (0.01 by default: a narrow file's light of 2.5 W went dark about 2 m away), so a
profile light gets a custom distance of PROFILE_REACH instead (Light.use_custom_distance; Cycles ignores it,
measured on 4.2 and 5.2).
"""
import bpy

from .. import compat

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
        tree.links.new(node.outputs[0], emission.inputs["Strength"])  # Fac on 4.x, Factor on 5.x
        _lookup(tree, ld.profile.lookup, node.inputs["Vector"])
        light.use_custom_distance = True
        light.cutoff_distance = PROFILE_REACH
    light.color = ld.color
    light.diffuse_factor = ld.diffuse
    light.specular_factor = ld.specular
    light.use_shadow = ld.shadow
    return light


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
