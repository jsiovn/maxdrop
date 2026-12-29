# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A material's displacement slot as heights for Blender's Displacement node, one pair for all its objects.

    slot(conv, m, ir, ref, vray=..., corona=...)    # called by a material's rule: ir.displacement, or a line or count
    settle(conv, m, ir)                             # once the map is a graph: a constant map, a file not found
    join(scene, desc, slots, displacing)            # once the objects are known: the heights of a relative one, its
                                                    # space, what the build needs of its users

The rules are measured (docs/FORMAT.md, "Displacement, measured"). With m the map's decoded value a point moves along
its normal by

    V-Ray:  the renderer's amount x the slot's multiplier x clamp(m, 0, 1), times the diagonal of the object's box / 10
            while the renderer is relative to the bounding box
    Corona: minimum + (maximum - minimum) x m, not clamped, in scene units; 3ds Max's Physical Material: amount x m

which is low + (high - low) x m in both. Each class is read for the renderers it was measured with; another pairing is
counted (ConvertStats.undisplaced), not guessed.

A Blender material has one Displacement output, V-Ray's relative move is another one per object. join() takes the first
that fits: in object space where every object is scaled evenly and its move over its scale is the same (instances of any
scale: exact); in world space where the moves are the same; else in world space the median, with a line. No bpy; numpy
is imported where a mesh is measured.
"""
import collections
import dataclasses
import math
import statistics

from ...reader import classids, controllers
from ...reader.errors import MaxFileError
from .. import displace, modifiers as rules, texmaps as _texmaps
from .ir import Displacement, OBJECT, Users, WORLD
from .values import mean

# The renderer's own color map: the one class of a map of one color whose move was measured with it
COLORS = {classids.VRAY_RENDERER: classids.VRAY_COLOR, classids.CORONA_RENDERER: classids.CORONA_COLOR}
SLOT = "displacement"  # the key of the map's graph in MaterialIR.textures
MAX_HEIGHT = 1e30  # beyond it a single-precision number of Blender's may overflow

# Why the slot of a material does not count, a key of ConvertStats.undisplaced
OTHER_RENDERER = "how the scene's renderer reads it was not measured"
SWITCHED_OFF = "V-Ray's global displacement switch is off"
NOT_OVERRIDDEN = "V-Ray's Override Max's settings is off, another result that was not decoded"

ISSUE = "%s %r: displacement: %s"
NO_HEIGHT = "its height is not a number Blender can hold: not converted"
NO_MAP = "its map converts to nothing: not converted"
NOT_FOUND = "its image file was not found (%s): not converted"
CONSTANT = "its map is one color: the whole surface moves by the same length"
BLACK = "its map is a black CoronaColor, which moves nothing in Corona: not converted"
OTHER_COLOR = ("its map (%s) comes to one color, whose move was measured for the renderer's own color map only: not "
               "converted")
NOTHING = "its map is one color that moves nothing: not converted"
WATER = "its water level is not cut away"
SHADER = "its map was not measured on the shader %s: not converted"
DIGITS = "%.6g"  # of a scale an object is measured at
AGREE = 0.01  # how much the moves of objects may differ, relative, and be one
RANGE = ("relative to the bounding box, its %d objects move by %.4g to %.4g units: a material has one height, all move "
         "by %.4g")
UNEVEN = ("%d of its %d objects are scaled unevenly, where Corona's move depends on the direction: drawn as on an even "
          "one")
# A displacement modifier on an object whose material displaces too: 3ds Max uses one of the two, Blender the material's
# and the modifier when it is built
ON_NODE = "displacement: %s on an object whose material displaces: %s"
BOTH = "3ds Max lets the modifier silence the material's, in Blender both act"
REFUSED = "3ds Max displaces by the modifier alone, which is not applied; the material's is imported"
MAPLESS = "a modifier without a map silences the material's in 3ds Max, not in Blender"
NUMBERS = ("3ds Max takes the material's map with the modifier's heights (%.4g to %.4g units), the material's own are "
           "imported (%.4g to %.4g)")
UNMEASURED = ("3ds Max takes the material's map with the modifier's heights, which were not measured for %s; the "
              "material's own are imported")
FLAT, LIMITED = "the 2D type", "a texmap range other than 0 to 1"
LAYER = "%s: %s's displacement not converted: the base material's alone counts"


def note(conv, m, ir, text):
    conv.issue(m.index, ISSUE % (conv._class_name(m), m.name, text), ir)


def slot(conv, m, ir, ref, vray=None, corona=None, water=False):
    """Fill ir.displacement from material m's displacement slot: ref the MapRef of its map, amount 1 (None: empty or
    switched off); vray, corona: the slot's (low, high) as that renderer reads it, a length in scene units (V-Ray's
    without the renderer's amount), None where it was not measured; water: its water level is on."""
    if ref is None:
        return
    d = conv.displacing
    now = {classids.VRAY_RENDERER: vray, classids.CORONA_RENDERER: corona}.get(d.renderer)
    why = OTHER_RENDERER if now is None else None
    if why is None and d.renderer == classids.VRAY_RENDERER:
        why = SWITCHED_OFF if not d.on else NOT_OVERRIDDEN if not d.override else None
        for x in conv.unheard_notes():
            note(conv, m, ir, x)
        now = tuple(d.amount * x for x in now)
    if why is not None:
        conv.stats.undisplaced[why][ir.source] += 1
        return
    relative = d.renderer == classids.VRAY_RENDERER and d.relative
    low, high = (x * (1.0 if relative else conv.meters) for x in now)
    if not (math.isfinite(low) and math.isfinite(high) and max(abs(low), abs(high)) < MAX_HEIGHT):
        note(conv, m, ir, NO_HEIGHT)
        return
    if low == 0.0 and high == 0.0:
        return
    ir.displacement = Displacement(ref, low, high, d.renderer == classids.VRAY_RENDERER, relative, water)


