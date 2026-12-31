# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A node's modifier stack: the evaluation run (UVW Map and the classes of convert.stackeval), extrusions, and the
layers."""
import collections

from ...reader import controllers
from .. import displace, extrude, modifiers as rules, stackeval, uvwmap
from .descriptions import _SPENT, ChunkError, LayerDescription, MAX_BUILT_CORNERS, MeshError
from .meshes import _merged_edges, _positions, mesh_description
from .nodes import _count_knots, _knots_spent, _read_shape, _shape
from .rims import _large, _rim_edges, _unit, lowered
from .smoothed import _polygons_part, _smoothed


def _evaluated(scene, stacks, node, issues, i, shape):
    """(stage, Extrude, run, rest) of node i's modifiers that render (reader.modifiers Modifiers, bottom first): the
    run is the bottom run of UVW Maps and modifiers with an evaluator (convert.stackeval), in stack order, rest the
    modifiers above it (the first that is neither ends the run). On a shape, stage is the bottom run of modifiers
    with a shape evaluator (stackeval.shape_entry: Edit Spline; () elsewhere) and the run starts above the Extrude
    right above it (None without one: no run, no rest; an Extrude above another modifier is an issue, else a UVW Map
    above the stage is one)."""
    try:
        st = stacks.object_stack(node.object)
    except ChunkError as exc:
        issues.append((i, "modifiers: the modifier stack cannot be read: %s" % exc))
        return (), None, (), ()
    active = [m for m in st.modifiers if m.renders]  # bottom first
    stage, ext, start = (), None, 0
    if shape:
        n = 0
        while n < len(active) and stackeval.shape_entry(active[n]) is not None:
            n += 1
        stage = tuple(active[:n])
        if not (n < len(active) and extrude.is_extrude(active[n])):
            if any(extrude.is_extrude(m) for m in active[n:]):
                _not_extruded(scene, issues, i, active[n])
            elif any(uvwmap.is_uvwmap(m) for m in active[n:]):  # 3ds Max makes a closed shape a filled mesh
                issues.append((i, "uvw map: a UVW Map above a shape is not evaluated: the shape is a curve"))
            return stage, None, (), ()
        ext, start = active[n], n + 1
    run = []
    for m in active[start:]:
        if not (uvwmap.is_uvwmap(m) or stackeval.entry(m) is not None):
            break
        run.append(m)
    return stage, ext, tuple(run), tuple(active[start + len(run):])


def _not_extruded(scene, issues, node, below):
    """The issue of an Extrude that stays out: the modifier below (reader Modifier) is not evaluated."""
    issues.append((node, "extrude: an Extrude above %s is not evaluated: the shape is a curve" %
                   (_class_name(scene, below.index) or "another modifier")))


class _Shaped(collections.namedtuple("_Shaped", "shape done stop key")):
    """A shape stage evaluated on one base: shape, the reader Shape it gives (None: the base shape is refused);
    done, the modifiers applied (bottom first); stop, the index in the stage of the modifier that refused (None:
    none did); key, the stackeval.key_part of each one applied: what the curve and extrusion keys add."""
    __slots__ = ()


def _shaped(scene, desc, shape_of, runs, base, stage, node):
    """The _Shaped of base's shape (_shape) under stage (_evaluated: the shape evaluators, bottom first), evaluated on
    first use (runs caches it per base and stage key) in order; a refusal ends it, one issue "modifiers: <Class> not
    applied: <reason>" named once per stage key; each evaluator's notes once per modifier."""
    sh = _shape(scene, desc, shape_of, base, node)
    if sh is None:
        return _Shaped(None, (), None, ())
    made = runs.shaped.setdefault(base, {})
    full = tuple(stackeval.key_part(m) for m in stage)
    found = made.get(full)
    if found is None:
        done, key, stop = [], [], None
        for k, m in enumerate(stage):
            cls = _class_name(scene, m.index) or "a modifier"
            try:
                spent = _knots_spent(desc, sh.class_id)
                if spent:
                    raise stackeval.Refused(spent)
                sh, notes = stackeval.shape_entry(m)(scene, m, sh)
            except stackeval.Refused as exc:
                desc.issues.append((node, "modifiers: %s not applied: %s" % (cls, exc)))
                stop = k
                break
            _count_knots(desc, sh)
            if m.index not in runs.noted:
                runs.noted.add(m.index)
                desc.issues.extend((node, "modifiers: %s: %s" % (cls, x)) for x in notes)
            done.append(m)
            key.append(full[k])
        found = made[full] = _Shaped(sh, tuple(done), stop, tuple(key))
    return found


