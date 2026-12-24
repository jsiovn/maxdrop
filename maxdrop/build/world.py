# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The scene's World from its sources (convert.lights WorldSource: a dome light, V-Ray's or Corona's overrides, a
Skylight, the environment's map, sky or color).

    world = make_world(dd, image, strength, axis)   # a new World of one source; image: the bpy Image of dd.texture, or
                                                    # None
    world = make_split_world(wd, images, strength, axis)   # of several, a source per kind of ray (convert.environment
                                                    # WorldDescription); images: one or None for each of wd.sources()

The World's Background has the dome's color, or with a texture an Environment Texture of its image, and the
strength dd.radiance x strength (the import's Light Strength) x the texture's amount; an image the converter made
Linear Rec.709 for its gamma gets a Gamma node, as a material's image does (texmaps.drawn_gamma). A texture that covers
a part of the source's color (dd.cover, a Skylight's) is mixed over it, texture x amount x cover + color x (1 - cover),
in a Vector Math node. Directions: Texture Coordinate Generated is the direction in Blender's world; axis (a 3x3
mathutils Matrix: the import's axis conversion, file to Blender) and dd.rotation take it into the dome's frame. A
hemisphere multiplies the strength by (local Z > 0). The texture is looked up as V-Ray does (convert.lights, "A dome
light"): V-Ray's u = 0.5 + (phi + turn) / 2 pi runs the other way round from Blender's equirectangular u = 0.5 - phi / 2
pi, so the direction is mirrored in Y and turned by -turn about Z: a Mapping node of scale (1, -1, 1), whose rotation R'
= Rz(-turn) F T F (F the mirror, T the direction's turn into the texture's frame) makes R' (F d) = Rz(-turn) F T d
(checked against V-Ray renders at +-X, +-Y, +-20 degrees). Camera, diffuse and glossy rays see it as the dome says
(World.cycles_visibility: Cycles). A texture whose values a gamma-off scene shows decoded (DomeTexture.shown): camera
rays see a second Background, the sRGB curve of the texture times the strength (SRGB_A x + SRGB_B in a Vector Math node,
then a Gamma node of SRGB_POWER: the curve's power segment, within 0.001 of it below its knee) at strength 1, picked by
a Mix Shader on the Light Path's Is Camera Ray; every other ray (reflections, and the sky seen through glass:
transmission rays) the texture as it is (maxdrop-6n0.6.21). An untextured dome of a gamma-off scene
(DomeDescription.shown) alike, its camera color computed exactly. The strength includes the import's Light Strength, so
the camera's sky is V-Ray's value at the default one.

A source with a sky (dd.sky, a convert.vraysky SkyDescription) gets a Sky Texture in place of the color
(compat.sky_texture), its sun turned by axis, at the strength that lights the ground as V-Ray's or Corona's sky
(build.sky.matching). Its horizon is Blender's, whatever axis is. dd.sky.used and dd.sky.notes then say which model this
Blender has and what it made otherwise.

Several sources (make_split_world) are joined by Mix Shaders on the Light Path node, camera rays first, then Is Glossy
Ray (every ray that is not diffuse), then Is Reflection Ray (the rest of those: transmission). Cycles samples a World
that is not one color in every direction (an image, a hemisphere) as a light, without saying for which ray: that sample
takes the last branch, so the diffuse source is there, and a rough reflection gets a part of its light from it (an
eighth to a fifth at roughness 0.4; none with plain colors). EEVEE asks the World once for reflections and refractions,
with both outputs 1: glass shows the glossy source there. Camera, glossy and transmission rays that no source feeds
(a renderer's override, or a Skylight, over a black environment) get a black Background: Cycles has no switch set
here for transmission rays, and EEVEE has none at all.
"""
import bpy
from mathutils import Matrix, Vector

from .. import compat
from ..convert import colors
from ..convert import texmaps as tx
from . import sky as sky_light

X_STEP = 220.0
SOURCE_STEP = 8 * X_STEP  # between the nodes of two sources, downward
MIRROR = Matrix.Diagonal((1.0, -1.0, 1.0))
SRGB_A, SRGB_B, SRGB_POWER = 1.0 / 1.055, 0.055 / 1.055, 2.4  # the sRGB curve above its knee: (a x + b) ^ power
CAMERA_BACKGROUND = "Camera Background"  # the Background camera rays see (DomeTexture.shown)


def _turn_z(angle):
    return Matrix.Rotation(angle, 3, 'Z')


def make_world(dd, image=None, strength=1.0, axis=None):
    """A new World named after its one source (not assigned to any scene)."""
    world, nodes, links, out = _new_world(dd)
    bg, seen = _source(nodes, links, dd, image, strength, axis)
    shader = bg.outputs["Background"]
    if seen is not None:
        path = nodes.new("ShaderNodeLightPath")
        path.location = (0.0, 4 * X_STEP)
        shader = _mix(nodes, links, path.outputs["Is Camera Ray"], shader, seen.outputs["Background"],
                      (X_STEP, X_STEP))
        out.location = (2 * X_STEP, 0.0)
    links.new(shader, out.inputs["Surface"])
    _show(world, dd.camera, dd.diffuse, dd.glossy)
    return world


def make_split_world(wd, images, strength=1.0, axis=None):
    """A new World named after wd.main (not assigned to any scene), each kind of ray reaching its own source."""
    world, nodes, links, out = _new_world(wd.main)
    drawn = {}  # source -> (the shader of the camera's rays, the one of the others)
    for k, (source, image) in enumerate(zip(wd.sources(), images)):
        bg, seen = _source(nodes, links, source, image, strength, axis, source is wd.camera, -k * SOURCE_STEP)
        bg.label = source.name
        drawn[source] = ((seen or bg).outputs["Background"], bg.outputs["Background"])
    if None in (wd.camera, wd.glossy, wd.transmission):
        black = nodes.new("ShaderNodeBackground")
        black.label = "Black"
        black.location = (0.0, -len(drawn) * SOURCE_STEP)
        black.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
        drawn[None] = (black.outputs["Background"],) * 2
    path = nodes.new("ShaderNodeLightPath")
    path.location = (0.0, 4 * X_STEP)

    def split(ray, no, yes, column):
        if no is None or no == yes:  # diffuse rays without a source take the others': _show switches them off
            return yes
        return _mix(nodes, links, path.outputs[ray], no, yes, (column * X_STEP, X_STEP))

    diffuse = drawn[wd.diffuse][1] if wd.diffuse is not None else None
    rest = split("Is Glossy Ray", diffuse, split("Is Reflection Ray", drawn[wd.transmission][1], drawn[wd.glossy][1],
                                                 1), 2)
    shader = split("Is Camera Ray", rest, drawn[wd.camera][0], 3)
    out.location = (4 * X_STEP, 0.0)
    links.new(shader, out.inputs["Surface"])
    _show(world, wd.camera is not None, wd.diffuse is not None, wd.glossy is not None)
    return world


def _new_world(source):
    """(a new World named after source with a World Output alone, its nodes, its links, that output)."""
    world = bpy.data.worlds.new(source.name or ("Dome" if source.dome else "Skylight"))
    tree = compat.node_tree(world)
    tree.nodes.clear()
    out = tree.nodes.new("ShaderNodeOutputWorld")
    out.location = (X_STEP, 0.0)
    return world, tree.nodes, tree.links, out


def _show(world, camera, diffuse, glossy):
    rays = getattr(world, "cycles_visibility", None)  # Cycles' property group: not there without Cycles
    if rays is not None:
        rays.camera, rays.diffuse, rays.glossy = camera, diffuse, glossy


def _mix(nodes, links, factor, no, yes, location):
    """The output of a Mix Shader: no where factor is 0, yes where it is 1."""
    mix = nodes.new("ShaderNodeMixShader")
    mix.location = location
    links.new(factor, mix.inputs[0])
    links.new(no, mix.inputs[1])
    links.new(yes, mix.inputs[2])
    return mix.outputs["Shader"]


def _source(nodes, links, dd, image, strength, axis, camera=True, y=0.0):
    """The nodes of the source dd, moved up by y: (its Background, the one camera rays see instead: None without one or
    without camera, for a source they do not see)."""
    before = set(nodes)
    bg = nodes.new("ShaderNodeBackground")
    dome = Matrix(dd.rotation)  # the dome's axes in the file's frame
    to_file = (axis if axis is not None else Matrix.Identity(3)).transposed()  # a rotation: its inverse
    texture = dd.texture if image is not None else None
    mixed = texture is not None and dd.cover < 1.0
    value = dd.radiance * strength * (texture.amount if texture is not None and not mixed else 1.0)
    coords = seen = None
    if texture is not None or dd.hemisphere:
        coords = nodes.new("ShaderNodeTexCoord")
        coords.location = (-4 * X_STEP, 0.0)
    if texture is not None:
        frame = (dome.transposed() if dd.locked else Matrix.Identity(3)) @ to_file
        mapping = nodes.new("ShaderNodeMapping")
        mapping.vector_type = 'VECTOR'
        mapping.location = (-3 * X_STEP, 0.0)
        mapping.inputs["Scale"].default_value = (1.0, -1.0, 1.0)
        mapping.inputs["Rotation"].default_value = (_turn_z(-texture.turn) @ MIRROR @ frame @ MIRROR).to_euler('XYZ')
        env = nodes.new("ShaderNodeTexEnvironment")
        env.location = (-2 * X_STEP, 0.0)
        env.image = image
        links.new(coords.outputs["Generated"], mapping.inputs["Vector"])
        links.new(mapping.outputs["Vector"], env.inputs["Vector"])
        color = env.outputs["Color"]
        gamma = tx.drawn_gamma(texture.image)
        if gamma is not None:
            power = nodes.new("ShaderNodeGamma")
            power.location = (-X_STEP, X_STEP)
            power.inputs["Gamma"].default_value = gamma
            links.new(color, power.inputs["Color"])
            color = power.outputs["Color"]
        if mixed:
            over = nodes.new("ShaderNodeVectorMath")
            over.operation = 'MULTIPLY_ADD'
            over.location = (-X_STEP, 0.0)
            links.new(color, over.inputs[0])
            over.inputs[1].default_value = (dd.cover * texture.amount,) * 3
            over.inputs[2].default_value = tuple(c * (1.0 - dd.cover) for c in dd.color)
            color = over.outputs["Vector"]
        links.new(color, bg.inputs["Color"])
        if texture.shown and camera:
            seen = _camera_background(nodes, links, color, value)
    elif dd.sky is not None:
        sun = axis @ Vector(dd.sky.sun) if axis is not None else dd.sky.sun
        node, used, dd.sky.notes = compat.sky_texture(bg.id_data, dd.sky.model, sun, dd.sky.turbidity, dd.sky.albedo)
        node.location = (-2 * X_STEP, 0.0)
        links.new(node.outputs["Color"], bg.inputs["Color"])
        dd.sky.used = compat.sky_name(used)
        value *= sky_light.matching(used, dd.sky.floors, dd.sky.height, dd.sky.turbidity)
    else:
        bg.inputs["Color"].default_value = tuple(dd.color) + (1.0,)
        if dd.shown and camera:
            seen = _camera_background(nodes, links, tuple(dd.color), value)
    if dd.hemisphere:
        up = nodes.new("ShaderNodeMapping")
        up.vector_type = 'VECTOR'
        up.location = (-3 * X_STEP, -2 * X_STEP)
        up.inputs["Rotation"].default_value = (dome.transposed() @ to_file).to_euler('XYZ')
        split = nodes.new("ShaderNodeSeparateXYZ")
        split.location = (-2 * X_STEP, -2 * X_STEP)
        above = nodes.new("ShaderNodeMath")
        above.operation = 'GREATER_THAN'
        above.location = (-X_STEP, -2 * X_STEP)
        above.inputs[1].default_value = 0.0
        times = nodes.new("ShaderNodeMath")
        times.operation = 'MULTIPLY'
        times.location = (-X_STEP, -X_STEP)
        times.inputs[1].default_value = value
        links.new(coords.outputs["Generated"], up.inputs["Vector"])
        links.new(up.outputs["Vector"], split.inputs["Vector"])
        links.new(split.outputs["Z"], above.inputs[0])
        links.new(above.outputs["Value"], times.inputs[0])
        links.new(times.outputs["Value"], bg.inputs["Strength"])
        if seen is not None:  # the camera's sky has the value in its color: the mask alone
            links.new(above.outputs["Value"], seen.inputs["Strength"])
    else:
        bg.inputs["Strength"].default_value = value
    for node in nodes:
        if node not in before:
            node.location.y += y
    return bg, seen


def _camera_background(nodes, links, color, value):
    """A Background named CAMERA_BACKGROUND of color x value through the sRGB curve at strength 1. color: a socket (the
    texture's), or the source's linear color (a swatch made so by the sRGB curve: as stored again first, then exact)."""
    seen = nodes.new("ShaderNodeBackground")
    seen.name = seen.label = CAMERA_BACKGROUND
    seen.location = (0.0, 2 * X_STEP)
    if isinstance(color, tuple):
        seen.inputs["Color"].default_value = tuple(
            colors.srgb_to_linear(colors.linear_to_srgb(c) * value) for c in color[:3]) + (1.0,)
    else:
        curve = nodes.new("ShaderNodeVectorMath")
        curve.operation = 'MULTIPLY_ADD'
        curve.location = (-X_STEP, 3 * X_STEP)
        links.new(color, curve.inputs[0])
        curve.inputs[1].default_value = (value * SRGB_A,) * 3
        curve.inputs[2].default_value = (SRGB_B,) * 3
        power = nodes.new("ShaderNodeGamma")
        power.location = (0.0, 3 * X_STEP)
        links.new(curve.outputs["Vector"], power.inputs["Color"])
        power.inputs["Gamma"].default_value = SRGB_POWER
        links.new(power.outputs["Color"], seen.inputs["Color"])
    seen.inputs["Strength"].default_value = 1.0
    return seen
