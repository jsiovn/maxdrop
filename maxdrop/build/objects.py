# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Blender objects and meshes from a convert.scene.SceneDescription.

    built = build(desc, collection)
    built.objects[node.index]           # the Object of each node
    built.meshes[node.mesh]             # the Mesh, one per MeshDescription: instances share it
    built.curves[node.curve]            # the Curve of a shape node, one per CurveDescription (build.curves)
    built.lights[node.light]            # the Light of a light node, one per LightDescription (build.lights)
    built.cameras[node.camera]          # the Camera of a camera node, one per CameraDescription (build.cameras)
    built.emitters[node.emitter]        # the Emission material of an emitter's node, one per EmitterDescription
    built.roots()                       # every object without a parent, the shear helper included
    built = build(desc, collection, slots=assign(...), material=make)   # with material slots
    built.materials[ir.index]           # the Material make(ir) returned, once per Max material
                                        # (make: build.materials.MaterialBuilder().make)
    built = yield from build_steps(desc, collection, ...)   # the same in steps: yields (done, steps_of(desc,
                                        # slots)) after each datablock, for an import that can be cancelled

Meshes are made with vertices.add / loops.add / polygons.add and foreach_set, then the edges are computed from the
polygons. Flat faces and sharp edges go to the sharp_face and sharp_edge attributes, which Blender 4.1 and later
use in place of auto smooth: the same result on 4.2, 4.5 and 5.2 without a modifier. A mesh whose every edge is
sharp (a Box with one smoothing group per side) is shaded flat all over (every sharp_face), which EEVEE already
draws and Cycles, left smooth, would round by averaging the corner normals (md.flatten_hard, maxdrop-0nh.43); a mesh a
converted modifier or Boolean reads keeps its shading, so the modifier's result is unchanged. Each UV layer is written
through its own layer, not the active one; Blender keeps at most MAX_UV_LAYERS, the channels past it are counted
in dropped_uv_layers. Without slots, the faces keep 3ds Max's material IDs and get no material slot. With slots
(convert.materials.assign: {mesh key: MeshSlots}), each face goes to its slot; a slot holds the same material for
every object sharing the mesh, or each object's own (the slot linked to the object); an empty slot holds none. A
curve in slots.curves gets its slots the same way, each spline on its slot (build.curves; without slots every
spline is at 0: Blender keeps a spline's index within the curve's materials).

Objects are made in walk order, so a parent exists before its children. The parent is set by node index with an
identity matrix_parent_inverse and matrix_basis = the node's local matrix, so Blender's world matrix is 3ds Max's
node transform. Blender decomposes matrix_basis into location, rotation and scale, which drops a shear (a scale
along a rotated axis, node.sheared): for such a node the rest, local @ basis^-1, goes into matrix_parent_inverse,
so world = parent world @ local again and the children inherit the shear. Blender ignores matrix_parent_inverse
without a parent, so a sheared top-level node gets one: the empty SHEAR_HELPER at the identity, one per build,
made only when needed and listed in built.helpers. It is not baked into the mesh instead because most such nodes
are empties (placeholders) and the object's own world matrix would stay off.
An EMPTY node becomes an empty with the custom property maxdrop_class, plain axes unless node.display (a Point's) says
its type, size and "In Front"; a CURVE node an object of its
Curve, with the slot of slots.curves (a rectangular section's hidden bevel object goes into collection, without a
material: build.curves); a LIGHT node an object of its Light (build.lights, power times light_strength; a light
with an IES profile its node tree, one Text per IES file in built.texts), with the light's object flags; a CAMERA
node an object of its Camera (build.cameras). A mesh light's or cylinder CoronaLight's node (node.emitter) is a MESH of
its emitter mesh, whose every face gets the emitter's Emission material (build.emitters, strength times
light_strength), its only slot whatever the slots say, with the emitter's object flags. An object whose every slot
holds a shadow-catcher material (convert.materials.shadow_catcher_users: CoronaShadowCatcherMtl) gets is_shadow_catcher
(Cycles; EEVEE has no shadow catcher and draws its grey material).