def _rest(run, ran, rest):
    """The modifiers above what the run evaluated: from the one that ended it (_Ran.stop) upward."""
    if ran is None or ran.stop is None:
        return rest
    return tuple(run[ran.stop:]) + tuple(rest)


def _above(scene, rest, issues, node):
    """The issue of the UVW Maps in rest (the modifiers above the run), which are not evaluated."""
    if any(uvwmap.is_uvwmap(m) for m in rest):
        issues.append((node, "uvw map: a UVW Map above %s is not evaluated" %
                       (_class_name(scene, rest[0].index) or "another modifier")))


def _material_above(scene, rest, issues, node):
    """The issue of a Material modifier in rest (the modifiers above the run): it is not applied, so the one material
    ID it would give every face below it is not set and the mesh keeps the IDs below. Applying it would mean writing
    the ID onto the base mesh under the converted modifiers between it and the run, a change MaxDrop does not make
    (docs/FORMAT.md "The Material modifier"); its sub-materials still load."""
    if any(stackeval.is_material(m) for m in rest):
        issues.append((node, "modifiers: Material above %s is not applied" %
                       (_class_name(scene, rest[0].index) or "another modifier")))


def _offset(t, i):
    """Node i's object offset (a reader matrix), None for the identity."""
    offset = t.offset(i)
    return None if offset == controllers.IDENTITY else offset


def _converted(scene, rest, meters, offset, told, convert):
    """(ModifierDescriptions, issues): the bottom run of rest (the modifiers that render above those evaluated,
    bottom first) that convert.modifiers turns into Blender modifiers. The first other modifier, or one the rules
    refuse, ends the run; each convertible modifier above it is an issue. A displacement modifier is stepped over: 3ds
    Max's stack goes on without the displacement (_displacements names it). A UVW Map left unapplied is not in rest (it
    changes no geometry). The rules' own issues are named once per modifier (told). convert False: nothing."""
    out, issues, stop = [], [], None
    if not convert:
        return (), []
    for m in rest:
        if displace.is_displacement(m):
            continue
        cls = _class_name(scene, m.index) or "another modifier"
        if stop is not None:
            if rules.is_convertible(m):
                issues.append("modifiers: %s above %s is not converted" % (cls, stop))
            continue
        if not rules.is_convertible(m):
            stop = cls
            continue
        first = m.index not in told
        told.add(m.index)
        try:
            md, more = rules.convert(scene, m, meters, offset)
        except rules.ModifierError as exc:
            issues.append("modifiers: %s not converted: %s" % (cls, exc))
            stop = cls
            continue
        out.append(md)
        if first:
            issues.extend("modifiers: %s: %s" % (cls, x) for x in more)
    return tuple(out), issues


def _displacements(scene, stacks, obj, stack, renderer):
    """The convert.displace Facts of the displacement modifiers of object obj that count (reader Stack stack; renderer:
    the ClassID of the scene's), from its full stack: the evaluated run has only what is on in renders, a switch V-Ray
    does not look at."""
    if not any(entry is not None and (entry.superclass, entry.class_id) in displace.CLASSES
               for entry in map(scene.entry, stack.modifiers)):
        return ()  # the common case, without reading the stack once more
    try:
        return displace.of_stack(scene, stacks.object_stack(obj).modifiers, renderer)
    except ChunkError:  # _evaluated named it
        return ()


