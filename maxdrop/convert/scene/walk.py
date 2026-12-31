# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""describe() and read(): the scene walked node by node into a SceneDescription."""
import collections
import functools
import math

from ...reader import assets as reader_assets
from ...reader import cfb, classids, controllers, geometry, modifiers as reader_modifiers, selsets, shapes, units
from ...reader import scene as reader_scene
from .. import cameras, colors, coronasky, displace, environment, exposure, ies, lights, modifiers as rules, \
    primitives, proxies, skylight, stackeval, tonemap, vraysky
from .descriptions import (
    _raising, blender_matrix, BooleanDescription, CAMERA, ChunkError, CURVE, determinant3, EMPTY, ENVIRONMENT,
    EXPOSURE_CONTROL, LIGHT, look_at_description, MESH, meshes_of, MeshError, NO_RECEIVE, NodeDescription,
    SceneDescription, SELECTION_SETS, SelectionSetDescription, TONE_MAPPING, UNNAMED_SET,
)
from .curves import sheared
from .meshes import normal_edges
from .nodes import _camera, _curve, _light, _primitive
from .emitters import _emitter
from .helpers import _point, build_planes, ON_PLANE
from .booleans import Booleans, is_boolean
from .stack import (
    _above, _class_name, _converted, _described, _displacements, _evaluated, _extruded, _Extrusions, _layer,
    _layer_descriptions, _mapped_mesh, _material_above, _name_zeroed, _not_extruded, _offset, _out_of_sight, _rest,
    _Runs, _shaped, _split,
)
from .rims import _lowered, _mirrors, _name_rim, _name_seam, _rim, _rim_mirrors, _seam, _shading, _unit
from .smoothed import _below


PREVIEW = ("preview", True)  # in the key of a mesh made of a proxy's preview beside those made of its file's own mesh


