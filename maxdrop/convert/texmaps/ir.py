# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The texture-graph IR (the node dataclasses) and its walkers."""
import collections
import dataclasses

from .ids import (
    CIRCULAR, EXPLICIT, GRADIENT_LINEAR, NORMAL_BLEND, OBJECT_XYZ, PERPENDICULAR, REGULAR, REWIRE_NONE, SRGB,
    TILE_CENTER,
)


@dataclasses.dataclass(frozen=True)
class Mapping:
    """How a Bitmap is laid on the surface (placed_uv). angle: U, V, W in radians; axis 0 UV, 1 VW, 2 WU; source
    EXPLICIT (the map channel), OBJECT_XYZ, VERTEX_COLOR (channel 0) or WORLD_XYZ. real_world: the map's Use Real-World
    Scale as stored. pivot: TILE_CENTER, or UV_ORIGIN for a map placed by the rule of that switch, whose tiling is the
    inverse of its size and whose offset is a length, both in the UVs' unit (the file's, on a real-world object); a map
    with the switch on that the rule is not measured for keeps TILE_CENTER."""
    channel: int = 1
    tiling: tuple = (1.0, 1.0)
    offset: tuple = (0.0, 0.0)
    angle: tuple = (0.0, 0.0, 0.0)
    tile: tuple = (True, True)
    mirror: tuple = (False, False)
    axis: int = 0
    source: int = EXPLICIT
    environment: bool = False
    real_world: bool = False
    blur: float = 1.0
    pivot: float = TILE_CENTER


@dataclasses.dataclass(frozen=True)
class Crop:
    """The part of the image used (u, v from the top left, width, height, 0..1): cropped, or placed (place: the
    whole image shrunk into that rectangle)."""
    u: float
    v: float
    w: float
    h: float
    place: bool = False


@dataclasses.dataclass(frozen=True)
class TexOutput:
    """A map's Output: level times the color plus offset (inverted: level times (1 - color) minus offset, measured),
    then times amount."""
    invert: bool = False
    amount: float = 1.0
    level: float = 1.0
    offset: float = 0.0


@dataclasses.dataclass(frozen=True)
class Image:
    """An image map (Bitmap, CoronaBitmap, VRayBitmap). path / resolved: as the scene stores them (resolved:
    FileAssetMetaData3's); found: the textures.Found of the lookup, None without a lookup or when the file was not
    found; gamma: the gamma 3ds Max reads it with in this scene (linear = pixel ^ gamma: its override, or the file
    input gamma), None for automatic (sRGB; 1.0 for an EXR or HDR file); with the gamma off on a color input or a
    mask the one the display-referred scene shows it with (None, sRGB, for an image read as stored; _shown, a
    CoronaBitmap's too); 1.0 for a VRayBitmap below a normal map (read as stored), its
    decode over 2.2 below a CoronaNormal that adds gamma (_add_gamma); alpha: the image's alpha is used, not its
    color."""
    index: int
    name: str
    path: str = ""
    resolved: str = ""
    found: object = None
    mapping: Mapping = Mapping()
    crop: object = None
    output: object = None
    colorspace: str = SRGB
    gamma: object = None
    alpha: bool = False


@dataclasses.dataclass(frozen=True)
class Constant:
    """A swatch: linear RGB in a color input, a float elsewhere."""
    value: object


@dataclasses.dataclass(frozen=True)
class Invert:
    input: object


@dataclasses.dataclass(frozen=True)
class Decode:
    """A gamma-off scene's display-referred color (a graph of kind STORED) as linear, what the display shows of it:
    the sRGB curve, drawn as a power of SRGB_GAMMA (a constant folded exactly). mean: the mean of the input's channels
    through the exact sRGB curve, a float (an image read as stored as a gamma-off mask: _stored_mask)."""
    input: object
    mean: bool = False


@dataclasses.dataclass(frozen=True)
class Mix:
    """a where factor (or the mask) is 0, b where it is 1."""
    a: object
    b: object
    factor: float = 0.5
    mask: object = None


@dataclasses.dataclass(frozen=True)
class Multiply:
    a: object
    b: object