def _split(scene, stack_modifiers, done, converted=()):
    """(applied, rest): the class names of the modifiers done (reader Modifiers, bottom first) and of the rest of the
    stack (object indices, top first) without them and without those converted (ModifierDescriptions)."""
    rest = list(stack_modifiers)
    for m in tuple(done) + tuple(converted):
        if m.index in rest:
            rest.remove(m.index)
    return tuple(_class_name(scene, m.index) for m in done), tuple(_class_name(scene, m) for m in rest)


def _mapping(scene, mapped, m, issues, node):
    """(Params, gizmo matrix) of UVW Map m, read once (mapped caches it; None when it is not evaluated: an issue on
    the first node only)."""
    if m.index not in mapped:
        mapped[m.index] = None
        try:
            params, more = uvwmap.read_params(scene, m)
            if not params.supported:
                issues.append((node, "uvw map: %s mapping is not evaluated: the stored channel stays" %
                               params.type_name))
            elif params.vertex_color:  # channel 0 is no UV layer: applying it would change nothing in Blender
                issues.append((node, "uvw map: the vertex color channel is not imported: not applied"))
            else:
                tm, gizmo_issues = uvwmap.gizmo(scene, m)
                mapped[m.index] = (params, tm)
                more = more + gizmo_issues
            issues.extend((node, "uvw map: %s" % x) for x in more)
        except uvwmap.UVWMapError as exc:
            issues.append((node, "uvw map: %s: the stored channel stays" % exc))
    return mapped[m.index]


class _Ran(collections.namedtuple("_Ran", "key carrier done stop repeat fits")):
    """A run evaluated on one base: key, the mesh key up to its last evaluated modifier; carrier, the
    convert.stackeval Carrier it gives (None: refused, _Runs.refuse); done, the modifiers applied (bottom first);
    stop, the index in the run of the modifier that refused (None: none did); repeat, the issues every node of the run
    gets; fits, whether its positions fit single precision (checked again only when an evaluator moved them)."""
    __slots__ = ()


class _Runs:
    """The runs evaluated in one scene, per base object index {run key: _Ran}, and the shape stages {stage key:
    _Shaped} (_shaped), let go with the base's last node (drop); noted: the modifiers whose evaluator's notes were
    named (once per modifier); built: the keys of the _Rans a mesh was made of, where some are refused (refuse)."""

    def __init__(self):
        self.made = {}
        self.shaped = {}
        self.noted = set()
        self.built = set()

    def refuse(self, base, ran):
        """No mesh was made of ran (_described's room): its arrays go (carrier None) unless a mesh has its key, which
        another node may share. What it says of its modifiers stays, and it is not evaluated again."""
        if ran.key not in self.built:
            made = self.made[base]
            for full in [full for full, r in made.items() if r is ran]:
                made[full] = ran._replace(carrier=None)

    def drop(self, base):
        self.made.pop(base, None)
        self.shaped.pop(base, None)


def _part(m):
    """What a modifier of a run adds to the run key: a UVW Map its index and context (matrix and box, the box being
    what a selection below is checked against; None without one), any other its convert.stackeval key part."""
    if uvwmap.is_uvwmap(m):
        return m.index, None if m.context is None else (m.context.tm, m.context.box)
    return stackeval.key_part(m)


