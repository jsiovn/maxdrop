# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The material IR: MapRef, Input, Medium, Displacement, MaterialIR, Layer, the renderer's Displacing and the stats."""
import collections
import dataclasses


@dataclasses.dataclass(frozen=True)
class MapRef:
    """A map object driving an input: its object index, the slot's amount (1 = full), whether the map holds the
    inverse of the input (a glossiness map feeding roughness) and a factor on the map before the amount mixes it
    with the input's value (Standard's Diffuse Level on a diffuse map, a Fresnel-off VRayMtl's 1 - metalness;
    linear; 1: none)."""
    index: int
    amount: float = 1.0
    invert: bool = False
    scale: float = 1.0


@dataclasses.dataclass(frozen=True)
class DiffuseLevel:
    """Standard's Diffuse Level map: 3ds Max renders the diffuse at level 1 (color: the swatch, linear, with the
    diffuse map mixed over it by its amount) times lerp(level, the mean of the map, its amount) (maxdrop-em3.150).
    level: the Diffuse Level as the swatch rule makes it, not clamped; map: the MapRef of the Diffuse Level map."""
    color: tuple
    level: float
    map: MapRef


@dataclasses.dataclass(frozen=True)
class Input:
    """A value (linear RGB tuple or float) and the map that drives it, None without one."""
    value: object
    map: object = None


@dataclasses.dataclass(frozen=True)
class Medium:
    """A homogeneous medium inside a closed mesh, per channel and per meter, linear: scattering (sigma_s) and
    absorption (sigma_a) coefficients, the Henyey-Greenstein anisotropy of the scattering, the radiance emitted per
    meter of path; single: Corona's single bounce on (named; Cycles' default Volume Bounces of 0 renders it so)."""
    scattering: tuple = (0.0, 0.0, 0.0)
    absorption: tuple = (0.0, 0.0, 0.0)
    anisotropy: float = 0.0
    emission: tuple = (0.0, 0.0, 0.0)
    single: bool = False


WORLD, OBJECT = "world", "object"  # Displacement.space


@dataclasses.dataclass(frozen=True)
class Users:
    """What the objects of a displacing material, VRayPlanes left out, say about how to draw it, in meters in the world:
    count of those with a mesh; largest the longest move of any; edge the mean edge of the coarsest mesh (halved by each
    viewport level of a smoother kept as a modifier); scales the smallest and the largest scale of any of their axes;
    unmapped the map channels the map reads that a mesh of theirs has no UV map for."""
    count: int
    largest: float
    edge: float
    scales: tuple
    unmapped: tuple = ()


@dataclasses.dataclass(frozen=True)
class Displacement:
    """How far a material's displacement map moves a surface along its normal: by low where the map's value is 0, by
    high where it is 1, in proportion between and, unless clamp cuts the value to 0..1, beyond. map: its MapRef (amount
    1: the heights hold the slot's). low and high in meters, or with relative (V-Ray's) in meters per meter of the
    diagonal of the object's box / 10, so times that of each object. low == high is a uniform move: no graph of the map
    is kept. constant: the map's value when it is one color, None for a map. water: the slot's water level is on, which
    is not cut away. displacement.join(), which knows the objects, makes a relative one absolute and fills users; space:
    whether the heights are lengths in the world or, OBJECT, in the objects' own units, which their scale multiplies."""
    map: MapRef
    low: float
    high: float
    clamp: bool = False
    relative: bool = False
    water: bool = False
    constant: object = None
    space: str = WORLD
    users: object = None  # Users, None before the join and without an object that has a mesh

    @property
    def uniform(self):
        return self.low == self.high


@dataclasses.dataclass(frozen=True)
class Displacing:
    """How the scene's renderer displaces by materials (convert.environment.displacing): renderer its ClassID (None: not
    known, no material displaces); V-Ray's settings, as a new scene has them: on the global switch, override Override
    Max's settings, amount, relative Relative to bbox; notes: what was met reading them."""
    renderer: object = None
    on: bool = True
    override: bool = True
    amount: float = 1.0
    relative: bool = True
    notes: tuple = ()