@dataclasses.dataclass(frozen=True)
class Blend:
    """op (BLEND_OPS) per channel on |a|^(1 / gamma) and |b|^(1 / gamma), the magnitude of the result raised to gamma:
    add a + b, subtract a - b floored at 0, divide a / b (a where b is 0, as Blender divides), min, max, difference
    |a - b|, screen 1 - (1 - a)(1 - b), overlay 2ab where a < 0.5 else 1 - 2(1 - a)(1 - b), hard light overlay(b, a),
    dodge a / (1 - b) at most 1 (1 where b is 1), burn 1 - (1 - a) / b at least 0 (0 where b is 0), linear burn
    a + b - 1 at least 0, linear light a + 2b - 1, exclusion a + b - 2ab, minus a - b, multiply a b. Not clamped otherwise (CoronaMix's
    formulas, drawn as they are: maxdrop-em3.161). A CoronaMix in sRGB mode is gamma 2.2 (the magnitudes of a
    negative layer, as Corona takes them: renderMap, maxdrop-em3.161)."""
    op: str
    a: object
    b: object
    gamma: float = 1.0


@dataclasses.dataclass(frozen=True)
class ColorCorrect:
    """rewire: the source of the red, green and blue outputs (REWIRE_NONE: unchanged; codes as CC_REWIRE's), applied
    first; hue: shift in turns; saturation: factor (1 = unchanged); brightness, contrast: added fractions; gain:
    factor; gamma: the advanced mode's (1 = none); magnitude: the gamma takes each channel's magnitude, so a negative
    one comes out positive (a CoronaMix gamma in sRGB mode, maxdrop-6n0.6.40), else a channel at or below 0 stays."""
    input: object
    rewire: tuple = REWIRE_NONE
    hue: float = 0.0
    saturation: float = 1.0
    brightness: float = 0.0
    contrast: float = 0.0
    gain: float = 1.0
    gamma: float = 1.0
    magnitude: bool = False


@dataclasses.dataclass(frozen=True)
class CompositeLayer:
    """A Composite layer: its node, opacity 0..1, blend mode (BLENDS) and mask (a data node, None: none). The result
    is lerp(below, blend(below, node), opacity x mask); the bottom layer is over black whatever its mode."""
    node: object
    opacity: float = 1.0
    blend: int = NORMAL_BLEND
    mask: object = None


@dataclasses.dataclass(frozen=True)
class Composite:
    """layers: CompositeLayers, bottom first."""
    layers: tuple


@dataclasses.dataclass(frozen=True)
class Facing:
    """A Falloff's ratio, 0 facing the viewer and 1 at grazing (PERPENDICULAR: 1 - |N.V|), away from it (TOWARDS:
    (1 - N.V) / 2), or the dielectric Fresnel reflectance of ior (FRESNEL)."""
    mode: str = PERPENDICULAR
    ior: float = 1.6


@dataclasses.dataclass(frozen=True)
class ImageAlpha:
    """The alpha of an Image that is drawn for its color beside it, a float: the same node's, as Blender gives a color
    already times its alpha from a node whose alpha is not used (EEVEE, an sRGB image: maxdrop-0nh.26)."""
    image: Image


@dataclasses.dataclass(frozen=True)
class Occlusion:
    """A VRayDirt's occlusion W, a float: the cosine weighted share of the directions about the normal that meet a surface
    within distance (a node: meters), 0 in the open, 1 closed in. inside: the directions into the object instead; local:
    only the object's own surface counts. The Mix above it holds the two sides."""
    distance: object
    inside: bool = False
    local: bool = False


@dataclasses.dataclass(frozen=True)
class Checker:
    """A Checker map's pattern, a float: 0 on the squares of its color 1, 1 on those of color 2, blended across the
    edges by soften (checker_value), on the UV its Mapping places (placed_uv: turned, then tiled); soften 0 when
    drawn hard. A leaf: the Mix above it holds the two sides."""
    mapping: Mapping = Mapping()
    soften: float = 0.0


@dataclasses.dataclass(frozen=True)
class Gradient:
    """A Gradient map's pattern x, a float: on the UV its Mapping places, wrapped to the tile, v (GRADIENT_LINEAR) or
    twice the distance from the tile's center (GRADIENT_RADIAL; past 1 toward the corners) (gradient_value). A
    leaf: the ColorRamp or the Remaps above it hold the three sides. A Gradient Ramp's position too: u
    (GRADIENT_ACROSS), twice the larger distance from the center along an axis (GRADIENT_BOX), the angle about it in
    turns, 0 straight up (GRADIENT_SPIRAL), or radial."""
    mapping: Mapping = Mapping()
    kind: str = GRADIENT_LINEAR