def _mapped_mesh(scene, desc, runs, mapped, key, carrier, run, node, offset, meters, ranges=None,
                 refusal="geometry: not built"):
    """The _Ran of the convert.stackeval Carrier carrier (base object index key[0], mesh key key) under the run (the
    UVW Maps and evaluated modifiers above it, bottom first: _evaluated), evaluated on first use (runs caches it
    per run key: every modifier's _part) and applied in order: a UVW Map as convert.uvwmap applies it (one not
    evaluated keeps the stored channel; an issue), another class through its evaluator; a refusal ends the run (one
    issue "modifiers: <Class> not applied: <reason>", named once per run key) and the rest of the run goes above it
    (_rest). A class passed (its entry's passes: Skin, Morpher) leaves the mesh as it is and stays out of the
    modifiers applied: one issue "modifiers: <Class> is not applied: <reason>" on every node of the run (none here
    for a displacement modifier, passed too: _displacements). The mesh
    key is extended per modifier evaluated or passed, by (modifier index, context matrix) per UVW Map or its
    convert.stackeval key part. None when the positions do not fit single precision (MeshError: an issue), found
    before any UVW Map is read (the maps leave the positions as they are) and again after the run when an evaluator
    moved them; ranges caches per key as given and per run key whether they fit, a refusal (its issue starts with
    refusal) then named on the first node only."""
    if ranges is not None and key in ranges:
        if not ranges[key]:
            return None
    else:
        fits = _positions_fit(desc, carrier.data, offset, meters, node, refusal)
        if ranges is not None:
            ranges[key] = fits  # a flag: a kept MeshError's traceback would hold the refused mesh in memory
        if not fits:
            return None
    made = runs.made.setdefault(key[0], {})
    full = key + tuple(_part(m) for m in run)
    ran = made.get(full)
    if ran is None:
        ran = made[full] = _ran(scene, desc, runs, mapped, key, carrier, run, node, offset, meters, ranges, refusal)
    else:
        desc.issues.extend((node, x) for x in ran.repeat)
    return ran if ran.fits else None


def _positions_fit(desc, data, offset, meters, node, refusal):
    """Whether reader MeshData data's positions fit single precision (_positions); an issue when they do not."""
    try:
        _positions(data, offset, meters, keep=False)
    except MeshError as exc:
        desc.issues.append((node, "%s: %s" % (refusal, exc)))
        return False
    return True


def _uvw(scene, desc, mapped, key, carrier, m, node, repeat):
    """(carrier, key, applied) after UVW Map m in a run (_ran): applied as convert.uvwmap applies it, on the selected
    faces alone above a face selection (stackeval.selected); not evaluated (the stored channel stays) with an issue."""
    found = _mapping(scene, mapped, m, desc.issues, node)
    if found is None:
        return carrier, key, False
    if m.context is None:
        repeat.append("uvw map: no modifier context: the stored channel stays")
        desc.issues.append((node, repeat[-1]))
        return carrier, key, False
    try:
        faces = stackeval.selected(carrier, stackeval.FACE, m.context)
    except stackeval.Refused as exc:
        desc.issues.append((node, "uvw map: %s: the stored channel stays" % exc))
        return carrier, key, False
    params, tm = found
    key = key + ((m.index, m.context.tm),)
    try:
        return carrier._replace(data=uvwmap.apply(carrier.data, params, tm, m.context.tm, faces)), key, True
    except uvwmap.UVWMapError as exc:
        desc.issues.append((node, "uvw map: %s: the stored channel stays" % exc))
        return carrier, key, False


def _ran(scene, desc, runs, mapped, key, carrier, run, node, offset, meters, ranges, refusal):
    """The _Ran of _mapped_mesh, evaluated now; after each modifier, what it passes up (stackeval.passed: the
    sub-object selection the next one acts on)."""
    done, repeat, moved, stop = [], [], False, None
    for k, m in enumerate(run):
        before = carrier
        cls = _class_name(scene, m.index) or "a modifier"
        if uvwmap.is_uvwmap(m):
            carrier, key, applied = _uvw(scene, desc, mapped, key, carrier, m, node, repeat)
            if applied:
                done.append(m)
            carrier = carrier._replace(selection=stackeval.passed(scene, m, cls, before.selection, before, carrier))
            continue
        found = stackeval.entry(m)
        if found.passes is not None:  # the mesh goes on as it is; the modifier stays not applied, a line per node
            reason = found.passes(scene, m)
            if reason is not None:  # None: a displacement modifier (_displacements)
                repeat.append(displace.NOT_APPLIED % (cls, reason))
                desc.issues.append((node, repeat[-1]))
            carrier = carrier._replace(selection=stackeval.passed(scene, m, cls, before.selection, before, carrier))
            key = key + (stackeval.key_part(m),)
            continue
        try:
            carrier, notes = found.evaluate(scene, m, carrier)
        except stackeval.Refused as exc:
            desc.issues.append((node, "modifiers: %s not applied: %s" % (cls, exc)))
            stop = k
            break
        carrier = carrier._replace(selection=stackeval.passed(scene, m, cls, before.selection, before, carrier))
        if m.index not in runs.noted:
            runs.noted.add(m.index)
            desc.issues.extend((node, "modifiers: %s: %s" % (cls, x)) for x in notes)
        key = key + (stackeval.key_part(m),)
        done.append(m)
        moved = moved or found.moves
    fits = True
    if moved:
        if ranges is not None and key in ranges:
            fits = ranges[key]
        else:
            fits = _positions_fit(desc, carrier.data, offset, meters, node, refusal)
            if ranges is not None:
                ranges[key] = fits
    return _Ran(key, carrier, tuple(done), stop, tuple(repeat), fits)