def settle(conv, m, ir):
    """What ir.displacement is, now that its map is ir.textures[SLOT] (or converted to nothing): no displacement when
    the map has none to give, a uniform one (low == high, no graph) for a constant map or equal heights. Without a
    TexmapConverter the map is not looked at."""
    if ir.displacement is not None and conv.texmaps is not None:
        _look(conv, m, ir)
    if ir.displacement is not None and ir.displacement.water:
        note(conv, m, ir, WATER)


def _look(conv, m, ir):
    d = ir.displacement
    graph = ir.textures.get(SLOT)
    root = graph.root if graph is not None else None
    constant = _value(root) if isinstance(root, _texmaps.Constant) else None
    renderer = conv.displacing.renderer
    own = conv.is_class(d.map.index, classids.SC_TEXMAP, COLORS[renderer])
    if constant == 0.0 and own and renderer == classids.CORONA_RENDERER:
        _drop(ir, None)
        note(conv, m, ir, BLACK)
    elif d.uniform:
        _drop(ir, dataclasses.replace(d, constant=constant))
    elif root is None:
        _drop(ir, None)
        note(conv, m, ir, NO_MAP)
    elif constant is not None and not own:
        _drop(ir, None)
        note(conv, m, ir, OTHER_COLOR % conv._class_name(conv.graph.get(d.map.index)))
    elif constant is not None:
        h = d.low + (d.high - d.low) * (min(1.0, max(0.0, constant)) if d.clamp else constant)
        moves = h != 0.0 and abs(h) < MAX_HEIGHT
        _drop(ir, dataclasses.replace(d, low=h, high=h, constant=constant) if moves else None)
        note(conv, m, ir, CONSTANT if moves else NOTHING if h == 0.0 else NO_HEIGHT)
    elif conv.texmaps.textures is not None:
        lost = sorted({x.name for x in _texmaps.images(root) if x.found is None})
        if lost:
            _drop(ir, None)
            note(conv, m, ir, NOT_FOUND % ", ".join(lost))


def _value(constant):
    v = constant.value
    return mean(v) if isinstance(v, tuple) else float(v)


def _drop(ir, displacement):
    ir.displacement = displacement
    ir.textures.pop(SLOT, None)


