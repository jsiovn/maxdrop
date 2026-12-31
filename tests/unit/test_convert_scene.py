# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/scene/, the scene description: no Blender. The smoothing-group rule, the loop reversal
of a mirrored object offset, and every committed fixture against its 3ds Max oracle (order, parents, world
matrices, world bounding boxes, counts, shared meshes, units) and its authoring script (UV channels, smoothing
groups), the shapes' curves against the oracle's knots and segment midpoints.

    python -I -m unittest discover tests
"""
import ast
import collections
import json
import math
import os
import sys
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.convert_scene_support import (  # noqa: E402 (after the loader)
    _described, _name, _oracle, _placed_oracle, _shading, _world_points, BBOX_TOLERANCE, conv, FIXTURES,
    MATRIX_TOLERANCE, numpy, ROOT,
)
from maxdrop_unit_tests.convert_scene_tables_support import (  # noqa: E402
    UV_LAYERS, SHARP_EDGES_POLY_BOX, SHARP_EDGES_EDITABLE_MESH, SHARP_EDGES_TALL_BOX, SHARP_EDGES_OPEN_BOX,
    SHARP_EDGES_SHELL, SHARP_EDGES_EXTRUDE, SHARP_EDGES_UVWMAP, SHARP_EDGES_PRIMITIVES, SHARP_EDGES_CHAMFERS,
    BOOLEANS, COMPOUND_COUNTS, FLAT_MESHES, ONE_FILE_PROXIES, PARTLY_FLAT, PLANE_COUNTS, PLAYED_PROXIES, PROXY_COUNTS,
    PRIMITIVE_CLASSES, PLACEHOLDERS, ISSUES, JOINED, LIGHT_CLASSES, UNBUILT_LIGHTS, EMITTERS, SHARP_EDGES_SMOOTHED,
    SHARP_EDGES_SEGMENTED_BOX, SHARP_EDGES_DEFORM, SHARP_EDGES_TWO_SEGMENT_BOX, SHARP_EDGES_EDITS,
    SHARP_EDGES_CONTEXTS, SHARP_EDGES_EMESH, CURVES_UNDER_EXTRUDE, BUILT_BELOW, SHARP_EDGES_BASES, SHARP_EDGES_FFD_B,
    SHARP_EDGES_FFD_C, SHARP_EDGES_FFD, SHARP_EDGES_XFORM, SHARP_EDGES_SELECT, SHARP_EDGES_EPOLY, SHARP_EDGES_EPOLY_B,
    SHARP_EDGES_REST,
    SHARP_EDGES_SMOOTHED_GRIDS, SHARP_EDGES_FLOORS, SHARP_EDGES_PROXIES, SHARP_EDGES_DETACHED_TOP,
    UNREAD_SHAPES, UNREAD_PRIMITIVES, _shape,
)
from maxdrop_unit_tests.stackeval_support import NOISE_REACH  # noqa: E402


def _run_py_table(name):
    """A module-level table of tests/blender/tables.py, whose package imports bpy: read from its source."""
    return _table(os.path.join(ROOT, "tests", "blender", "tables.py"), name)


def _table(path, name):
    """The literal a module of path assigns to name, read from its source."""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), path)
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in stmt.targets):
            return ast.literal_eval(stmt.value)
    raise AssertionError("no %s in %s" % (name, path))


def _uv_layers(fixture, mesh):
    """UV_LAYERS of one mesh: a fixture's list, or its table per mesh (a mesh not in a plain dict has none)."""
    want = UV_LAYERS[fixture]
    if isinstance(want, collections.defaultdict):
        return want[mesh]
    return want.get(mesh, []) if isinstance(want, dict) else want


EDIT_SPLINE = ["0x00000060", "0x00000000"]  # its ClassID as the oracle writes it
EDIT_SPLINE_REFUSED = _run_py_table("EDIT_SPLINE_REFUSED")  # the base shape is built


def _edited_splines(fixture, o):
    """The splines 3ds Max evaluates for oracle node o of fixture when an Edit Spline that renders is in its stack
    (the oracle's shape is the base shape without modifiers): its sidecar's (tests/fixtures/<fixture>.eval.jsonl:
    per knot pos, in and out, no mid; under a UVW Map, which 3ds Max fills into a mesh, its probed splines), None
    otherwise and under one refused (EDIT_SPLINE_REFUSED)."""
    if o["name"] in EDIT_SPLINE_REFUSED or not any(
            m["class_id"] == EDIT_SPLINE and m["enabled"] and m["enabled_in_renders"] for m in o["modifiers"]):
        return None
    with open(os.path.join(ROOT, "tests", "fixtures", fixture + ".eval.jsonl"), encoding="ascii") as f:
        record = next(r for r in map(json.loads, f) if r and r["name"] == o["name"])
    return (record["eval"] if "splines" in record["eval"] else record["probed"])["splines"]


