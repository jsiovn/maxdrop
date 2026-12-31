# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The displacement modifiers, VRayDisplacementMod and CoronaDisplacementMod: what a Displace modifier needs to move the
surface as V-Ray 5.2 and Corona 12 do, or the reason there is none.

    facts = of_stack(scene, modifiers, renderer)    # a Facts per modifier of a stack (reader Modifiers) that counts
    facts[0].reason, facts[0].role                  # why it is not built whatever its map is, or None; what it does
    m = move(facts[0], scales(world), diagonal, meters)     # Move(strength, mid_level, limits, notes)
    p = placed(facts[0], graph)                     # Placed(image, channel, scale, offset, ...) or a reason
    n = levels(corners, limit, edge, stop)          # how often the mesh is subdivided for it
    found, lowered = spread([(corners, n), ...], limit)     # the same over a scene
    wire(scene, desc, assets, files, renderer)      # all of it for a scene description: node.converted gets a DISPLACE

The rules are measured (docs/FORMAT.md, "Displacement, measured"). With m the map's decoded value (the mean of red,
green and blue, each stored value ^ 2.2) a point moves along its normal by

    V-Ray:  shift + amount x clamp(m, texmap_min, texmap_max), a length in the world; both times the diagonal of the
            object's box / 10 with relativeToBBox. The 2D type clamps nothing and reads the modifier's own channel
    Corona: levelMin + (levelMax - levelMin) x m, a length over the mean of the node's three scales in object space

which is base + span x m in both. Blender's Displace moves by (value - mid level) x strength in object space: strength
is span, mid level -base / span, over the node's scale. Without a span every point moves alike: no texture.