def join(scene, desc, slots, displacing, uvs=True):
    """Join each displacing material of slots (assign()'s Slots) with the objects that use it: its Displacement gets
    heights in meters, a space and its Users; a relative one without an object to measure is dropped. Returns (material
    issues [(object index, line)], node issues of desc, likewise), changing nothing before all of it is known. scene,
    desc: the reader's Scene and the SceneDescription made from it; displacing: what the converter was given; uvs False:
    the import leaves the UV maps out. A VRayPlane is no such object: its square has a size of MaxDrop's own and no UVs.
    The IRs in MaterialIR.layers are not joined: a layer's displacement does not count."""
    from ..scene import meshes_of, PLANE
    nodes = {n.index: n for n in desc.nodes}
    users, irs = collections.defaultdict(dict), {}
    for plan in list(slots.values()) + list(slots.curves.values()):
        for slot_irs in plan.slots:
            for u, ir in zip(plan.users, slot_irs):
                if ir is not None and ir.displacement is not None:
                    irs[id(ir)] = ir
                    if u in nodes and nodes[u].mesh in desc.meshes and nodes[u].mesh[0] != PLANE:
                        users[id(ir)][u] = nodes[u]
    if not irs:
        return [], []
    measure, found, issues = _Measure(scene, desc), {}, []
    for key, ir in irs.items():
        made, lines = _joined(ir.displacement, users[key].values(), measure, desc.meters, displacing)
        if made is not None and made.users is not None and SLOT in ir.textures:
            made = dataclasses.replace(made, users=dataclasses.replace(made.users, unmapped=_unmapped(
                ir.textures[SLOT].root, [md for n in users[key].values() for md in meshes_of(desc, n)] if uvs else [])))
        found[key] = made
        issues.extend((ir.index, ISSUE % (ir.source, ir.name, x)) for x in lines)
    on_nodes = _precedence(desc, irs, users, found, displacing, measure)
    for key, ir in irs.items():
        if found[key] is None:
            _drop(ir, None)
        ir.displacement = found[key]
    return issues, on_nodes


def drop(slots):
    """Take the displacement from every material of slots: what a join that failed leaves."""
    for plan in list(slots.values()) + list(slots.curves.values()):
        for ir in (ir for irs in plan.slots for ir in irs if ir is not None):
            _drop(ir, None)


class _Measure:
    """The sizes of the objects of a scene, each mesh at each scale (to DIGITS: turning an instance changes the last
    bits of its axes' lengths) once: a material may have thousands of instances."""

    def __init__(self, scene, desc):
        self.transforms, self.desc = controllers.Transforms(scene), desc
        self._diagonals, self._edges = {}, {}

    def diagonal(self, node):
        """The diagonal in meters of node's box in its object's own axes, under its scale; 0 when it has none."""
        try:
            world, offset = self.transforms.object_world(node.index), self.transforms.offset(node.index)
        except MaxFileError:
            return 0.0
        size = _rounded(math.hypot(*row[:3]) for row in world[:3])  # all that box_diagonal takes from the matrix
        key = node.mesh, size, tuple(map(tuple, offset))
        if key not in self._diagonals:
            self._diagonals[key] = displace.box_diagonal(self.desc.meshes[node.mesh].positions, self.desc.meters,
                                                         offset, _scaling(size)) * self.desc.meters
        return self._diagonals[key]

    def edge(self, node):
        """The mean edge in meters of node's mesh in the world, under the smoothers kept as its modifiers."""
        from ..scene import meshes_of
        size = displace.scales(node.world)
        world = _scaling(_rounded(size)) if _straight(node.world) else tuple(_rounded(r[:3]) for r in node.world[:3])
        key = node.mesh, world
        if key not in self._edges:
            self._edges[key] = displace.size(meshes_of(self.desc, node), world)[1]
        return displace.above(node.converted, 0, self._edges[key], "levels")[1]


def _rounded(values):
    return tuple(float(DIGITS % x) for x in values)


def _scaling(size):
    return tuple(tuple(s if r == c else 0.0 for c in range(3)) for r, s in enumerate(size))


def _straight(world):
    """Whether the axes of a node's world matrix (Blender's: columns) stay at right angles: no shear."""
    size = displace.scales(world)
    return all(abs(sum(world[r][a] * world[r][b] for r in range(3))) <= displace.EVEN * size[a] * size[b]
               for a, b in ((0, 1), (0, 2), (1, 2)))


def _even(world):
    size = displace.scales(world)
    return max(size) - min(size) <= displace.EVEN * max(size) and _straight(world)


def _agree(values):
    return max(values) - min(values) <= AGREE * max(values)