With collections (build.collections.make), each object goes into its layer's collection, else into collection.
A node hidden in 3ds Max gets hide_viewport and is hidden in view_layer (hide_set), one that does not render
hide_render, a frozen one hide_select. A mesh or curve node with Cast Shadows off gets visible_shadow False (the
same on 4.2 and 5.2); a light's shadows are its Light's use_shadow, so its node's flag is not used.

    kept = track_targets(desc, built)   # "Keep Targets": a Track To to each look-at's target, [(node, reason)]

A node aimed by a Look At controller is built with the rotation 3ds Max computed (convert.scene); track_targets
adds a Track To constraint (named TRACK_TO_NAME) aiming it at its target's object instead, so it follows when the
target moves. The ones no Track To can aim as 3ds Max does keep the baked rotation and are returned with the reason.
"""
import bpy
from mathutils import Matrix

from ..convert import materials as convert_materials
from ..convert import scene as convert_scene
from . import cameras as build_cameras
from . import curves as build_curves
from . import emitters as build_emitters
from . import lights as build_lights

MAX_UV_LAYERS = 8
CLASS_PROPERTY = "maxdrop_class"
HELPER_PROPERTY = build_curves.HELPER_PROPERTY  # the shear helper; build.curves marks section objects too
SHEAR_HELPER = "MaxDrop Shear"
TRACK_TO_NAME = "MaxDrop Target"
# build_steps() makes a mesh of more face corners than this in several steps (mesh_steps), so that Esc and redraws do
# not wait for it, and looks its sharp edges up EDGE_CHUNK edges a step. foreach_set() writes a whole array, so one
# array of a huge mesh stays one step (scene B's largest, 5.6 M corners: about 0.6 s).
STEP_LOOPS = 250000
EDGE_CHUNK = 1 << 20
NO_TARGET = "its target is not imported"
SELF_TARGET = "it is aimed at itself"


class Built:
    """objects {node index: Object}, meshes {mesh key: Mesh}, curves {curve key: Curve}, lights {light key:
    Light}, cameras {camera key: Camera}, dropped_uv_layers
    (channels Blender had no room for), helpers (objects that are no node: the shear helper, then the operands of
    Booleans, which build.booleans adds), materials {Max material object index: Material}, emitters {emitter key: its
    Emission Material}, texts {(IES file name, text): Text} (build.lights: one per file)."""
    __slots__ = ("objects", "meshes", "curves", "lights", "cameras", "dropped_uv_layers", "helpers", "materials",
                 "emitters", "texts")

    def __init__(self):
        self.objects, self.meshes, self.dropped_uv_layers, self.helpers = {}, {}, 0, []
        self.curves, self.materials, self.lights, self.cameras, self.emitters = {}, {}, {}, {}, {}
        self.texts = {}

    def roots(self):
        """The objects without a parent, helpers included: what a change of axes turns."""
        return [ob for ob in list(self.objects.values()) + self.helpers if ob.parent is None]


def _keep_shear(ob, local):
    """Give ob (parented, matrix_basis already set to local) the shear Blender's decomposition of matrix_basis
    dropped: matrix_parent_inverse = local @ basis^-1, in doubles. A basis that cannot be inverted (a zero scale)
    becomes the identity, and local all of the parent inverse."""
    import numpy
    m = numpy.array(local, dtype=numpy.float64)
    basis = numpy.array(ob.matrix_basis, dtype=numpy.float64)
    if abs(numpy.linalg.det(basis[:3, :3])) < 1e-12:
        ob.matrix_basis = Matrix.Identity(4)
        rest = m
    else:
        rest = m @ numpy.linalg.inv(basis)
    ob.matrix_parent_inverse = Matrix(rest.tolist())


def _shear_helper(built, collection):
    helper = next((ob for ob in built.helpers if ob[HELPER_PROPERTY] == "shear"), None)
    if helper is None:
        helper = bpy.data.objects.new(SHEAR_HELPER, None)
        helper.empty_display_type = 'PLAIN_AXES'
        helper[HELPER_PROPERTY] = "shear"
        collection.objects.link(helper)
        built.helpers.append(helper)
    return helper


def _attribute(mesh, name, domain):
    attr = mesh.attributes.get(name)
    if attr is None:
        attr = mesh.attributes.new(name, 'BOOLEAN', domain)
    return attr


def _drain(steps):
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


def _repeating(steps, value):
    """Generator: steps run to its end, yielding value for each of its yields; its return value."""
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value
        yield value


def _edge_flag_steps(mesh, pairs):
    """Generator of _sharp_edge_flags(): yields before each EDGE_CHUNK edges it looks up, returns the flags."""
    import numpy
    pairs = numpy.asarray(pairs, dtype=numpy.int64).reshape(-1, 2)
    flags = numpy.zeros(len(mesh.edges), dtype=bool)
    if not len(pairs):
        return flags
    edges = numpy.empty(len(mesh.edges) * 2, dtype=numpy.int32)
    mesh.edges.foreach_get("vertices", edges)
    edges = edges.reshape(-1, 2)
    n = len(mesh.vertices)
    yield
    # (low, high) as the edge keys below, so a pair given (high, low) still matches; a binary search per edge: isin
    # sorts every edge key
    wanted = numpy.minimum(pairs[:, 0], pairs[:, 1]) * n + numpy.maximum(pairs[:, 0], pairs[:, 1])
    if len(wanted) > 1 and not (wanted[1:] > wanted[:-1]).all():  # convert.scene.sharp_edges gives them sorted
        wanted = numpy.unique(wanted)
    for start in range(0, len(edges), EDGE_CHUNK):
        yield
        part = edges[start:start + EDGE_CHUNK].astype(numpy.int64)
        keys = numpy.minimum(part[:, 0], part[:, 1]) * n + numpy.maximum(part[:, 0], part[:, 1])
        at = numpy.minimum(numpy.searchsorted(wanted, keys), len(wanted) - 1)
        flags[start:start + len(part)] = wanted[at] == keys
    return flags


def _sharp_edge_flags(mesh, pairs):
    """One bool per Blender edge: whether its vertex pair is in pairs (int (E, 2), each pair in either order; faster
    when sorted (low, high) and without repeats, as convert.scene.sharp_edges gives them)."""
    return _drain(_edge_flag_steps(mesh, pairs))


def make_mesh(md, indices=None):
    """A Mesh of a MeshDescription; the number of UV layers that did not fit. indices: each face's material index,
    md.material_indices when None."""
    return _drain(mesh_steps(md, indices))


def mesh_steps(md, indices=None):
    """make_mesh() as a generator: yields between its phases (the arrays written, the edges, the sharp-edge lookup by
    EDGE_CHUNK edges, each UV layer) and returns (mesh, dropped). Closed early, the new mesh is left without users for
    the caller to remove; never with elements added and not filled."""
    import numpy
    mesh = bpy.data.meshes.new(md.name)
    mesh.vertices.add(len(md.positions))
    mesh.vertices.foreach_set("co", numpy.ascontiguousarray(md.positions, dtype=numpy.float32).ravel())
    yield
    mesh.loops.add(len(md.loop_vertices))
    mesh.loops.foreach_set("vertex_index", numpy.ascontiguousarray(md.loop_vertices, dtype=numpy.int32))
    yield
    mesh.polygons.add(len(md.loop_starts))
    mesh.polygons.foreach_set("loop_start", numpy.ascontiguousarray(md.loop_starts, dtype=numpy.int32))
    mesh.polygons.foreach_set("material_index", numpy.ascontiguousarray(
        md.material_indices if indices is None else indices, dtype=numpy.int32))
    yield
    mesh.update(calc_edges=True)
    _attribute(mesh, "sharp_face", 'FACE').data.foreach_set("value", numpy.asarray(md.sharp_faces, dtype=bool))
    yield
    flags = yield from _edge_flag_steps(mesh, md.sharp_edges)
    _attribute(mesh, "sharp_edge", 'EDGE').data.foreach_set("value", flags)
    # Every edge sharp (a Box with one smoothing group per side): EEVEE draws it flat, but Cycles averages the corner
    # normals and rounds it. Shading every face flat gives the same EEVEE picture and the right Cycles one
    # (maxdrop-0nh.43). md.flatten_hard is False for a mesh a modifier or Boolean reads, so its result is unchanged.
    if md.flatten_hard and len(flags) and flags.all():
        _attribute(mesh, "sharp_face", 'FACE').data.foreach_set("value", numpy.ones(len(mesh.polygons), dtype=bool))
    dropped = 0
    for name, uv in md.uv_layers:
        if len(mesh.uv_layers) >= MAX_UV_LAYERS:
            dropped += 1
            continue
        yield
        layer = mesh.uv_layers.new(name=name, do_init=False)
        if layer is None:
            dropped += 1
            continue
        layer.data.foreach_set("uv", numpy.ascontiguousarray(uv, dtype=numpy.float32).ravel())
    mesh.update()
    return mesh, dropped


def _material(built, ir, make):
    """The Material of a MaterialIR (None for an empty slot or without make), made once per Max material."""
    if ir is None or make is None:
        return None
    if ir.index not in built.materials:
        built.materials[ir.index] = make(ir)
    return built.materials[ir.index]


def _curve_plans(slots):
    """slots.curves of a convert.materials.Slots, {} for a plain {mesh key: MeshSlots}."""
    return getattr(slots, "curves", None) or {}


def _slots(built, slots, make):
    """The material slots of each mesh, then of each curve: on the data when every user has the same material
    there, else empty on the data and linked to each object with its own. Yields after each mesh's or curve's
    slots."""
    for found, plans in ((built.meshes, slots), (built.curves, _curve_plans(slots))):
        for key, plan in plans.items():
            data = found.get(key)
            if data is not None:
                _data_slots(built, data, plan, make)
                if found is built.curves:
                    build_curves.set_material_indices(data, plan.indices)
            yield


def _data_slots(built, data, plan, make):
    """plan's slots on data (a Mesh or a Curve) and its users' objects; the users whose every slot is a shadow
    catcher become one."""
    for s, irs in enumerate(plan.slots):
        if all(ir is irs[0] for ir in irs):
            data.materials.append(_material(built, irs[0], make))
            continue
        data.materials.append(None)
        for node, ir in zip(plan.users, irs):
            ob = built.objects.get(node)
            if ob is not None:
                slot = ob.material_slots[s]
                slot.link = 'OBJECT'
                slot.material = _material(built, ir, make)
    for node in convert_materials.shadow_catcher_users(plan):
        ob = built.objects.get(node)
        if ob is not None:
            ob.is_shadow_catcher = True


def _emitter_slots(desc, built):
    """The Emission material of each emitter mesh as its only slot, on every face (an emitter mesh is used by the
    nodes of one light only; convert.materials.assign gives it no slots)."""
    import numpy
    done = set()
    for node in desc.nodes:
        if node.emitter is None or node.mesh in done:
            continue
        done.add(node.mesh)
        mesh = built.meshes.get(node.mesh)
        if mesh is None:
            continue
        mesh.materials.clear()
        mesh.materials.append(built.emitters[node.emitter])
        mesh.polygons.foreach_set("material_index", numpy.zeros(len(mesh.polygons), dtype=numpy.int32))


def build(desc, collection, collections=None, view_layer=None, slots=None, material=None, light_strength=1.0):
    """Every node of desc as an Object linked to collection, or to its layer's collection of collections; the
    Built result. view_layer: where a hidden node is hidden (hide_set), the context's when None. slots: {mesh key:
    convert.materials.MeshSlots}, each face's slot and each slot's materials (convert.materials.Slots: its curves
    too); material: make(MaterialIR) -> a Material, called once per Max material (no material in the slots without
    it); light_strength: the factor on every light's power."""
    return _drain(build_steps(desc, collection, collections, view_layer, slots, material, light_strength))


