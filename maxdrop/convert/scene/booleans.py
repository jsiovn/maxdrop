# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The older Boolean compound object (reader.compounds) as the meshes of its operands and what Blender's Boolean
modifier does with them.

    booleans = Booleans(scene, stacks, meters, built, check, base_mesh)     # one per scene
    d = booleans.of(base, offset, node)             # a BooleanDescription, or the text of why there is none
    key, converted = booleans.on_node(desc, node, offset, told, convert)    # the same in desc, for build/

The file stores no result, so what is not measured cannot be checked against one: it is a reason, not a guess
(docs/FORMAT.md, "The older Boolean"). An operand is an object with its modifiers: its mesh is the one a node of it
would get when all of them are evaluated (convert.stackeval), at its place in the space of the outermost Boolean, that
one's object offset applied. An operand can be a Boolean itself, A as well as B; everything that can refuse the object
without a mesh is looked at before the first mesh is read. No bpy.
"""
import collections

from ...reader import classids, compounds, controllers, shapes
from .. import displace, modifiers as rules, stackeval, uvwmap
from .descriptions import BOOLEAN, BooleanDescription, ChunkError, MAX_BUILT_CORNERS, SceneDescription
from .rims import _shading
from .stack import _class_name, _converted, _described, _evaluated, _mapped_mesh, _Runs

MAX_DEPTH = 8  # Booleans inside each other, the outermost counted
MAX_OPERANDS = 4096  # operand objects of a scene, one per operation of each node: the 331 scenes of a census hold 772
UNION, INTERSECT, DIFFERENCE = "UNION", "INTERSECT", "DIFFERENCE"  # as Blender's modifier names them
# the stored operation -> (Blender's, whether B is the mesh the object carries and A the one that acts on it)
OPERATIONS = {compounds.UNION: (UNION, False), compounds.INTERSECTION: (INTERSECT, False),
              compounds.A_LESS_B: (DIFFERENCE, False), compounds.B_LESS_A: (DIFFERENCE, True)}

# Why an object has no description
NEWER = "the newer Boolean class is not read"
CUT = "its operation is a cut"
OPERATION_HELD = "a controller holds its operation"
OPERANDS_SHOWN = "it shows its operands, not its result"
NO_OPERAND = "no operand %s is picked"
DAMAGED = "it cannot be read: %s"
LOOP = "it is an operand of itself"
TOO_DEEP = "more than %d Booleans inside each other"
# the same of one operand, after OPERAND
OPERAND = "operand %s: "
NO_CONTROLLER = "it has no transform controller"
KEYS = "its transform controller has %d keys"
CONTROLLER = "its transform controller: %s"
MOVED = "it is moved off its place"
NO_BASE = "it has no base object"
CLASS = "its class is not read: %s"
MODIFIER = "%s above it is not evaluated"
NO_FACES = "its mesh has no faces"
SPENT = "the meshes before it, primitives, extrusions and operands, reach %d face corners, the budget for one scene"
MANY = "the Booleans before it have %d operand objects, the limit for one scene"

# What the report says on a node
NOT_BUILT = "boolean: not built: %s"
UVW_MAP = "uvw map: a UVW Map above a Boolean is not evaluated"
NOT_APPLIED = "modifiers: %s not applied: the file has no result of the Boolean below it"
ACT_ON_RESULT = "boolean: the modifiers above it act on Blender's result, whose faces are not 3ds Max's"


class _Refused(Exception):
    """An object that gets no description; the text is the reason."""


_Object = collections.namedtuple("_Object", "object")  # what _evaluated asks of a node
_Level = collections.namedtuple("_Level", "operation parts")  # a Boolean without its operands' own operands
_Part = collections.namedtuple("_Part", "base run place nested")  # an operand; run: its modifiers, bottom first
_Leaf = collections.namedtuple("_Leaf", "base run place label")  # an operand with a mesh; place: in the outermost space


def is_boolean(scene, base):
    """Whether base object base is a Boolean compound object, of the older or the newer class."""
    return any(scene.is_a(base, classids.SC_GEOMOBJECT, cid) for cid in (classids.BOOLEAN, classids.BOOLEAN_NEW))


class Booleans:
    """The Booleans of one scene. stacks: its reader.modifiers Modifiers; built: [face corners the primitives and
    extrusions made so far], which counts every further use of an operand's mesh too (a small file can name one mesh in
    2 ** MAX_DEPTH places); check: asked before each mesh; base_mesh: the walk's _base_mesh (the walk imports this
    module)."""

    def __init__(self, scene, stacks, meters, built, check, base_mesh):
        self.scene, self.stacks, self.meters = scene, stacks, meters
        self.built, self.check, self.base_mesh = built, check, base_mesh
        self.levels = {}  # Boolean object index -> its _Level, or the text of its refusal
        self.made = {}  # (Boolean object index, node offset, material, shading) -> BooleanDescription, or its refusal
        self.used = set()  # base objects an operand's mesh was made of
        self.operands = 0  # operand objects of the nodes so far (MAX_OPERANDS)

    def on_node(self, desc, node, offset, told, convert):
        """(mesh key, ModifierDescriptions) of reader Node node, whose base object is a Boolean, with the object offset
        offset: its description, or why there is none, in desc.booleans, its meshes in desc.meshes, its lines in
        desc.issues; (None, ()) without one. The modifiers above it that become Blender modifiers act on Blender's
        result; the others have no mesh to be evaluated on. told and convert as stack._converted's."""
        i, issues, heard = node.index, [], set(told)
        _stage, _ext, run, rest = _evaluated(self.scene, self.stacks, node, issues, i, False)
        above = [m for m in run + rest if not uvwmap.is_uvwmap(m)]
        converted, more = _converted(self.scene, above, self.meters, offset, heard, convert)
        d = desc.booleans[i] = MANY % MAX_OPERANDS if self.operands >= MAX_OPERANDS else self.of(
            self.scene.object_stack(node.object).base, offset, node, _shading(converted))
        if isinstance(d, str):
            desc.issues.append((i, NOT_BUILT % d))
            return None, ()
        self.operands += d.operations()
        told |= heard
        if len(above) < len(run + rest):
            issues.append((i, UVW_MAP))
        issues.extend((i, NOT_APPLIED % (_class_name(self.scene, m.index) or "a modifier")) for m in above
                      if stackeval.entry(m) is not None and not displace.is_displacement(m))
        meshes = d.meshes()
        if not meshes[0].users:
            issues.extend((i, "boolean: " + x) for x in d.lines)
        for md in meshes:
            desc.meshes[md.key] = md
            md.users.append(i)
        converted, lowered = rules.budget(converted, displace.size(meshes)[0])
        desc.issues.extend(issues + [(i, x) for x in more + lowered])
        if converted:
            desc.issues.append((i, ACT_ON_RESULT))
        return meshes[0].key, converted

    def of(self, base, offset, node, shading=None):
        """The BooleanDescription of Boolean object base with the object offset offset (None: the identity) on reader
        Node node, or why it has none; shading: _described's, a smoother's above it. One for every node of the same
        object, offset, material and shading: Blender's modifier takes no material that a slot links to an object."""
        key = (base, offset, node.material, shading)
        if key not in self.made:
            try:
                self.made[key] = self._describe(key, node)
            except _Refused as exc:
                self.made[key] = str(exc)
        return self.made[key]

    def _describe(self, key, node):
        base, offset, _material, shading = key
        tree = self._tree(base, controllers.IDENTITY if offset is None else offset, "", ())
        meshes = _Meshes(self, node, shading)
        d = self._filled(tree, meshes)._replace(lines=tuple(meshes.lines))
        for n, md in enumerate(d.meshes()):
            md.key, md.users = (BOOLEAN,) + key + (n,), []
        return d

    def _tree(self, base, place, label, above):
        """The BooleanDescription of Boolean object base with a _Leaf where a mesh goes; place: of its space in the
        outermost one's; label: what its reasons start with; above: the Booleans it is an operand of."""
        if base in above:
            raise _Refused(label + LOOP)
        if len(above) == MAX_DEPTH:
            raise _Refused(label + TOO_DEEP % MAX_DEPTH)
        level = self._level(base)
        if isinstance(level, str):
            raise _Refused(label + level)
        parts = []
        for letter, part in zip("AB", level.parts):
            at, where = label + OPERAND % letter, controllers.multiply(part.place, place)
            parts.append(self._tree(part.base, where, at, above + (base,)) if part.nested
                         else _Leaf(part.base, part.run, where, at))
        operation, swapped = OPERATIONS[level.operation]
        carried, acting = reversed(parts) if swapped else parts
        return BooleanDescription(operation, carried, acting)

    def _level(self, base):
        """The _Level of Boolean object base, or why the object is refused whatever its operands' own operands are."""
        if base not in self.levels:
            try:
                self.levels[base] = self._read(base)
            except _Refused as exc:
                self.levels[base] = str(exc)
            except ChunkError as exc:
                self.levels[base] = DAMAGED % exc
        return self.levels[base]

    def _read(self, base):
        if self.scene.is_a(base, classids.SC_GEOMOBJECT, classids.BOOLEAN_NEW):
            raise _Refused(NEWER)
        found = compounds.read_boolean(self.scene, base)
        if found.operation is None:
            raise _Refused(OPERATION_HELD)
        if found.operation == compounds.CUT:
            raise _Refused(CUT)
        if not found.shown:
            raise _Refused(OPERANDS_SHOWN)
        for letter, operand in zip("AB", found.operands):
            if operand.object is None:
                raise _Refused(NO_OPERAND % letter)
        parts = []
        for letter, operand in zip("AB", found.operands):
            try:
                place = self._place(operand)
                if letter == "A" and place != controllers.IDENTITY:
                    raise _Refused(MOVED)
                parts.append(self._part(operand.object, place))
            except _Refused as exc:
                raise _Refused(OPERAND % letter + str(exc)) from None
        return _Level(found.operation, tuple(parts))

    def _place(self, operand):
        """The matrix from reader.compounds Operand operand's object into the space of its Boolean."""
        if operand.controller is None:
            raise _Refused(NO_CONTROLLER)
        keys = compounds.most_keys(self.scene, operand.controller)
        if keys > 1:
            raise _Refused(KEYS % keys)
        tm, issues = controllers.matrix(self.scene, operand.controller)
        if issues:
            raise _Refused(CONTROLLER % issues[0].reason)
        return controllers.multiply(operand.matrix, tm)

    def _part(self, i, place):
        """The _Part of the operand at object reference i: its modifiers that render, all with an evaluator."""
        issues = []
        base = self.scene.object_stack(i).base
        if base is None:
            raise _Refused(NO_BASE)
        if shapes.is_shape(self.scene, base):  # also under an Extrude: no fixture has one as an operand
            raise _Refused(CLASS % _class_name(self.scene, base))
        nested = is_boolean(self.scene, base)
        _stage, _ext, run, rest = _evaluated(self.scene, self.stacks, _Object(i), issues, None, False)
        if issues:
            raise _Refused(issues[0][1])
        # the run passes a displacement modifier: a node's becomes a modifier or a line, an operand's would be lost
        left = tuple(m for m in run if nested or displace.is_displacement(m)) + rest
        if left:
            raise _Refused(MODIFIER % (_class_name(self.scene, left[0].index) or "a modifier"))
        return _Part(base, run, place, nested)

    def _filled(self, tree, meshes):
        """tree with the meshes of its _Leafs."""
        return tree._replace(**{side: meshes.of(part) if isinstance(part, _Leaf) else self._filled(part, meshes)
                                for side, part in (("carried", tree.carried), ("acting", tree.acting))})