def _described(desc, ran, node, name, offset, meters, shading=None, check=None, rim=False, mirrors=(), above=(),
               below=None, room=None):
    """The key in desc.meshes of _Ran ran's mesh on node, made on first use: ran.key extended, below a converted
    smoother (below, the converted modifiers between: smoothed._below), by what the join of its triangles adds
    (_polygons_part; _smoothed's issues on the first node), then by ("shading", shading) when a converted smoother
    changes the shading (SMOOTH: no sharp edge or flat face; CREASE: the sharp edges creased), then by ("rim", True)
    when a converted Shell's rim is hardened (_rim): the open edges join the sharp ones. Above the Mirrors mirrors
    (_mirrors), ("rim", their settings and mirror matrices) instead, and the open edges they weld shut stay smooth
    (_rim_edges): marked sharp, the weld would make them a hard seam. With Mirrors above right above the Shell
    (_seam; mirrors then those below it), ("seam", the settings and matrices of mirrors, those of above) before the
    shading entry; md.lowered and md.seam_issue say which of them go below the Shell (lowered()), and the rim is that
    of mirrors and those. check goes to mesh_description. room, a callable, is asked with the mesh's data before a mesh
    is made: None when it returns false."""
    key, carrier = ran.key, ran.carrier
    part = _polygons_part(carrier.hidden, below)
    if part is not None:
        key = key + (part,)
    if above:
        key = key + (("seam", tuple((m.settings, m.mirror) for m in mirrors),
                      tuple((m.settings, m.mirror) for m in above)),)
    if shading is not None:
        key = key + (("shading", shading),)
    if rim:
        key = key + (("rim", tuple((m.settings, m.mirror) for m in mirrors) or True),)
    md = desc.meshes.get(key)
    if md is None:
        data = carrier.data
        if room is not None and not room(data):
            return None
        sharp = carrier.sharp
        if part is not None:
            data, issues = _smoothed(data, carrier.hidden, below, offset, meters, check)
            desc.issues.extend((node, x) for x in issues)
            sharp = None  # the join numbers the vertices anew; 3ds Max's mesh of the proxy has no normals to go by
        md = desc.meshes[key] = mesh_description(key, name, data, offset, meters, check, sharp)
        md.applied = ran.done
        if shading == rules.SMOOTH:
            md.sharp_faces[:] = False
            md.sharp_edges = md.sharp_edges[:0]
        if above:
            md.lowered, md.seam_issue = lowered(md, mirrors, above, _unit(offset, meters), _large(md, check))
        if rim:
            md.sharp_edges = _merged_edges(md.sharp_edges, _rim_edges(md, mirrors + tuple(above[:md.lowered]),
                                                                      _large(md, check)))
        md.creases = shading == rules.CREASE
        if md.dropped_faces:
            desc.issues.append((node, "geometry: %d faces with a repeated vertex or doubled, left out"
                                % md.dropped_faces))
        _name_zeroed(desc, md, node)
    md.users.append(node)
    return key


def _name_zeroed(desc, md, node):
    """The issue of the UV coordinates of MeshDescription md that were not numbers, on node (none when there were
    none)."""
    if md.zeroed_uvs:
        desc.issues.append((node, "geometry: %d UV coordinates that are not numbers set to 0" % md.zeroed_uvs))