@dataclasses.dataclass
class MaterialIR:
    """One material, renderer-neutral, linear color. index: the Max material object it was converted from; source:
    that material's class name; unknown: a grey material (a class without a rule, or one whose rule names what it
    leaves out: CORONA_GREY)."""
    index: object
    name: str
    source: str = ""
    base_color: Input = Input((0.8, 0.8, 0.8))
    metallic: Input = Input(0.0)
    roughness: Input = Input(0.5)
    specular: Input = Input(1.0)  # a reflection weight: 1 is the IOR's own Fresnel (Blender's 0.5)
    fresnel: bool = True  # False: the weight is reflected at every angle, no Fresnel curve (VRayMtl Fresnel off)
    mirror_color: tuple = (1.0, 1.0, 1.0)  # with fresnel False: the color of that reflection (VRayMtl: R / max(R))
    ior: float = 1.5
    transmission: Input = Input(0.0)
    thin_walled: bool = False
    emission_color: Input = Input((0.0, 0.0, 0.0))
    emission_strength: float = 0.0
    alpha: Input = Input(1.0)
    normal: object = None  # MapRef of a normal map
    bump: object = None  # MapRef of a height map
    displacement: object = None  # Displacement; its map's graph is textures["displacement"]
    diffuse_level: object = None  # DiffuseLevel of a Standard material with a Diffuse Level map
    subsurface_weight: float = 0.0
    subsurface_color: tuple = (1.0, 1.0, 1.0)
    subsurface_radius: float = 0.0  # meters
    coat_weight: float = 0.0
    coat_color: tuple = (1.0, 1.0, 1.0)
    coat_roughness: float = 0.0
    coat_ior: float = 1.5
    sheen_weight: float = 0.0
    sheen_color: tuple = (1.0, 1.0, 1.0)
    sheen_roughness: float = 0.5
    translucency: Input = Input(0.0)  # VRay2SidedMtl: the share of the light from the other side (a Translucent BSDF)
    translucency_color: Input = Input((0.8, 0.8, 0.8))  # that light's color: the other side's base color
    two_sided: bool = False  # Standard's twoSided: 3ds Max renders the back faces too
    shadow_catcher: bool = False  # CoronaShadowCatcherMtl: an object with nothing else is a shadow catcher
    medium: object = None  # Medium inside the mesh (Corona volumes), None without one
    unknown: bool = False
    textures: dict = dataclasses.field(default_factory=dict)  # {input name: texmaps.TextureGraphIR}
    issues: list = dataclasses.field(default_factory=list)
    layers: list = dataclasses.field(default_factory=list)  # [Layer] mixed over this one, bottom first


MIX, ADD, BACK = "mix", "add", "back"  # Layer.mode


@dataclasses.dataclass
class Layer:
    """A material over the ones below it (CoronaLayeredMtl, a VRayBlendMtl's coat, a VRay2SidedMtl's back, a Blend's
    material 2): its MaterialIR, its amount, its mask (a MapRef, or None) and the weight's TextureGraphIR when a
    TexmapConverter made one. Its weight is amount x that graph: a CoronaLayeredMtl's graph (MASK) is lerp(1, mask, mask
    amount) (Corona 12 renders), a VRayBlendMtl's and a Blend's (DATA) the weight of layered._weight (V-Ray 5.2
    renders). mode: MIX mixes it over what is below by the weight;
    ADD adds it, scaled by the weight, over what is below (VRayBlendMtl's additive mode); BACK shows it on back faces
    instead of what is below, its weight unused (a VRay2SidedMtl's back material). The displacement of its ir does not
    count and is as its own rule left it, not joined with the objects. fallback: the weight drawn when the
    graph comes to nothing at build (its map's file not found), as a slot shows its swatch then; None: the amount."""
    ir: MaterialIR
    amount: float = 1.0
    mask: object = None
    graph: object = None
    mode: str = MIX
    fallback: object = None


class ConvertStats:
    """What the report needs: peeled {class name: wrapper objects peeled}, unknown {class name: materials made
    grey}, undisplaced {reason: {class name: materials whose displacement map does not count for it}}, issues [(object
    index, reason)]."""
    __slots__ = ("peeled", "unknown", "undisplaced", "issues")

    def __init__(self):
        self.peeled, self.unknown, self.issues = collections.Counter(), collections.Counter(), []
        self.undisplaced = collections.defaultdict(collections.Counter)