@dataclasses.dataclass(frozen=True)
class Tiles:
    """A Tiles map's pattern, a float: 0 on a tile, 1 on the mortar (tiles_value), on the UV its Mapping places, wrapped
    to the tile. count and gap per axis (u, v): the tiles of a UV tile, and half a joint's width in UV units; shift the
    line shift, 0.5 a stack, 0 a running bond. A leaf: the Mix above it holds the tiles' side and the mortar's."""
    mapping: Mapping = Mapping()
    count: tuple = (4.0, 4.0)
    gap: tuple = (0.005, 0.005)
    shift: float = 0.5


@dataclasses.dataclass(frozen=True)
class TileTint:
    """The tiles' side of a Tiles map with a fade variance: on each tile of input, its Tiles leaf, one value of its own
    between low and high (a color or a float of the graph's kind)."""
    input: object
    low: object
    high: object


@dataclasses.dataclass(frozen=True)
class ColorRamp:
    """A float input through a ramp of constants: stops, (position, value) pairs with the position ascending, each
    value a color or a float of the graph's kind, joined by straight lines and flat past the ends (Blender's Color
    Ramp, linear). A Gradient's three colors, a Gradient Ramp's flags."""
    input: object
    stops: tuple


@dataclasses.dataclass(frozen=True)
class Coordinates:
    """How a 3D map (an XYZGen part) is laid in space: source (OBJECT_XYZ, WORLD_XYZ or EXPLICIT, a map channel), map
    channel, offset (meters; UV units on a map channel), tiling and angle (X, Y, Z in radians)."""
    source: int = OBJECT_XYZ
    channel: int = 1
    offset: tuple = (0.0, 0.0, 0.0)
    tiling: tuple = (1.0, 1.0, 1.0)
    angle: tuple = (0.0, 0.0, 0.0)


@dataclasses.dataclass(frozen=True)
class Noise:
    """A Noise map's pattern, a float 0..1: Blender's Noise Texture on its Coordinates at its size (meters; UV units on
    a map channel), phase, levels, kind (REGULAR, FRACTAL, TURBULENCE) and thresholds low < high (noise_placement,
    noise_range, noise_detail). A leaf: the Mix above it holds the two sides."""
    coords: Coordinates = Coordinates()
    size: float = 0.635
    phase: float = 0.0
    levels: float = 3.0
    low: float = 0.0
    high: float = 1.0
    kind: str = REGULAR


@dataclasses.dataclass(frozen=True)
class Cellular:
    """A Cellular map's pattern u, a float: Blender's Voronoi Texture on its Coordinates at its size (meters; UV units
    on a map channel), circular (the squared F1 / spread) or chips (1 - the distance to the edge ^ 0.6 / spread),
    with detail octaves past the first (fractal: their normalized sum) (cellular_placement, cellular_power,
    cellular_ramp). A leaf: two Remaps of it mix the three sides."""
    coords: Coordinates = Coordinates()
    size: float = 0.127
    spread: float = 0.5
    kind: str = CIRCULAR
    detail: float = 0.0


@dataclasses.dataclass(frozen=True)
class Remap:
    """A float input through a curve: points, (x, y) pairs with x ascending, joined by straight lines and flat past
    the ends (a Falloff's mix curve, curve_samples; flat is assumed, a Falloff's ratio stays within 0..1). Its result
    is not clamped."""
    input: object
    points: tuple


@dataclasses.dataclass(frozen=True)
class Smoothstep:
    """Mix's Use Curve on a float input (mix_factor): 0 below lower, 1 from upper, smoothstep between; a step at
    lower when lower >= upper."""
    input: object
    lower: float = 0.3
    upper: float = 0.7


@dataclasses.dataclass(frozen=True)
class Adjust:
    """A wrapper's Output (TexOutput) over its input."""
    input: object
    output: TexOutput


@dataclasses.dataclass(frozen=True)
class Tint:
    """RGB Tint: input R x red + G x green + B x blue, each a linear RGB."""
    input: object
    red: tuple = (1.0, 0.0, 0.0)
    green: tuple = (0.0, 1.0, 0.0)
    blue: tuple = (0.0, 0.0, 1.0)