class _Meshes:
    """The operands' meshes of one outermost Boolean, made by the functions that make a node's on a SceneDescription of
    their own; lines: what those said, each after its operand's label."""

    def __init__(self, booleans, node, shading):
        self.booleans, self.node, self.name, self.shading = booleans, node.index, node.name, shading
        self.into, self.runs, self.mapped = SceneDescription(booleans.meters), _Runs(), {}
        self.carriers = {}  # base object index -> its convert.stackeval Carrier
        self.lines = []

    def of(self, leaf):
        """The MeshDescription of _Leaf leaf."""
        if self.booleans.check is not None:
            self.booleans.check()
        said = len(self.into.issues)
        md = self._made(leaf)
        new = [text for _node, text in self.into.issues[said:]]
        if md is None:
            raise _Refused(leaf.label + (new[-1] if new else CLASS % (
                _class_name(self.booleans.scene, leaf.base) or "it has no name")))
        if not len(md.loop_starts):
            raise _Refused(leaf.label + NO_FACES)
        self.lines.extend(leaf.label + text for text in new)
        return md

    def _made(self, leaf):
        """The MeshDescription, or None: the last issue says why, no new one that no mesh of the class is read."""
        b, base = self.booleans, leaf.base
        again, spent = base in b.used, b.built[0]
        if again and spent >= MAX_BUILT_CORNERS:
            raise _Refused(leaf.label + SPENT % MAX_BUILT_CORNERS)
        if base not in self.carriers:
            self.carriers[base] = b.base_mesh(b.scene, self.into, base, self.node, b.built, b.check)
        carrier = self.carriers[base]
        if carrier is None:
            return None
        b.used.add(base)
        if again and b.built[0] == spent:  # base_mesh counts a primitive it builds again
            b.built[0] += len(carrier.data.loop_vertices)
        place = None if leaf.place == controllers.IDENTITY else leaf.place
        ran = _mapped_mesh(b.scene, self.into, self.runs, self.mapped, (base, place), carrier, leaf.run, self.node,
                           place, b.meters)
        if ran is None or ran.stop is not None:
            return None
        return self.into.meshes[_described(self.into, ran, self.node, self.name, place, b.meters, self.shading,
                                           b.check)]