def _joined(d, nodes, measure, meters, displacing):
    """(the Displacement d on nodes, or None, its lines)."""
    height, moved, huge = max(abs(d.low), abs(d.high)), [], False
    for n in nodes:
        size = displace.scales(n.world)
        k = measure.diagonal(n) * displace.RELATIVE if d.relative else 1.0
        if k > 0.0 and all(math.isfinite(x) and x > 0.0 for x in size):
            if height * k < MAX_HEIGHT:
                moved.append((n, size, k))
            else:
                huge = True
    if not moved:
        return None if d.relative else d, [NO_HEIGHT] if huge else []
    factors, lines, space = [k for _n, _size, k in moved], [], WORLD
    if not d.relative:
        k = 1.0
        uneven = sum(not _even(n.world) for n, _size, _k in moved)
        if uneven and displacing.renderer == classids.CORONA_RENDERER:
            lines.append(UNEVEN % (uneven, len(moved)))
    else:
        own = [k / (sum(size) / 3.0) for _n, size, k in moved]
        if all(_even(n.world) for n, _size, _k in moved) and _agree(own):
            space, k = OBJECT, statistics.median(own)
        else:
            k = statistics.median(factors)
            if not _agree(factors):
                ends = min(factors), max(factors), k
                lines.append(RANGE % ((len(moved),) + tuple(height * x / meters for x in ends)))
    users = Users(len(moved), height * max(factors), max(measure.edge(n) for n, _size, _k in moved),
                  (min(min(size) for _n, size, _k in moved), max(max(size) for _n, size, _k in moved)))
    return dataclasses.replace(d, low=d.low * k, high=d.high * k, relative=False, space=space, users=users), lines


def _unmapped(root, meshes):
    """The map channels of a graph that one of meshes has no UV map for; no meshes: all of them."""
    from ..scene import UV_FIRST, UV_NAME
    named = [{name for name, _uv in md.uv_layers} for md in meshes] or [set()]
    return tuple(sorted(c for c in _texmaps.channels(root)
                        if any((UV_FIRST if c == 1 else UV_NAME % c) not in names for names in named)))


def _precedence(desc, irs, users, found, displacing, measure):
    """The issues of the nodes that have a displacement modifier that counts and a material that displaces."""
    of_node = collections.defaultdict(list)
    for key in irs:
        if found[key] is not None:
            for u in users[key]:
                of_node[u].append(irs[key].displacement)
    issues = []
    for node in desc.nodes:
        for f in node.displacements if node.index in of_node else ():
            if f.role == displace.OWN:
                built = any(m.kind == rules.DISPLACE and m.index == f.index for m in node.converted)
                text = BOTH if built else REFUSED
            elif f.role == displace.MAPLESS:
                text = MAPLESS
            elif f.role == displace.MATERIAL:
                k = measure.diagonal(node) * displace.RELATIVE
                lines = (_other_numbers(f, d, k, desc.meters, displacing) for d in of_node[node.index])
                text = next(filter(None, lines), None)
            else:  # another renderer's, or not readable: named already
                text = None
            if text is not None:
                issues.append((node.index, ON_NODE % (f.class_name, text)))
    return issues


def _other_numbers(f, d, k, meters, displacing):
    """The line where a modifier that takes the material's map (Facts f) moves this object by other heights than the
    slot does (Displacement d before the join), None where it moves it by the same; k: the object's diagonal in meters
    x RELATIVE. V-Ray gives the modifier the map times the slot's multiplier, Corona the map alone; V-Ray's was measured
    for the 3D type at its whole range only."""
    if displacing.renderer == classids.VRAY_RENDERER and f.limits != (0.0, 1.0):
        return UNMEASURED % (FLAT if f.limits is None else LIMITED)
    own = [h * (k if d.relative else 1.0) / meters for h in (d.low, d.high)]
    if displacing.renderer == classids.VRAY_RENDERER:
        slot_value = displacing.amount * (1.0 if d.relative else meters)
        got = [f.base + f.span * h / slot_value for h in (d.low, d.high)]
    else:
        got = [f.base + f.span * m for m in ((0.0, 1.0) if d.constant is None else (d.constant,) * 2)]
    if f.relative:
        got = [h * k / meters for h in got]
    top = max(map(abs, own + got))
    return NUMBERS % tuple(got + own) if any(abs(a - b) > AGREE * top for a, b in zip(got, own)) else None