@dataclasses.dataclass(frozen=True)
class Bump:
    """A height input and its strength."""
    input: object
    strength: float = 1.0


@dataclasses.dataclass(frozen=True)
class Bevel:
    """A VRayEdgesTex' rounded edges, at the root of a bump input only: the normal turned from radius (meters) on, measured
    from an edge, to halfway between the two faces at it. A leaf without a strength."""
    radius: float


@dataclasses.dataclass(frozen=True)
class NormalMap:
    """A tangent-space normal image, its strength, its channel flips, the map channel of its tangents and an
    additional Bump (or None)."""
    input: object
    strength: float = 1.0
    flip_red: bool = False
    flip_green: bool = False
    swap: bool = False
    bump: object = None
    channel: int = 1


@dataclasses.dataclass(frozen=True)
class TextureGraphIR:
    """What drives one input: root node, the input's kind, approximated (a map was peeled below a class whose own
    effect is lost), and the issues met on the way, each once. Shared by every material using the same slot."""
    root: object
    kind: str
    approximated: bool = False
    issues: tuple = ()


class TexmapStats:
    """peeled {class name: map objects peeled}, unsupported {class name: map objects without a usable map below},
    approximated {class name: procedural map objects drawn approximately (with Blender's own pattern, a Gradient
    Ramp without its noise or a flag's map, a VRayDirt of another distribution or falloff than Blender's, a
    VRayEdgesTex' rounded edges)}, issues
    [(object index, reason)]."""
    __slots__ = ("peeled", "unsupported", "approximated", "issues")

    def __init__(self):
        self.peeled, self.unsupported, self.issues = collections.Counter(), collections.Counter(), []
        self.approximated = collections.Counter()


class _Walk:
    """The state of one map's conversion: approximated and the issues of its subtree."""
    __slots__ = ("approximated", "issues")

    def __init__(self):
        self.approximated, self.issues = False, []

    def merge(self, approximated, issues):
        self.approximated = self.approximated or approximated
        self.issues.extend(r for r in issues if r not in self.issues)


def _children(node):
    if isinstance(node, (Invert, Decode, Bump, ColorCorrect, Adjust, Tint, Remap, Smoothstep, ColorRamp, TileTint)):
        return (node.input,)
    if isinstance(node, Mix):
        return tuple(n for n in (node.a, node.b, node.mask) if n is not None)
    if isinstance(node, (Multiply, Blend)):
        return (node.a, node.b)
    if isinstance(node, Occlusion):
        return (node.distance,)
    if isinstance(node, ImageAlpha):
        return (node.image,)
    if isinstance(node, Composite):
        return tuple(n for layer in node.layers for n in (layer.node, layer.mask) if n is not None)
    if isinstance(node, NormalMap):
        return (node.input,) if node.bump is None else (node.input, node.bump)
    return ()


def _has_decode(node):
    """Whether a graph has a Decode node (a DAG walked once per node)."""
    seen, stack = set(), [node]
    while stack:
        n = stack.pop()
        if id(n) not in seen:
            seen.add(id(n))
            if isinstance(n, Decode):
                return True
            stack.extend(_children(n))
    return False


def tree_size(node):
    """The number of nodes of a graph drawn as a tree (a shared node counted at each use), in linear time."""
    sizes = {}

    def size(n):
        k = id(n)
        if k not in sizes:
            sizes[k] = 1 + sum(size(c) for c in _children(n))
        return sizes[k]
    return size(node)


def _nodes(node):
    """The nodes of a graph, depth first, each once."""
    seen, stack = set(), [node]
    while stack:
        n = stack.pop()
        if id(n) in seen:
            continue
        seen.add(id(n))
        yield n
        stack.extend(reversed(_children(n)))


def images(node):
    """The Images of a graph, depth first, each once."""
    return (n for n in _nodes(node) if isinstance(n, Image))


def channels(node):
    """The map channels whose UV map a graph is drawn on (channel 0, the vertex color, is drawn on 1): none for a map
    laid in object or world space."""
    found = set()
    for n in _nodes(node):
        if hasattr(n, "mapping"):
            found.add(n.mapping.channel or 1)
        elif hasattr(n, "coords") and n.coords.source == EXPLICIT:
            found.add(n.coords.channel or 1)
    return found


def first_image(node):
    """The first Image of a graph, depth first, None without one."""
    return next(images(node), None)