def describe(scene, meters=1.0, unit=None, convert_modifiers=True, assets=None, views=None, cancel=None,
             files=None, proxy_mode=proxies.BUDGET):
    """The SceneDescription of a reader.scene.Scene; meters is the length of one file unit; convert_modifiers False
    leaves the modifiers Blender has an equivalent for in node.modifiers, unconverted and unreported; assets, the
    scene's reader.assets.AssetTable, names the files of web and IES lights (None: not named); views, the file's
    convert.cameras.SavedViews, picks the scene camera (None: the first camera); cancel, a callable asked before each
    node of both walks and inside the read and description of a large mesh, ends it with Cancelled once it returns
    true; files, a convert.textures.TextureIndex, finds the IES files of VRayIES lights and, with assets, the mesh files
    of VRayProxy and CProxy objects (None: not looked up, a proxy is a placeholder without an issue); proxy_mode, one of
    convert.proxies' BUDGET, PREVIEWS and ALL, says what those are made of."""
    if not (math.isfinite(meters) and meters > 0):
        raise ValueError("meters per unit must be a positive number, not %r" % (meters,))
    check = _raising(cancel)
    t = controllers.Transforms(scene)
    stacks = reader_modifiers.Modifiers(scene)
    desc = SceneDescription(meters, unit)
    stored = unit.meters if unit is not None else meters  # what the file's own numbers are in
    proxy_files = proxies.Lookup(scene, files, assets, stored, proxy_mode) \
        if files is not None and assets is not None else None
    order = []  # the nodes described: all of the walk's but those of a Particle Flow (_not_placed)
    found = {}  # node -> (reader Node, Stack or None), or the ChunkError its record or object stack raised
    shape_of = {}  # base object index -> reader Shape, or the text of the reader's refusal (_shape)
    unbuilt = set()  # curve keys refused for their range (CurveError), named on their first node
    remaining = collections.Counter()  # base object (_stand) -> nodes still to build: its MeshData goes with the last
    for i in scene.walk():
        if check is not None:
            check()
        try:
            node = scene.node(i)
            stack = scene.object_stack(node.object) if node.object is not None else None
            if stack is not None and _not_placed(scene, i, stack.base):
                desc.particle_flow[_class_name(scene, stack.base)] += 1
                continue
            found[i] = (node, stack)
            if stack is not None and stack.base is not None:
                remaining[_stand(proxy_files, stack.base)] += 1
        except ChunkError as exc:
            found[i] = exc
        order.append(i)
    data_of = {}  # base object index -> its convert.stackeval Carrier, or None when there is no mesh (_base_mesh)
    runs = _Runs()  # the runs evaluated per base object, until its last node (_mapped_mesh)
    built = [0]  # face corners the primitives and extrusions made so far
    extrusions = _Extrusions(scene, desc, shape_of, built)  # shared by the shapes' nodes and the mesh lights
    mapped = {}  # UVW Map modifier index -> (Params, gizmo matrix), or None when it is not evaluated
    told = set()  # modifier indices whose conversion issues were named (on the first node only)
    rims = set()  # (Shell modifier index, mesh key) whose rim issues were named
    ranges = {}  # mesh key before its run, and run key -> whether its positions fit single precision (_mapped_mesh)
    layers = {}  # layer object index -> reader Layer, or None when its record cannot be read
    unlit = {}  # light base object index -> why it is not built
    light_params = {}  # light base object index -> its values (convert.lights.read_params)
    emitter_meshes = {}  # V-Ray mesh light base -> its mesh (_emitter_mesh) or why it has none, until its last node
    emitter_refused = {}  # (emitter's light base, node offset) -> why its emitter mesh is not made (MeshError)
    ies_files = ies.Lookup(files) if files is not None else None
    swatches = None  # the scene's swatch rule, read for the first light
    skylights = []  # (node, its name, its values) of each Skylight
    suns = []  # (node, its base object, its values) of each VRaySun
    corona_suns = []  # (node, its values and whether it is hidden) of each CoronaSun
    env, env_issues = environment.read(scene)
    corona_sky = lights.corona_sky(scene, env)
    unseen = {}  # camera base object index -> why it is not built
    camera_params = {}  # camera base object index -> its values (convert.cameras.read_params)
    points = {}  # Point base object index -> its EmptyDisplay, or why its parameters cannot be read (_point)
    booleans = Booleans(scene, stacks, meters, built, check, _base_mesh)
    planes = []  # the NodeDescriptions of the VRayPlanes, built once the rest of the scene is described
    mm = stored * 1000.0  # the thin lens is in the file's own unit
    for i in order:
        if check is not None:
            check()
        local, world = t.local(i), t.world(i)
        kind, key, class_name, modifiers, name, node, layer, base = EMPTY, None, "", (), "", None, None, None
        curve, applied, converted, light, camera, emitter, stack = None, (), (), None, None, None, None
        display, is_plane = None, False
        if isinstance(found[i], ChunkError):  # a damaged node record or object stack: an empty, children placed
            desc.issues.append((i, "node: %s" % found[i]))
        else:
            node, stack = found[i]
            name = node.name
            layer = _layer(scene, node.layer, layers, desc.issues, i)
            base = stack.base if stack is not None else None
            if stack is not None:
                modifiers = tuple(_class_name(scene, m) for m in stack.modifiers)
            if base is not None and shapes.is_shape(scene, base):
                class_name = _class_name(scene, base)
                stage, ext, run, rest = _evaluated(scene, stacks, node, desc.issues, i, True) if stack.modifiers \
                    else ((), None, (), ())
                shaped = _shaped(scene, desc, shape_of, runs, base, stage, i) if stage else None
                done = shaped.done if shaped is not None else ()
                if ext is not None and shaped is not None and shaped.stop is not None:
                    _not_extruded(scene, desc.issues, i, stage[shaped.stop])
                    ext = None
                if ext is not None:
                    offset = _offset(t, i)
                    ran = _extruded(scene, desc, extrusions, runs, mapped, base, ext, run, i, offset, meters, ranges,
                                    shaped)
                    _material_above(scene, rest, desc.issues, i)  # rest: the modifiers above the run
                    rest = _rest(run, ran, rest)
                    _above(scene, rest, desc.issues, i)
                    if ran is not None:  # its modifiers' issues are named on a node whose Extrude is made
                        conv, conv_issues = _converted(scene, rest, meters, offset, told, convert_modifiers)
                        shell, (seam, above) = _rim(conv), _seam(conv)
                        mirrors = _mirrors(conv, seam if shell is None else shell)
                        key = _described(desc, ran, i, name, offset, meters, _shading(conv), check,
                                         shell is not None, mirrors, above, _below(conv))
                if key is not None:
                    kind = MESH
                    moved = above[:desc.meshes[key].lowered]
                    conv = _lowered(conv, seam, moved)
                    converted, more = rules.budget(conv, len(desc.meshes[key].loop_vertices))
                    desc.issues.extend((i, x) for x in conv_issues + more)
                    _name_seam(desc, rims, above, key, i)
                    _name_rim(desc, rims, shell, key, i, check,
                              _rim_mirrors(desc.meshes[key], mirrors, above, _unit(_offset(t, i), meters)))
                    applied, modifiers = _split(scene, stack.modifiers, done + (ext,) + ran.done, conv)
                else:
                    kind, curve = _curve(scene, desc, shape_of, unbuilt, base, i, name, t.offset(i), meters, shaped)
                    if curve is not None and done:
                        applied, modifiers = _split(scene, stack.modifiers, done)
                remaining[base] -= 1
                if not remaining[base]:
                    extrusions.drop(base)
                    runs.drop(base)
            elif base is not None and lights.light_class(scene, base) is not None:
                class_name = _class_name(scene, base)
                if swatches is None:
                    swatches = colors.of_scene(scene)
                light = _light(scene, desc, unlit, light_params, base, i, name, meters, swatches, world, assets,
                               ies_files, corona_sky)
                kind = LIGHT if light is not None else EMPTY
                if base in light_params and lights.is_skylight(light_params[base]):
                    skylights.append((i, name, light_params[base]))
                if base in light_params and lights.is_sun(light_params[base]):
                    suns.append((i, base, light_params[base]))
                if base in light_params and lights.is_corona_sun(light_params[base]):
                    corona_suns.append((i, dict(light_params[base], hidden=_out_of_sight(scene, node))))
                if light is None and base in light_params and lights.is_emitter(light_params[base]):
                    refused = (base, _offset(t, i))
                    if refused in emitter_refused:  # not described again for each node
                        desc.issues.append((i, "light: not built: %s" % emitter_refused[refused]))
                    else:
                        try:
                            key, emitter, converted = _emitter(scene, t, desc, emitter_meshes, light_params[base],
                                                               base, i, name, meters, swatches, built, check, stacks,
                                                               told, convert_modifiers, extrusions)
                        except MeshError as exc:  # single precision, or the corners are spent: nothing of it is written
                            emitter_refused[refused] = str(exc)
                            desc.issues.append((i, "light: not built: %s" % exc))
                        else:
                            if key is not None:
                                kind = MESH
                                if desc.meshes[key].users == [i]:
                                    _name_zeroed(desc, desc.meshes[key], i)
                remaining[base] -= 1
                if not remaining[base]:
                    mesh = emitter_meshes.pop(base, None)
                    if isinstance(mesh, tuple) and not remaining[mesh[0]]:  # a picked shape no node still needs
                        extrusions.drop(mesh[0])
            elif base is not None and cameras.camera_class(scene, base) is not None:
                class_name = _class_name(scene, base)
                camera = _camera(scene, t, desc, unseen, camera_params, base, i, name, meters, mm)
                kind = CAMERA if camera is not None else EMPTY
            elif base is not None and scene.is_a(base, classids.SC_HELPER, classids.POINT):
                class_name = _class_name(scene, base)
                display = _point(scene, desc, points, base, i, meters)
            elif base is not None and scene.is_a(base, classids.SC_GEOMOBJECT, classids.VRAY_PLANE):
                class_name, is_plane = _class_name(scene, base), True
            elif base is not None and is_boolean(scene, base):
                class_name = _class_name(scene, base)
                key, converted = booleans.on_node(desc, node, _offset(t, i), told, convert_modifiers)
                if key is not None:
                    kind = MESH
                    applied, modifiers = _split(scene, stack.modifiers, (), converted)
            elif base is not None:
                class_name = _class_name(scene, base)
                base = _stand(proxy_files, base)
                if base not in data_of:
                    data_of[base] = _base_mesh(scene, desc, base, i, built, check, proxy_files)
                carrier = data_of[base]
                if carrier is not None:
                    _stage, _ext, run, rest = _evaluated(scene, stacks, node, desc.issues, i, False) \
                        if stack.modifiers else ((), None, (), ())
                    offset = _offset(t, i)
                    room = functools.partial(proxy_files.room, base) \
                        if proxy_files is not None and proxy_files.is_proxy(base) else None
                    on_base = functools.partial(_on_base, scene, desc, runs, mapped, ranges, told, i, name, run, rest,
                                                offset, meters, convert_modifiers, check)
                    said = len(desc.issues)
                    made = on_base((base, offset), carrier, room)
                    if made.refused:  # past the budget of the proxies' meshes: made of the file's preview
                        runs.refuse(base, made.ran)
                        data, lines = proxy_files.stand_in(base, check)
                        if data is not None:
                            noted, made = made.issues, None  # the refused mesh's arrays go
                            made = on_base((base, offset, PREVIEW), stackeval.of_base(data, None),
                                           functools.partial(room, stand_in=True))
                            made = made._replace(issues=list(dict.fromkeys(noted + made.issues)))
                            if made.refused:
                                runs.refuse(base, made.ran)
                                lines.append(proxy_files.past_both(base))
                        desc.issues.extend((i, x) for x in lines)
                        desc.issues[said:] = dict.fromkeys(desc.issues[said:])  # what both said of the modifiers
                    ran, key, conv, conv_issues, shell, seam, above, mirrors = made
                    if key is not None:
                        if room is not None:
                            runs.built.add(ran.key)
                        desc.issues.extend((i, x) for x in conv_issues)
                        moved = above[:desc.meshes[key].lowered]
                        converted = _lowered(conv, seam, moved)
                        converted, more = rules.budget(converted, len(desc.meshes[key].loop_vertices))
                        desc.issues.extend((i, x) for x in more)
                        _name_seam(desc, rims, above, key, i)
                        _name_rim(desc, rims, shell, key, i, check,
                                  _rim_mirrors(desc.meshes[key], mirrors, above, _unit(offset, meters)))
                        if ran.done or converted:
                            applied, modifiers = _split(scene, stack.modifiers, ran.done, converted)
                        kind = MESH
                remaining[base] -= 1
                if not remaining[base]:
                    del data_of[base]
                    runs.drop(base)
                    if proxy_files is not None:
                        proxy_files.drop(base)
        if kind == EMPTY and not (base is not None and (scene.is_a(base, classids.SC_HELPER, classids.DUMMY) or
                                                        scene.is_a(base, classids.SC_GEOMOBJECT,
                                                                   classids.TARGET_OBJECT) or base in unlit
                                                        or base in light_params or base in unseen
                                                        or display is not None or is_plane)):
            desc.placeholders[class_name] += 1
        displacements = ()
        if convert_modifiers and stack is not None:
            where = displace.ON_CURVE if kind == CURVE else displace.ON_LIGHT if light is not None \
                or emitter is not None else None if kind == MESH else ON_PLANE if is_plane else displace.NO_MESH
            facts = _displacements(scene, stacks, node.object, stack, env.renderer if env is not None else None)
            desc.issues.extend((i, displace.NOT_APPLIED % (f.class_name, where or f.reason)) for f in facts
                               if where or f.reason)  # the others: displace.wire, which has their maps
            if where is None:
                displacements = tuple(f._replace(diagonal=displace.box_diagonal(
                    desc.meshes[key].positions, meters, _offset(t, i), t.object_world(i))) if f.relative else f
                                      for f in facts)
        flags = {}
        if node is not None:
            render = reader_scene.render_flags(node, None if layer is None else layers[layer])
            flags = dict(hidden=node.hidden, frozen=node.frozen, renderable=bool(render & reader_scene.RENDERABLE),
                         group_head=node.group_head, group_member=node.group_member,
                         cast_shadows=bool(render & reader_scene.CAST_SHADOWS),
                         receive_shadows=bool(render & reader_scene.RECEIVE_SHADOWS))
            if not flags["receive_shadows"] and kind in (MESH, CURVE):
                desc.issues.append((i, NO_RECEIVE))
        desc.nodes.append(NodeDescription(i, name, scene.parent(i), blender_matrix(local, meters),
                                          blender_matrix(world, meters), kind, key, class_name,
                                          determinant3(world) < 0, modifiers, layer, sheared=sheared(local),
                                          curve=curve, applied=applied, converted=converted,
                                          look_at=look_at_description(t.look_at(i)), light=light, camera=camera,
                                          emitter=emitter, displacements=displacements, display=display, **flags))
        if is_plane:
            planes.append(desc.nodes[-1])
    build_planes(desc, t, planes, meters, check)
    desc.render, issues = cameras.render_settings(scene)
    desc.issues.extend((None, "render: %s" % x) for x in issues)
    names = {node.index: node.name or "object %d" % node.index for node in desc.nodes}
    desc.camera, reason, desc.camera_note = cameras.render_camera(
        desc.render, views, [n.index for n in desc.nodes if n.kind == CAMERA], names)
    if reason is not None:
        desc.issues.append((desc.camera, "camera: %s" % reason))
    seen = cameras.rendered_view(desc.render, views)
    unbuilt = seen is not None and seen[1] == cameras.CAMERA_VIEW and (seen[2] is None or seen[2] != desc.camera)
    of_cameras, issues = exposure.expose(scene, env, desc.cameras.values(), camera_params,
                                         seen is not None and seen[1] == cameras.CAMERA_VIEW and not unbuilt)
    desc.issues.extend((i, "camera: %s" % x) for i, x in of_cameras)
    desc.issues.extend((EXPOSURE_CONTROL, x) for x in issues)
    through = next((n.camera for n in desc.nodes if n.index == desc.camera), None)  # its key: (base object, ...)
    desc.exposure, issues = tonemap.read(scene, env, camera_params[through[0]] if through is not None else None,
                                         unbuilt, desc.camera_exposure is not None)
    desc.issues.extend((TONE_MAPPING, x) for x in issues)
    env, more = vraysky.read(scene, env, suns, names, t)
    issues = env_issues + more
    env, more = coronasky.read(scene, env, corona_suns, names, t)
    issues += more
    if swatches is None:
        swatches = colors.of_scene(scene)
    sky, unlit_skies = skylight.source(scene, skylights, env, swatches)
    desc.issues.extend((i, "light: %s" % x) for i, x in unlit_skies)
    desc.world, more = environment.world(desc.dome, env, swatches, sky)
    desc.issues.extend((ENVIRONMENT, "light: %s" % x) for x in issues + more)
    desc.issues.extend((issue.node, "transform: %s" % issue.reason) for issue in t.issues)
    desc.unknown_controllers.update(
        _class_name(scene, issue.controller) if issue.controller is not None else ""
        for issue in t.issues if issue.reason == controllers.UNKNOWN_CLASS)
    desc.layers = _layer_descriptions(scene, layers)
    _selection_sets(scene, desc)
    if proxy_files is not None:
        desc.proxies_missing = proxy_files.missing
        desc.issues.extend((None, x) for x in proxy_files.scene_lines())
    for node in desc.nodes:
        # a converted modifier (SUBSURF, SOLIDIFY, MIRROR) or a Boolean changes a mesh's evaluated shape: its faces are
        # not flattened, so the modifier's result is unchanged (build.objects, maxdrop-0nh.43). A converted displacement
        # is wired after this walk: displace.wire clears the flag for the meshes it reads.
        if node.converted or isinstance(desc.booleans.get(node.index), BooleanDescription):
            for md in meshes_of(desc, node):
                md.flatten_hard = False
    return desc