Each reads its own renderer's modifier alone. V-Ray does not look at the switch "off in renders", Corona does. A
Displace moves vertices, so a coarse mesh is subdivided first (levels), within bounds in face corners. No bpy; numpy is
imported where a mesh is measured.
"""
import collections
import heapq
import math

from ..reader import classids, pblock
from . import modifiers as rules, params, texmaps

VRAY = (classids.SC_OSMODIFIER, classids.VRAY_DISPLACEMENT_MOD)
CORONA = (classids.SC_OSMODIFIER, classids.CORONA_DISPLACEMENT_MOD)
CLASSES = {VRAY: classids.VRAY_RENDERER, CORONA: classids.CORONA_RENDERER}  # each with the renderer that reads it
SLOT_BLOCK = 0
V_AMOUNT, V_TEXMAP, V_SHIFT, V_CHANNEL, V_WATER, V_TYPE, V_OBJECT_MTL, V_RELATIVE, V_VECTOR, V_MIN, V_MAX = \
    0, 2, 5, 7, 8, 11, 13, 23, 25, 27, 28
C_TEXMAP, C_WATER, C_MIN, C_MAX, C_SOURCE, C_OVERRIDE, C_SIZE_TYPE, C_WORLD_SIZE = \
    100, 101, 103, 104, 105, 106, 107, 109
TYPE_2D = 0
SOURCE_MATERIAL = 0
SIZE_WORLD = 1
RELATIVE = 0.1  # relativeToBBox: amount and shift times the diagonal, times this

OWN, MATERIAL, MAPLESS = "own", "material", "mapless"  # Facts.role: the map it displaces by

NOT_APPLIED = "modifiers: %s is not applied: %s"
NOTE = "modifiers: %s: %s"
UNREAD = "its parameters cannot be read"
OTHER_RENDERER = "%s alone displaces with it, and the scene has another renderer"
MATERIAL_MAP = "it takes the map of the material's displacement"
NO_MAP = "it has no map"
VECTOR = "vector displacement"
SEVERAL = "the object has more than one displacement modifier"
NOTHING = "it moves nothing"
NOT_FOUND = "its image file was not found: %s"
NOT_LOADED = "its image file does not load: %s"
TOO_LARGE = "its image is too large to be read: %d x %d pixels"
NOT_MADE = "its texture is not made (%s: %s)"
NO_UVS = "the mesh has no UV map for its map channel %d"
NO_SCALE = "the node's scale is 0, or its move is too large"
NOT_ONE_IMAGE = "its map is not one image file, read as it is"
COORDINATES = "its map is placed in a way a texture cannot repeat (an angle, a mirror, a crop, one axis alone)"
ON_CURVE = "the object is a curve"
ON_LIGHT = "the object is a light"
NO_MESH = "the object has no mesh"

WATER_NOTE = "its water level is not cut away"
UNEVEN_NOTE = "the node is scaled unevenly: the move is right for the mean of its scales"
BOX_NOTE = "relative to the object's box, taken without the modifiers above it that Blender applies"
GAMMA_NOTE = "how it reads its map with the scene's gamma off was not measured"
COLOR_NOTE = "its image is not an opaque grey one: its values are used as stored"
LOWERED = ("displacement: %d of the %d objects subdivided for it get fewer levels, to keep them within %d face corners "
           "together in the viewport and %d at render")
CONTROLLER_NOTE = "parameter %d is animated: %s"

EVEN = 1e-4  # how much the scales of a node may differ, relative, and be one
MAX_MOVE = 1e30  # beyond it a single-precision number of Blender's may overflow
DECODE = 2.2  # what V-Ray and Corona decode an 8-bit image by, a pure power
CROP_LIMIT = 10.0  # an image texture's crop_min_* and crop_max_* run from -10 to 10
REPEAT_LIMIT = 512  # its repeat_x and repeat_y, whole numbers from 1

# Face corners a displaced object may reach by its subdivision, and all of them together
OBJECT_VIEWPORT, OBJECT_RENDER = 262144, 4194304
SCENE_VIEWPORT, SCENE_RENDER = rules.MAX_VIEWPORT_CORNERS, 1 << 24
MAX_LEVELS = 11  # what a Subdivision Surface takes


class Facts(collections.namedtuple("Facts", "index name class_name show_viewport role reason base span limits texmap "
                                            "channel relative world edge notes diagonal", defaults=(None,))):
    """What the file says of one displacement modifier that counts. index its object index, name the user's; role OWN,
    MATERIAL or MAPLESS (None when it is another renderer's or cannot be read); reason why it is not built whatever its
    map is, else None. The move is base + span x m, m in limits (low, high; None: not clamped), in file units (times the
    diagonal of the object's box x RELATIVE when relative); texmap its map's object index; channel the mapping channel
    it reads instead of the map's (None: the map's); world whether the move is a length in the world (V-Ray's), not one
    over the node's mean scale (Corona's); edge the length in file units it subdivides to, None when it does
    not say one in the world; notes: what is left out though it is built; diagonal: of the object's box (box_diagonal),
    when relative and known."""
    __slots__ = ()


class Move(collections.namedtuple("Move", "strength mid_level limits notes")):
    """What a Displace modifier gets: strength in the object's own units; mid_level; limits, the range its texture's
    value is cut to, or None. Without a span: mid_level 0 and no texture (Facts.span is 0)."""
    __slots__ = ()


class Displace(collections.namedtuple("Displace", "image channel uv_layer scale offset extension gamma limits "
                                                  "density")):
    """What a DISPLACE description has beside its settings: image the texmaps.Image (None: a uniform move, nothing else
    set), read through mapping channel channel, the UV map uv_layer, as Placed says, its value cut to limits after the
    decode; density a Density or None."""
    __slots__ = ()


# V-Ray moves each side of a box by the whole length, a Displace a vertex along the mean normal: over a subdivision the
# sides' insides rise whole. Corona moves the corners as a Displace does: no subdivision
UNIFORM = Displace(None, None, "", None, None, None, 1.0, None, None)


class Density(collections.namedtuple("Density", "levels render_levels")):
    """The simple subdivision right below a Displace: never a SUBSURF description, which is a 3ds Max smoother's."""
    __slots__ = ()


class Placed(collections.namedtuple("Placed", "image channel scale offset extension gamma")):
    """The image of a map as a texture reads it: image the texmaps.Image, channel its mapping channel, read at scale x
    uv + offset per axis, extension REPEAT or CLIP (0 outside), gamma the power that decodes its stored values (1: as
    stored)."""
    __slots__ = ()


def is_displacement(modifier):
    return (modifier.superclass, modifier.class_id) in CLASSES


def counts(modifier):
    """Whether the renderer of a displacement modifier displaces by it: V-Ray whenever it is switched on, Corona only
    when it is on in renders too. In the viewport or not is the Displace modifier's own switch."""
    if (modifier.superclass, modifier.class_id) == VRAY:
        return modifier.enabled
    return modifier.renders


def of_stack(scene, modifiers, renderer):
    """(Facts, ...) of the displacement modifiers among modifiers that count, bottom first; renderer the ClassID of the
    scene's. Two that displace on one object were not measured: neither is built (SEVERAL)."""
    found = [read(scene, m, renderer) for m in modifiers if is_displacement(m) and counts(m)]
    if sum(f.role is not None for f in found) > 1:
        found = [f._replace(reason=SEVERAL) if f.reason is None else f for f in found]
    return tuple(found)


def read(scene, modifier, renderer):
    """The Facts of a displacement modifier."""
    kind = (modifier.superclass, modifier.class_id)
    entry = scene.entry(modifier.index)
    class_name = entry.name if entry is not None else ""
    f = Facts(modifier.index, modifier.name or class_name, class_name, modifier.enabled_in_views, None, None, 0.0, 0.0,
              None, None, None, False, kind == VRAY, None, ())
    if renderer != CLASSES[kind]:
        return f._replace(reason=OTHER_RENDERER % ("V-Ray" if kind == VRAY else "Corona"))
    block = modifier.blocks.get(SLOT_BLOCK)
    if block is None:
        return f._replace(reason=UNREAD)
    notes = []

    def heard(pid, _controller, _read, issues):
        notes.extend(CONTROLLER_NOTE % (pid, x) for x in issues)

    def number(pid, default):
        v = params.frame_zero(scene, block, pid, block.get(pid), heard)
        if v is not None and not params.finite(v):
            notes.append("parameter %d is not a number: %g used" % (pid, default))
        return float(v) if params.finite(v) else float(default)

    f = (_vray if kind == VRAY else _corona)(f, block, number)
    if f.reason is None and f.span == 0.0 and f.base == 0.0:
        f = f._replace(reason=NOTHING)
    return f._replace(notes=tuple(notes) + f.notes)


def _map(block, pid):
    v = block.get(pid)
    return v.index if isinstance(v, pblock.Reference) else None


def _vray(f, block, number):
    texmap, flat = _map(block, V_TEXMAP), number(V_TYPE, TYPE_2D) == TYPE_2D
    role = MATERIAL if number(V_OBJECT_MTL, 0) else OWN if texmap is not None else MAPLESS
    return f._replace(
        role=role, reason=_reason(role, number(V_VECTOR, 0)), base=number(V_SHIFT, 0), span=number(V_AMOUNT, 1),
        limits=None if flat else (number(V_MIN, 0), number(V_MAX, 1)), texmap=texmap,
        channel=int(number(V_CHANNEL, 1)) if flat else None, relative=bool(number(V_RELATIVE, 0)),
        notes=(WATER_NOTE,) if number(V_WATER, 0) else ())


def _corona(f, block, number):
    texmap = _map(block, C_TEXMAP)
    role = MATERIAL if number(C_SOURCE, 1) == SOURCE_MATERIAL else OWN if texmap is not None else MAPLESS
    low, size = number(C_MIN, 0), number(C_WORLD_SIZE, 0)
    in_world = number(C_OVERRIDE, 0) and number(C_SIZE_TYPE, 0) == SIZE_WORLD and size > 0
    return f._replace(role=role, reason=_reason(role), base=low, span=number(C_MAX, 1) - low, texmap=texmap,
                      edge=size if in_world else None, notes=(WATER_NOTE,) if number(C_WATER, 0) else ())


def _reason(role, vector=False):
    return {MATERIAL: MATERIAL_MAP, MAPLESS: NO_MAP}.get(role, VECTOR if vector else None)


def scales(world):
    """The lengths of the three axes of a node's world matrix (Blender's: columns)."""
    return tuple(math.hypot(*(world[r][c] for r in range(3))) for c in range(3))


def move(facts, scale, diagonal=None, meters=1.0):
    """The Move of Facts without a reason on a node whose axes are scaled by scale (scales), or a reason; diagonal, of
    its box in file units (box_diagonal), when facts.relative."""
    mean = sum(scale) / 3.0
    k = meters * (diagonal * RELATIVE if facts.relative else 1.0)
    if not (mean > 0.0 and math.isfinite(k / mean)):
        return NO_SCALE
    k /= mean
    base, span = facts.base * k, facts.span * k
    if not max(abs(base), abs(span), abs(facts.base / facts.span) if facts.span else 0.0) < MAX_MOVE:
        return NO_SCALE
    if base == 0.0 and span == 0.0:  # a relative one on a box of no size
        return NOTHING
    uneven = facts.world and max(scale) - min(scale) > EVEN * max(scale)
    notes = facts.notes + ((UNEVEN_NOTE,) if uneven else ())
    if facts.span == 0.0:
        return Move(base, 0.0, None, notes)
    return Move(span, -facts.base / facts.span, facts.limits, notes)


def placed(facts, graph):
    """The Placed of facts' map, graph the texmaps.TextureGraphIR its map converts to as a data input (None: to
    nothing), or a reason."""
    image = graph.root if graph is not None else None
    if not isinstance(image, texmaps.Image) or graph.approximated or image.output is not None or image.alpha:
        return NOT_ONE_IMAGE
    m = image.mapping
    if (m.environment or m.real_world or m.source != texmaps.EXPLICIT or m.axis != 0 or any(m.angle) or any(m.mirror)
            or m.tile[0] != m.tile[1] or image.crop is not None):
        return COORDINATES
    extension = 'REPEAT' if m.tile[0] else 'CLIP'
    # texmaps.placed_uv without an angle: 0.5 + tiling x (uv - 0.5 - offset)
    offset = tuple(0.5 - t * (0.5 + o) for t, o in zip(m.tiling, m.offset))
    try:
        for t, o in zip(m.tiling, offset):
            axis(t, o, m.tile[0])
    except ValueError:
        return COORDINATES
    gamma = 1.0 if image.colorspace == texmaps.NON_COLOR else image.gamma or DECODE
    return Placed(image, facts.channel if facts.channel is not None else m.channel, tuple(m.tiling), offset, extension,
                  gamma)


def axis(scale, offset, tiles):
    """(repeat, crop_min, crop_max) of an image texture that reads an axis at scale x u + offset; ValueError when a
    texture cannot."""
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


def box_diagonal(positions, meters, offset, world):
    """The diagonal, in file units, of the box of a mesh in its object's own axes under the node's scale: positions in
    meters with the object offset baked (convert.scene MeshDescription), offset that matrix (None: the identity), world
    the object's matrix in the world, offset included (reader matrices: rows). 0 for a mesh without a vertex."""
    import numpy
    p = numpy.asarray(positions, dtype=numpy.float64) / meters
    if not len(p):
        return 0.0
    rows = numpy.asarray(world, dtype=numpy.float64)[:3, :3]
    if offset is not None:
        o = numpy.asarray(offset, dtype=numpy.float64)
        try:
            p = (p - o[3, :3]) @ numpy.linalg.inv(o[:3, :3])
        except numpy.linalg.LinAlgError:  # an object scaled flat has no axes to go back to
            pass
    return float(numpy.sqrt(((numpy.ptp(p, axis=0) * numpy.sqrt((rows ** 2).sum(axis=1))) ** 2).sum()))


def mean_edge(md, world, meters):
    """The mean length, in file units, of the edges of MeshDescription md's faces, each face's own, on a node of world
    matrix world (Blender's: columns)."""
    import numpy
    if not len(md.loop_vertices):
        return 0.0
    p = numpy.asarray(md.positions, dtype=numpy.float64) @ numpy.asarray(world, dtype=numpy.float64)[:3, :3].T
    after = numpy.arange(1, len(md.loop_vertices) + 1)
    after[md.loop_starts + md.loop_totals - 1] = md.loop_starts
    d = p[md.loop_vertices[after]] - p[md.loop_vertices]
    return float(numpy.sqrt((d ** 2).sum(axis=1)).mean()) / meters


def size(mds, world=None, meters=1.0):
    """(face corners, mean edge as mean_edge's, 0.0 without world) of MeshDescriptions mds together."""
    corners = [len(md.loop_vertices) for md in mds]
    total = sum(corners)
    if world is None or not total:
        return total, 0.0
    return total, sum(n * mean_edge(md, world, meters) for n, md in zip(corners, mds)) / total


def above(converted, corners, edge, key):
    """(face corners, mean edge) of a mesh of corners and edge above its converted modifiers (ModifierDescriptions), key
    'levels' (the viewport) or 'render_levels'; counted as modifiers.budget does."""
    for m in converted:
        if m.kind == rules.SUBSURF:
            n = dict(m.settings)[key]
            corners, edge = corners * 4 ** n, edge / 2.0 ** n
        else:
            corners *= {rules.SOLIDIFY: 3, rules.MIRROR: 2}.get(m.kind, 1)
    return corners, edge


def levels(corners, limit, edge=0.0, stop=None):
    """How often a mesh of corners face corners is subdivided to be displaced: a level makes four of each corner, and at
    most limit are left. stop: a length at which it ends, edge the mesh's mean one, halved by a level."""
    n = 0
    while n < MAX_LEVELS and corners * 4 ** (n + 1) <= limit and not (stop is not None and edge / 2.0 ** n <= stop):
        n += 1
    return n


def spread(items, limit):
    """(levels per item, how many were lowered) of items [(face corners, levels)], one per displaced object of a scene:
    the largest lowered first, one level at a time, until all together have at most limit face corners or no level."""
    found = [n for _corners, n in items]
    total = sum(corners * 4 ** n for corners, n in items)
    heap = [(-corners * 4 ** n, i) for i, (corners, n) in enumerate(items) if n]
    heapq.heapify(heap)
    while total > limit and heap:
        size, i = heapq.heappop(heap)
        found[i] -= 1
        total += size - size // 4
        if found[i]:
            heapq.heappush(heap, (size // 4, i))
    return found, sum(a != b for a, (_corners, b) in zip(found, items))


def wire(scene, desc, assets=None, files=None, renderer=None, uvs=True):
    """Turn the displacement modifiers that desc, scene's SceneDescription, holds Facts of (NodeDescription
    .displacements) into DISPLACE descriptions at the end of node.converted, a reason in desc.issues for each other one.
    assets, files, renderer: as a texmaps.TexmapConverter gets them (files a share of the import's TextureIndex: its
    names not found go to desc.textures_missing); uvs False: the import leaves the UV maps out."""
    from ..reader import materials as reader_materials
    from . import colors
    from .materials import MapRef
    from .scene import meshes_of
    wanted = [(node, f) for node in desc.nodes for f in node.displacements if f.reason is None]
    if not wanted:
        return
    graph, swatches = reader_materials.MaterialGraph(scene), colors.of_scene(scene)
    tex = texmaps.TexmapConverter(graph, assets, textures=files, swatches=swatches, renderer=renderer,
                                  meters=desc.meters)
    made, issues = [], []
    for node, f in wanted:
        found = move(f, scales(node.world), f.diagonal, desc.meters)
        d = notes = None
        if isinstance(found, Move):
            notes = found.notes + ((BOX_NOTE,) if f.relative and (node.converted or node.index in desc.booleans)
                                   else ())
            if f.span != 0.0:
                ir = tex.convert(MapRef(f.texmap), texmaps.DATA)
                d = _displace(f, found, ir, meshes_of(desc, node), uvs)
                notes += (() if swatches.linear else (GAMMA_NOTE,)) + (ir.issues if ir is not None else ())
            elif f.world:
                d = UNIFORM
        if isinstance(found, str) or isinstance(d, str):
            issues.append((node.index, NOT_APPLIED % (f.class_name, found if isinstance(found, str) else d)))
            continue
        made.append((node, f, found, d))
        issues.extend((node.index, NOTE % (f.class_name, x)) for x in notes)
    made, line = _dense(desc, made)
    desc.issues.extend(issues + line)  # nothing of desc is changed before this: an error above leaves it as it was
    for node, f, found, d in made:
        for md in meshes_of(desc, node):  # a converted displacement reshapes the mesh: do not flatten it (maxdrop-0nh.43)
            md.flatten_hard = False
        settings = (("direction", "NORMAL"), ("strength", found.strength), ("mid_level", found.mid_level))
        node.converted += (rules.ModifierDescription(f.index, rules.DISPLACE, f.name, f.class_name, f.show_viewport,
                                                     settings, None, None, None, d),)
        left = list(node.modifiers)
        left.remove(f.class_name)
        node.modifiers = tuple(left)
    if files is not None:
        desc.textures_missing = files.report.missing


def _displace(facts, found, graph, mds, uvs):
    """The Displace, without its density, of Facts whose Move is found and whose map converts to graph, on the faces of
    MeshDescriptions mds; or a reason."""
    from .scene import UV_FIRST, UV_NAME
    p = placed(facts, graph)
    if isinstance(p, str):
        return p
    if p.image.found is None:
        return NOT_FOUND % p.image.name
    layer = UV_FIRST if p.channel == 1 else UV_NAME % p.channel
    if not uvs or any(layer not in (name for name, _uv in md.uv_layers) for md in mds):
        return NO_UVS % p.channel
    return Displace(p.image, p.channel, layer, p.scale, p.offset, p.extension, p.gamma, found.limits, None)


def _dense(desc, made):
    """(made with the Density of each Displace that has one, the issue of a scene that got fewer levels than its objects
    alone)."""
    from .scene import meshes_of
    rows, both = [i for i, (_node, _f, _move, d) in enumerate(made) if d is not None], []
    sizes = {i: size(meshes_of(desc, node), node.world if f.edge is not None else None, desc.meters)
             for i in rows for node, f in [made[i][:2]]}
    for key, alone, together in (("levels", OBJECT_VIEWPORT, SCENE_VIEWPORT),
                                 ("render_levels", OBJECT_RENDER, SCENE_RENDER)):
        items = []
        for i in rows:
            node, f = made[i][:2]
            corners, edge = above(node.converted, *sizes[i], key)
            items.append((corners, levels(corners, alone, edge, f.edge)))
        both.append((items, spread(items, together)[0]))
    (alone_v, view), (alone_r, render) = both
    lowered = sum(v < a[1] or r < b[1] for v, r, a, b in zip(view, render, alone_v, alone_r))
    for i, n, m in zip(rows, view, render):
        node, f, found, d = made[i]
        made[i] = node, f, found, d._replace(density=Density(n, m) if n or m else None)
    return made, [(None, LOWERED % (lowered, len(rows), SCENE_VIEWPORT, SCENE_RENDER))] if lowered else []