def steps_of(desc, slots=None):
    """The number of steps build_steps() takes for desc: one per mesh, curve, light, emitter, camera, node, and mesh
    or curve with material slots."""
    return (len(desc.meshes) + len(desc.curves) + len(desc.lights) + len(desc.emitters) + len(desc.cameras)
            + len(desc.nodes) + len(slots or {}) + len(_curve_plans(slots)))


def build_steps(desc, collection, collections=None, view_layer=None, slots=None, material=None,
                light_strength=1.0):
    """build() in steps, for an import that shows its progress and can be cancelled: a generator that yields
    (steps done, steps_of(desc, slots)) after each datablock it made, also between the phases of a mesh of more
    than STEP_LOOPS face corners with the count unchanged, and returns the Built result. Closing it early
    leaves what it made so far for the caller to remove (everything is linked into collection or the layers'
    collections, or is data of those objects)."""
    built = Built()
    slots = {} if slots is None else slots  # not "or": a Slots without meshes may still hold curves
    total, done = steps_of(desc, slots), 0
    view_layer = view_layer or bpy.context.view_layer
    for key, md in desc.meshes.items():
        plan = slots.get(key)
        indices = plan.indices if plan is not None else None
        if len(md.loop_vertices) > STEP_LOOPS:  # the same count each phase: steps_of() has one step per mesh
            built.meshes[key], dropped = yield from _repeating(mesh_steps(md, indices), (done, total))
        else:
            built.meshes[key], dropped = make_mesh(md, indices)
        built.dropped_uv_layers += dropped
        done += 1
        yield done, total
    for key, cd in desc.curves.items():
        built.curves[key] = build_curves.make_curve(cd, collection)
        done += 1
        yield done, total
    for key, ld in desc.lights.items():
        built.lights[key] = build_lights.make_light(ld, light_strength, built.texts)
        done += 1
        yield done, total
    for key, ed in desc.emitters.items():
        built.emitters[key] = build_emitters.make_material(ed, light_strength)
        done += 1
        yield done, total
    for key, cd in desc.cameras.items():
        built.cameras[key] = build_cameras.make_camera(cd)
        done += 1
        yield done, total
    identity = Matrix.Identity(4)
    hidden = []
    for node in desc.nodes:
        data = (built.meshes[node.mesh] if node.kind == convert_scene.MESH else
                built.curves[node.curve] if node.kind == convert_scene.CURVE else
                built.lights[node.light] if node.kind == convert_scene.LIGHT else
                built.cameras[node.camera] if node.kind == convert_scene.CAMERA else None)
        ob = bpy.data.objects.new(node.name, data)
        (collections.of(node) if collections is not None else collection).objects.link(ob)
        if data is None:
            ob.empty_display_type = 'PLAIN_AXES'
            ob[CLASS_PROPERTY] = node.class_name
            if node.display is not None:
                ob.empty_display_type, ob.empty_display_size, ob.show_in_front = node.display
        parent = built.objects.get(node.parent) if node.parent is not None else None
        if parent is None and node.sheared:
            parent = _shear_helper(built, collection)
        if parent is not None:
            ob.parent = parent
            ob.matrix_parent_inverse = identity
        ob.matrix_basis = Matrix(node.matrix)
        if parent is not None and node.sheared:
            _keep_shear(ob, node.matrix)
        ob.hide_render = not node.renderable
        ob.hide_select = node.frozen
        if node.kind in (convert_scene.MESH, convert_scene.CURVE):
            ob.visible_shadow = node.cast_shadows
        if node.hidden:
            ob.hide_viewport = True
            hidden.append(ob)
        if node.kind == convert_scene.LIGHT:
            build_lights.set_object(ob, desc.lights[node.light])
        elif node.emitter is not None:
            build_emitters.set_object(ob, desc.emitters[node.emitter])
        built.objects[node.index] = ob
        done += 1
        yield done, total
    for _ in _slots(built, slots, material):
        done += 1
        yield done, total
    _emitter_slots(desc, built)
    for ob in hidden:
        try:
            ob.hide_set(True, view_layer=view_layer)
        except RuntimeError:  # not in that view layer (collection not linked there): hide_viewport still holds
            pass
    return built


def track_targets(desc, built):
    """A Track To constraint on the object of every node with a look_at, aiming at its target's object; the
    [(node index, reason)] of those left with their baked rotation."""
    kept = []
    for node in desc.nodes:
        look = node.look_at
        if look is None:
            continue
        ob, target = built.objects.get(node.index), built.objects.get(look.target)
        if ob is None:
            continue
        if target is None or target is ob:  # a Particle Flow node is not built; a self-aim is damaged
            kept.append((node.index, NO_TARGET if target is None else SELF_TARGET))
            continue
        if look.track is None:
            kept.append((node.index, look.reason))
            continue
        c = ob.constraints.new('TRACK_TO')
        c.name = TRACK_TO_NAME
        c.target = target
        c.track_axis = look.track
        c.up_axis = look.up
        c.use_target_z = look.target_z
    return kept