def _extruded(scene, desc, extrusions, runs, mapped, base, ext, run, node, offset, meters, ranges=None, shaped=None):
    """The _Ran of shape base under the Extrude ext and the run above it (_mapped_mesh: its Carrier's kind
    EXTRUSION, order None), mesh key (base, offset (_offset's: None for the identity), the stage's key parts, Extrude
    index); shaped, the _Shaped of the shape stage below the Extrude (None: none, the base shape). None when the shape
    or the Extrude cannot be read or the scene's MAX_BUILT_CORNERS are spent (an issue, once per base object, stage
    and Extrude: _Extrusions), or when its positions do not fit single precision (_mapped_mesh, which gets ranges; the
    shape is then drawn as a curve)."""
    data = extrusions.get(base, ext, node, shaped=shaped)
    if isinstance(data, tuple):
        kind, text = data
        if kind != _SHAPE_KIND and extrusions.tell(base, ext, shaped):  # a refused shape: _shape named it
            desc.issues.append((node, "extrude: " + ("not made: " + text if kind == _SPENT_KIND else text)))
        return None
    carrier = stackeval.Carrier(data, None, True, stackeval.EXTRUSION, hidden=data.hidden)
    key = (base, offset) + (shaped.key if shaped is not None else ()) + (ext.index,)
    return _mapped_mesh(scene, desc, runs, mapped, key, carrier, run, node, offset, meters, ranges,
                        "extrude: not made")


def _made_key(ext, shaped):
    """What _Extrusions keys an extrusion by on its base: the Extrude's index, with the stage's key parts first."""
    return ext.index if shaped is None or not shaped.key else (shaped.key, ext.index)


_SHAPE_KIND, _SPENT_KIND, _EXTRUDE_KIND = "shape", "spent", "extrude"  # why _Extrusions did not make one
_DROPPED = "dropped"  # an extrusion made, named and counted, whose MeshData is gone


class _Extrusions:
    """The extrusions of one scene's shapes, one per (shape base object, Extrude modifier index), shared by the shape's
    own nodes (_extruded) and the mesh lights that pick it (_emitter_shape): made, its shape and Extrude issues named
    (on the node that makes it) and its face corners counted against MAX_BUILT_CORNERS once (a refused adaptive
    Extrude's ExtrudeError.spent too, once for both paths). drop() lets the MeshData go once no node needs it; a mesh
    light after that gets the same mesh made again, naming and counting nothing. Mesh lights that pick one shape
    share its count as nodes of the shape at different offsets do (each still gets a mesh of its own in desc.meshes).
    A shape a mesh light reads first and the reader refuses is not kept in shape_of: the shape's own node reads it
    again and names the refusal (_shape), where a user looks for it. shape_of: the scene's reader Shapes (_shape);
    built: [face corners made so far]. A shape stage below the Extrude (shaped, a _Shaped: the shape's own nodes
    only) is in the key: each edit gets an extrusion of its own, made from the edited shape."""

    def __init__(self, scene, desc, shape_of, built):
        self.scene, self.desc, self.shape_of, self.built = scene, desc, shape_of, built
        self.made = {}  # base -> {_made_key: MeshData, _DROPPED or (kind, text) why it is not made}
        self.told = set()  # (base, _made_key) whose refusal a shape's node named

    def get(self, base, ext, node, light=False, shaped=None):
        """The reader MeshData of shape base (under the shape stage shaped: its _Shaped, None without one) under the
        Extrude ext (a reader Modifier) for node (light: a mesh light's), or (kind, text) why it is not made:
        _SHAPE_KIND (the shape is refused; text its reason), _SPENT_KIND (MAX_BUILT_CORNERS; text says so) or
        _EXTRUDE_KIND (the Extrude cannot be read or made)."""
        cache = self.made.setdefault(base, {})
        key = _made_key(ext, shaped)
        found = cache.get(key)
        if found is None:
            found = cache[key] = self._make(base, ext, node, light, shaped)
        elif found is _DROPPED:
            sh = self.shape_of[base] if shaped is None else shaped.shape
            try:
                found, _issues = extrude.extrude(sh, extrude.read_params(self.scene, ext)[0])
            except ChunkError as exc:  # it did not fail the first time; a refusal all the same
                found = (_EXTRUDE_KIND, str(exc))
        return found

    def _make(self, base, ext, node, light, shaped):
        if shaped is not None:
            sh = shaped.shape
        elif light and base not in self.shape_of:
            try:
                sh = _read_shape(self.scene, self.desc, base)
            except ChunkError as exc:  # not kept: the shape's own node reads it again and names it
                return _SHAPE_KIND, str(exc)
            self.shape_of[base] = sh
            self.desc.issues.extend((node, "shape: %s" % x) for x in sh.issues)
        else:
            sh = _shape(self.scene, self.desc, self.shape_of, base, node)
        if sh is None:
            return _SHAPE_KIND, self.shape_of[base]
        if self.built[0] >= MAX_BUILT_CORNERS:
            return _SPENT_KIND, _SPENT % MAX_BUILT_CORNERS
        try:
            params, issues = extrude.read_params(self.scene, ext)
            data, more = extrude.extrude(sh, params)
        except ChunkError as exc:  # ExtrudeError, or a block the reader refuses
            self.built[0] += getattr(exc, "spent", 0)  # a refused adaptive Extrude made its points first
            return _EXTRUDE_KIND, str(exc)
        self.built[0] += len(data.loop_vertices)
        self.desc.issues.extend((node, "extrude: %s" % x) for x in issues + more)
        return data

    def tell(self, base, ext, shaped=None):
        """Whether a shape's node is the first to meet the refusal of base (under shaped) under ext (it names it
        then)."""
        key = (base, _made_key(ext, shaped))
        if key in self.told:
            return False
        self.told.add(key)
        return True

    def drop(self, base):
        """The MeshData of base's extrusions let go; what they were (made, or why not) stays known."""
        cache = self.made.get(base, {})
        for index, found in cache.items():
            if not isinstance(found, tuple):
                cache[index] = _DROPPED