def _selection_sets(scene, desc):
    """The named selection sets into desc, their members among desc.nodes, with what could not be read of them."""
    placed = {node.index for node in desc.nodes}
    sets, reasons = selsets.read(scene)
    desc.selection_sets = [SelectionSetDescription(s.name or UNNAMED_SET, tuple(i for i in s.nodes if i in placed))
                           for s in sets]
    desc.issues.extend((SELECTION_SETS, x) for x in reasons)


class _Made(collections.namedtuple("_Made", "ran key converted issues shell seam above mirrors")):
    """What _on_base made: ran, the _Ran (None: its positions do not fit single precision); key, the mesh's in
    desc.meshes, None without one; converted and issues, _converted's; shell, seam, above and mirrors, what _rim, _seam
    and _mirrors say of them."""
    __slots__ = ()

    @property
    def refused(self):
        """Whether it has no mesh because room said no."""
        return self.ran is not None and self.key is None


def _on_base(scene, desc, runs, mapped, ranges, told, node, name, run, rest, offset, meters, convert, check, key,
             carrier, room):
    """The _Made of node's mesh on the convert.stackeval Carrier carrier of its base, mesh key key, under the modifiers
    run and rest (_evaluated); room is _described's."""
    ran = _mapped_mesh(scene, desc, runs, mapped, key, carrier, run, node, offset, meters, ranges)
    _material_above(scene, rest, desc.issues, node)  # rest: the modifiers above the run (not a refused run tail)
    rest = _rest(run, ran, rest)
    _above(scene, rest, desc.issues, node)
    if ran is None or ran.carrier is None:
        return _Made(ran, None, (), [], None, None, (), ())
    conv, issues = _converted(scene, rest, meters, offset, told, convert)
    shell, (seam, above) = _rim(conv), _seam(conv)
    mirrors = _mirrors(conv, seam if shell is None else shell)
    key = _described(desc, ran, node, name, offset, meters, _shading(conv), check, shell is not None, mirrors, above,
                     _below(conv), room)
    return _Made(ran, key, conv, issues, shell, seam, above, mirrors)