def _extruded_nodes():
    """(fixture, node name) of every oracle node check_extruded (tests/blender/checks_objects.py) runs on: a shape
    under an Extrude (an Extrude that is off leaves no eval_verts; test_counts_equal_the_oracle holds that rule to the
    node kinds). The tables are keyed by node name: an extruded object with instances would need its mesh's name."""
    return [(_name(p), o["name"]) for p in FIXTURES for o in _oracle(p)["nodes"]
            if _shape(o) is not None and o["eval_verts"] is not None and o["name"] not in CURVES_UNDER_EXTRUDE]


class FixtureTables(unittest.TestCase):
    """Every committed fixture has an entry in the per-fixture tables, here and in tests/blender/tables.py, and every
    extruded object one in tables.py's per-object extrude tables, so a new fixture or object fails the plain suite
    instead of only the Blender run."""

    def _same_names(self, table, where):
        names = {_name(p) for p in FIXTURES}
        self.assertTrue(names)
        self.assertEqual(sorted(names - set(table)), [], "fixtures without an entry in " + where)
        self.assertEqual(sorted(set(table) - names), [], "entries without a fixture in " + where)

    def test_uv_layers_lists_every_fixture(self):
        self._same_names(UV_LAYERS, "UV_LAYERS of tests/unit/convert_scene_tables_support.py")

    def test_blender_run_uv_layers_lists_every_fixture(self):
        self._same_names(_run_py_table("UV_LAYERS"), "UV_LAYERS of tests/blender/tables.py")

    def test_unread_shapes_is_one_table(self):
        self.assertEqual(_run_py_table("UNREAD_SHAPES"), UNREAD_SHAPES)
        self.assertEqual(_table(os.path.join(ROOT, "tests", "smoke_import.py"), "UNREAD_SHAPES"), UNREAD_SHAPES)

    def test_unread_primitives_is_one_table(self):
        self.assertEqual(_run_py_table("UNREAD_PRIMITIVES"), UNREAD_PRIMITIVES)

    def test_blender_run_extrude_tables_list_every_extruded_object(self):
        nodes = _extruded_nodes()
        names = {n for _f, n in nodes}
        self.assertTrue(names)
        self.assertEqual(len(names), len(nodes), "extruded node names repeat across fixtures: " + str(nodes))
        for table in ("EXTRUDE_EULER", "EXTRUDE_SHARP_EDGES"):  # indexed by check_extruded
            keys = set(_run_py_table(table))
            self.assertEqual(sorted(names - keys), [], "extruded objects without an entry in %s of "
                             "tests/blender/tables.py" % table)
            self.assertEqual(sorted(keys - names), [], "entries without an extruded object in %s of "
                             "tests/blender/tables.py" % table)
        self.assertEqual(_run_py_table("EXTRUDE_SHARP_EDGES"), SHARP_EDGES_EXTRUDE,
                         "EXTRUDE_SHARP_EDGES of tests/blender/tables.py differs from SHARP_EDGES_EXTRUDE")
        uv = _run_py_table("EXTRUDE_UV_LAYERS")  # read with .get(name, []): no entry is no UV layer
        self.assertEqual(sorted(set(uv) - names), [], "entries without an extruded object in EXTRUDE_UV_LAYERS "
                         "of tests/blender/tables.py")
        for fixture, name in nodes:
            self.assertEqual(uv.get(name, []), _uv_layers(fixture, name),
                             "%s: EXTRUDE_UV_LAYERS of tests/blender/tables.py differs from UV_LAYERS" % name)


