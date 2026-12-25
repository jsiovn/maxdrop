# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Checks of build.displace on meshes and image files made here (maxdrop-r9a.11)."""
import os
import struct
import tempfile
import zlib

import bpy

from .core import check, empty_scene

SIZE = 8  # pixels of an image's side, vertices of the grid's
GREY, RGB, RGBA = 0, 2, 6  # PNG color types


def _png(path, pixels, kind, depth=8):
    """A PNG of SIZE x SIZE: pixels[y][x] a tuple of whole numbers, y up as in a UV map."""
    form = ">%d%s" % (len(pixels[0][0]) * SIZE, "B" if depth == 8 else "H")
    raw = b"".join(b"\0" + struct.pack(form, *(v for pixel in row for v in pixel)) for row in reversed(pixels))

    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, depth, kind, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def _grid(name, uv, other=None):
    """A flat grid object of SIZE x SIZE vertices facing +Z; vertex (x, y) at uv(x, y) in the layer "Map", at other(x, y)
    in the active layer."""
    n = SIZE
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x, y, 0.0) for y in range(n) for x in range(n)], [],
                     [(y * n + x, y * n + x + 1, (y + 1) * n + x + 1, (y + 1) * n + x)
                      for y in range(n - 1) for x in range(n - 1)])
    for layer, place in (("Map", uv), ("Active", other or uv)):
        data = mesh.uv_layers.new(name=layer).data
        for i, loop in enumerate(mesh.loops):
            data[i].uv = place(loop.vertex_index % n, loop.vertex_index // n)
    mesh.uv_layers.active = mesh.uv_layers["Active"]
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _evaluated(ob):
    bpy.context.view_layer.update()
    return ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data


def _off(ob, wanted):
    """The largest distance of ob's evaluated vertices from its own ones moved up by wanted(x, y)."""
    return max((v.co - ob.data.vertices[i].co - type(v.co)((0.0, 0.0, wanted(i % SIZE, i // SIZE)))).length
               for i, v in enumerate(_evaluated(ob).vertices))


def _center(x, y):
    return (x + 0.5) / SIZE, (y + 0.5) / SIZE


def check_displace():
    """A Displace built by the helper moves each vertex by (value - mid level) x strength within 1e-4: 8-bit grey, color
    (the mean) and half-transparent, 16-bit; a named UV layer that is not the active one; a scale and an offset, whole
    and not, with crop, with repeats, clipped; the ramp's gamma and limits within 1e-3, clipped too; a float image as it
    is and clamped; without a texture a uniform move. One texture per image and settings. The density modifier: 4^levels
    faces of a quad, 3 x 4^(levels - 1) of a triangle, positions and UVs kept. A placement no texture expresses, a file
    Blender cannot decode and an unknown method are refused; the method helper sets each of the three."""
    from maxdrop.build import displace
    empty_scene()
    before = (set(bpy.data.images), set(bpy.data.textures))
    try:
        with tempfile.TemporaryDirectory() as folder:
            _check_values(displace, folder)
            _check_placement(displace, folder)
            _check_ramp(displace, folder)
        _check_density(displace)
        material = bpy.data.materials.new("Method")
        for method in ('BOTH', 'DISPLACEMENT', 'BUMP'):
            displace.set_method(material, method)
            check("displace: a material's method %s" % method, material.displacement_method == method,
                  material.displacement_method)
        try:
            displace.set_method(material, 'BUMPY')
            refused = False
        except TypeError:
            refused = True
        check("displace: a method Blender does not know is refused", refused and material.displacement_method == 'BUMP')
    finally:
        empty_scene()
        for blocks, kept in zip((bpy.data.textures, bpy.data.images), reversed(before)):
            for block in set(blocks) - kept:
                blocks.remove(block)


def _load(folder, name, pixels, kind, depth=8, space="Non-Color"):
    path = os.path.join(folder, name)
    _png(path, pixels, kind, depth)
    image = bpy.data.images.load(path, check_existing=False)
    image.colorspace_settings.name = space
    return image


def _level(x, y):
    return (37 * x + 91 * y) % 256


def _greys():
    return [[(_level(x, y),) for x in range(SIZE)] for y in range(SIZE)]


def _check_values(displace, folder):
    def color(x, y):
        return _level(x, y), _level(y, x), 255 - _level(x, y)
    colors = [[color(x, y) for x in range(SIZE)] for y in range(SIZE)]
    images = (("8-bit grey, sRGB", _load(folder, "grey.png", _greys(), GREY, space="sRGB"),
               lambda x, y: _level(x, y) / 255.0),
              ("8-bit color", _load(folder, "color.png", colors, RGB), lambda x, y: sum(color(x, y)) / 765.0),
              ("8-bit color, alpha 0.5", _load(folder, "alpha.png", [[c + (128,) for c in row] for row in colors], RGBA),
               lambda x, y: sum(color(x, y)) / 765.0),
              ("16-bit color, alpha 0.5", _load(folder, "deep.png", [[tuple(257 * v for v in c) + (32896,) for c in row]
                                                                    for row in colors], RGBA, 16),
               lambda x, y: sum(color(x, y)) / 765.0))
    cache = {}
    for label, image, value in images:
        tex = displace.texture(image, cache)
        for strength, mid in ((0.5, 0.0), (-2.0, 0.25), (1.0, -0.5), (1.0, 2.0)):
            ob = _grid("Values", _center, lambda x, y: (0.5 / SIZE, 0.5 / SIZE))
            mod = displace.displace(ob, "Displacement", strength, mid, tex, "Map")
            off = _off(ob, lambda x, y: (value(x, y) - mid) * strength)
            check("displace: %s, strength %g, mid level %g: (value - mid level) x strength" % (label, strength, mid),
                  off <= 1e-4 and mod.type == 'DISPLACE' and mod.name == "Displacement", "off by %.6f" % off)
    check("displace: one texture for one image and settings, another for others", len(cache) == len(images)
          and displace.texture(images[0][1], cache) == displace.texture(images[0][1], cache)
          and len(cache) == len(images)
          and displace.texture(images[0][1], cache, scale=(2.0, 1.0)) != displace.texture(images[0][1], cache))
    ob = _grid("Uniform", _center)
    displace.displace(ob, "Displacement", 2.0, 0.25)
    off = _off(ob, lambda x, y: 1.5)
    check("displace: without a texture a uniform move", off <= 1e-4, "off by %.6f" % off)


def _check_placement(displace, folder):
    image, cache = _load(folder, "placed.png", _greys(), GREY), {}

    for scale, offset, extension in (((2.5, 0.5), (0.3, -0.4), 'REPEAT'), ((-1.0, 3.0), (0.0, 7.25), 'REPEAT'),
                                     ((40.0, 15.0), (0.25, -3.5), 'REPEAT'), ((2.5, 0.5), (0.3, -0.4), 'CLIP')):
        def read(texel):  # vertex i reads this texel of the endless pattern: from two images before to three after
            return 2 * texel - 4 if extension == 'CLIP' else 5 * texel - 2 * SIZE  # CLIP: half of them inside

        def uv(x, y):
            return tuple(((read(i) + 0.5) / SIZE - o) / s for i, s, o in zip((x, y), scale, offset))

        def value(x, y):
            i, j = read(x), read(y)
            if extension == 'CLIP' and not (0 <= i < SIZE and 0 <= j < SIZE):
                return 0.0
            return _level(i % SIZE, j % SIZE) / 255.0
        ob = _grid("Placed", uv)
        displace.displace(ob, "Displacement", 1.0, 0.0, displace.texture(image, cache, scale, offset, extension), "Map")
        off = _off(ob, value)
        check("displace: scale %s, offset %s, %s" % (scale, offset, extension), off <= 1e-4, "off by %.6f" % off)
    refused, made = 0, len(bpy.data.textures)
    for scale, extension in ((40.5, 'REPEAT'), (513.0, 'REPEAT'), (12.0, 'CLIP'), (float("inf"), 'REPEAT')):
        try:
            displace.texture(image, cache, (scale, 1.0), extension=extension)
        except ValueError:
            refused += 1
    check("displace: a placement no texture expresses is refused, nothing made", refused == 4
          and len(bpy.data.textures) == made, "%d refused" % refused)


def _check_ramp(displace, folder):
    image, cache = _load(folder, "ramp.png", _greys(), GREY), {}
    tinted = _load(folder, "tinted.png", [[(_level(x, y), 0, 0) for x in range(SIZE)] for y in range(SIZE)], RGB)
    clear = _load(folder, "clear.png", [[(9, 9, 9, 128)] * SIZE] * SIZE, RGBA)
    check("displace: is_grey of a grey, a red and a half-transparent image",
          [displace.is_grey(i) for i in (image, tinted, clear)] == [True, False, False])
    with open(os.path.join(folder, "ramp.png"), "rb") as f, open(os.path.join(folder, "cut.png"), "wb") as g:
        g.write(f.read(40))
    cut = bpy.data.images.load(os.path.join(folder, "cut.png"), check_existing=False)
    check("displace: is_grey of a file cut off after its header", displace.is_grey(cut) is False)
    for gamma, low, high in ((2.2, 0.0, 1.0), (2.2, 0.25, 0.75), (1.0, 0.25, 0.75), (2.2, 0.0, 3.0), (1.0, 0.5, 0.5),
                             (1.0, 0.75, 0.25), (2.2, 2.0, 3.0), (1.0, -1.0, 0.0)):
        ob = _grid("Ramp", _center)
        tex = displace.texture(image, cache, gamma=gamma, limits=(low, high))
        displace.displace(ob, "Displacement", 1.0, 0.0, tex, "Map")
        off = _off(ob, lambda x, y: min(max((_level(x, y) / 255.0) ** gamma, low), high))
        check("displace: the ramp, gamma %g, %g to %g" % (gamma, low, high), off <= 1e-3, "off by %.6f" % off)
    plain = displace.texture(tinted, cache, limits=(0.0, 1.0))
    check("displace: 0 to 1 needs no ramp and no texture of its own on an 8-bit image",
          not plain.use_color_ramp and plain == displace.texture(tinted, cache))
    tex = displace.texture(image, cache, (2.0, 2.0), (-0.5625, -0.5625), 'CLIP', limits=(0.25, 0.75))
    ob = _grid("Clipped ramp", _center)
    displace.displace(ob, "Displacement", 1.0, 0.0, tex, "Map")

    def clipped(x, y):  # vertex i reads texel 2 i - 4
        i, j = 2 * x - 4, 2 * y - 4
        level = _level(i, j) / 255.0 if 0 <= i < SIZE and 0 <= j < SIZE else 0.0
        return min(max(level, 0.25), 0.75)
    off = _off(ob, clipped)
    check("displace: a ramp with CLIP gives its value for 0 outside", off <= 1e-3, "off by %.6f" % off)
    _check_float(displace, folder)


def _check_float(displace, folder):
    def value(x, y):  # -1 to 2.875 in eighths, exact in half floats
        return (_level(x, y) // 8) / 8.0 - 1.0
    made = bpy.data.images.new("Float", SIZE, SIZE, float_buffer=True, is_data=True)
    made.pixels[:] = [v for y in range(SIZE) for x in range(SIZE) for v in (value(x, y),) * 3 + (1.0,)]
    made.filepath_raw = os.path.join(folder, "float.exr")
    made.file_format = 'OPEN_EXR'
    made.save()
    image = bpy.data.images.load(made.filepath_raw, check_existing=False)
    image.colorspace_settings.name = "Non-Color"
    for limits in (None, (0.0, 1.0)):
        ob = _grid("Float", _center)
        displace.displace(ob, "Displacement", 1.0, 0.0, displace.texture(image, {}, limits=limits), "Map")
        off = _off(ob, lambda x, y: min(max(value(x, y), 0.0), 1.0) if limits else value(x, y))
        check("displace: a float image, limits %s" % (limits,), off <= 1e-3, "off by %.6f" % off)


def _check_density(displace):
    quads = _grid("Quads", _center)
    mesh = bpy.data.meshes.new("Triangle")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    triangle = bpy.data.objects.new("Triangle", mesh)
    bpy.context.scene.collection.objects.link(triangle)
    base = len(quads.data.polygons)
    for levels in (0, 1, 3):
        quads.modifiers.clear()
        triangle.modifiers.clear()
        mod = displace.densify(quads, "Density", levels, levels + 2)
        displace.densify(triangle, "Density", levels, levels)
        a, b = _evaluated(quads), _evaluated(triangle)
        check("displace: density level %d: %d faces of a quad, 4^levels corners per corner of a triangle" % (
              levels, 4 ** levels), len(a.polygons) == base * 4 ** levels and len(b.loops) == 3 * 4 ** levels
              and (mod.levels, mod.render_levels) == (levels, levels + 2),
              "%d faces, %d corners" % (len(a.polygons), len(b.loops)))
        uvs = a.uv_layers["Map"].data
        off = max((uvs[i].uv - type(uvs[i].uv)(_center(*a.vertices[loop.vertex_index].co[:2]))).length
                  for i, loop in enumerate(a.loops))
        check("displace: density level %d keeps the plane and its UVs" % levels, off <= 1e-5
              and max(abs(v.co.z) for v in a.vertices) <= 1e-6, "UVs off by %.6f" % off)
