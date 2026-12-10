# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/stackeval/rest.py, the modifiers that change nothing at rest: no Blender. Every node of
stack_rest and stack_rest_b against 3ds Max's own evaluated mesh (tests/fixtures/stack_rest.eval.jsonl and
stack_rest_b's: eval, probed with the modifiers above the one under test off, below with it off too); the run going
on above a class passed; the cheap pose tests on the fixtures' Skins (stack_rest_b's under an object offset) and
Morphers (stack_rest_b's switched off and past their limits) and on synthetic Morphers, and each read that cannot tell
giving the plain line.

    python -I -m unittest discover tests
"""
import collections
import importlib
import json
import math
import os
import struct
import sys
import types
import unittest
from unittest import mock

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.stackeval_support import (  # noqa: E402 (after the loader)
    cfb, classids, controllers, conv, IDENTITY, mesh, numpy, pblock, reader_modifiers, reader_scene, ROOT,
    smooth_modifier, stackeval,
)

rest = stackeval.rest
report = importlib.import_module(stackeval.__name__.rsplit(".", 1)[0] + ".report")

REST = os.path.join(ROOT, "tests", "fixtures", "stack_rest.max")
REST_B = os.path.join(ROOT, "tests", "fixtures", "stack_rest_b.max")
TOLERANCE = 1e-4  # file units: the sidecar's single-precision positions
# node name -> (applied, not applied, converted, the sidecar mesh ours equals, the one it differs from, issues)
SKIN_LINE = "modifiers: Skin is not applied: " + rest.SKIN_REST
NODES = {
    "FixtureRestAttr": (("Attribute Holder", "UVW Map"), (), [], "eval", None, []),
    "FixtureRestAttrCA": (("Attribute Holder", "UVW Map"), (), [], "eval", None, []),
    # eval is after the TurboSmooth (converted: a Blender modifier); the mesh the TurboSmooth receives
    "FixtureRestSkin": (("UVW Map",), ("Skin",), ["TurboSmooth"], "probed", None, [SKIN_LINE]),
    "FixtureRestSkinPosed": (("UVW Map",), ("Skin",), [], "below", "probed",
                             ["modifiers: Skin is not applied: " + rest.SKIN_POSED]),
    "FixtureRestMorph": (("UVW Map",), ("Morpher",), [], "eval", None,
                         ["modifiers: Morpher is not applied: " + rest.MORPHER_REST]),
    "FixtureRestMorphHalf": (("UVW Map",), ("Morpher",), [], "below", "probed",
                             ["modifiers: Morpher is not applied: channel 1 is at 50 %, " + rest.MORPHER_REST]),
    # Physique stays a guard (an attached one is not shown): the UVW Map above it is not evaluated
    "FixtureRestPhysique": ((), ("UVW Map", "Physique"), [], "eval", None,
                            ["uvw map: a UVW Map above Physique is not evaluated"]),
}
BONES = ("FixtureRestBone", "FixtureRestBonePosed")


def _skin(posed):
    return ("UVW Map",), ("Skin",), [], *(("below", "probed") if posed else ("eval", None)), \
        ["modifiers: Skin is not applied: " + (rest.SKIN_POSED if posed else rest.SKIN_REST)]


def _morph(words):
    line = "modifiers: Morpher is not applied: " + (words + ", " if words else "") + rest.MORPHER_REST
    return ("UVW Map",), ("Morpher",), [], *(("below", "probed") if words else ("eval", None)), [line]


# stack_rest_b (tools/fixtures/stack_rest_b.ms): Skins under an object offset of the skinned node or of the bone, at
# rest, posed and moved with their bone; Morphers whose channels are bounded by the global limits (on: -20 / 60) or by
# their own (-10 / 30, global limits off), switched off, or at 0 within the default limits (0 / 100); the line names
# the value 3ds Max uses (the sidecar: probed against below)
NODES_B = {
    "FixtureRestBSkinPivot": _skin(False),
    "FixtureRestBSkinPivotPosed": _skin(True),
    "FixtureRestBSkinPivotMoved": _skin(False),
    "FixtureRestBSkinBonePivot": _skin(False),
    "FixtureRestBSkinBonePivotPosed": _skin(True),
    "FixtureRestBMorphGlobal": _morph("channel 1 is at 60 %, channel 2 is at -20 %, channel 4 is at 50 %"),
    "FixtureRestBMorphFree": _morph("channel 1 is at 150 %, channel 2 is at 30 %, channel 3 is at -10 %"),
    "FixtureRestBMorphClamped": _morph(""),
}
BONES_B = ("FixtureRestBBone", "FixtureRestBBonePosed", "FixtureRestBBoneMoved", "FixtureRestBBonePivot",
           "FixtureRestBBonePivotPosed")


def _sidecar(path=REST):
    with open(path[:-4] + ".eval.jsonl", encoding="ascii") as f:
        return {r["name"]: r for r in map(json.loads, f) if r}


@unittest.skipIf(numpy is None, "numpy missing")
@unittest.skipUnless(os.path.exists(REST), "no stack_rest")
class StackRest(unittest.TestCase):
    PATH, NODES, BONES = REST, NODES, BONES

    @classmethod
    def setUpClass(cls):
        cls.side = _sidecar(cls.PATH)
        cls.desc = conv.read(cls.PATH)
        cls.nodes = {n.name: n for n in cls.desc.nodes}
        cls.issues = collections.defaultdict(list)
        for i, text in cls.desc.issues:
            cls.issues[i].append(text)
        with cfb.CompoundFile(cls.PATH) as cf:  # the object offsets, baked into our meshes (the sidecar's are not)
            t = controllers.Transforms(reader_scene.Scene.from_file(cf))
            cls.offsets = {n.name: numpy.asarray(t.offset(n.index), dtype=numpy.float64) for n in cls.desc.nodes}

    def test_the_nodes(self):
        self.assertEqual(sorted(self.nodes), sorted(tuple(self.NODES) + self.BONES))

    def test_as_3ds_max_at_rest_and_as_below_when_posed(self):
        for name, (applied, left, converted, equal, differs, issues) in self.NODES.items():
            node = self.nodes[name]
            with self.subTest(name):
                self.assertEqual(node.applied, applied)
                self.assertEqual(node.modifiers, left)
                self.assertEqual([c.name for c in node.converted], converted)
                self.assertEqual(self.issues[node.index], issues)
                ours = numpy.asarray(self.desc.meshes[node.mesh].positions, dtype=numpy.float64) / self.desc.meters
                o = self.offsets[name]
                for what in ("below", equal):
                    theirs = numpy.asarray(self.side[name][what]["verts"], dtype=numpy.float64) @ o[:3, :3] + o[3, :3]
                    self.assertEqual(ours.shape, theirs.shape, what)
                    self.assertLessEqual(float(numpy.abs(ours - theirs).max()), TOLERANCE, what)
                if differs is not None:  # 3ds Max's posed mesh: the line says so
                    theirs = numpy.asarray(self.side[name][differs]["verts"], dtype=numpy.float64)
                    theirs = theirs @ o[:3, :3] + o[3, :3]
                    self.assertGreater(float(numpy.abs(ours - theirs).max()), 1.0)

    def test_the_report_counts_them(self):
        rep = report.gather(self.desc)
        self.assertEqual(dict(rep.modifiers_applied), {"Attribute Holder": 2, "UVW Map": 6})
        self.assertEqual(dict(rep.modifiers_converted), {"TurboSmooth": 1})
        self.assertEqual(dict(rep.modifiers), {"Skin": 2, "Morpher": 2, "UVW Map": 1, "Physique": 1})


@unittest.skipUnless(os.path.exists(REST_B), "no stack_rest_b")
class StackRestB(StackRest):
    PATH, NODES, BONES = REST_B, NODES_B, BONES_B

    def test_the_report_counts_them(self):
        rep = report.gather(self.desc)
        self.assertEqual(dict(rep.modifiers_applied), {"UVW Map": 8})
        self.assertEqual(dict(rep.modifiers_converted), {})
        self.assertEqual(dict(rep.modifiers), {"Skin": 5, "Morpher": 3})


STUB = classids.ClassId(0x51AB0011, 0x51AB0012)  # a class no file holds
STUB_KEY = (classids.SC_OSMODIFIER, STUB)
SCENE = types.SimpleNamespace(entry=lambda i: types.SimpleNamespace(name="Stub"))  # every object a "Stub"
QUAD = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]


@unittest.skipIf(numpy is None, "numpy missing")
class Passed(unittest.TestCase):

    def test_the_run_goes_on_and_every_node_gets_the_line(self):
        base = stackeval.of_base(mesh(QUAD, [[0, 1, 2, 3]]), stackeval.EDITABLE_POLY)
        passed = smooth_modifier(index=7)._replace(class_id=STUB)
        above = smooth_modifier(index=8)
        entry = stackeval.Entry(None, passes=lambda _scene, m: "why %d" % m.index)
        with mock.patch.dict(stackeval.REGISTRY, {STUB_KEY: entry}):
            desc, runs = types.SimpleNamespace(meshes={}, issues=[]), conv._Runs()
            got = [conv._mapped_mesh(SCENE, desc, runs, {}, (3, None), base, (passed, above), node, None, 1.0)
                   for node in (0, 1)]
        self.assertIs(got[0], got[1])  # the second node reuses the run
        ran = got[0]
        self.assertIsNone(ran.stop)
        self.assertEqual(ran.done, (above,))  # the Smooth above is applied, the class passed is not
        self.assertEqual(ran.key, (3, None, stackeval.key_part(passed), stackeval.key_part(above)))
        self.assertEqual(ran.repeat, ("modifiers: Stub is not applied: why 7",))
        self.assertEqual(desc.issues, [(0, "modifiers: Stub is not applied: why 7"),
                                       (1, "modifiers: Stub is not applied: why 7")])
        self.assertEqual(conv._split(SCENE, (8, 7), ran.done), (("Stub",), ("Stub",)))

    def test_a_refusal_above_ends_the_run_past_it(self):
        def refusing(_scene, _m, _carrier):
            raise stackeval.Refused("no")

        base = stackeval.of_base(mesh(QUAD, [[0, 1, 2, 3]]), stackeval.EDITABLE_POLY)
        passed = smooth_modifier(index=7)._replace(class_id=STUB)
        other = classids.ClassId(0x51AB0013, 0x51AB0014)
        refused = smooth_modifier(index=8)._replace(class_id=other)
        run = (passed, refused)
        entries = {STUB_KEY: stackeval.Entry(None, passes=lambda _scene, _m: "why"),
                   (classids.SC_OSMODIFIER, other): stackeval.Entry(refusing)}
        with mock.patch.dict(stackeval.REGISTRY, entries):
            desc = types.SimpleNamespace(meshes={}, issues=[])
            ran = conv._mapped_mesh(SCENE, desc, conv._Runs(), {}, (3, None), base, run, 0, None, 1.0)
        self.assertEqual((ran.stop, ran.done), (1, ()))
        self.assertIs(ran.carrier.data, base.data)
        self.assertEqual(conv._rest(run, ran, ()), (refused,))  # the passed one is not above the run
        self.assertEqual([r for _i, r in desc.issues], ["modifiers: Stub is not applied: why",
                                                        "modifiers: Stub not applied: no"])
        self.assertEqual(conv._split(SCENE, (8, 7), ran.done), ((), ("Stub", "Stub")))

    def test_passed_above_an_extrude(self):
        """A shape's run starts above its Extrude: a Skin there is in it, and so is the UVW Map above."""
        ext = smooth_modifier(index=5)._replace(class_id=classids.EXTRUDE)
        skin = smooth_modifier(index=6)._replace(class_id=classids.SKIN)
        uvw = smooth_modifier(index=7)._replace(class_id=classids.UVW_MAP)
        top = smooth_modifier(index=8)._replace(class_id=classids.TURBOSMOOTH)
        stacks = types.SimpleNamespace(object_stack=lambda _o: types.SimpleNamespace(modifiers=[ext, skin, uvw, top]))
        node = types.SimpleNamespace(object=1)
        stage, found, run, above = conv._evaluated(SCENE, stacks, node, [], 0, True)
        self.assertEqual((stage, found, run, above), ((), ext, (skin, uvw), (top,)))

    def test_the_registry(self):
        def entry(cid):
            return stackeval.entry(smooth_modifier()._replace(class_id=cid))

        holder = entry(classids.ATTRIBUTE_HOLDER)
        self.assertEqual((holder.evaluate, holder.passes), (rest.attribute_holder, None))
        self.assertEqual((entry(classids.SKIN).evaluate, entry(classids.SKIN).passes), (None, rest.skin))
        self.assertEqual((entry(classids.MORPHER).evaluate, entry(classids.MORPHER).passes), (None, rest.morpher))
        self.assertIsNone(entry(classids.ClassId(0x00000100, 0)))  # Physique: a guard

    def test_an_attribute_holder_changes_nothing(self):
        base = stackeval.of_base(mesh(QUAD, [[0, 1, 2, 3]]), stackeval.EDITABLE_POLY)
        self.assertEqual(rest.attribute_holder(None, None, base), (base, ()))


class _Chunk:
    """A chunk stand-in: id, children (a container) or payload bytes."""

    def __init__(self, cid, kids=None, payload=b""):
        self.id, self.kids, self.payload = cid, kids, payload
        self.container = kids is not None

    @property
    def payload_size(self):
        return len(self.payload)

    def first(self, cid):
        return next((k for k in self.kids or () if k.id == cid), None)

    def unpack(self, fmt, offset=0):
        return struct.unpack_from(fmt, self.payload, offset)


OFF = (False, -10.0, 30.0)  # a channel's own limits, off


def _settings(active=True, own=OFF):
    """A channel's 0x0130 (docs/FORMAT.md): in use, 1, its own Use Limits, 0, Minimum, Maximum, Channel Active."""
    return _Chunk(0x0130, payload=struct.pack("<IIIIffI", 1, 1, int(own[0]), 0, own[1], own[2], int(active)))


def _channel(k, points, settings):
    return _Chunk(0x0200 + k - 1, [_Chunk(0x0101, payload=struct.pack("<I", points)), settings])


def _morpher(values, points=None, stored=(), glob=(True, 0.0, 100.0), off=(), own=None, settings=None):
    """(scene, Morpher modifier) with channels 1.. of values (each held by controller 1000 + k, or stored as a value
    when k is in stored), their point counts (26 each by default), the global limits glob (Use Limits, Minimum,
    Maximum: the default), the channels in off switched off, own: {channel: its own limits} (off by default),
    settings: {channel: its 0x0130 chunk}."""
    points, own, settings = points or {}, own or {}, settings or {}
    legacy, refs = {0: pblock.ParamBlock({0: (1, int(glob[0])), 1: (0, glob[1]), 2: (0, glob[2])})}, {}
    for k in values:
        if k in stored:
            legacy[k] = pblock.ParamBlock({0: (0, values[k])})
        else:
            legacy[k] = pblock.ParamBlock({0: (0, None)}, controllers={0: 0})
        refs[k] = 500 + k
    chunk = _Chunk(0, [_channel(k, points.get(k, 26), settings.get(k, _settings(k not in off, own.get(k, OFF))))
                       for k in values])
    scene = types.SimpleNamespace(chunk=lambda i: chunk, refs=lambda i: {0: 1000 + i - 500})
    m = smooth_modifier(index=9)._replace(class_id=classids.MORPHER, legacy=legacy, refs=refs)
    return scene, m


class Morpher(unittest.TestCase):

    def reason(self, values, points=None, stored=(), issues=(), **kw):
        scene, m = _morpher(values, points, stored, **kw)
        by_controller = {1000 + k: v for k, v in values.items()}

        def value(_scene, j):
            return by_controller[j], [object()] if j - 1000 in issues else []

        with mock.patch.object(rest.controllers, "parameter_value", side_effect=value):
            return rest.morpher(scene, m)

    def test_at_rest(self):
        self.assertEqual(self.reason({1: 0.0, 2: 0.0}), rest.MORPHER_REST)
        self.assertEqual(self.reason({}), rest.MORPHER_REST)

    def test_channels_not_at_0(self):
        self.assertEqual(self.reason({1: 0.0, 2: 25.5, 4: -10.0}, glob=(False, 0.0, 100.0)),
                         "channel 2 is at 25.5 %, channel 4 is at -10 %, " + rest.MORPHER_REST)
        self.assertEqual(self.reason({k: 10.0 * k for k in range(1, 5)}),
                         "channel 1 is at 10 %, channel 2 is at 20 %, channel 3 is at 30 %, 1 more channel is not "
                         "at 0, " + rest.MORPHER_REST)
        self.assertEqual(self.reason({k: 1.0 for k in range(1, 7)}),
                         "channel 1 is at 1 %, channel 2 is at 1 %, channel 3 is at 1 %, 3 more channels are not at "
                         "0, " + rest.MORPHER_REST)

    def test_switched_off_is_left_out(self):
        self.assertEqual(self.reason({1: 50.0, 2: 20.0}, off=(1,)), "channel 2 is at 20 %, " + rest.MORPHER_REST)
        self.assertEqual(self.reason({1: 50.0}, off=(1,)), rest.MORPHER_REST)

    def test_the_global_limits_bound_every_channel(self):
        glob = (True, -20.0, 60.0)
        self.assertEqual(self.reason({1: 150.0, 2: -40.0, 3: 30.0}, glob=glob),
                         "channel 1 is at 60 %, channel 2 is at -20 %, channel 3 is at 30 %, " + rest.MORPHER_REST)
        # on, they are used and a channel's own are not
        self.assertEqual(self.reason({1: 50.0}, glob=glob, own={1: (True, -10.0, 30.0)}),
                         "channel 1 is at 50 %, " + rest.MORPHER_REST)
        # the default 0 / 100: a channel below 0 is at 0
        self.assertEqual(self.reason({1: -40.0, 2: 150.0}), "channel 2 is at 100 %, " + rest.MORPHER_REST)

    def test_a_channels_own_limits_when_the_global_ones_are_off(self):
        glob, own = (False, 0.0, 100.0), (True, -10.0, 30.0)
        self.assertEqual(self.reason({1: 50.0, 2: -40.0, 3: 150.0}, glob=glob, own={1: own, 2: own}),
                         "channel 1 is at 30 %, channel 2 is at -10 %, channel 3 is at 150 %, " + rest.MORPHER_REST)
        self.assertEqual(self.reason({1: 50.0}, glob=glob, own={1: (True, 0.0, 0.0)}), rest.MORPHER_REST)
        # bounded before it is compared with 0: limits that leave 0 out move a channel at 0
        self.assertEqual(self.reason({1: 0.0}, glob=(True, 10.0, 60.0)), "channel 1 is at 10 %, " + rest.MORPHER_REST)

    def test_limits_that_cannot_be_read(self):
        # the global ones: no block, not stored (None), not a number, not finite, Minimum above Maximum
        scene, m = _morpher({1: 50.0})
        value = mock.Mock(return_value=(50.0, []))
        with mock.patch.object(rest.controllers, "parameter_value", value):
            for block in (None, pblock.ParamBlock({0: (1, None), 1: (0, 0.0), 2: (0, 100.0)}),
                          pblock.ParamBlock({0: (0, 1.0), 1: (0, 0.0), 2: (0, 100.0)}),
                          pblock.ParamBlock({0: (1, 1), 1: (0, None), 2: (0, 100.0)}),
                          pblock.ParamBlock({0: (1, 1), 1: (0, 0.0), 2: (0, math.inf)}),
                          pblock.ParamBlock({0: (1, 1), 1: (0, 80.0), 2: (0, 20.0)})):
                legacy = dict(m.legacy)
                legacy.pop(0)
                if block is not None:
                    legacy[0] = block
                self.assertEqual(rest.morpher(scene, m._replace(legacy=legacy)), rest.MORPHER_REST, block)
        # a channel's: settings missing or short, its own limits not finite or Minimum above Maximum
        glob = (False, 0.0, 100.0)
        for bad in (_Chunk(0x0131, payload=b""), _Chunk(0x0130, payload=b"\x01" * 27),
                    _Chunk(0x0130, payload=_settings().payload + b"\x00" * 4),
                    _settings(own=(True, math.nan, 30.0)), _settings(own=(True, 40.0, 30.0))):
            self.assertEqual(self.reason({1: 50.0, 2: 20.0}, glob=glob, settings={1: bad}),
                             "channel 2 is at 20 %, " + rest.MORPHER_REST, bad.payload)
        # off, or the global limits on, a channel's own limits are not read
        bad = _settings(own=(False, math.nan, 0.0))
        self.assertEqual(self.reason({1: 50.0}, glob=glob, settings={1: bad}),
                         "channel 1 is at 50 %, " + rest.MORPHER_REST)
        bad = _settings(own=(True, math.nan, 0.0))
        self.assertEqual(self.reason({1: 50.0}, settings={1: bad}), "channel 1 is at 50 %, " + rest.MORPHER_REST)

    def test_a_stored_value(self):
        self.assertEqual(self.reason({1: 30.0}, stored=(1,)), "channel 1 is at 30 %, " + rest.MORPHER_REST)

    def test_what_cannot_tell_is_left_out(self):
        # an empty channel, a controller with an issue, a value that is not finite or not a number
        self.assertEqual(self.reason({1: 50.0}, points={1: 0}), rest.MORPHER_REST)
        self.assertEqual(self.reason({1: 50.0}, issues=(1,)), rest.MORPHER_REST)
        self.assertEqual(self.reason({1: math.inf, 2: math.nan, 3: None, 4: (1.0, 2.0, 3.0)}), rest.MORPHER_REST)
        self.assertEqual(self.reason({1: 50.0, 2: 20.0}, issues=(1,)), "channel 2 is at 20 %, " + rest.MORPHER_REST)

    def test_another_layout_is_not_read(self):
        scene, m = _morpher({1: 50.0})
        two = pblock.ParamBlock({0: (0, None), 1: (0, None)}, controllers={0: 0, 1: 1})
        shifted = pblock.ParamBlock({0: (0, None)}, controllers={0: 1})
        value = mock.Mock(return_value=(50.0, []))
        with mock.patch.object(rest.controllers, "parameter_value", value):
            for block in (two, shifted):
                self.assertEqual(rest.morpher(scene, m._replace(legacy={**m.legacy, 1: block})), rest.MORPHER_REST)
            wide = types.SimpleNamespace(chunk=scene.chunk, refs=lambda i: {0: 1001, 1: 1002})
            self.assertEqual(rest.morpher(wide, m), rest.MORPHER_REST)
            self.assertEqual(rest.morpher(scene, m._replace(refs={})), rest.MORPHER_REST)
        value.assert_not_called()

    def test_a_damaged_chunk_gives_the_plain_line(self):
        scene, m = _morpher({1: 50.0})

        def broken(_i):
            raise controllers.ChunkError("damaged")

        with mock.patch.object(rest.controllers, "parameter_value", return_value=(50.0, [])):
            self.assertEqual(rest.morpher(types.SimpleNamespace(chunk=broken, refs=scene.refs), m),
                             rest.MORPHER_REST)
            short = _Chunk(0, [_Chunk(0x0200, [_Chunk(0x0101, payload=b"\x01")])])
            self.assertEqual(rest.morpher(types.SimpleNamespace(chunk=lambda i: short, refs=scene.refs), m),
                             rest.MORPHER_REST)


@unittest.skipUnless(os.path.exists(REST), "no stack_rest")
class Skin(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.cf = cfb.CompoundFile(REST)
        cls.scene = reader_scene.Scene.from_file(cls.cf)
        stacks = reader_modifiers.Modifiers(cls.scene)
        cls.skins = {}
        for i in cls.scene.walk():
            node = cls.scene.node(i)
            if node.name in ("FixtureRestSkin", "FixtureRestSkinPosed"):
                cls.skins[node.name] = stacks.stack(node).modifiers[0]

    @classmethod
    def tearDownClass(cls):
        cls.cf.close()

    def test_rest_and_posed(self):
        self.assertIs(rest.skin_posed(self.scene, self.skins["FixtureRestSkin"]), False)
        self.assertIs(rest.skin_posed(self.scene, self.skins["FixtureRestSkinPosed"]), True)
        self.assertEqual(rest.skin(self.scene, self.skins["FixtureRestSkin"]), rest.SKIN_REST)
        self.assertEqual(rest.skin(self.scene, self.skins["FixtureRestSkinPosed"]), rest.SKIN_POSED)

    def test_under_an_object_offset(self):
        """stack_rest_b: 0x0010 is the skinned node's object matrix (its offset times its node matrix), 0x0480 the
        bone's node matrix; both told at rest and posed, also with node and bone moved together."""
        want = {"FixtureRestBSkinPivot": False, "FixtureRestBSkinPivotPosed": True, "FixtureRestBSkinPivotMoved": False,
                "FixtureRestBSkinBonePivot": False, "FixtureRestBSkinBonePivotPosed": True}
        with cfb.CompoundFile(REST_B) as cf:
            scene = reader_scene.Scene.from_file(cf)
            stacks = reader_modifiers.Modifiers(scene)
            got = {}
            for i in scene.walk():
                node = scene.node(i)
                if node.name in want:
                    got[node.name] = rest.skin_posed(scene, stacks.stack(node).modifiers[0])
        self.assertEqual(got, want)

    def test_another_layout_is_not_known(self):
        m = self.skins["FixtureRestSkinPosed"]
        bone = m.refs[rest.SKIN_BONE_SLOT]
        other = next(j for j in self.scene.node_indices if j != bone)
        moved = dict(m.refs)
        moved[9] = moved.pop(rest.SKIN_BONE_SLOT)
        for refs in ({**m.refs, 11: other}, moved, {**m.refs, 25: m.refs[0]}, {}):
            self.assertIsNone(rest.skin_posed(self.scene, m._replace(refs=refs)), refs)
            self.assertEqual(rest.skin(self.scene, m._replace(refs=refs)), rest.SKIN_REST)

    def test_a_context_without_its_data_is_not_known(self):
        m = self.skins["FixtureRestSkinPosed"]
        for context in (None, reader_modifiers.Context(IDENTITY, None, None),
                        reader_modifiers.Context(IDENTITY, None, _Chunk(0x2512, []))):
            self.assertIsNone(rest.skin_posed(self.scene, m._replace(context=context)))

    def test_a_transform_that_cannot_tell_is_not_known(self):
        m = self.skins["FixtureRestSkinPosed"]

        class Issues:
            def __init__(self, _scene):
                self.issues = ["unknown class"]

            def world(self, _i):
                return IDENTITY

            def offset(self, _i):
                return IDENTITY

            def object_world(self, i):
                return rest.multiply(self.offset(i), self.world(i))

        class NotFinite(Issues):
            def __init__(self, _scene):
                self.issues = []

            def world(self, _i):
                return IDENTITY[:3] + ((math.nan, 0.0, 0.0, 1.0),)

        class Scaled(NotFinite):  # an object offset that scales: no fixture shows what 0x0010 holds then
            def world(self, _i):
                return IDENTITY

            def offset(self, _i):
                return ((2.0, 0.0, 0.0, 0.0),) + IDENTITY[1:]

        class Mirrored(Scaled):
            def offset(self, _i):
                return ((-1.0, 0.0, 0.0, 0.0),) + IDENTITY[1:]

        for kind in (Issues, NotFinite, Scaled, Mirrored):
            with mock.patch.object(rest.controllers, "Transforms", kind):
                self.assertIsNone(rest.skin_posed(self.scene, m), kind.__name__)
                self.assertEqual(rest.skin(self.scene, m), rest.SKIN_REST)

    def test_bone_and_node_moved_together_are_at_rest(self):
        # the probe's rule p * S * inverse(B) * N * inverse(S'): the identity when N = B * W and S' = S * W
        bound_bone = ((0.0, 0.0, 1.0, 0.0), (1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 40.0, 0.0, 1.0))
        bound_node = IDENTITY[:3] + ((0.0, 40.0, 0.0, 1.0),)
        w = ((0.0, 1.0, 0.0, 0.0), (-1.0, 0.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (12.0, -7.0, 3.0, 1.0))
        mul = rest.multiply
        self.assertIs(rest._moved((bound_bone, bound_bone), (bound_node, bound_node)), False)
        self.assertIs(rest._moved((bound_bone, mul(bound_bone, w)), (bound_node, mul(bound_node, w))), False)
        self.assertIs(rest._moved((bound_bone, mul(bound_bone, w)), (bound_node, bound_node)), True)
        self.assertIs(rest._moved((bound_bone, bound_bone), (bound_node, mul(bound_node, w))), True)
        flat = IDENTITY[:2] + ((0.0, 0.0, 0.0, 0.0), IDENTITY[3])  # cannot be inverted
        self.assertIsNone(rest._moved((flat, bound_bone), (bound_node, bound_node)))

    def test_a_damaged_file_gives_the_plain_line(self):
        m = self.skins["FixtureRestSkinPosed"]

        def broken(_i):
            raise controllers.ChunkError("damaged")

        scene = types.SimpleNamespace(node_indices=self.scene.node_indices, chunk=broken)
        self.assertEqual(rest.skin(scene, m), rest.SKIN_REST)