def _layer(scene, i, layers, issues, node):
    """The object index of node's layer i, or None (no layer, or a record that cannot be read: an issue, once per
    node); layers caches the reader records."""
    if i is None:
        return None
    if i not in layers:
        try:
            layers[i] = scene.layer(i)
        except ChunkError as exc:
            layers[i] = exc
    if isinstance(layers[i], ChunkError):
        issues.append((node, "layer: %s" % layers[i]))
        return None
    return i


def _out_of_sight(scene, node):
    """Whether 3ds Max hides the node: its own flag, its layer's or that of a layer above it."""
    if node.hidden:
        return True
    i, seen = node.layer, set()
    while i is not None and i not in seen:
        seen.add(i)
        try:
            layer = scene.layer(i)
        except ChunkError:
            return False
        if layer.hidden:
            return True
        i = layer.parent
    return False


def _layer_descriptions(scene, used):
    """The layers that hold a node and their parent layers, in the Layer Manager's order, every parent first."""
    records = {i: la for i, la in used.items() if not isinstance(la, ChunkError)}
    wanted = set()
    for la in list(records.values()):
        seen = set()
        while la is not None and la.index not in seen:  # parents are cycle-free; seen only bounds the walk
            seen.add(la.index)
            wanted.add(la.index)
            if la.parent is None:
                break
            try:
                la = records[la.parent] if la.parent in records else scene.layer(la.parent)
            except ChunkError:
                break
            records[la.index] = la
    out, done = [], set()
    for i in scene.layer_order():
        if i not in wanted or i in done:
            continue
        chain, j = [], i
        while j is not None and j in wanted and j not in done:
            chain.append(j)
            done.add(j)
            j = records[j].parent
        for j in reversed(chain):
            la = records[j]
            parent = la.parent if la.parent in wanted else None
            out.append(LayerDescription(j, la.name, parent, la.hidden, la.frozen, la.renderable))
    return out


def _class_name(scene, i):
    entry = scene.entry(i)
    return entry.name if entry is not None else ""