@unittest.skipIf(numpy is None, "numpy missing")
class Fixtures(unittest.TestCase):
    """Every committed fixture against its 3ds Max oracle."""

    @classmethod
    def setUpClass(cls):
        cls.cases = [(_name(p), _described(p), _placed_oracle(p)) for p in FIXTURES]

    def test_units_follow_the_file(self):
        meters = {name: desc.meters for name, desc, _o in self.cases}
        self.assertEqual(meters["units_mm"], 0.001)
        self.assertEqual(meters["units_cm"], 0.01)
        self.assertEqual(meters["units_in"], 0.0254)
        self.assertEqual(meters["box_poly_standard"], 0.001)

    def test_order_names_and_parents_equal_the_oracle(self):
        for name, desc, oracle in self.cases:
            position = {n["handle"]: k for k, n in enumerate(oracle["nodes"])}
            ours = {node.index: k for k, node in enumerate(desc.nodes)}
            self.assertEqual([n.name for n in desc.nodes], [n["name"] for n in oracle["nodes"]], name)
            self.assertEqual([None if n.parent is None else ours[n.parent] for n in desc.nodes],
                             [None if n["parent"] is None else position[n["parent"]] for n in oracle["nodes"]],
                             name)

    def test_a_node_not_described_is_counted(self):
        """The nodes the oracles hold beside those the tests here pair with: as many as the description counts."""
        for path, (name, desc, oracle) in zip(FIXTURES, self.cases):
            self.assertEqual(sum(desc.particle_flow.values()), len(_oracle(path)["nodes"]) - len(oracle["nodes"]), name)

    def test_world_matrices_equal_the_oracle(self):
        for name, desc, oracle in self.cases:
            for node, o in zip(desc.nodes, oracle["nodes"]):
                w = node.world
                rows = [[w[c][r] for c in range(3)] for r in range(3)] + [[w[c][3] / desc.meters for c in range(3)]]
                expected = [o["transform"][k:k + 3] for k in range(0, 12, 3)]
                for got_row, want_row in zip(rows, expected):
                    for got, want in zip(got_row, want_row):
                        self.assertAlmostEqual(got, want, delta=MATRIX_TOLERANCE, msg="%s %s" % (name, node.name))

    def test_local_matrices_compose_to_the_world(self):
        for name, desc, _o in self.cases:
            by_index = {n.index: n for n in desc.nodes}
            for node in desc.nodes:
                m = numpy.asarray(node.matrix)
                if node.parent is not None:
                    m = numpy.asarray(by_index[node.parent].world) @ m
                numpy.testing.assert_allclose(m, numpy.asarray(node.world), atol=1e-9, err_msg=name)

    def test_world_bounding_boxes_equal_the_oracle(self):
        for name, desc, oracle in self.cases:
            for node, o in zip(desc.nodes, oracle["nodes"]):
                # the oracle's box is after every modifier: a UVW Map left as it is moves nothing
                if node.kind != conv.MESH or any(m != "UVW Map" for m in node.modifiers) or node.converted or \
                        (o["modifiers"] and not node.applied) or node.emitter is not None:
                    continue
                if node.name in PLAYED_PROXIES or node.name in PLANE_COUNTS or node.name in BOOLEANS:
                    continue
                if any(not m["enabled_in_views"] for m in o["modifiers"]):  # the oracle's box is the viewport's
                    continue  # test_modifier_switches.py
                p = _world_points(node, desc.meshes[node.mesh]) / desc.meters
                # under an approximated Noise: each side within the Noise's reach (its pattern is not 3ds Max's)
                reach = NOISE_REACH.get(node.name) if name == "stack_noise" else None
                tolerance = numpy.asarray(reach or (0.0, 0.0, 0.0)) + BBOX_TOLERANCE
                for got, want in ((p.min(axis=0), o["bbox_min"]), (p.max(axis=0), o["bbox_max"])):
                    self.assertTrue((numpy.abs(got - numpy.asarray(want)) <= tolerance).all(),
                                    "%s %s: %s vs %s" % (name, node.name, got.tolist(), want))

    def test_unread_shapes_are_those_no_shape_is_made_of(self):
        """A class MaxDrop reads leaves UNREAD_SHAPES: its checks would not run."""
        unread = {tuple(o["base_class_id"]) for _name, desc, oracle in self.cases
                  for node, o in zip(desc.nodes, oracle["nodes"]) if o["shape"] is not None and node.kind == conv.EMPTY}
        self.assertEqual(unread, UNREAD_SHAPES)

    def test_unread_primitives_are_those_no_mesh_is_made_of(self):
        """A node MaxDrop builds leaves UNREAD_PRIMITIVES: its checks would not run."""
        unread = {o["name"] for _name, desc, oracle in self.cases for node, o in zip(desc.nodes, oracle["nodes"])
                  if tuple(o["base_class_id"] or ()) in PRIMITIVE_CLASSES and node.kind == conv.EMPTY}
        self.assertEqual(unread, UNREAD_PRIMITIVES)

    def test_counts_equal_the_oracle(self):
        for name, desc, oracle in self.cases:
            for node, o in zip(desc.nodes, oracle["nodes"]):
                extruded = _shape(o) is not None and o["eval_verts"] is not None \
                    and o["name"] not in CURVES_UNDER_EXTRUDE  # an Extrude on the shape
                primitive = tuple(o["base_class_id"]) in PRIMITIVE_CLASSES and o["name"] not in UNREAD_PRIMITIVES
                light = tuple(o["base_class_id"] or ()) in LIGHT_CLASSES and o["name"] not in UNBUILT_LIGHTS | EMITTERS
                unmeshed = {**PROXY_COUNTS, **COMPOUND_COUNTS, **PLANE_COUNTS}.get(o["name"])
                kind = conv.MESH if o["base_verts"] is not None or extruded or primitive or unmeshed is not None or \
                    o["name"] in EMITTERS else \
                    conv.CURVE if _shape(o) else conv.LIGHT if light else \
                    conv.CAMERA if o["camera"] is not None else conv.EMPTY
                self.assertEqual(node.kind, kind, "%s %s" % (name, node.name))
                self.assertEqual(node.emitter is not None, o["name"] in EMITTERS, "%s %s" % (name, node.name))
                if node.kind == conv.MESH and node.emitter is None:
                    md = desc.meshes[node.mesh]
                    if unmeshed is not None:
                        self.assertEqual((len(md.positions), len(md.loop_starts)), unmeshed,
                                         "%s %s" % (name, node.name))
                    elif o["name"] in BUILT_BELOW:
                        self.assertEqual((len(md.positions), int((md.loop_totals - 2).sum())),
                                         BUILT_BELOW[o["name"]], "%s %s" % (name, node.name))
                    elif name in JOINED and any(c.kind == "SUBSURF" for c in node.converted):
                        pass  # its triangles joined: test_polygons.py, test_displace_rules.py
                    elif primitive and o["modifiers"] and not node.applied:  # 3ds Max's counts after the TurboSmooth
                        self.assertTrue(node.converted, "%s %s" % (name, node.name))
                    elif extruded or primitive:  # 3ds Max's counts are of triangles, after converted modifiers
                        if not node.converted:
                            self.assertEqual((len(md.positions), int((md.loop_totals - 2).sum())),
                                             (o["eval_verts"], o["eval_faces"]), "%s %s" % (name, node.name))
                    elif not node.modifiers and ("Edit Mesh" in node.applied
                                                 or ("Edit Poly" in node.applied and not node.converted)):
                        # 3ds Max's counts are of triangles, as the edit left them (an Edit Poly's delete)
                        self.assertEqual((len(md.positions), int((md.loop_totals - 2).sum())),
                                         (o["eval_verts"], o["eval_faces"]), "%s %s" % (name, node.name))
                    else:
                        self.assertEqual((len(md.positions), len(md.loop_starts)), (o["base_verts"], o["base_faces"]),
                                         "%s %s" % (name, node.name))
                    self.assertEqual(int(md.loop_totals.sum()), len(md.loop_vertices))

    def test_shared_meshes_equal_the_oracle_instances(self):
        """The nodes sharing a base object, or the file of a VRayProxy, and the same object offset share one mesh (the
        offset is baked)."""
        for name, desc, oracle in self.cases:
            handle = {node.index: o["handle"] for node, o in zip(desc.nodes, oracle["nodes"])}
            by_handle = {o["handle"]: o for o in oracle["nodes"]}

            def offset(o):
                return o["offset_pos"], o["offset_rot"], o["offset_scale"]

            shading = {o["handle"]: _shading(node) for node, o in zip(desc.nodes, oracle["nodes"])}
            for node, o in zip(desc.nodes, oracle["nodes"]):
                if node.kind == conv.MESH:
                    # a converted smoother's shading is the mesh's own: an instance without it has another mesh
                    one_file = next((g for g in ONE_FILE_PROXIES if o["name"] in g), ())
                    alike = [n["handle"] for n in oracle["nodes"]
                             if n["handle"] in o["instances"] or n["name"] in one_file]
                    want = [h for h in alike if offset(by_handle[h]) == offset(o)
                            and shading[h] == shading[o["handle"]]]
                    self.assertEqual(sorted(handle[u] for u in desc.meshes[node.mesh].users), sorted(want),
                                     "%s %s" % (name, node.name))

    def test_rotated_pivot_leaves_the_object_in_place(self):
        """modifier_pivot: FixtureBent's pivot alone is turned 30 degrees about Z. Its baked base mesh is the
        source's, moved by the 30 units between the two nodes: the offset rotation undoes the pivot's."""
        desc = dict((n, d) for n, d, _o in self.cases)["modifier_pivot"]
        by_name = {n.name: n for n in desc.nodes}
        src, bent = by_name["FixtureSource"], by_name["FixtureBent"]
        self.assertNotEqual(src.mesh, bent.mesh)
        self.assertIsNotNone(bent.mesh[1])
        a = _world_points(src, desc.meshes[src.mesh]) / desc.meters
        b = _world_points(bent, desc.meshes[bent.mesh]) / desc.meters - [30, 0, 0]
        numpy.testing.assert_allclose(b, a, atol=BBOX_TOLERANCE)

    def test_instances_share_one_mesh_and_the_copy_has_its_own(self):
        desc = dict((n, d) for n, d, _o in self.cases)["instances"]
        self.assertEqual(len(desc.meshes), 2)
        self.assertEqual(sorted(len(md.users) for md in desc.meshes.values()), [1, 4])

    def test_mirrored_flag(self):
        desc = dict((n, d) for n, d, _o in self.cases)["hierarchy"]
        self.assertEqual([n.name for n in desc.nodes if n.mirrored], ["FixtureLeaf"])

    def test_object_offset_is_baked_into_the_mesh(self):
        desc = dict((n, d) for n, d, _o in self.cases)["hierarchy"]
        root = desc.nodes[0]
        self.assertEqual(root.name, "FixtureRoot")
        self.assertIsNotNone(root.mesh[1])
        self.assertIsNone(desc.nodes[2].mesh[1])  # FixtureLeaf: no offset

    def test_uv_layers_follow_the_map_channels(self):
        for name, desc, _o in self.cases:
            for md in desc.meshes.values():
                want = _uv_layers(name, md.name)
                self.assertEqual([n for n, _uv in md.uv_layers], want, name)
                for _n, uv in md.uv_layers:
                    self.assertEqual(uv.shape, (len(md.loop_vertices), 2))
                    self.assertEqual(uv.dtype, numpy.float32)

    def test_sharp_edges_from_smoothing_groups(self):
        for name, desc, _o in self.cases:
            want = {"editable_mesh": SHARP_EDGES_EDITABLE_MESH,
                    "modifier_pivot": SHARP_EDGES_TALL_BOX, "uvwmap": 28,
                    "stack_shell": SHARP_EDGES_OPEN_BOX, "vray_mesh_light": 0,
                    "stack_deform": SHARP_EDGES_SEGMENTED_BOX,
                    "stack_edits": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "stack_contexts": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "stack_bases": SHARP_EDGES_TWO_SEGMENT_BOX,
                    # but the Smooth Sub nodes (SHARP_EDGES_SELECT)
                    "stack_select": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "stack_emesh": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "stack_ffd": SHARP_EDGES_SEGMENTED_BOX,
                    "stack_ffd_b": SHARP_EDGES_SEGMENTED_BOX,
                    "stack_ffd_c": SHARP_EDGES_SEGMENTED_BOX,
                    "stack_xform": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "stack_epoly": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "stack_rest": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "stack_noise": SHARP_EDGES_SEGMENTED_BOX,
                    "stack_smoothed": 0,
                    "stack_smoothed_caps": 0,
                    "stack_soft": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "stack_rest_b": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "displacement_corona": SHARP_EDGES_DETACHED_TOP,
                    "stack_epoly_b": SHARP_EDGES_TWO_SEGMENT_BOX}.get(name, SHARP_EDGES_POLY_BOX)
            for md in desc.meshes.values():
                if name in ("primitives", "primitives_2017"):  # FixtureBox is a name of other fixtures too
                    want = SHARP_EDGES_PRIMITIVES[md.name]
                want_here = SHARP_EDGES_SMOOTHED.get(md.name, SHARP_EDGES_EXTRUDE.get(
                    md.name, SHARP_EDGES_UVWMAP.get(md.name, want)))
                if name in ("parametric_objects", "chamfers"):
                    want_here = SHARP_EDGES_CHAMFERS.get(md.name, want_here)
                if name == "stack_shell":
                    want_here = SHARP_EDGES_SHELL.get(md.name, want_here)
                if name == "stack_deform":
                    want_here = SHARP_EDGES_DEFORM.get(md.name, want_here)
                if name == "stack_edits":
                    want_here = SHARP_EDGES_EDITS.get(md.name, want_here)
                if name == "stack_bases":
                    want_here = SHARP_EDGES_BASES.get(md.name, want_here)
                if name == "stack_contexts":
                    want_here = SHARP_EDGES_CONTEXTS.get(md.name, want_here)
                if name == "stack_ffd_b":
                    want_here = SHARP_EDGES_FFD_B.get(md.name, want_here)
                if name == "stack_ffd_c":
                    want_here = SHARP_EDGES_FFD_C.get(md.name, want_here)
                if name == "stack_select":
                    want_here = SHARP_EDGES_SELECT.get(md.name, want_here)
                if name == "stack_emesh":
                    want_here = SHARP_EDGES_EMESH.get(md.name, want_here)
                if name == "stack_ffd":
                    want_here = SHARP_EDGES_FFD.get(md.name, want_here)
                if name == "stack_xform":
                    want_here = SHARP_EDGES_XFORM.get(md.name, want_here)
                if name == "stack_epoly":
                    want_here = SHARP_EDGES_EPOLY.get(md.name, want_here)
                if name == "stack_epoly_b":
                    want_here = SHARP_EDGES_EPOLY_B.get(md.name, want_here)
                if name == "stack_smoothed":
                    want_here = SHARP_EDGES_SMOOTHED_GRIDS.get(md.name, want_here)
                if name == "stack_rest":
                    want_here = SHARP_EDGES_REST.get(md.name, want_here)
                want_here = SHARP_EDGES_FLOORS.get(md.name, want_here)
                want_here = SHARP_EDGES_PROXIES.get(md.name, want_here)
                self.assertEqual(len(md.sharp_edges), want_here, "%s %s" % (name, md.name))
                if md.name in PARTLY_FLAT:
                    self.assertEqual(int(md.sharp_faces.sum()), PARTLY_FLAT[md.name], md.name)
                    continue
                # an unsmoothed GeoSphere has no smoothing group: every face flat
                self.assertEqual(bool(md.sharp_faces.any()), md.name in FLAT_MESHES, "%s %s" % (name, md.name))
                if md.name in FLAT_MESHES:
                    self.assertTrue(md.sharp_faces.all(), name)

    def test_placeholders(self):
        for name, desc, _o in self.cases:
            # the group head is a Dummy: converted, an empty
            self.assertEqual(dict(desc.placeholders), PLACEHOLDERS.get(name, {}), name)
            self.assertEqual(sorted(r for _i, r in desc.issues), ISSUES.get(name, []), name)
            self.assertEqual(dict(desc.unknown_controllers), {}, name)
        desc = dict((n, d) for n, d, _o in self.cases)["layers_flags"]
        head = next(n for n in desc.nodes if n.kind == conv.EMPTY)
        self.assertEqual((head.name, head.class_name, head.mesh), ("FixtureGroup", "Dummy", None))

    def test_flags_and_layers_equal_the_oracle(self):
        for name, desc, oracle in self.cases:
            names = {la.index: la.name for la in desc.layers}
            used = []
            for node, o in zip(desc.nodes, oracle["nodes"]):
                self.assertEqual((node.hidden, node.frozen, node.renderable, names[node.layer]),
                                 (o["hidden"], o["frozen"], o["renderable"], o["layer"]), o["name"])
                self.assertEqual((node.cast_shadows, node.receive_shadows), (o["cast_shadows"], o["receive_shadows"]),
                                 o["name"])
                if o["layer"] not in used:
                    used.append(o["layer"])
            parents = {la["name"]: la["parent"] for la in oracle["layers"]}
            for layer in list(used):  # a parent layer is kept, nodes or not
                while parents[layer] is not None and parents[layer] not in used:
                    layer = parents[layer]
                    used.append(layer)
            # the Layer Manager's order: every fixture makes a parent layer before its children, so it is also the
            # converter's parents-first order (test_a_parent_listed_later_is_moved_before_its_child covers the other)
            order = [la["name"] for la in oracle["layers"]]
            self.assertEqual([la.name for la in desc.layers], sorted(used, key=order.index), name)
            flags = {la["name"]: (la["hidden"], la["frozen"], la["renderable"], la["parent"])
                     for la in oracle["layers"]}
            by_index = {la.index: la for la in desc.layers}

            def inherited(la, flag):  # the oracle's hidden and frozen hold for the layers below too (layers_nested)
                while la is not None:
                    if getattr(la, flag):
                        return True
                    la = by_index.get(la.parent)
                return False
            for la in desc.layers:
                parent = None if la.parent is None else names[la.parent]
                self.assertEqual((inherited(la, "hidden"), inherited(la, "frozen"), la.renderable, parent),
                                 flags[la.name], la.name)

    def test_layers_flags_organisation(self):
        desc = dict((n, d) for n, d, _o in self.cases)["layers_flags"]
        self.assertEqual([la.name for la in desc.layers], ["FixtureLayerA", "FixtureLayerB"])
        by_name = {n.name: n for n in desc.nodes}
        self.assertEqual([k for k, n in by_name.items() if n.hidden], ["FixtureHidden"])
        self.assertEqual([k for k, n in by_name.items() if not n.renderable], ["FixtureNoRender"])
        self.assertEqual([k for k, n in by_name.items() if not n.cast_shadows], ["FixtureNoCastShadow"])
        self.assertEqual([k for k, n in by_name.items() if not n.receive_shadows], ["FixtureNoReceiveShadow"])
        self.assertEqual(desc.issues, [(by_name["FixtureNoReceiveShadow"].index, conv.NO_RECEIVE)])
        self.assertEqual([k for k, n in by_name.items() if n.group_head], ["FixtureGroup"])
        head = by_name["FixtureGroup"].index
        self.assertEqual(sorted(k for k, n in by_name.items() if n.group_member),
                         sorted(k for k, n in by_name.items() if n.parent == head))
        self.assertEqual(len([n for n in desc.nodes if n.parent == head]), 2)

    def test_layers_more_organisation(self):
        """The layer flags live on the layers, not on their nodes; a parent layer without a node is kept."""
        desc = dict((n, d) for n, d, _o in self.cases)["layers_more"]
        names = {la.index: la.name for la in desc.layers}
        self.assertEqual([(la.name, la.hidden, la.frozen, la.renderable, names.get(la.parent)) for la in desc.layers],
                         [("0", False, False, True, None), ("FixtureHiddenLayer", True, False, True, None),
                          ("FixtureFrozenLayer", False, True, True, None),
                          ("FixtureNoRenderLayer", False, False, False, None),
                          ("FixtureParentLayer", False, False, True, None),
                          ("FixtureChildLayer", False, False, True, "FixtureParentLayer"),
                          ("FixtureLäyer中", False, False, True, None)])
        by_name = {n.name: n for n in desc.nodes}
        self.assertEqual([k for k, n in by_name.items() if n.hidden], ["FixtureHiddenParent"])
        self.assertEqual([k for k, n in by_name.items() if n.frozen], ["FixtureFrozen"])
        self.assertTrue(all(n.renderable for n in desc.nodes))
        self.assertEqual(by_name["FixtureVisibleChild"].parent, by_name["FixtureHiddenParent"].index)
        self.assertEqual(names[by_name["FixtureNested"].layer], "FixtureChildLayer")

    def test_layers_render_organisation(self):
        """Rendering Control By Layer: a By Layer node renders, casts and receives as its own layer says (its own
        flags off on FixtureByLayerOwnOff, a parent layer with all three off above FixtureByLayerChild); a By Object
        node on the same layer keeps its own."""
        desc = dict((n, d) for n, d, _o in self.cases)["layers_render"]
        by_name = {n.name: n for n in desc.nodes}
        got = {k: (n.renderable, n.cast_shadows, n.receive_shadows) for k, n in by_name.items()}
        self.assertEqual(got, {"FixtureByLayerNoCast": (True, False, True),
                               "FixtureByObjectOnNoCast": (True, True, True),
                               "FixtureByLayerNoReceive": (True, True, False),
                               "FixtureByLayerNoRender": (False, True, True),
                               "FixtureByObjectOnNoRender": (True, True, True),
                               "FixtureByLayerOwnOff": (True, True, True),
                               "FixtureByLayerChild": (True, True, True)})
        self.assertEqual(desc.issues, [(by_name["FixtureByLayerNoReceive"].index, conv.NO_RECEIVE)])

    def test_curves_equal_the_oracle(self):
        """Every shape node's curve: splines, points and cyclic flags as 3ds Max converts the shape, each segment's
        Bezier midpoint where 3ds Max interpolates it (straight segments included), resolution and bevel."""
        for name, desc, oracle in self.cases:
            for node, o in zip(desc.nodes, oracle["nodes"]):
                if _shape(o) is None or node.kind == conv.MESH:  # an extruded shape is a mesh
                    self.assertIsNone(node.curve)
                    continue
                label = "%s %s" % (name, node.name)
                cd = desc.curves[node.curve]
                self.assertIn(node.index, cd.users, label)
                self.assertIsNone(node.curve[1], label)  # no object offset in the fixtures: object space = curve's
                want = _edited_splines(name, o) or o["shape"]["splines"]
                self.assertEqual([(len(sp.points), sp.cyclic) for sp in cd.splines],
                                 [(len(w["knots"]), w["closed"]) for w in want], label)
                for sp, w in zip(cd.splines, want):
                    n = len(sp.points)
                    for k, knot in enumerate(w["knots"]):
                        numpy.testing.assert_allclose(numpy.asarray(sp.points[k]) / desc.meters, knot["pos"],
                                                      atol=1e-4, err_msg=label)
                        if "mid" not in knot:  # the sidecar: curved segments, whose handles are the vectors
                            numpy.testing.assert_allclose(numpy.asarray([sp.left[k], sp.right[k]]) / desc.meters,
                                                          [knot["in"], knot["out"]], atol=1e-4, err_msg=label)
                            continue
                        if knot["mid"] is None:
                            continue
                        j = (k + 1) % n
                        mid = (numpy.asarray(sp.points[k]) + 3 * numpy.asarray(sp.right[k]) +
                               3 * numpy.asarray(sp.left[j]) + numpy.asarray(sp.points[j])) / 8 / desc.meters
                        numpy.testing.assert_allclose(mid, knot["mid"], atol=1e-4, err_msg="%s knot %d" % (label, k))
                s = o["shape"]
                # steps are null on a Helix, which has none: straight segments
                self.assertEqual(cd.resolution, conv.ADAPTIVE if s["adaptive"] else (s["steps"] or 0) + 1, label)
                if s["renderable"] and s["rectangular"]:
                    self.assertEqual(cd.bevel_depth, 0.0, label)
                    x, y = s["width"] / 2 * desc.meters, s["length"] / 2 * desc.meters
                    numpy.testing.assert_allclose(sorted(numpy.hypot(*numpy.transpose(cd.section))),
                                                  [math.hypot(x, y)] * 4, rtol=1e-9, err_msg=label)
                elif s["renderable"]:
                    self.assertAlmostEqual(cd.bevel_depth, s["thickness"] / 2 * desc.meters, places=9)
                    self.assertEqual(cd.bevel_resolution, (s["sides"] - 4) // 2, label)
                    self.assertIsNone(cd.section, label)
                else:
                    self.assertEqual((cd.bevel_depth, cd.section), (0.0, None), label)

    def test_shapes_are_not_placeholders(self):
        desc = dict((n, d) for n, d, _o in self.cases)["shapes"]
        self.assertEqual([n.kind for n in desc.nodes], [conv.CURVE] * 13 + [conv.MESH])
        self.assertEqual(len(desc.curves), 13)
        line = next(n for n in desc.nodes if n.name == "FixtureLine")
        self.assertEqual(desc.curves[line.curve].bevel_resolution, 2)  # 8 sides

    def test_rectangular_sections(self):
        """FixtureSection (width 4, length 1, angle 30): the corners of 3ds Max's render mesh at its first point,
        (Y, Z) = (-1.48205, 1.43301), (1.98205, -0.566987), ..., in Blender's profile, whose x is the line's -Y."""
        desc = dict((n, d) for n, d, _o in self.cases)["shapes_more"]
        by_name = {n.name: desc.curves[n.curve] for n in desc.nodes if n.kind == conv.CURVE}
        m = desc.meters
        numpy.testing.assert_allclose(by_name["FixtureSection"].section,
                                      numpy.array([(1.48205, 1.43301), (-1.98205, -0.566987), (-1.48205, -1.43301),
                                                   (1.98205, 0.566987)]) * m, atol=1e-5 * m)
        loop = by_name["FixtureSectionLoop"].section
        numpy.testing.assert_allclose(loop, numpy.array([(1.5, 0.75), (-1.5, 0.75), (-1.5, -0.75), (1.5, -0.75)]) * m,
                                      atol=1e-12)
        self.assertEqual(sum(1 for cd in desc.curves.values() if cd.section is not None), 2)

    def test_fixture_spline_material_ids(self):
        """shapes_more: FixtureCurveIds' splines at IDs 2 and 1, FixtureCurveMixed's at 2, 1, 1 (zero-based 1 and 0);
        every other curve at ID 1."""
        desc = dict((n, d) for n, d, _o in self.cases)["shapes_more"]
        got = {n.name: [(sd.material, sd.material_ids) for sd in desc.curves[n.curve].splines]
               for n in desc.nodes if n.kind == conv.CURVE}
        self.assertEqual(got.pop("FixtureCurveIds"), [(1, (1,)), (0, (0,))])
        self.assertEqual(got.pop("FixtureCurveMixed"), [(1, (1, 0))])
        names = {n.index: n.name for n in desc.nodes}  # the mixed spline's issue comes from convert.materials
        self.assertEqual([r for i, r in desc.issues if names.get(i, "").startswith("FixtureCurve")], [])
        self.assertEqual({sp for v in got.values() for sp in v}, {(0, (0,))})

    def test_material_indices_from_the_reader(self):
        desc = dict((n, d) for n, d, _o in self.cases)["box_poly_standard"]
        md = next(iter(desc.meshes.values()))
        self.assertEqual(sorted(md.material_indices.tolist()), [0, 1, 2, 3, 4, 5])
        self.assertEqual(md.material_indices.dtype, numpy.int32)


if __name__ == "__main__":
    unittest.main()
