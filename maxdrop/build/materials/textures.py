# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""_Textures: normal and bump maps, UVs, image texture nodes, crops and repeats."""
import math

import bpy

from ...convert import texmaps as tx
from .sockets import (
    _default, _EPS, _in, _out, clip_axes, CLIP_LABEL, COLOR, extension, FLOAT, mirror_scale, MISSING, per_axis,
    repeat_axes, uv_layer_name, uv_transform,
)


class _Textures:
    """Normal and bump maps, UVs and image textures: part of _Tree."""

    def normal_root(self, n, depth, normal):
        """The Normal output of a normal or bump graph's root (normal when its images are missing); normal: a
        normal to bump or bevel further, or None."""
        if isinstance(n, tx.Bevel):
            return self.bevel(n, depth, normal)
        if isinstance(n, tx.NormalMap):
            out = self.normal_map(n, depth + (1 if n.bump is not None else 0))
            out = normal if out is None else out
            return self.bump(n.bump, depth, out) if n.bump is not None else out
        if not isinstance(n, tx.Bump):
            n = tx.Bump(n)
        return self.bump(n, depth, normal)

    def bump(self, n, depth, normal):
        """A Bump node over normal (None: the surface's); normal itself when the height map is missing."""
        height = self.graph(n.input, FLOAT, depth + 1)
        if not isinstance(height, bpy.types.NodeSocket):
            return normal
        b = self.node("ShaderNodeBump", depth)
        self.links.new(height, _in(b, "Height"))
        b.invert = n.strength < 0  # a negative bump amount inverts the height
        _in(b, "Strength").default_value = min(1.0, abs(n.strength))
        _in(b, "Distance").default_value = max(1.0, abs(n.strength))
        if normal is not None:
            self.links.new(normal, _in(b, "Normal"))
        return _out(b, "Normal")

    def bevel(self, n, depth, normal):
        """A Bevel node over normal (None: the surface's), which EEVEE passes on as it is; its samples as created."""
        b = self.node("ShaderNodeBevel", depth)
        _in(b, "Radius").default_value = n.radius * tx.BEVEL_REACH
        if normal is not None:
            self.links.new(normal, _in(b, "Normal"))
        return _out(b, "Normal")

    def normal_map(self, n, depth):
        """A Normal Map node, None when its image is missing. A normal input without an image, a constant color, is
        drawn through an RGB node: V-Ray tilts the normal by it as by an image of that color ((0.5, 0.5, 1) is flat;
        maxdrop-em3.76, em3.128). One whose image is missing and left a constant (a Mix's other side) stays None."""
        flips = n.flip_red or n.flip_green or n.swap
        color = self.graph(n.input, COLOR, depth + (3 if flips else 1))
        if color is MISSING or (not isinstance(color, bpy.types.NodeSocket) and tx.first_image(n.input) is not None):
            return None
        color = self.socket(color, COLOR, depth + (3 if flips else 1))
        nm = self.node("ShaderNodeNormalMap", depth)
        nm.space = 'TANGENT'
        channel = self.channel(n.channel, tx.first_image(n))
        if channel != 1:
            nm.uv_map = uv_layer_name(channel)
        _in(nm, "Strength").default_value = max(0.0, n.strength)
        if flips:
            sep = self.node("ShaderNodeSeparateColor", depth + 2)
            comb = self.node("ShaderNodeCombineColor", depth + 1)
            self.links.new(color, _in(sep, "Color"))
            red, green = _out(sep, "Red"), _out(sep, "Green")
            if n.swap:
                red, green = green, red
            for out, flip, target in ((red, n.flip_red, "Red"), (green, n.flip_green, "Green")):
                if flip:
                    inv = self.node("ShaderNodeMath", depth + 1)
                    inv.operation = 'SUBTRACT'
                    inv.inputs[0].default_value = 1.0
                    self.links.new(out, inv.inputs[1])
                    out = inv.outputs[0]
                self.links.new(out, _in(comb, target))
            self.links.new(_out(sep, "Blue"), _in(comb, "Blue"))
            color = _out(comb, "Color")
        self.links.new(color, _in(nm, "Color"))
        return _out(nm, "Normal")

    def channel(self, channel, img):
        """The map channel drawn for img: channel 0 (the vertex color as UVW) is no UV layer build.objects makes,
        so UV channel 1, reported."""
        if channel != 0:
            return channel
        self.builder.issue(self.label, "map channel 0 (vertex color) not imported: %s on UV channel 1"
                           % (img.name if img is not None else "a normal map"))
        return 1

    def uv(self, channel, depth):
        if channel not in self.uvs:
            if channel == 1:
                n = self.node("ShaderNodeTexCoord", depth)
            else:
                n = self.node("ShaderNodeUVMap", depth)
                n.uv_map = uv_layer_name(channel)
            self.uvs[channel] = _out(n, "UV")
        return self.uvs[channel]

    def image(self, img, space, depth):
        """The output of an Image's Texture node (made once per material), MISSING when it has no image."""
        tex = self.texture_nodes.get(id(img))
        if tex is None:
            tex = self.texture_nodes[id(img)] = self.texture_node(img, depth)
        if tex.image is None:
            return MISSING
        out = self.masked(img, tex, "Alpha" if img.alpha else "Color", depth)
        # texmaps made the image Linear Rec.709 (Non-Color where Blender lacks it) for its gamma: decode it with that
        # gamma, on a color, data or mask input alike (a data input's image is Non-Color where its pixels are taken
        # as stored). The power comes after Blender's primaries conversion: exact in the default working space
        # (Linear Rec.709) and on greys; in FLOAT the mean is taken after it, of the decoded channels.
        if not img.alpha and tx.drawn_gamma(img) is not None:
            out = self.gamma(out, img.gamma, depth)
        return self.output(img.output, out, depth) if img.output is not None else out

    def texture_node(self, img, depth):
        tex = self.node("ShaderNodeTexImage", depth)
        tex.image = self.builder.image(img, self.label)
        tex.label = img.name
        tex.extension = extension(img.mapping, img.crop)
        placed = uv_transform(img.mapping) or ()
        double = mirror_scale(img.mapping)
        cell = per_axis(img.mapping, img.crop)
        channel = self.channel(img.mapping.channel, img)
        vector = None
        if placed or double is not None or cell or channel != 1:
            vector = self.uv(channel, depth + 5 + max(1, len(placed)))
        for k, p in enumerate(placed):
            vector = self.placement(vector, p, depth + 4 + len(placed) - k)
        if double is not None:
            n = self.node("ShaderNodeVectorMath", depth + 4)
            n.operation = 'MULTIPLY'
            self.links.new(vector, _in(n, "Vector"))
            _in(n, "Vector_001").default_value = double
            vector = _out(n, "Vector")
        if cell:
            vector = self.repeat_cell(vector, img.mapping, img.crop, depth + 1)
        if img.crop is not None:
            c = img.crop
            m = self.node("ShaderNodeMapping", depth + 1)
            m.vector_type = 'TEXTURE' if c.place else 'POINT'
            _in(m, "Location").default_value = (c.u, 1.0 - c.v - c.h, 0.0)
            _in(m, "Scale").default_value = (c.w, c.h, 1.0)
            self.links.new(vector, _in(m, "Vector"))
            vector = _out(m, "Vector")
        if vector is not None:
            self.links.new(vector, _in(tex, "Vector"))
        clip = clip_axes(img.mapping, img.crop)
        if clip and tex.image is not None:
            self.clip_masks[id(img)] = self.clip_mask(vector, clip, depth + 1)
        return tex

    def placement(self, vector, placed, depth):
        """vector through a POINT Mapping node of placed's (location, rotation, scale)."""
        m = self.node("ShaderNodeMapping", depth)
        m.vector_type = 'POINT'
        _in(m, "Location").default_value = placed[0]
        _in(m, "Rotation").default_value = placed[1]
        _in(m, "Scale").default_value = placed[2]
        self.links.new(vector, _in(m, "Vector"))
        return _out(m, "Vector")

    def checker(self, n, depth):
        """A Checker leaf's pattern, a float socket (texmaps.checker_value, drawn) in Math nodes, so that the tests'
        node evaluator reads it without a render. The UV in squares (checker_squares). Hard: the parity of floor(x) +
        floor(y) by a Math WRAP to 0..2 (0 or 1, also below 0), x shifted by one square so that the even squares give
        1 (color 2 at the origin). Soft: per axis pingpong(a + s) - pingpong(a - s), 2 s times the filtered square
        wave, their product times 1 / (8 s^2) plus 0.5, clamped."""
        soft = n.soften > 0.0
        top = depth + (6 if soft else 3)  # the Separate XYZ's column
        vector = self.checker_squares(n.mapping, top + 1, 0.0 if soft else 1.0)
        sep = self.node("ShaderNodeSeparateXYZ", top)
        self.links.new(vector, _in(sep, "Vector"))
        if soft:
            return self.soft_checker(sep, n.soften, depth)
        floors = []
        for axis in "XY":
            f = self.node("ShaderNodeMath", depth + 2)
            f.operation = 'FLOOR'
            self.links.new(_out(sep, axis), _in(f, "Value"))
            floors.append(_out(f, "Value"))
        add = self.node("ShaderNodeMath", depth + 1)
        add.operation = 'ADD'
        self.links.new(floors[0], _in(add, "Value"))
        self.links.new(floors[1], _in(add, "Value_001"))
        wrap = self.node("ShaderNodeMath", depth)
        wrap.operation = 'WRAP'  # inputs: value, max, min
        self.links.new(_out(add, "Value"), _in(wrap, "Value"))
        _in(wrap, "Value_001").default_value, _in(wrap, "Value_002").default_value = 2.0, 0.0
        return _out(wrap, "Value")

    def checker_squares(self, mapping, depth, shift):
        """The UV a Checker's UVGen places (texmaps.placed_uv: turned about its pivot, then tiled) in squares (times
        CHECKER_SQUARES), x plus shift: uv_transform's Mapping nodes (the turn about the pivot + offset when an angle
        is set, then the tiling). Its map channel is 1 or more: texmaps reported a channel 0 and drew it on
        UV channel 1, so self.channel() has nothing to say here."""
        placed = uv_transform(mapping, tx.CHECKER_SQUARES, shift)
        vector = self.uv(mapping.channel, depth + len(placed))
        for k, p in enumerate(placed):
            vector = self.placement(vector, p, depth + len(placed) - 1 - k)
        return vector

    def soft_checker(self, sep, soften, depth):
        """A soft Checker's pattern from the Separate XYZ of its UV in squares (checker): texmaps._square_wave per
        axis, 0.5 + 0.5 Sx Sy. Each axis is wrapped to one period (0..2) first, so that float32 keeps the ramp
        however far the UV is tiled."""
        waves = []
        for axis in "XY":
            period = self.node("ShaderNodeMath", depth + 5)
            period.operation = 'WRAP'  # inputs: value, max, min
            self.links.new(_out(sep, axis), _in(period, "Value"))
            _in(period, "Value_001").default_value, _in(period, "Value_002").default_value = 2.0, 0.0
            ends = []
            for op in ('ADD', 'SUBTRACT'):
                end = self.node("ShaderNodeMath", depth + 4)
                end.operation = op
                self.links.new(_out(period, "Value"), _in(end, "Value"))
                _in(end, "Value_001").default_value = soften
                ping = self.node("ShaderNodeMath", depth + 3)
                ping.operation = 'PINGPONG'
                self.links.new(_out(end, "Value"), _in(ping, "Value"))
                _in(ping, "Value_001").default_value = 1.0
                ends.append(_out(ping, "Value"))
            wave = self.node("ShaderNodeMath", depth + 2)
            wave.operation = 'SUBTRACT'
            self.links.new(ends[0], _in(wave, "Value"))
            self.links.new(ends[1], _in(wave, "Value_001"))
            waves.append(_out(wave, "Value"))
        product = self.node("ShaderNodeMath", depth + 1)
        product.operation = 'MULTIPLY'
        self.links.new(waves[0], _in(product, "Value"))
        self.links.new(waves[1], _in(product, "Value_001"))
        out = self.node("ShaderNodeMath", depth)
        out.operation = 'MULTIPLY_ADD'
        out.use_clamp = True
        self.links.new(_out(product, "Value"), _in(out, "Value"))
        _in(out, "Value_001").default_value = 1.0 / (8.0 * soften * soften)
        _in(out, "Value_002").default_value = 0.5
        return _out(out, "Value")

    def gradient(self, n, depth):
        """A Gradient leaf's pattern x, a float socket (texmaps.gradient_value, drawn): the UV placed as a Bitmap's
        (uv_transform: a Mapping node, two when turned), wrapped to the tile (Vector Math FRACTION), then its Y
        (linear), its X (across) or twice the distance of (x, y, 0) from (0.5, 0.5, 0) (radial: Separate / Combine XYZ
        drop the z a U or V angle gives, Vector Math DISTANCE, Math MULTIPLY); box and spiral: from_center. Its map
        channel is 1 or more, as a Checker's."""
        placed = uv_transform(n.mapping) or (((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)),)
        radial, centered = n.kind == tx.GRADIENT_RADIAL, n.kind in (tx.GRADIENT_BOX, tx.GRADIENT_SPIRAL)
        top = depth + (3 if centered else 2 if radial else -1)  # the leaf's last node in column depth
        vector = self.uv(n.mapping.channel, top + 3 + len(placed))
        for k, p in enumerate(placed):
            vector = self.placement(vector, p, top + 2 + len(placed) - k)
        frac = self.node("ShaderNodeVectorMath", top + 2)
        frac.operation = 'FRACTION'
        self.links.new(vector, _in(frac, "Vector"))
        if centered:
            return self.from_center(_out(frac, "Vector"), n.kind == tx.GRADIENT_SPIRAL, depth)
        sep = self.node("ShaderNodeSeparateXYZ", top + 1)
        self.links.new(_out(frac, "Vector"), _in(sep, "Vector"))
        if not radial:
            return _out(sep, "X" if n.kind == tx.GRADIENT_ACROSS else "Y")
        comb = self.node("ShaderNodeCombineXYZ", depth + 2)
        for axis in "XY":
            self.links.new(_out(sep, axis), _in(comb, axis))
        dist = self.node("ShaderNodeVectorMath", depth + 1)
        dist.operation = 'DISTANCE'
        self.links.new(_out(comb, "Vector"), _in(dist, "Vector"))
        _in(dist, "Vector_001").default_value = (0.5, 0.5, 0.0)
        twice = self.node("ShaderNodeMath", depth)
        twice.operation = 'MULTIPLY'
        self.links.new(_out(dist, "Value"), _in(twice, "Value"))
        _in(twice, "Value_001").default_value = 2.0
        return _out(twice, "Value")

    def from_center(self, vector, spiral, depth):
        """A Gradient Ramp's position from the wrapped UV less the tile's center (Vector Math SUBTRACT): spiral, its
        angle in turns less a quarter (Math ARCTAN2, MULTIPLY_ADD), wrapped (FRACT); box, twice the larger of its
        absolute x and y (Vector Math ABSOLUTE, Math MAXIMUM, MULTIPLY)."""
        center = self.node("ShaderNodeVectorMath", depth + 4)
        center.operation = 'SUBTRACT'
        self.links.new(vector, _in(center, "Vector"))
        _in(center, "Vector_001").default_value = (0.5, 0.5, 0.0)
        vector = _out(center, "Vector")
        if not spiral:
            size = self.node("ShaderNodeVectorMath", depth + 3)
            size.operation = 'ABSOLUTE'
            self.links.new(vector, _in(size, "Vector"))
            vector = _out(size, "Vector")
        sep = self.node("ShaderNodeSeparateXYZ", depth + (3 if spiral else 2))
        self.links.new(vector, _in(sep, "Vector"))
        both = self.node("ShaderNodeMath", depth + (2 if spiral else 1))
        both.operation = 'ARCTAN2' if spiral else 'MAXIMUM'
        for axis, identifier in zip("YX", ("Value", "Value_001")):  # ARCTAN2: y, then x
            self.links.new(_out(sep, axis), _in(both, identifier))
        scaled = self.node("ShaderNodeMath", depth + (1 if spiral else 0))
        scaled.operation = 'MULTIPLY_ADD' if spiral else 'MULTIPLY'
        self.links.new(_out(both, "Value"), _in(scaled, "Value"))
        _in(scaled, "Value_001").default_value = 1.0 / math.tau if spiral else 2.0
        if not spiral:
            return _out(scaled, "Value")
        _in(scaled, "Value_002").default_value = -0.25
        turn = self.node("ShaderNodeMath", depth)
        turn.operation = 'FRACT'
        self.links.new(_out(scaled, "Value"), _in(turn, "Value"))
        return _out(turn, "Value")

    def tiles(self, n, depth):
        """A Tiles leaf's pattern, a float socket: the Brick Texture's Fac, 0 on a brick and 1 on the mortar."""
        return _out(self.brick(n, depth), "Fac")

    def tile_tint(self, n, depth):
        """The tiles' side of a fade variance, a color socket: the Color of its leaf's own Brick Texture, which gives
        each brick a value of its own between Color1 and Color2 (on the mortar the Mix above shows its other side)."""
        tex = self.brick(n.input, depth)
        for identifier, value in (("Color1", n.low), ("Color2", n.high)):
            _default(_in(tex, identifier), value)
        return _out(tex, "Color")

    def brick(self, n, depth):
        """The Brick Texture of a Tiles leaf, one per leaf: the UV placed as a Bitmap's (uv_transform), wrapped to the
        tile (Vector Math FRACTION: 3ds Max's pattern starts again in each, Blender's does not), scaled and one row up,
        at the numbers of texmaps.tiles_brick. Every input the layout needs is set: the node's defaults are not ours.
        Its map channel is 1 or more, as a Checker's."""
        if id(n) in self.texture_nodes:
            return self.texture_nodes[id(n)]
        numbers = tx.tiles_brick(n)
        placed = uv_transform(n.mapping) or ()
        vector = self.uv(n.mapping.channel, depth + 3 + len(placed))
        for k, p in enumerate(placed):
            vector = self.placement(vector, p, depth + 2 + len(placed) - k)
        frac = self.node("ShaderNodeVectorMath", depth + 2)
        frac.operation = 'FRACTION'
        self.links.new(vector, _in(frac, "Vector"))
        vector = self.placement(_out(frac, "Vector"), ((0.0, numbers.height, 0.0), (0.0, 0.0, 0.0),
                                                       numbers.scale + (1.0,)), depth + 1)
        tex = self.texture_nodes[id(n)] = self.node("ShaderNodeTexBrick", depth)
        tex.offset, tex.offset_frequency, tex.squash = numbers.offset, 2, 1.0
        self.links.new(vector, _in(tex, "Vector"))
        for identifier, value in (("Scale", 1.0), ("Mortar Size", numbers.mortar), ("Mortar Smooth", 0.0),
                                  ("Bias", 0.0), ("Brick Width", numbers.width), ("Row Height", numbers.height)):
            _in(tex, identifier).default_value = value
        return tex

    def coordinates(self, coords, depth):
        """The source point of a 3D map's Coordinates, one node per material and source: Texture Coordinate > Object
        (Object XYZ, meters), Geometry > Position (World XYZ, meters: Texture Coordinate has no world output) or the UV
        of its map channel (UV units)."""
        if coords.source == tx.WORLD_XYZ:
            if "world" not in self.uvs:
                self.uvs["world"] = _out(self.node("ShaderNodeNewGeometry", depth), "Position")
            return self.uvs["world"]
        if coords.source == tx.EXPLICIT:
            return self.uv(coords.channel, depth)
        return _out(self.uv(1, depth).node, "Object")  # the Texture Coordinate node UV channel 1 uses

    def noise(self, n, depth):
        """A Noise leaf's pattern, a float socket: its source point (coordinates) through a POINT Mapping node
        (texmaps.noise_placement), a Noise Texture (fBm, not normalized: its raw sum of octaves, Scale 1, Detail
        texmaps.noise_detail, Roughness 0.5, Lacunarity 2, no distortion; 4D with W the phase when there is one), a
        turbulence folded (ABSOLUTE), then a clamped Map Range from texmaps.noise_range (the thresholds, the gain
        folded in) to 0..1. Every input set: the node's defaults are not 3ds Max's (Scale 5, Detail 2)."""
        top = depth + (2 if n.kind == tx.TURBULENCE else 1)  # the Noise Texture's column
        vector = self.placement(self.coordinates(n.coords, top + 2), tx.noise_placement(n), top + 1)
        tex = self.node("ShaderNodeTexNoise", top)
        tex.noise_dimensions = '4D' if n.phase else '3D'
        tex.noise_type = 'FBM'
        tex.normalize = False
        self.links.new(vector, _in(tex, "Vector"))
        for identifier, value in (("W", n.phase), ("Scale", 1.0), ("Detail", tx.noise_detail(n)), ("Roughness", 0.5),
                                  ("Lacunarity", 2.0), ("Distortion", 0.0)):
            _in(tex, identifier).default_value = value
        value = _out(tex, "Fac")
        if n.kind == tx.TURBULENCE:
            folded = self.node("ShaderNodeMath", depth + 1)
            folded.operation = 'ABSOLUTE'
            self.links.new(value, _in(folded, "Value"))
            value = _out(folded, "Value")
        ramp = self.node("ShaderNodeMapRange", depth)
        ramp.data_type, ramp.interpolation_type, ramp.clamp = 'FLOAT', 'LINEAR', True
        self.links.new(value, _in(ramp, "Value"))
        low, high = tx.noise_range(n)
        for identifier, v in (("From Min", low), ("From Max", high), ("To Min", 0.0), ("To Max", 1.0)):
            _in(ramp, identifier).default_value = v
        return _out(ramp, "Result")

    def cellular(self, n, depth):
        """A Cellular leaf's pattern u, a float socket: its source point through a POINT Mapping node
        (texmaps.cellular_placement), a Voronoi Texture (3D, Euclidean; circular F1, chips the distance to the edge;
        Scale 1, Detail the leaf's, Roughness 0.5, Lacunarity 2, Randomness 1; normalized only with octaves: at Detail
        0 Normalize divides F1 by sqrt 3, measured), its distance to the power texmaps.cellular_power (a Math
        POWER), then a Math MULTIPLY_ADD (texmaps.cellular_ramp). Every input set: the node's defaults are not
        ours."""
        power = tx.cellular_power(n)
        top = depth + (2 if power != 1.0 else 1)  # the Voronoi Texture's column
        vector = self.placement(self.coordinates(n.coords, top + 2), tx.cellular_placement(n), top + 1)
        tex = self.node("ShaderNodeTexVoronoi", top)
        tex.voronoi_dimensions = '3D'
        tex.feature = 'DISTANCE_TO_EDGE' if n.kind == tx.CHIPS else 'F1'
        tex.distance = 'EUCLIDEAN'
        tex.normalize = n.detail > 0.0
        self.links.new(vector, _in(tex, "Vector"))
        for identifier, value in (("Scale", 1.0), ("Detail", n.detail), ("Roughness", tx.CELL_ROUGHNESS),
                                  ("Lacunarity", tx.CELL_LACUNARITY), ("Randomness", 1.0)):
            _in(tex, identifier).default_value = value
        distance = _out(tex, "Distance")
        if power != 1.0:
            pw = self.node("ShaderNodeMath", depth + 1)
            pw.operation = 'POWER'  # inputs: base, exponent
            self.links.new(distance, _in(pw, "Value"))
            _in(pw, "Value_001").default_value = power
            distance = _out(pw, "Value")
        ramp = self.node("ShaderNodeMath", depth)
        ramp.operation = 'MULTIPLY_ADD'  # inputs: value, multiplier, addend
        self.links.new(distance, _in(ramp, "Value"))
        _in(ramp, "Value_001").default_value, _in(ramp, "Value_002").default_value = tx.cellular_ramp(n)
        return _out(ramp, "Value")

    def clip_mask(self, vector, axes, depth):
        """1 where the image coordinate lies in 0..1 on each of the axes, else 0 (Math COMPARE, |x - 0.5| <= 0.5)."""
        sep = self.node("ShaderNodeSeparateXYZ", depth + 1)
        self.links.new(vector, _in(sep, "Vector"))
        mask = None
        for axis in axes:
            n = self.node("ShaderNodeMath", depth)
            n.operation = 'COMPARE'
            self.links.new(_out(sep, "XYZ"[axis]), n.inputs[0])
            n.inputs[1].default_value = n.inputs[2].default_value = 0.5
            mask = n.outputs[0] if mask is None else self.times(mask, n.outputs[0], depth)
        return mask

    def masked(self, img, tex, name, depth):
        """The Image Texture's output name ("Color" or "Alpha"), times the image's clip mask where it has one
        (one Clip node per image and output): 0 where the CLIP extension would give transparent black."""
        out = tex.outputs[name]
        mask = self.clip_masks.get(id(img))
        if mask is None:
            return out
        key = (id(img), name)
        if key not in self.clipped:
            if name == "Color":
                n = self.node("ShaderNodeVectorMath", depth)
                n.operation = 'SCALE'
                self.links.new(out, _in(n, "Vector"))
                self.links.new(mask, _in(n, "Scale"))
                self.clipped[key] = _out(n, "Vector")
            else:
                n = self.node("ShaderNodeMath", depth)
                n.operation = 'MULTIPLY'
                self.links.new(out, n.inputs[0])
                self.links.new(mask, n.inputs[1])
                self.clipped[key] = n.outputs[0]
            n.label = CLIP_LABEL
        return self.clipped[key]

    def repeat_cell(self, vector, mapping, crop, depth):
        """The UV of the 0..1 cell (the image's, or a crop's), per axis: wrapped (tile), ping-ponged (mirror, after
        mirror_scale doubled it) or left as it is (clip). A cropped image's clipped axis goes c + K floor(c),
        K = 1 / size + 1: 0 <= c < 1 stays, any other c lands outside the image once the crop mapping scales it into
        the crop rectangle. An image without a crop or a placed one needs nothing there: the CLIP extension, or the
        TEXTURE mapping, already sends a c outside 0..1 out of the image; where the other axis repeats the clip mask
        (clip_axes) cuts it, the image coordinate outside 0..1 either way."""
        axes = repeat_axes(mapping)
        clip_out = crop is None or crop.place
        if axes == ('REPEAT', 'REPEAT'):
            frac = self.node("ShaderNodeVectorMath", depth + 1)
            frac.operation = 'FRACTION'
            self.links.new(vector, _in(frac, "Vector"))
            return _out(frac, "Vector")
        if clip_out and axes == ('CLIP', 'CLIP'):
            return vector
        sep = self.node("ShaderNodeSeparateXYZ", depth + 2)
        comb = self.node("ShaderNodeCombineXYZ", depth)
        self.links.new(vector, _in(sep, "Vector"))
        for axis, how, size in (("X", axes[0], crop and crop.w), ("Y", axes[1], crop and crop.h)):
            v = _out(sep, axis)
            if how == 'CLIP' and not clip_out:
                fl = self.node("ShaderNodeMath", depth + 1)
                fl.operation = 'FLOOR'
                self.links.new(v, fl.inputs[0])
                n = self.node("ShaderNodeMath", depth + 1)
                n.operation = 'MULTIPLY_ADD'
                self.links.new(fl.outputs[0], n.inputs[0])
                n.inputs[1].default_value = 1.0 / max(size, _EPS) + 1.0
                self.links.new(v, n.inputs[2])
                v = n.outputs[0]
            elif how != 'CLIP':
                n = self.node("ShaderNodeMath", depth + 1)
                self.links.new(v, n.inputs[0])
                if how == 'REPEAT':
                    n.operation = 'WRAP'
                    n.inputs[1].default_value, n.inputs[2].default_value = 1.0, 0.0
                else:
                    n.operation = 'PINGPONG'
                    n.inputs[1].default_value = 1.0
                v = n.outputs[0]
            self.links.new(v, _in(comb, axis))
        return _out(comb, "Vector")
