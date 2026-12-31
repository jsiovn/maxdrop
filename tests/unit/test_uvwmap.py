# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/uvwmap.py, the UVW Map modifier: no Blender. Every node of every fixture whose oracle
dumps an evaluated map channel (eval_maps) and whose whole stack MaxDrop evaluates: per triangle corner of 3ds Max's
mesh, matched to the face corner of the built mesh by world position and face normal, U and V within 1e-4 (planar,
box) or 1e-3 (cylindrical, spherical: U up to whole units per face, which show the same image, the poles left out; on
uvwmap_pole every corner, the poles included, in 3ds Max's own turn), and W the same way through the modifier alone;
the parameters as the fixture script set them; what is not evaluated (shrink-wrap, a UVW Map above a Bend, a
switched-off one) keeps the stored channel; damaged and hostile parameters.

    python -I -m unittest discover tests
"""
import glob
import importlib
import os
import sys
import types
import unittest
from unittest import mock

try:
    import numpy
except ImportError:  # optional here: CI installs it, Blender ships it
    numpy = None

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
FIXTURE = os.path.join(FIXTURES, "uvwmap.max")
TOLERANCE = {"planar": 1e-4, "box": 1e-4, "cylindrical": 1e-3, "spherical": 1e-3}
POSITION_TOLERANCE = 1e-3  # the oracle keeps 6 significant digits
POLE = 1e-3  # a spherical corner this close to v = 0 or 1 (before tiling) has no angle to compare
# uvwmap_pole's nodes whose axis vertices are pushed past the bound: no pole, the angle
PUSHED_OFF = ("FixtureUVWPoleOff", "FixtureUVWPoleDiagonal", "FixtureUVWPoleSphereOff", "FixtureUVWPoleSphereTall")

_PKG = "maxdrop_convert_test"  # the same package as test_convert_scene: the add-on's __init__ never runs
if _PKG not in sys.modules:
    _pkg = types.ModuleType(_PKG)
    _pkg.__path__ = [os.path.join(ROOT, "maxdrop")]
    sys.modules[_PKG] = _pkg
conv = importlib.import_module(_PKG + ".convert.scene")
uvwmap = importlib.import_module(_PKG + ".convert.uvwmap")
report = importlib.import_module(_PKG + ".convert.report")
cfb = importlib.import_module(_PKG + ".reader.cfb")
classids = importlib.import_module(_PKG + ".reader.classids")
controllers = importlib.import_module(_PKG + ".reader.controllers")
geometry = importlib.import_module(_PKG + ".reader.geometry")
pblock = importlib.import_module(_PKG + ".reader.pblock")
reader_modifiers = importlib.import_module(_PKG + ".reader.modifiers")
reader_scene = importlib.import_module(_PKG + ".reader.scene")
_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.convert_scene_support import _placed_oracle  # noqa: E402 (after the loader)
from maxdrop_unit_tests.stackeval_support import NOISE_REACH  # noqa: E402 (after the loader)

# From tools/fixtures/uvwmap.ms: (type, U V W tile, U V W flip, cap, length width height, alignment, channel,
# real-world) of each node's UVW Maps, bottom first.
PARAMS = {
    "FixtureUVWPlanar": [("planar", (1, 1, 1), (0, 0, 0), 0, (20, 30, 10), 2, 1, 0)],
    "FixtureUVWGizmo": [("planar", (2, 3, 1.5), (1, 0, 0), 0, (17, 23, 13), 2, 2, 0)],
    "FixtureUVWBox": [("box", (1, 1, 1), (0, 1, 0), 0, (17, 23, 13), 2, 1, 0)],
    "FixtureUVWCyl": [("cylindrical", (1, 1, 2), (0, 0, 1), 1, (16, 16, 16), 2, 1, 0)],
    "FixtureUVWCylAxisX": [("cylindrical", (1, 1, 1), (0, 0, 0), 1, (17, 23, 13), 0, 1, 0)],
    "FixtureUVWSphere": [("spherical", (2, 1, 1), (0, 0, 0), 0, (16, 16, 16), 2, 1, 0)],
    "FixtureUVWAxisY": [("planar", (1, 1, 1), (0, 0, 0), 0, (20, 30, 10), 1, 1, 0)],
    "FixtureUVWRealWorld": [("planar", (1, 4, 1), (0, 0, 0), 0, (7, 60, 3), 2, 1, 1)],
    "FixtureUVWSharedA": [("planar", (1, 1, 1), (0, 0, 0), 0, (25, 65, 25), 2, 1, 0)],
    "FixtureUVWSharedB": [("planar", (1, 1, 1), (0, 0, 0), 0, (25, 65, 25), 2, 1, 0)],
    "FixtureUVWExtrude": [("box", (1, 1, 1), (0, 0, 0), 0, (30, 40, 25), 2, 1, 0)],
    "FixtureUVWTwo": [("planar", (1, 1, 1), (0, 0, 0), 0, (20, 30, 10), 2, 1, 0),
                      ("spherical", (1, 1, 1), (0, 0, 0), 0, (20, 30, 10), 0, 3, 0)],
    "FixtureUVWShrink": [("shrink-wrap", (1, 1, 1), (0, 0, 0), 0, (20, 30, 10), 2, 1, 0)],
    "FixtureUVWOff": [("planar", (1, 1, 1), (0, 0, 0), 0, (5, 5, 10), 2, 1, 0)],
    "FixtureUVWAboveBend": [("cylindrical", (1, 1, 1), (0, 0, 0), 0, (20, 34.835, 11.696), 2, 1, 0)],
}
NOT_EVALUATED = ("FixtureUVWShrink", "FixtureUVWOff", "FixtureUVWAboveBend")
# stack_select: a UVW Map right above an Editable Poly or Mesh, or an Edit Mesh or Edit Poly, left in face level with
# one polygon selected: 3ds Max maps that polygon alone, the other corners keep the stored channel (docs/FORMAT.md,
# "A sub-object selection below")
SELECTION_ONLY = ("FixtureSelPolyFaceUVWSub", "FixtureSelMeshFaceUVWSub", "FixtureSelEMeshFaceUVWSub",
                  "FixtureSelEPolyFaceUVWSub")
# stack_rest and stack_rest_b: nodes whose modifiers not applied are passed at rest (the mesh below is 3ds Max's own
# there): their UVW Map is compared. Not the posed twins: their gizmo fits the posed mesh (docs/FORMAT.md, "Attribute
# Holder, Skin, Morpher and Physique at rest")
AT_REST = {"FixtureRestMorph": ("Morpher",), "FixtureRestBMorphClamped": ("Morpher",),
           "FixtureRestBSkinPivot": ("Skin",), "FixtureRestBSkinPivotMoved": ("Skin",),
           "FixtureRestBSkinBonePivot": ("Skin",)}


def _fixtures():
    out = []
    for path in sorted(glob.glob(os.path.join(FIXTURES, "*.max"))):
        oracle = _placed_oracle(path)
        if any(n["eval_maps"] for n in oracle["nodes"]):
            out.append((path, oracle))
    return out


def _match(tri_points, tri_normal, corners, faces):
    """The face corners (loop indices) of the built mesh at the three oracle corners, all on one face, where the
    triangle they make in the face's own loop order faces the oracle's way (not the face's normal: a deformed quad is
    not planar); None when no face holds them."""
    picks = []
    for p in tri_points:
        near = numpy.flatnonzero(numpy.abs(corners - p).max(axis=1) <= POSITION_TOLERANCE * max(1.0, abs(p).max()))
        picks.append(near)
    common = set(faces[picks[0]].tolist())
    for near in picks[1:]:
        common &= set(faces[near].tolist())
    found = []
    for f in common:
        loops = [int(near[faces[near] == f][0]) for near in picks]
        a, b, c = corners[sorted(loops)]  # three loops of a face in increasing order keep its winding
        n = numpy.cross(b - a, c - a)
        if numpy.dot(n / (numpy.linalg.norm(n) or 1.0), tri_normal) > 0.99:
            found.append(loops)
    return found[0] if len(found) == 1 else None


def _around_the_axis(u, tile):
    """Whether the U values of one face of a round map need more than half a turn whichever way round: the face goes
    around the map's axis, where U has no single answer (3ds Max's own then depends on how it shares map vertices)."""
    raw = numpy.sort((u / tile) % 1.0)
    gaps = numpy.diff(numpy.concatenate((raw, raw[:1] + 1.0)))
    return 1.0 - float(gaps.max()) > 0.5


def _compare(case, label, kind, tile, ours, theirs, poles, face_u):
    """ours, theirs: (3, k) coordinates of one triangle; U may differ by whole units (the same image; a whole turn
    is not one when the tile is not a whole number) for the round types, and is not compared on a face around the
    axis (face_u: the U of every corner of the built face)."""
    tolerance = TOLERANCE[kind]
    d = ours - theirs
    if kind in ("cylindrical", "spherical"):
        keep = ~poles
        if not keep.any():
            return
        d[:, 0] -= round(float(d[keep, 0].mean()))
        d = d[keep]
        if numpy.abs(d[:, 0]).max() > tolerance and _around_the_axis(face_u, tile):
            d = d[:, 1:]
    case.assertLessEqual(float(numpy.abs(d).max()), tolerance, "%s: %s vs %s" % (label, ours.tolist(),
                                                                                theirs.tolist()))


@unittest.skipIf(numpy is None, "numpy missing")
class Fixtures(unittest.TestCase):
    """Every fixture with a UVW Map, against its oracle."""

    @classmethod
    def setUpClass(cls):
        cls.cases = [(path, oracle, conv.read(path)) for path, oracle in _fixtures()]

    def test_the_fixtures_with_a_uvw_map(self):
        self.assertEqual(sorted(os.path.basename(p) for p, _o, _d in self.cases),
                         ["modifier_pivot.max", "realworld_maps.max", "stack_basic.max", "stack_contexts.max",
                          "stack_deform.max", "stack_edits.max", "stack_ffd.max", "stack_ffd_b.max", "stack_ffd_c.max",
                          "stack_material.max",
                          "stack_noise.max", "stack_rest.max", "stack_rest_b.max", "stack_select.max",
                          "stack_wsm.max", "stack_xform.max", "uvwmap.max", "uvwmap_oblique.max", "uvwmap_pole.max"])

    def triangles(self):
        """(path, node name, kind, (u tile, v tile), label, tri, ours, face_u) per triangle of 3ds Max's evaluated
        mesh of every node whose whole stack MaxDrop evaluates (or passes at rest: AT_REST): tri its (3, 9) oracle
        corners, ours the (3, 2) UV of the built mesh there, face_u the U of every corner of the built face they lie
        on."""
        for path, oracle, desc in self.cases:
            kinds = self.kinds(path)
            for node, o in zip(desc.nodes, oracle["nodes"]):
                # a converted modifier changes the mesh in Blender, after the UVs MaxDrop makes
                if not o["eval_maps"] or node.kind != conv.MESH or node.converted                         or node.modifiers != AT_REST.get(o["name"], ()):
                    continue
                if os.path.basename(path) == "stack_noise.max" and o["name"] in NOISE_REACH:
                    # its positions are approximated: test_under_an_approximated_noise
                    continue
                md = desc.meshes[node.mesh]
                m = numpy.asarray(node.world, dtype=numpy.float64)
                p = (numpy.asarray(md.positions, dtype=numpy.float64) @ m[:3, :3].T + m[:3, 3]) / desc.meters
                if numpy.linalg.det(m[:3, :3]) < 0:
                    self.fail("a mirrored node in a UVW Map fixture: the normals below would be turned")
                faces = numpy.repeat(numpy.arange(len(md.loop_starts)), md.loop_totals)
                corners = p[md.loop_vertices]
                layers = dict(md.uv_layers)
                for channel in o["eval_maps"]:
                    ch = channel["channel"]
                    kind, tile = kinds[(o["name"], ch)]
                    uv = layers[conv.UV_FIRST if ch == 1 else conv.UV_NAME % ch]
                    c = numpy.asarray(channel["corners"], dtype=numpy.float64)
                    for t in range(0, len(c), 3):
                        tri = c[t:t + 3]
                        loops = _match(tri[:, :3], tri[0, 3:6], corners, faces)
                        label = "%s %s channel %d triangle %d" % (os.path.basename(path), o["name"], ch, t // 3)
                        self.assertIsNotNone(loops, label)
                        f = faces[loops[0]]
                        face_u = uv[md.loop_starts[f]:md.loop_starts[f] + md.loop_totals[f], 0]
                        ours = uv[loops].astype(numpy.float64)
                        yield path, o["name"], kind, tile, label, tri, ours, face_u

    def test_uv_of_every_corner_equals_the_oracle(self):
        compared = 0
        for _path, _name, kind, tile, label, tri, ours, face_u in self.triangles():
            poles = numpy.abs(tri[:, 7] / tile[1] - 0.5) > 0.5 - POLE if kind == "spherical" else \
                numpy.zeros(3, dtype=bool)
            _compare(self, label, kind, tile[0], ours, tri[:, 6:8], poles, face_u)
            compared += 1
        # the triangles of the 76 nodes whose stack is evaluated (stack_select's four object-level twins and four
        # nodes over a face selection: 8 x 48; stack_contexts' Edit Mesh and Edit Poly pairs under a UVW Map: 4 x 48;
        # the boxes under stack_ffd's FFD 3x3x3s and 4x4x4s and stack_ffd_b's FixtureFFD2All: 5 x 192, its
        # FixtureFFDFlat: 32; stack_xform's FixtureXFormUVW: 48; stack_rest's two Attribute Holders and the Morpher at
        # rest and stack_rest_b's three Skins and Morpher at rest: 7 x 48; stack_ffd's five FFD(box) nodes and
        # stack_ffd_b's FFD(box) and FFD(cyl): 7 x 192; stack_ffd_c's FixtureFFDBoxCorners (6 x 6 x 6 segments): 432,
        # its other three: 3 x 192; realworld_maps' two boxes under a UVW Map: 2 x 12; stack_material's two boxes with a
        # UVW Map above or below the Material: 2 x 12)
        self.assertEqual(compared, 3300 + 8 * 48 + 4 * 48 + 5 * 192 + 32 + 48 + 7 * 48 + 7 * 192 + 432 + 3 * 192 +
                         2 * 12 + 2 * 12)

    def test_under_an_approximated_noise(self):
        """stack_noise's FixtureNoiseUVW: a planar UVW Map above an approximated Noise (NOISE_REACH), never compared
        corner by corner: the triangles as many as 3ds Max's, and the range of U and of V within the reach carried
        through the map (fitted to 3ds Max's corners: planar, a linear function of the position)."""
        path, oracle, desc = next(c for c in self.cases if os.path.basename(c[0]) == "stack_noise.max")
        compared = 0
        for node, o in zip(desc.nodes, oracle["nodes"]):
            if not o["eval_maps"]:
                continue
            self.assertIn(o["name"], NOISE_REACH)
            self.assertEqual((node.applied, node.modifiers), (("Noise", "UVW Map"), ()))
            md = desc.meshes[node.mesh]
            layers = dict(md.uv_layers)
            for channel in o["eval_maps"]:
                c = numpy.asarray(channel["corners"], dtype=numpy.float64)
                self.assertEqual(int((md.loop_totals - 2).sum()), len(c) // 3)
                fit, residual = numpy.linalg.lstsq(numpy.hstack((c[:, :3], numpy.ones((len(c), 1)))), c[:, 6:8],
                                                   rcond=None)[:2]
                self.assertLess(float(numpy.sqrt(residual.max() / len(c))), 1e-4)  # planar
                reach = numpy.abs(fit[:3]).T @ numpy.asarray(NOISE_REACH[o["name"]]) + 1e-4
                ours = layers[conv.UV_FIRST if channel["channel"] == 1 else conv.UV_NAME % channel["channel"]]
                ours = numpy.asarray(ours, dtype=numpy.float64)
                for got, want in ((ours.min(axis=0), c[:, 6:8].min(axis=0)), (ours.max(axis=0), c[:, 6:8].max(axis=0))):
                    self.assertTrue((numpy.abs(got - want) <= reach).all(), "%s: %s vs %s within %s" % (
                        o["name"], got.tolist(), want.tolist(), reach.tolist()))
                compared += 1
        self.assertEqual(compared, 1)

    def test_a_uvw_map_over_a_face_selection_maps_those_faces(self):
        """stack_select: 3ds Max maps the selected polygon alone (the top's +x +y quarter, with the gizmo fitted to
        it); every corner equals the oracle (test_uv_of_every_corner_equals_the_oracle), and the four nodes are
        compared there, their UVW Map applied."""
        desc = dict((os.path.basename(p), d) for p, _o, d in self.cases)["stack_select.max"]
        applied = sorted(n.name for n in desc.nodes if n.name in SELECTION_ONLY and n.applied[-1:] == ("UVW Map",)
                         and not n.modifiers)
        self.assertEqual(applied, sorted(SELECTION_ONLY))

    def test_the_corners_on_the_axis_equal_the_oracle(self):
        """uvwmap_pole: every corner, the poles included, under turned gizmos (the axis vertices a float residue off
        the axis) and pushed just inside and outside the bound: U 0.5 on a cylindrical map (also a cone's apex with
        cap on, also tiled), the face mean on a spherical one (also at the gizmo's center, V 0.5 there), or the angle.
        A face has 3ds Max's own turn, also across the seam with a U tile of 2.5; a face that goes around the axis (a
        pushed vertex inside it) has no single U and is compared per corner, in whole units."""
        oracle = dict((os.path.basename(p), o) for p, o, _d in self.cases)["uvwmap_pole.max"]
        centers = {}
        for o in oracle["nodes"]:
            # a vertex on the axis is the center of a fan of 10 triangles; no other vertex has more than 6
            c = numpy.round(numpy.asarray(o["eval_maps"][0]["corners"], dtype=numpy.float64)[:, :3], 4)
            points, count = numpy.unique(c, axis=0, return_counts=True)
            centers[o["name"]] = points[count == 10]
        self.assertEqual(sum(len(c) for c in centers.values()), 13 * 2)
        poles = whole = around = 0
        for path, name, kind, tile, label, tri, ours, _face_u in self.triangles():
            if os.path.basename(path) != "uvwmap_pole.max":
                continue
            theirs = tri[:, 6:8]
            pole = (numpy.round(tri[:, None, :3], 4) == centers[name][None]).all(axis=2).any(axis=1)
            if name in PUSHED_OFF:
                pole[:] = False
            d = ours - theirs
            if _around_the_axis(theirs[~pole, 0], tile[0]):
                d[:, 0] -= numpy.round(d[:, 0])
                around += 1
            else:
                whole += 1
                poles += int(pole.sum())
            self.assertLessEqual(float(numpy.abs(d).max()), TOLERANCE[kind], "%s: %s vs %s" % (
                label, ours.tolist(), theirs.tolist()))
        # 6 cylinders of 40 triangles, 6 spheres of 80, a cone of 20; a face around the axis at each pushed-off vertex
        self.assertEqual((whole, around, poles), (732, 8, 9 * 2 * 10))

    def kinds(self, path):
        """{(node name, channel): (type name, (u tile, v tile))} of the UVW Maps evaluated in path."""
        out = {}
        with cfb.CompoundFile(path) as cf:
            sc = reader_scene.Scene.from_file(cf)
            stacks = reader_modifiers.Modifiers(sc)
            for i in sc.walk():
                node = sc.node(i)
                for m in stacks.stack(node).modifiers:
                    if uvwmap.is_uvwmap(m):
                        p, _issues = uvwmap.read_params(sc, m)
                        out[(node.name, p.channel)] = (p.type_name, (p.utile, p.vtile))
        return out

    def test_w_of_every_corner_equals_the_oracle(self):
        """The whole UVW, the modifiers applied to the reader's mesh in object space (W is not a UV layer)."""
        compared = 0
        with cfb.CompoundFile(FIXTURE) as cf:
            sc = reader_scene.Scene.from_file(cf)
            stacks = reader_modifiers.Modifiers(sc)
            oracle = {n["name"]: n for n in dict((os.path.basename(p), o) for p, o, _d in self.cases)[
                "uvwmap.max"]["nodes"]}
            for i in sc.walk():
                node = sc.node(i)
                o = oracle[node.name]
                st = stacks.stack(node)
                mesh = sc.entry(st.base).superclass == classids.SC_GEOMOBJECT  # not the extruded shape
                if node.name in NOT_EVALUATED or not o["eval_maps"] or not mesh:
                    continue
                data = geometry.read_mesh(sc, st.base)
                kinds = {}
                for m in st.modifiers:
                    p, _issues = uvwmap.read_params(sc, m)
                    tm, _issues = uvwmap.gizmo(sc, m)
                    data = uvwmap.apply(data, p, tm, m.context.tm)
                    kinds[p.channel] = (p.type_name, (p.utile, p.vtile, p.wtile))
                ot = numpy.asarray(o["object_transform"], dtype=numpy.float64).reshape(4, 3)
                inv = numpy.linalg.inv(numpy.vstack((numpy.hstack((ot, [[0], [0], [0], [1]])))))
                pos = numpy.asarray(data.positions, dtype=numpy.float64)
                faces = numpy.repeat(numpy.arange(len(data.loop_starts)), data.loop_totals)
                corners = pos[data.loop_vertices]
                for channel in o["eval_maps"]:
                    kind, tile = kinds[channel["channel"]]
                    mc = data.maps[channel["channel"]]
                    uvw = mc.uvw[mc.indices].astype(numpy.float64)
                    c = numpy.asarray(channel["corners"], dtype=numpy.float64)
                    local = numpy.hstack((c[:, :3], numpy.ones((len(c), 1)))) @ inv
                    local_n = c[:, 3:6] @ ot[:3].T  # the fixture's nodes are not scaled: rotation only
                    for t in range(0, len(c), 3):
                        tri = c[t:t + 3]
                        loops = _match(local[t:t + 3, :3], local_n[t], corners, faces)
                        label = "%s triangle %d" % (node.name, t // 3)
                        self.assertIsNotNone(loops, label)
                        poles = numpy.abs(tri[:, 7] / tile[1] - 0.5) > 0.5 - POLE if kind == "spherical" else \
                            numpy.zeros(3, dtype=bool)
                        f = faces[loops[0]]
                        face_u = uvw[data.loop_starts[f]:data.loop_starts[f] + data.loop_totals[f], 0]
                        _compare(self, label, kind, tile[0], uvw[loops], tri[:, 6:9], poles, face_u)
                        compared += 1
        self.assertEqual(compared, 800)  # the same, but FixtureUVWExtrude (a shape)

    def test_parameters_as_the_script_set_them(self):
        with cfb.CompoundFile(FIXTURE) as cf:
            sc = reader_scene.Scene.from_file(cf)
            stacks = reader_modifiers.Modifiers(sc)
            seen = {}
            for i in sc.walk():
                node = sc.node(i)
                got = []
                for m in stacks.stack(node).modifiers:
                    if not uvwmap.is_uvwmap(m):
                        continue
                    p, issues = uvwmap.read_params(sc, m)
                    self.assertEqual(issues, [], node.name)
                    got.append((p.type_name, (p.utile, p.vtile, p.wtile), (p.uflip, p.vflip, p.wflip), p.cap,
                tuple(round(x, 3) for x in (p.length, p.width, p.height)), p.axis, p.channel,
                                p.real_world))
                seen[node.name] = got
        want = {k: [(t, tuple(map(float, tl)), tuple(map(bool, fl)), bool(cap), tuple(map(float, size)), axis, ch,
                     bool(rw)) for t, tl, fl, cap, size, axis, ch, rw in v] for k, v in PARAMS.items()}
        self.assertEqual(seen, want)

    def test_what_is_not_evaluated_keeps_the_stored_channel(self):
        _path, oracle, desc = next(c for c in self.cases if c[0] == FIXTURE)
        nodes = {n.name: n for n in desc.nodes}
        planar = desc.meshes[nodes["FixtureUVWPlanar"].mesh]
        for name in NOT_EVALUATED:
            node = nodes[name]
            self.assertEqual(node.applied, (), name)
            self.assertIn("UVW Map", node.modifiers, name)
            self.assertEqual(len(node.mesh), 2, name)  # (base, offset): the base mesh as stored
            md = desc.meshes[node.mesh]
            # the stored channel of a box with mapcoords: each side 0..1, not the planar projection of the box
            self.assertFalse(numpy.allclose(md.uv_layers[0][1], planar.uv_layers[0][1]), name)
        self.assertEqual(sorted(r for _i, r in desc.issues),
                         ["uvw map: a UVW Map above Bend is not evaluated",
                          "uvw map: shrink-wrap mapping is not evaluated: the stored channel stays"])

    def test_the_report_counts_uvw_map_as_applied(self):
        _path, _oracle, desc = next(c for c in self.cases if c[0] == FIXTURE)
        nodes = {n.name: n for n in desc.nodes}
        self.assertEqual(nodes["FixtureUVWExtrude"].applied, ("Extrude", "UVW Map"))
        self.assertEqual(nodes["FixtureUVWTwo"].applied, ("UVW Map", "UVW Map"))
        rep = report.gather(desc)
        self.assertEqual(dict(rep.modifiers_applied), {"UVW Map": 12, "Extrude": 1})
        self.assertEqual(dict(rep.modifiers), {"UVW Map": 3, "Bend": 1})

    def test_the_shared_modifier_keys_a_mesh_per_context(self):
        _path, _oracle, desc = next(c for c in self.cases if c[0] == FIXTURE)
        nodes = {n.name: n for n in desc.nodes}
        a, b = nodes["FixtureUVWSharedA"].mesh, nodes["FixtureUVWSharedB"].mesh
        self.assertEqual(a[2][0], b[2][0])  # one modifier
        self.assertNotEqual(a[2][1], b[2][1])  # two contexts

    def test_a_uvw_map_that_cannot_be_read_keeps_the_stored_channel(self):
        with mock.patch.object(uvwmap, "read_params", side_effect=uvwmap.UVWMapError("refused")):
            desc = conv.read(FIXTURE)
        self.assertTrue(all(n.applied in ((), ("Extrude",)) for n in desc.nodes))
        self.assertEqual(len([r for _i, r in desc.issues if r == "uvw map: refused: the stored channel stays"]), 13)

    def test_a_gizmo_that_cannot_be_evaluated_keeps_the_stored_channel(self):
        bad = controllers.Issue(None, 1, None, None, controllers.UNKNOWN_CLASS)
        with mock.patch.object(controllers, "matrix", return_value=(controllers.IDENTITY, [bad])):
            desc = conv.read(FIXTURE)
        self.assertTrue(all("UVW Map" not in n.applied for n in desc.nodes))

    def test_a_vertex_color_uvw_map_is_not_applied(self):
        real = uvwmap.read_params

        def to_vertex_color(scene, m):
            p, issues = real(scene, m)
            return p._replace(vertex_color=True), issues

        with mock.patch.object(uvwmap, "read_params", to_vertex_color):
            desc = conv.read(FIXTURE)
        self.assertTrue(all("UVW Map" not in n.applied for n in desc.nodes))
        self.assertEqual(len([r for _i, r in desc.issues
                              if r == "uvw map: the vertex color channel is not imported: not applied"]), 12)


class FakeBlock:
    def __init__(self, values):
        self.values = values

    def get(self, i, default=None):
        return self.values.get(i, default)


# An object chunk 0x0001 holding a 0x2150 whose children do not parse (a cut-short chunk header): Real-World Map
# Size off (reader.realworld), the rest of the object read.
DAMAGED_REAL_WORLD = bytes.fromhex("01000f000080" "502109000080" "300107")


class FakeScene:
    def chunk(self, i):
        return uvwmap.chunks.index(DAMAGED_REAL_WORLD)[0]


def _modifier(values):
    return types.SimpleNamespace(index=1, legacy={1: FakeBlock(values)} if values is not None else {},
                                 class_id=classids.UVW_MAP, superclass=classids.SC_OSMODIFIER, refs={}, gizmo=None)


class Parameters(unittest.TestCase):
    def test_values_and_defaults(self):
        p, issues = uvwmap.read_params(FakeScene(), _modifier({0: 4, 1: 2.0, 5: 1, 9: 3.0, 13: 4}))
        self.assertEqual((p.maptype, p.utile, p.vflip, p.length, p.width, p.channel, p.axis, p.real_world),
                         (uvwmap.BOX, 2.0, True, 3.0, 1.0, 4, uvwmap.AXIS_Z, False))
        self.assertEqual(issues, [])
        p, _issues = uvwmap.read_params(FakeScene(), _modifier({8: 1, 13: 4}))
        self.assertEqual(p.channel, 0)  # vertex color

    def test_refused(self):
        for values in (None, {0: pblock.Animated(3)}, {1: float("nan")}, {9: "two"}, {10: (1.0, 2.0, 3.0)},
                       {11: 0.0}, {13: 100}, {13: -1}, {9: float("inf")}):
            with self.assertRaises(uvwmap.UVWMapError, msg=repr(values)):
                uvwmap.read_params(FakeScene(), _modifier(values))

    def test_real_world_is_read_from_its_own_chunk_and_class(self):
        """Real-World Map Size comes from reader.realworld (tests/unit/test_realworld.py has its cases), asked
        for the modifier's own chunk and the UVW Map class; a damaged 0x2150 is off."""
        own = object()
        scene = types.SimpleNamespace(chunk=lambda i: own if i == 1 else None)
        with mock.patch.object(uvwmap.realworld, "flag", return_value=True) as flag:
            p, _issues = uvwmap.read_params(scene, _modifier({}))
        self.assertTrue(p.real_world)
        flag.assert_called_once_with(own, classids.UVW_MAP)
        p, _issues = uvwmap.read_params(FakeScene(), _modifier({}))
        self.assertFalse(p.real_world)

    def test_an_unknown_alignment_is_made_as_z(self):
        p, issues = uvwmap.read_params(FakeScene(), _modifier({12: 7}))
        self.assertEqual((p.axis, len(issues)), (uvwmap.AXIS_Z, 1))

    def test_unsupported_types(self):
        for t in (uvwmap.SHRINK_WRAP, uvwmap.FACE, uvwmap.XYZ_TO_UVW, 42):
            p, _issues = uvwmap.read_params(FakeScene(), _modifier({0: t}))
            self.assertFalse(p.supported, t)
        self.assertEqual(uvwmap.read_params(FakeScene(), _modifier({0: 42}))[0].type_name, "type 42")

    def test_no_gizmo(self):
        with self.assertRaises(uvwmap.UVWMapError):
            uvwmap.gizmo(FakeScene(), _modifier({}))

    def test_is_uvwmap(self):
        self.assertTrue(uvwmap.is_uvwmap(_modifier({})))
        self.assertFalse(uvwmap.is_uvwmap(types.SimpleNamespace(class_id=classids.UVW_MAP,
                                                                superclass=classids.SC_SHAPE)))


def _quad_mesh(points, faces):
    starts, lv = [], []
    for f in faces:
        starts.append(len(lv))
        lv.extend(f)
    return geometry.MeshData(numpy.asarray(points, dtype=numpy.float32), numpy.asarray(lv, dtype=numpy.int32),
                             numpy.asarray(starts, dtype=numpy.int32), numpy.zeros(len(faces), dtype=numpy.uint32),
                             numpy.zeros(len(faces), dtype=numpy.uint16), {})


IDENTITY = controllers.IDENTITY


@unittest.skipIf(numpy is None, "numpy missing")
class Synthetic(unittest.TestCase):
    def params(self, **kw):
        return uvwmap.DEFAULT._replace(**dict(dict(length=2.0, width=2.0, height=2.0), **kw))

    def test_planar_under_identity(self):
        data = _quad_mesh([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [(0, 1, 2, 3)])
        out = uvwmap.apply(data, self.params(), IDENTITY, IDENTITY)
        mc = out.maps[1]
        # the frame turns the gizmo half a turn: -x maps to u = 1
        numpy.testing.assert_allclose(mc.uvw[mc.indices], [(1, 1, 0.5), (0, 1, 0.5), (0, 0, 0.5), (1, 0, 0.5)])
        self.assertEqual(out.maps.keys(), {1})
        self.assertIs(out.positions, data.positions)

    def test_a_face_selection_keeps_the_stored_channel_elsewhere(self):
        data = _quad_mesh([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0), (3, 1, 0)], [(0, 1, 2, 3), (1, 4, 2)])
        stored = numpy.asarray([(0.25, 0.5, 0), (float("nan"), 0, 0)], dtype=numpy.float32)  # kept as it is
        data.maps[1] = geometry.MapChannel(1, stored, numpy.asarray([0, 0, 0, 0, 1, 1, 0], dtype=numpy.int32))
        out = uvwmap.apply(data, self.params(), IDENTITY, IDENTITY, numpy.asarray([True, False]))
        mc = out.maps[1]
        self.assertEqual(mc.indices.tolist(), [2, 3, 4, 5, 1, 1, 0])
        numpy.testing.assert_allclose(mc.uvw[2:], [(1, 1, 0.5), (0, 1, 0.5), (0, 0, 0.5), (1, 0, 0.5)])
        numpy.testing.assert_array_equal(mc.uvw[:2], stored)
        self.assertEqual(data.maps[1].indices.tolist(), [0, 0, 0, 0, 1, 1, 0])  # the input is left alone
        with self.assertRaisesRegex(uvwmap.UVWMapError, "^a sub-object selection below: map channel 3 is not stored"):
            uvwmap.apply(data, self.params(map_channel=3), IDENTITY, IDENTITY, numpy.asarray([True, False]))

    def test_other_channels_stay(self):
        data = _quad_mesh([(0, 0, 0), (1, 0, 0), (1, 1, 0)], [(0, 1, 2)])
        data.maps[2] = geometry.MapChannel(2, numpy.zeros((3, 3), dtype=numpy.float32),
                                           numpy.arange(3, dtype=numpy.int32))
        out = uvwmap.apply(data, self.params(map_channel=5), IDENTITY, IDENTITY)
        self.assertEqual(sorted(out.maps), [2, 5])
        self.assertEqual(sorted(data.maps), [2])  # the input is left alone

    def test_a_cylinder_seam_does_not_smear(self):
        # a quad straddling the seam (object -Y: the frame's +Y, where u wraps): U runs on past 1
        data = _quad_mesh([(0.2, -1, -0.5), (-0.2, -1, -0.5), (-0.2, -1, 0.5), (0.2, -1, 0.5)], [(0, 1, 2, 3)])
        out = uvwmap.apply(data, self.params(maptype=uvwmap.CYLINDRICAL), IDENTITY, IDENTITY)
        u = out.maps[1].uvw[:, 0]
        self.assertLess(float(u.max() - u.min()), 0.5)
        self.assertLess(float(u.min()), 0.0)  # 3ds Max moves the corners above 0.5 down a turn

    def test_a_pole_takes_the_face_mean(self):
        data = _quad_mesh([(0, 0, 1), (1, -1, 0.5), (1, 1, 0.5)], [(0, 1, 2)])
        out = uvwmap.apply(data, self.params(maptype=uvwmap.SPHERICAL), IDENTITY, IDENTITY)
        u = out.maps[1].uvw[:, 0]
        self.assertAlmostEqual(float(u[0]), float((u[1] + u[2]) / 2), places=6)
        self.assertAlmostEqual(float(out.maps[1].uvw[0, 1]), 1.0, places=6)

    def fan(self, maptype, pole, a=(1, -0.3, 0.3), b=(1, 0.3, 0.3), **kw):
        """UVW of the corners (pole, a, b) of one triangle under the identity gizmo of radius 1."""
        data = _quad_mesh([pole, a, b], [(0, 1, 2)])
        return uvwmap.apply(data, self.params(maptype=maptype, **kw), IDENTITY, IDENTITY).maps[1].uvw.astype(float)

    def fan_u(self, maptype, pole, a=(1, -0.3, 0.3), b=(1, 0.3, 0.3)):
        return self.fan(maptype, pole, a, b)[:, 0]

    def test_a_cylindrical_pole_gets_one_half(self):
        # 3ds Max shares one map vertex at U 0.5 on the axis of a cylindrical map, whatever the face
        for pole in ((0, 0, 0), (1e-9, -2e-9, 0), (5e-5, 5e-5, 0), (0, 9e-5, 0.4)):
            u = self.fan_u(uvwmap.CYLINDRICAL, pole)
            self.assertAlmostEqual(u[0], 0.5, places=6, msg=pole)
            self.assertNotAlmostEqual(u[0], (u[1] + u[2]) / 2, places=2)

    def test_a_cylindrical_pole_stays_at_one_half_across_the_seam(self):
        # 3ds Max: 0.5 and the two just above and below 0 (the one above 0.5 goes down a turn)
        u = self.fan_u(uvwmap.CYLINDRICAL, (0, 0, 0), (0.2, -1, 0.3), (-0.2, -1, 0.3))
        numpy.testing.assert_allclose(u, [0.5, 0.0314164, -0.0314164], atol=1e-6)

    def test_the_seam_keeps_the_image_with_a_fractional_tile(self):
        # a turn down before tiling, as 3ds Max: with U tile 2.5 a turn up would be 2.5 units off, half an image
        for maptype, first in ((uvwmap.CYLINDRICAL, 1.25), (uvwmap.SPHERICAL, 0.0)):
            u = self.fan(maptype, (0, 0, 1), (0.2, -1, 0.3), (-0.2, -1, 0.3), utile=2.5)[:, 0]
            numpy.testing.assert_allclose(u[1:], [0.0785410, -0.0785410], atol=1e-6, err_msg=maptype)
            self.assertAlmostEqual(u[0], first, places=6, msg=maptype)

    def test_the_center_of_a_spherical_gizmo(self):
        # a float residue off the center: V 0.5 and the face mean, as 3ds Max at its own exact zero
        for center in ((0, 0, 0), (1e-12, -1e-12, 1e-12), (0, 0, 1e-11)):
            uvw = self.fan(uvwmap.SPHERICAL, center)
            self.assertAlmostEqual(uvw[0, 0], (uvw[1, 0] + uvw[2, 0]) / 2, places=6, msg=center)
            self.assertAlmostEqual(uvw[0, 1], 0.5, places=6, msg=center)
        # 1e-7 off is a point with an angle (3ds Max: 1e-20 radii off already is)
        uvw = self.fan(uvwmap.SPHERICAL, (1e-7, 0, 0))
        self.assertAlmostEqual(uvw[0, 0], 0.25, places=6)
        self.assertAlmostEqual(uvw[0, 1], 0.5, places=6)
        self.assertAlmostEqual(self.fan(uvwmap.SPHERICAL, (0, 0, 1e-7))[0, 1], 1.0, places=6)

    def test_a_cylindrical_pole_is_found_by_its_distance_to_the_axis(self):
        # (8e-5, 8e-5) is 1.13e-4 radii off the axis: it has an angle (3ds Max: 0.375 there too)
        self.assertAlmostEqual(self.fan_u(uvwmap.CYLINDRICAL, (8e-5, 8e-5, 0))[0], 0.375, places=6)
        self.assertAlmostEqual(self.fan_u(uvwmap.CYLINDRICAL, (2e-4, 0, 0))[0], 0.25, places=6)

    def test_a_spherical_pole_is_found_per_axis_relative_to_r(self):
        for pole in ((0, 0, 1), (1e-9, 1e-9, 1), (8e-5, 8e-5, 1), (-4e-5, 0, 0.5), (0, 0, 0)):
            u = self.fan_u(uvwmap.SPHERICAL, pole)
            self.assertAlmostEqual(u[0], (u[1] + u[2]) / 2, places=6, msg=pole)
        for pole, want in (((2e-4, 0, 1), 0.25), ((6e-5, 0, 0.5), 0.25)):  # 1.2e-4 of r = 0.5
            self.assertAlmostEqual(self.fan_u(uvwmap.SPHERICAL, pole)[0], want, places=6, msg=pole)

    def test_flip_then_tile(self):
        data = _quad_mesh([(-1, -1, 0), (1, -1, 0), (1, 1, 0)], [(0, 1, 2)])
        out = uvwmap.apply(data, self.params(uflip=True, utile=3.0), IDENTITY, IDENTITY)
        numpy.testing.assert_allclose(out.maps[1].uvw[:, 0], [0.0, 3.0, 3.0])

    def test_refused(self):
        data = _quad_mesh([(0, 0, 0), (1, 0, 0), (1, 1, 0)], [(0, 1, 2)])
        flat = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0))
        with self.assertRaises(uvwmap.UVWMapError):
            uvwmap.apply(data, self.params(), flat, IDENTITY)
        with self.assertRaises(uvwmap.UVWMapError):
            uvwmap.apply(data, self.params(maptype=uvwmap.FACE), IDENTITY, IDENTITY)
        tiny = self.params(length=1e-300)
        with self.assertRaises(uvwmap.UVWMapError):
            uvwmap.apply(data, tiny, IDENTITY, IDENTITY)

    def test_a_gizmo_is_refused_by_its_shape_not_its_size(self):
        """A uniformly tiny gizmo inverts; one squashed flat relative to its other axes does not."""
        data = _quad_mesh([(-1, -1, 0), (1, -1, 0), (1, 1, 0)], [(0, 1, 2)])

        def scaled(x, y, z):
            return ((x, 0.0, 0.0, 0.0), (0.0, y, 0.0, 0.0), (0.0, 0.0, z, 0.0), (0.0, 0.0, 0.0, 1.0))

        out = uvwmap.apply(data, self.params(), scaled(1e-5, 1e-5, 1e-5), IDENTITY)
        numpy.testing.assert_allclose(out.maps[1].uvw[:, 0], [0.5 + 1e5 / 2, 0.5 - 1e5 / 2, 0.5 - 1e5 / 2], rtol=1e-6)
        for bad in (scaled(1.0, 1.0, 1e-13), scaled(1.0, float("nan"), 1.0), scaled(0.0, 0.0, 0.0)):
            with self.assertRaises(uvwmap.UVWMapError):
                uvwmap.apply(data, self.params(), bad, IDENTITY)

    def test_an_empty_mesh(self):
        data = _quad_mesh([], [])
        data = geometry.MeshData(numpy.zeros((0, 3), dtype=numpy.float32), numpy.zeros(0, dtype=numpy.int32),
                                 numpy.zeros(0, dtype=numpy.int32), numpy.zeros(0, dtype=numpy.uint32),
                                 numpy.zeros(0, dtype=numpy.uint16), {})
        for t in uvwmap.SUPPORTED:
            out = uvwmap.apply(data, self.params(maptype=t, cap=True), IDENTITY, IDENTITY)
            self.assertEqual(out.maps[1].uvw.shape, (0, 3))


if __name__ == "__main__":
    unittest.main()