def _not_placed(scene, i, base):
    """Whether node i, base the object at the bottom of its stack, is a part of a Particle Flow that is only counted.
    One with a child node is placed, or the child would lose its place."""
    entry = scene.entry(base) if base is not None else None
    return entry is not None and classids.is_particle_flow(entry.superclass, entry.class_id) and not scene.children(i)


def _stand(proxy_files, base):
    """The base object whose mesh base object base has, in every table of describe() and in the mesh key: base, or the
    first proxy of its file, flip and scale (convert.proxies)."""
    return base if proxy_files is None else proxy_files.stand(base)


def _base_mesh(scene, desc, base, node, built, check, proxy_files=None):
    """The convert.stackeval Carrier of base object base's mesh (an Editable Mesh, an Editable Poly or a primitive:
    its kind from the class, its order from it: stackeval.order_of; the file of a proxy that proxy_files, a
    convert.proxies.Lookup, finds, and a ProBoolean's stored result: no kind), None when the reader refuses it (an
    issue on node) or reads no mesh of its class."""
    if proxy_files is not None and proxy_files.is_proxy(base):
        data, normals, lines = proxy_files.mesh(base, check)
        desc.issues.extend((node, x) for x in lines)
        if data is None:
            return None
        carrier = stackeval.of_base(data, None)
        if normals is None:
            return carrier
        return carrier._replace(sharp=normal_edges(data.loop_vertices, data.loop_starts, data.loop_totals, *normals,
                                                   check))
    try:
        data = geometry.read_mesh(scene, base, check)
    except geometry.OutOfDate as exc:
        desc.issues.append((node, "compound: not built: %s" % exc))
        return None
    except geometry.GeometryError as exc:
        desc.issues.append((node, "geometry: %s" % exc))
        return None
    if data is not None:  # a class read_mesh reads beside these two: no kind (its order not known, None)
        kind = next((k for cid, k in ((classids.EDITABLE_MESH, stackeval.EDITABLE_MESH),
                                      (classids.EDITABLE_POLY, stackeval.EDITABLE_POLY))
                     if scene.is_a(base, classids.SC_GEOMOBJECT, cid)), None)
        return stackeval.of_base(data, kind)
    if primitives.is_primitive(scene, base):
        data = _primitive(scene, base, desc.issues, node, built)
        return None if data is None else stackeval.of_base(data, stackeval.PRIMITIVE)
    return None


def read(path, meters=None, convert_modifiers=True, files=None, proxy_mode=proxies.BUDGET):
    """The SceneDescription of a .max file. meters None: the file's system unit, 1.0 when it does not say;
    convert_modifiers, files and proxy_mode as describe's."""
    with cfb.CompoundFile(path) as cf:
        sc = reader_scene.Scene.from_file(cf)
        unit = units.system_unit(sc)
        if meters is None:
            meters = unit.meters if unit is not None else 1.0
        return describe(sc, meters, unit, convert_modifiers, reader_assets.AssetTable.from_file(cf),
                        cameras.saved_views(cf), files=files, proxy_mode=proxy_mode)
