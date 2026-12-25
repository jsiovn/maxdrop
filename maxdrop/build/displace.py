# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What displaces a surface in Blender: a Displace modifier with its texture and the subdivision below it, or a
material's Displacement output. The one place that knows how Blender behaves here; every fact is from docs/FORMAT.md,
"Blender's displacement, measured".

    textures = {}                                              # one per import: (image, settings) -> ImageTexture
    tex = texture(image, textures, scale=(2.0, 2.0), gamma=2.2)
    densify(ob, "Density", levels=3, render_levels=5)          # before the Displace: a coarse mesh has no vertices to move
    displace(ob, "Displacement", strength, mid_level, tex, "UVMap")
    set_method(material, 'BOTH')
"""
import math

import bpy

RAMP_STOPS = 32  # the most a color ramp takes
CROP_LIMIT = 10.0  # crop_min_* and crop_max_* run from -10 to 10
REPEAT_LIMIT = 512  # repeat_x and repeat_y, whole numbers from 1
GREY_TOLERANCE = 1.5 / 255.0  # one step of an 8-bit channel, what a JPEG does to a grey image


def ramp_stops(gamma=1.0, low=0.0, high=1.0):
    """((position, value), ...) of a linear color ramp that gives min(max(m ** gamma, low), high) for m in 0 to 1. With
    32 stops spaced for an equal error between each two, gamma 2.2 is met within 0.0003. A ramp holds no negative value:
    a high below 0 gives 0."""
    a, b = (min(max(v, 0.0), 1.0) for v in (low, high))
    if a >= b:
        return ((0.0, low if 1.0 <= low < high else max(high, 0.0)),)
    count = 2 if gamma == 1.0 else RAMP_STOPS
    a, b = math.sqrt(a), math.sqrt(b)
    roots = [a + (b - a) * i / (count - 1) for i in range(count)]
    return tuple((min(r ** (2.0 / gamma), 1.0), r * r) for r in roots)


def is_grey(image):
    """True when a ramp reads image right: opaque, its three channels alike. A ramp takes the largest channel (times
    the alpha), a texture without one their mean. False for a file Blender cannot decode. Reads every pixel: 0.4 s and, at
    its peak, 28 bytes a pixel for 4096 x 4096."""
    import numpy
    if not len(image.pixels):
        return False
    pixels = numpy.empty(len(image.pixels), dtype=numpy.float32)
    image.pixels.foreach_get(pixels)
    pixels = pixels.reshape(-1, image.channels)
    color = pixels[:, :3]
    return bool((image.channels < 4 or pixels[:, 3].min() >= 1.0)
                and (color.max(axis=1) - color.min(axis=1)).max() <= GREY_TOLERANCE)


def _axis(scale, offset, tiles):
    """(repeat, crop_min, crop_max) that reads an axis at scale * u + offset; ValueError when a texture cannot."""
    if not (math.isfinite(scale) and math.isfinite(offset)):
        raise ValueError("a texture cannot read %g u + %g" % (scale, offset))
    if tiles:
        offset -= math.floor(offset + 0.5 * scale + 0.5)  # whole tiles do not count: keep the crop's ends in range
    if max(abs(offset), abs(offset + scale)) <= CROP_LIMIT:
        return 1, offset, offset + scale
    if tiles and scale == int(scale) and 1 <= scale <= REPEAT_LIMIT:
        offset -= math.floor(offset)
        return int(scale), offset, offset + 1.0
    raise ValueError("a texture cannot read %g u + %g" % (scale, offset))


def texture(image, cache, scale=(1.0, 1.0), offset=(0.0, 0.0), extension='REPEAT', gamma=1.0, limits=None):
    """The ImageTexture that gives a Displace modifier image's stored values at (scale * uv + offset), per axis; the
    one of cache (a dict of the caller's, who removes what a failed import made) when image and settings are the same.

    extension: REPEAT, or CLIP (0 outside the image). ValueError for a placement a texture cannot express: a scale
    beyond about 19 that is not a whole number of repeats, beyond 10 with CLIP. A rotation, a mirror (4.2 and 4.5
    ignore it) and one axis repeating alone have no parameter.

    The value is the mean of red, green and blue, whatever an 8-bit image's color space; a 16-bit or float image comes
    through its color space: load it as Non-Color for the stored values.

    gamma, limits (low, high): a color ramp makes min(max(m ** gamma, low), high) of the stored value m; only for an
    image that is_grey. The ramp cuts m itself to 0 to 1, and with CLIP gives its value for m = 0 outside the image.
    There is none without the two (a float image keeps its values below 0 and above 1), nor on an 8-bit image for
    limits its values are always within."""
    if limits and not (image.is_float or limits[0] > 0.0 or limits[1] < 1.0):
        limits = None  # an 8-bit image is within them
    key = (image, tuple(scale), tuple(offset), extension, gamma, limits and tuple(limits))
    if key in cache:
        return cache[key]
    x, y = (_axis(s, o, extension == 'REPEAT') for s, o in zip(scale, offset))
    tex = bpy.data.textures.new(image.name, 'IMAGE')
    tex.image = image
    tex.extension = extension
    tex.repeat_x, tex.crop_min_x, tex.crop_max_x = x
    tex.repeat_y, tex.crop_min_y, tex.crop_max_y = y
    tex.use_clamp = False  # on, it cuts a float image's negative values
    # on, it divides by the alpha, which only a Non-Color float image was not multiplied by
    tex.use_alpha = not (image.colorspace_settings.is_data and image.is_float)
    if gamma != 1.0 or limits:
        tex.use_calculate_alpha = True  # the ramp reads the alpha: this makes it the largest channel
        tex.use_color_ramp = True
        ramp = tex.color_ramp
        ramp.interpolation = 'LINEAR'
        while len(ramp.elements) > 1:
            ramp.elements.remove(ramp.elements[-1])
        for i, (position, value) in enumerate(ramp_stops(gamma, *(limits or (0.0, 1.0)))):
            element = ramp.elements.new(position) if i else ramp.elements[0]
            element.position = position
            element.color = (value, value, value, 1.0)
    cache[key] = tex
    return tex


def displace(ob, name, strength, mid_level=0.0, tex=None, uv_layer=""):
    """Add a Displace modifier to ob: each vertex moves along its normal by (tex's value - mid_level) * strength, in
    ob's own units (its scale multiplies the move); without tex by strength * (1 - mid_level). uv_layer must be one of
    the mesh's: Blender takes the active one for a name it does not find."""
    mod = ob.modifiers.new(name, 'DISPLACE')
    mod.direction = 'NORMAL'
    mod.strength = strength
    mod.mid_level = mid_level
    if tex is not None:
        mod.texture = tex
        mod.texture_coords = 'UV'
        mod.uv_layer = uv_layer
    return mod


def densify(ob, name, levels, render_levels):
    """Add a simple Subdivision Surface to ob: the shape and the UVs stay, a face of n corners becomes n quads and each
    further level four of every quad, so a level L gives (face corners) * 4 ** L corners."""
    mod = ob.modifiers.new(name, 'SUBSURF')
    mod.subdivision_type = 'SIMPLE'
    mod.levels = levels
    mod.render_levels = render_levels
    return mod


def set_method(material, method):
    """What material's Displacement output does: 'BUMP' (shading alone, right on any mesh), 'DISPLACEMENT' (Cycles moves
    the vertices and nothing more) or 'BOTH' (the vertices and the shading; Cycles multiplies that shading by the
    object's scale along the normal). EEVEE shades all three alike, moves the vertices with the last two, and opens the
    mesh where flat faces of different directions meet. No method adds a vertex."""
    material.displacement_method = method
