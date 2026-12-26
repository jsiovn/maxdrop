# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/reader/modifiers.py, the modifier stack of a node: no Blender. Every committed fixture against
its 3ds Max oracle (classes, names, order, the three switches, the modifier context), stack_basic's instanced
modifier and nested stack, and synthetic Scene streams for the world-space derived object and damaged input.

    python -I -m unittest discover tests
"""
import glob
import importlib
import json
import math
import os
import re
import struct
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIXTURES = sorted(glob.glob(os.path.join(ROOT, "tests", "fixtures", "*.max")))
STACK_BASIC = os.path.join(ROOT, "tests", "fixtures", "stack_basic.max")
STACK_EDITS = os.path.join(ROOT, "tests", "fixtures", "stack_edits.max")
STACK_DEFORM = os.path.join(ROOT, "tests", "fixtures", "stack_deform.max")
# FFD(box) and FFD(cyl) keep an empty name, and 3ds Max shows the class name with the point counts appended
# (FFD(box) 4x4x4, stack_ffd): MaxDrop names them by the class directory
COUNTS_IN_SHOWN_NAME = {(0x8AB36CC5, 0x82D7FE74), (0x98F37A63, 0x3FFE9BCA)}
SHOWN_COUNTS = re.compile(r" \d+x\d+x\d+$")


_PKG = "maxdrop_convert_test"  # the package the convert tests make: maxdrop/__init__.py (bpy) never runs
if _PKG not in sys.modules:
    _pkg = types.ModuleType(_PKG)
    _pkg.__path__ = [os.path.join(ROOT, "maxdrop")]
    sys.modules[_PKG] = _pkg
cfb = importlib.import_module(_PKG + ".reader.cfb")
chunks = importlib.import_module(_PKG + ".reader.chunks")
classdir = importlib.import_module(_PKG + ".reader.classdir")
scene = importlib.import_module(_PKG + ".reader.scene")
pblock = importlib.import_module(_PKG + ".reader.pblock")
modifiers = importlib.import_module(_PKG + ".reader.modifiers")
ChunkError = chunks.ChunkError


IDENTITY_4 = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0))


def _oracle(path):
    with open(path[:-4] + ".oracle.json", encoding="ascii") as f:
        return json.load(f)


def _cid(pair):
    return tuple(int(x, 16) for x in pair)


def _close(test, got, want, msg):
    test.assertEqual(len(got), len(want), msg)
    for g, w in zip(got, want):
        test.assertTrue(math.isclose(g, w, rel_tol=1e-5, abs_tol=1e-4), "%s: %r vs %r" % (msg, got, want))


def _stacks(path):
    """{node name: (ModifierStack, node)} of a fixture, read once."""
    with cfb.CompoundFile(path) as cf:
        s = scene.Scene.from_file(cf)
        reader = modifiers.Modifiers(s)
        out = {}
        for n in s.nodes():
            out[n.name] = (reader.stack(n), s.object_stack(n.object) if n.object is not None else None)
        return out


@unittest.skipUnless(FIXTURES, "no fixtures")
class TestFixtures(unittest.TestCase):
    def test_every_fixture_against_the_oracle(self):
        """Class, name, switches and context of every modifier, bottom first (the oracle lists them top first),
        and the base object, which is the one Scene.object_stack finds."""
        for path in FIXTURES:
            oracle = _oracle(path)
            with self.subTest(fixture=os.path.basename(path)):
                stacks = _stacks(path)
                for n in oracle["nodes"]:
                    st, plain = stacks[n["name"]]
                    label = n["name"]
                    self.assertEqual([why for _i, why in st.issues], [], label)
                    self.assertEqual(st.base, plain.base if plain is not None else None, label)
                    want = list(reversed(n["modifiers"]))
                    self.assertEqual([m.class_id for m in st.modifiers], [_cid(m["class_id"]) for m in want], label)
                    # getModContextTM answers undefined for a world-space modifier: the oracle's context is null
                    self.assertEqual([m.world_space for m in st.modifiers], [w["context_tm"] is None for w in want],
                                     label)
                    # a binding keeps an empty name: the class directory's (MapScaler), not the one 3ds Max shows
                    # (Map Scaler Binding)
                    self.assertEqual([m.name for m in st.modifiers if not m.world_space],
                                     [SHOWN_COUNTS.sub("", w["name"]) if _cid(w["class_id"]) in COUNTS_IN_SHOWN_NAME
                                      else w["name"] for w in want if w["context_tm"] is not None], label)
                    self.assertEqual([(m.enabled, m.enabled_in_views, m.enabled_in_renders) for m in st.modifiers],
                                     [(m["enabled"], m["enabled_in_views"], m["enabled_in_renders"]) for m in want],
                                     label)
                    for m, w in zip(st.modifiers, want):
                        self.assertIsNotNone(m.context, label)
                        if m.world_space:  # its context in the file: identity, the box of the stack below
                            self.assertEqual(m.context.tm, IDENTITY_4, label)
                            continue
                        _close(self, [v for row in m.context.tm for v in row[:3]], w["context_tm"], label)
                        self.assertEqual([row[3] for row in m.context.tm], [0.0, 0.0, 0.0, 1.0], label)
                        # Max computes a context's box when the modifier first needs it: the file may hold none
                        if m.context.box is not None:
                            _close(self, m.context.box[0] + m.context.box[1],
                                   w["context_bbox_min"] + w["context_bbox_max"], label)

    @unittest.skipUnless(os.path.exists(STACK_BASIC), "no stack_basic")
    def test_stack_basic(self):
        stacks = _stacks(STACK_BASIC)
        smooth = stacks["FixtureTurbo"][0]
        self.assertEqual([m.name for m in smooth.modifiers], ["FixtureUVW", "TurboSmooth"])  # bottom first
        uvw, turbo = smooth.modifiers
        # UVW Map keeps the old ParamBlock: 0 map type (4 = box), 9..11 length, width, height
        self.assertEqual(list(uvw.blocks), [])
        old = next(iter(uvw.legacy.values()))
        self.assertEqual((old.get(0), old.get(9), old.get(10), old.get(11)), (4, 30.0, 30.0, 30.0))
        self.assertIsNotNone(uvw.gizmo)
        # TurboSmooth: a ParamBlock2, parameter 0 = iterations
        self.assertEqual([b.get(0) for b in turbo.blocks.values()], [2])
        self.assertIsNone(turbo.gizmo)
        self.assertEqual(smooth.modifiers[0].context.box, ((-10.0, -10.0, 0.0), (10.0, 10.0, 20.0)))

        flags = stacks["FixtureFlags"][0]
        self.assertEqual([(m.name, m.enabled, m.enabled_in_views, m.enabled_in_renders) for m in flags.modifiers],
                         [("Bend", False, True, True), ("Taper", True, False, True), ("Twist", True, True, False)])
        self.assertEqual([m.active for m in flags.modifiers], [False, False, True])
        self.assertEqual([m.renders for m in flags.modifiers], [False, True, False])

        a, b = stacks["FixtureSharedA"][0], stacks["FixtureSharedB"][0]
        self.assertEqual(a.modifiers[0].index, b.modifiers[0].index)  # one modifier object on two nodes
        self.assertNotEqual(a.derived, b.derived)
        self.assertEqual(a.modifiers[0].context.tm[3], (-10.0, 0.0, -10.0, 1.0))
        self.assertEqual(b.modifiers[0].context.tm[3], (10.0, 0.0, -10.0, 1.0))
        self.assertEqual(a.modifiers[0].context.box, ((-15.0, -5.0, -10.0), (15.0, 5.0, 10.0)))
        self.assertEqual(a.modifiers[0].name, "FixtureNoise")

        nested, ref = stacks["FixtureNested"][0], stacks["FixtureNestedRef"][0]
        self.assertEqual(nested.base, ref.base)
        self.assertEqual([m.name for m in ref.modifiers], ["Taper", "Twist"])
        self.assertEqual(ref.modifiers[0].index, nested.modifiers[0].index)
        self.assertEqual(len(ref.derived), 2)
        self.assertEqual(ref.derived[1], nested.derived[0])
        self.assertEqual(ref.modifiers[0].derived, nested.derived[0])  # the derived object holding each one
        self.assertEqual(ref.modifiers[1].derived, ref.derived[0])

    @unittest.skipUnless(os.path.exists(STACK_EDITS), "no stack_edits")
    def test_edit_poly_block(self):
        """Edit Poly's block keeps parameter 13 as a matrix3 (type 20): the identity on FixtureEPolyPlain."""
        (edit_poly,) = _stacks(STACK_EDITS)["FixtureEPolyPlain"][0].modifiers
        (block,) = edit_poly.blocks.values()
        self.assertEqual((block.param(13).base_type, block.issues), (20, ()))
        self.assertEqual(block.get(13), IDENTITY_4)

    @unittest.skipUnless(os.path.exists(STACK_EDITS) and os.path.exists(STACK_DEFORM), "no stack_edits")
    def test_context_data_and_slot(self):
        """The per-node data (0x2512) of a context, kept detached from the file: Edit Spline, Edit Mesh and Edit
        Poly have a container, TurboSmooth an empty leaf, UVW Map, Smooth and FFD none; slot is the reference slot
        of the derived object the context belongs to (the top of the stack is slot 0)."""
        edits, deform = _stacks(STACK_EDITS), _stacks(STACK_DEFORM)  # read with the compound file closed after
        kinds = set()
        for name, (st, _plain) in edits.items():
            for m in st.modifiers:
                data = m.context.data
                if m.name in ("Edit Spline", "Edit Mesh", "Edit Poly"):
                    self.assertEqual((data.id, data.container), (0x2512, True), name)
                    self.assertGreater(len(data.children), 0, name)  # readable after the file is closed
                    kinds.add(m.name)
                elif m.name == "TurboSmooth":
                    self.assertEqual((data.id, data.container, data.payload_size), (0x2512, False, 0), name)
                else:
                    self.assertIsNone(data, "%s %s" % (name, m.name))
        self.assertEqual(kinds, {"Edit Spline", "Edit Mesh", "Edit Poly"})
        for name, (st, _plain) in deform.items():
            for m in st.modifiers:
                if m.name != "TurboSmooth":
                    self.assertIsNone(m.context.data, "%s %s" % (name, m.name))
        uvw, ffd = deform["FixtureFFDPointsUVW"][0].modifiers[::-1]  # bottom first: FFD, then the UVW Map
        self.assertEqual((uvw.name, uvw.slot, ffd.name, ffd.slot), ("UVW Map", 0, "FFD 2x2x2", 1))
        turbo, epoly = edits["FixtureEPolyTurbo"][0].modifiers[::-1]
        self.assertEqual((turbo.slot, epoly.slot), (0, 1))

    def test_stack_wsm(self):
        """A Map Scaler binding: node slot 1 is a 0x2033 derived object over the 0x2032 one (FixtureWSM) or over
        the base object (FixtureWSMOnly); the binding comes last, world_space, and Scene.object_stack agrees."""
        path = os.path.join(ROOT, "tests", "fixtures", "stack_wsm.max")
        with cfb.CompoundFile(path) as cf:
            s = scene.Scene.from_file(cf)
            by_name = {n.name: n for n in s.nodes()}
            reader = modifiers.Modifiers(s)
            for name, depth in (("FixtureWSM", 2), ("FixtureWSMOnly", 1)):
                n = by_name[name]
                self.assertEqual(s.class_index(n.object), modifiers.WSM_DERIVED_OBJECT, name)
                self.assertIsNone(s.entry(n.object), name)
                st, plain = reader.stack(n), s.object_stack(n.object)
                self.assertEqual(len(st.derived), depth, name)
                self.assertEqual((plain.base, plain.derived), (st.base, st.derived), name)
                self.assertEqual(plain.modifiers, tuple(m.index for m in reversed(st.modifiers)), name)
                base = s.entry(st.base)
                self.assertEqual((base.class_a, base.class_b), (0x1BF8338D, 0x192F6098), name)  # Editable Poly
                self.assertEqual([(m.name, m.superclass, m.world_space, m.derived) for m in st.modifiers][-1],
                                 ("MapScaler", 0x820, True, n.object), name)
                self.assertEqual(st.issues, (), name)
            wsm = reader.stack(by_name["FixtureWSM"])
            self.assertEqual([(m.name, m.world_space) for m in wsm.modifiers], [("UVW Map", False),
                                                                                 ("MapScaler", True)])
            self.assertEqual(s.class_index(wsm.derived[1]), modifiers.DERIVED_OBJECT)

    def test_box_not_computed(self):
        """modifier_pivot was saved before anything evaluated its stacks: the Bend and the TurboSmooth have the
        empty box (+1e30 .. -1e30), the UVW Map one; the oracle, dumped after evaluating, has all three."""
        stacks = _stacks(os.path.join(ROOT, "tests", "fixtures", "modifier_pivot.max"))
        uvw, bend = stacks["FixtureBent"][0].modifiers
        self.assertEqual((uvw.context.box, bend.context.box), (((-5.0, -5.0, 0.0), (5.0, 5.0, 40.0)), None))
        self.assertIsNone(stacks["FixtureSmooth"][0].modifiers[0].context.box)
        # stack_ffd_b: FixtureFFDNoBox's FFD (a copy of FixtureFFD2All's) saved with its box set back to not computed,
        # the UVW Map above it never evaluated; FixtureFFD2All's FFD keeps the box of the object below
        stacks = _stacks(os.path.join(ROOT, "tests", "fixtures", "stack_ffd_b.max"))
        self.assertEqual([m.context.box for m in stacks["FixtureFFDNoBox"][0].modifiers], [None, None])
        self.assertEqual(stacks["FixtureFFD2All"][0].modifiers[0].context.box,
                         ((-10.0, -10.0, 0.0), (10.0, 10.0, 20.0)))

    def test_module_function(self):
        with cfb.CompoundFile(STACK_BASIC) as cf:
            s = scene.Scene.from_file(cf)
            n = next(n for n in s.nodes() if n.name == "FixtureFlags")
            def key(st):  # parameter blocks are compared by what they hold, not by identity
                return st.base, st.derived, st.issues, [m._replace(blocks=sorted(m.blocks), legacy=sorted(m.legacy))
                                                        for m in st.modifiers]
            self.assertEqual(key(modifiers.stack(s, n)), key(modifiers.Modifiers(s).stack(n)))
            self.assertEqual(key(modifiers.Modifiers(s).object_stack(n.object)), key(modifiers.stack(s, n)))


def leaf(cid, payload=b""):
    return struct.pack("<HI", cid, 6 + len(payload)) + payload


def node(cid, *children):
    body = b"".join(children)
    return struct.pack("<HI", cid, (6 + len(body)) | 0x80000000) + body


def _entry(a, b, superclass, name):
    return node(0x2040, leaf(0x2060, struct.pack("<iIII", -1, a, b, superclass)),
                leaf(0x2042, name.encode("utf-16-le")))


def _refs(*values):
    return leaf(0x2034, struct.pack("<%di" % len(values), *values))


IDENTITY = struct.pack("<12fI", 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 7)
EMPTY_BOX = struct.pack("<6f", 1e30, 1e30, 1e30, -1e30, -1e30, -1e30)


def _context(tm=IDENTITY, box=EMPTY_BOX):
    parts = [leaf(0x2510, tm)] if tm is not None else []
    if box is not None:
        parts.append(leaf(0x2511, box))
    return node(0x2500, *parts, leaf(0x2513, b"\x00\x01\x04\x00"))


def _derived(cid, refs, contexts):
    return node(cid, _refs(*refs), leaf(0x204B, b"\x2e"), *contexts, leaf(0x2501))


def _modifier(cls, *info):
    return node(cls, leaf(0x204B, b"\x2e"), node(0x39BF, *info))


def _scene(*objects):
    """Class indices: 0 Editable Poly, 1 Bend (modifier), 2 Map Scaler (world-space modifier), 3 Node, 4 Edit Poly,
    5 VRayDisplacementMod, 6 CoronaDisplacementMod."""
    classes = classdir.ClassDirectory.parse(
        _entry(0x1BF8338D, 0x192F6098, 0x10, "Editable Poly") + _entry(0x10, 0, 0x810, "Bend") +
        _entry(0x2A3C4D5E, 0, 0x820, "MapScaler") + _entry(1, 0, 1, "Node") +
        _entry(0x79AA6E1D, 0x71A075B7, 0x810, "Edit Poly") +
        _entry(0x765F3FE6, 0x15716C20, 0x810, "VRayDisplacementMod") +
        _entry(0xAB654816, 0x55168506, 0x810, "CoronaDisplacementMod"))
    return scene.Scene(node(0x2025, *objects), classes)


class TestSynthetic(unittest.TestCase):
    def test_world_space_derived_object(self):
        """0x2033 (stack_wsm's FixtureWSM, a Map Scaler binding): [world-space modifiers, the object's derived
        object]; its modifiers come last, marked world_space."""
        s = _scene(node(0), _modifier(1, leaf(0x0100)), _modifier(2, leaf(0x0100)),
                   _derived(0x2032, (1, 0), [_context()]), _derived(0x2033, (2, 3), [_context()]))
        st = modifiers.Modifiers(s).object_stack(4)
        self.assertEqual(st.base, 0)
        self.assertEqual([(m.index, m.name, m.world_space) for m in st.modifiers],
                         [(1, "Bend", False), (2, "MapScaler", True)])
        self.assertEqual(st.derived, (4, 3))
        self.assertEqual(st.issues, ())
        self.assertEqual(s.object_stack(4), scene.Stack(0, (2, 1), (4, 3)))  # top first

    def test_no_object_and_bare_object(self):
        s = _scene(node(0))
        reader = modifiers.Modifiers(s)
        self.assertEqual(reader.object_stack(None), modifiers.ModifierStack(None, (), (), ()))
        self.assertEqual(reader.object_stack(0), modifiers.ModifierStack(0, (), (), ()))

    def test_empty_slots_and_empty_base(self):
        s = _scene(node(0), _modifier(1), _derived(0x2032, (-1, 1, -1), [_context(), _context()]))
        st = modifiers.Modifiers(s).object_stack(2)
        self.assertEqual((st.base, [m.index for m in st.modifiers]), (None, [1]))

    def test_missing_and_damaged_contexts(self):
        """A context that is missing or short leaves that modifier without one (an issue); the stack is kept."""
        s = _scene(node(0), _modifier(1), _modifier(1),
                   _derived(0x2032, (1, 2, 0), [_context(tm=IDENTITY[:20])]))
        st = modifiers.Modifiers(s).object_stack(3)
        self.assertEqual([m.index for m in st.modifiers], [2, 1])
        self.assertEqual([m.context for m in st.modifiers], [None, None])
        self.assertEqual(len(st.issues), 2)

    def test_context_without_a_matrix(self):
        """A context without 0x2510 (stack_xform's FixtureXFormReset: 0x2511 and 0x2513 only) is the identity, as
        getModContextTM answers, with its box and data and no issue; a damaged 0x2510 stays an issue."""
        data = node(0x2512, leaf(0x2740, struct.pack("<I", 4)))
        box = struct.pack("<6f", -1, -2, -3, 1, 2, 3)
        s = _scene(node(0), _modifier(1), _modifier(1),
                   _derived(0x2032, (1, 2, 0), [_context(tm=None, box=box), node(0x2500, data)]))
        st = modifiers.Modifiers(s).object_stack(3)
        top, bottom = st.modifiers[::-1]
        self.assertEqual(st.issues, ())
        self.assertEqual((top.context.tm, top.context.box), (IDENTITY_4, ((-1.0, -2.0, -3.0), (1.0, 2.0, 3.0))))
        self.assertEqual((bottom.context.tm, bottom.context.box), (IDENTITY_4, None))
        self.assertEqual(bottom.context.data.first(0x2740).unpack("<I"), (4,))
        s = _scene(node(0), _modifier(1), _derived(0x2032, (1, 0), [_context(tm=IDENTITY[:47])]))
        st = modifiers.Modifiers(s).object_stack(2)
        self.assertIsNone(st.modifiers[0].context)
        self.assertEqual([why for _i, why in st.issues], ["modifier context 0: 0x2510 of 47 bytes"])

    def test_non_finite_tm_and_box(self):
        nan_tm = struct.pack("<12fI", float("nan"), 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 7)
        s = _scene(node(0), _modifier(1), _derived(0x2032, (1, 0), [_context(tm=nan_tm, box=b"\x00" * 7)]))
        st = modifiers.Modifiers(s).object_stack(2)
        self.assertIsNone(st.modifiers[0].context)
        self.assertEqual(len(st.issues), 2)

    def test_flags_and_name(self):
        name = "Bent ä".encode("utf-16-le")
        s = _scene(node(0), _modifier(1, leaf(0x0100, name), leaf(0x0110), leaf(0x0130)), node(1),
                   _derived(0x2032, (1, 0), [_context()]), _derived(0x2032, (2, 0), [_context()]))
        reader = modifiers.Modifiers(s)
        m = reader.object_stack(3).modifiers[0]
        self.assertEqual((m.name, m.enabled, m.enabled_in_views, m.enabled_in_renders), ("Bent ä", False, True,
                                                                                           False))
        bare = reader.object_stack(4).modifiers[0]  # no 0x39BF at all: the class name, every switch on
        self.assertEqual((bare.name, bare.enabled, bare.enabled_in_views, bare.enabled_in_renders),
                         ("Bend", True, True, True))

    def test_info_one_container_down(self):
        """Three classes keep their 0x39BF in a container of their own (displacement_vray and modifier_switches show them, against
        their oracles above);
        no other class is looked at there."""
        name = leaf(0x0100, "Moved".encode("utf-16-le"))

        def read(cls, *children):
            s = _scene(node(0), node(cls, leaf(0x204B, b"\x2e"), *children), _derived(0x2032, (1, 0), [_context()]))
            m = modifiers.Modifiers(s).object_stack(2)
            self.assertEqual(m.issues, ())
            return m.modifiers[0].name, m.modifiers[0].enabled

        for cls, holder, shown in ((4, 0x0080, "Edit Poly"), (5, 0x0101, "VRayDisplacementMod"),
                                   (6, 0x0FA0, "CoronaDisplacementMod")):
            info = node(0x39BF, name, leaf(0x0110))
            self.assertEqual(read(cls, node(holder, info)), ("Moved", False))
            self.assertEqual(read(cls, leaf(holder, b"\x01\x00\x00\x00")), (shown, True))
            self.assertEqual(read(cls, node(holder, leaf(0x0100))), (shown, True))
            self.assertEqual(read(cls), (shown, True))
            self.assertEqual(read(1, node(holder, info)), ("Bend", True))

    def test_damaged_holder_poisons_only_its_modifier(self):
        """As a damaged 0x39BF: an issue, the class name and every switch on, the other modifier read."""
        bad = struct.pack("<HI", 0x39BF, 6 + 400) + b"ab"
        s = _scene(node(0), node(4, leaf(0x204B, b"\x2e"), node(0x0080, bad)), _modifier(1, leaf(0x0110)),
                   _derived(0x2032, (1, 2, 0), [_context(), _context()]))
        st = modifiers.Modifiers(s).object_stack(3)
        self.assertEqual([(m.index, m.name, m.enabled) for m in st.modifiers],
                         [(2, "Bend", False), (1, "Edit Poly", True)])
        self.assertEqual([i for i, _why in st.issues], [1])

    def test_cycle(self):
        s = _scene(node(0), _modifier(1), _derived(0x2032, (1, 3), [_context()]),
                   _derived(0x2032, (1, 2), [_context()]))
        with self.assertRaises(ChunkError):
            modifiers.Modifiers(s).object_stack(2)

    def test_damaged_modifier_poisons_itself(self):
        """A modifier whose references cannot be read keeps its class and switches, no blocks, and an issue."""
        s = _scene(node(0), node(1, leaf(0x2034, b"\x01\x02\x03")), _derived(0x2032, (1, 0), [_context()]))
        st = modifiers.Modifiers(s).object_stack(2)
        self.assertEqual([(m.index, m.blocks, m.legacy) for m in st.modifiers], [(1, {}, {})])
        self.assertEqual(len(st.issues), 1)

    def test_damaged_info_poisons_only_its_modifier(self):
        """A 0x39BF whose child claims more bytes than it holds: that modifier keeps its class name and every
        switch on, the stack and the other modifier are read."""
        bad = struct.pack("<HI", 0x0100, 6 + 400) + b"ab"
        s = _scene(node(0), node(1, leaf(0x204B, b"\x2e"), node(0x39BF, bad)), _modifier(1, leaf(0x0110)),
                   _derived(0x2032, (1, 2, 0), [_context(), _context()]))
        st = modifiers.Modifiers(s).object_stack(3)
        self.assertEqual([(m.index, m.name, m.enabled) for m in st.modifiers], [(2, "Bend", False), (1, "Bend", True)])
        self.assertEqual([i for i, _why in st.issues], [1])

    def test_shared_modifier_issues_on_every_stack(self):
        """One damaged modifier in two stacks: both name it, whichever is read first."""
        s = _scene(node(0), node(1, leaf(0x2034, b"\x01\x02\x03")), _derived(0x2032, (1, 0), [_context()]),
                   _derived(0x2032, (1, 0), [_context()]))
        reader = modifiers.Modifiers(s)
        self.assertEqual([len(reader.object_stack(i).issues) for i in (2, 3, 2)], [1, 1, 1])

    def test_not_a_modifier_in_a_modifier_slot(self):
        """A geometry object or a derived object where a modifier belongs: kept, named in issues, not followed."""
        s = _scene(node(0), node(0), _derived(0x2032, (1, 0), [_context()]), _derived(0x2032, (2, 0), [_context()]))
        reader = modifiers.Modifiers(s)
        geo, derived = reader.object_stack(2), reader.object_stack(3)
        self.assertEqual([(m.index, m.superclass) for m in geo.modifiers], [(1, 0x10)])
        self.assertEqual([(m.index, m.class_id, m.name) for m in derived.modifiers], [(2, None, "")])
        self.assertEqual((len(geo.issues), len(derived.issues), derived.base), (1, 1, 0))

    def test_odd_name_chunk_keeps_the_class_name(self):
        s = _scene(node(0), _modifier(1, leaf(0x0100, b"x")), _derived(0x2032, (1, 0), [_context()]))
        self.assertEqual(modifiers.Modifiers(s).object_stack(2).modifiers[0].name, "Bend")

    def test_context_data(self):
        """A context's 0x2512 is kept as a copy of its own; a context without one has none; the slot is the
        modifier's reference slot in its derived object."""
        data = node(0x2512, leaf(0x2740, struct.pack("<I", 4)))
        s = _scene(node(0), _modifier(1), _modifier(1),
                   _derived(0x2032, (1, 2, 0), [_context(), node(0x2500, leaf(0x2510, IDENTITY), data)]))
        top, bottom = modifiers.Modifiers(s).object_stack(3).modifiers[::-1]
        self.assertEqual((top.index, top.slot, bottom.index, bottom.slot), (1, 0, 2, 1))
        self.assertIsNone(top.context.data)
        kept = bottom.context.data
        self.assertEqual((kept.id, kept.container, [c.id for c in kept.children]), (0x2512, True, [0x2740]))
        self.assertEqual(kept.first(0x2740).unpack("<I"), (4,))
        self.assertEqual(modifiers.Context(IDENTITY_4, None).data, None)

    def test_context_data_read_once_and_not_without_a_matrix(self):
        """A derived object's context data is copied once per reader (two nodes of one instance share it); a context
        whose matrix cannot be read keeps no data and names no issue for it."""
        data = node(0x2512, leaf(0x2740, struct.pack("<I", 4)))
        s = _scene(node(0), _modifier(1), _derived(0x2032, (1, 0), [node(0x2500, leaf(0x2510, IDENTITY), data)]),
                   _derived(0x2032, (1, 0), [node(0x2500, leaf(0x2510, IDENTITY[:20]), data)]))
        reader = modifiers.Modifiers(s)
        first, again = (reader.object_stack(2).modifiers[0] for _k in range(2))
        self.assertIs(first.context.data, again.context.data)
        bad = reader.object_stack(3)
        self.assertIsNone(bad.modifiers[0].context)
        self.assertEqual(len(bad.issues), 1)  # the matrix only

    def test_shared_modifier_read_once(self):
        s = _scene(node(0), _modifier(1), _derived(0x2032, (1, 0), [_context()]),
                   _derived(0x2032, (1, 0), [_context()]))
        reader = modifiers.Modifiers(s)
        a, b = reader.object_stack(2).modifiers[0], reader.object_stack(3).modifiers[0]
        self.assertIs(a.blocks, b.blocks)
        self.assertEqual((a.derived, b.derived), (2, 3))


if __name__ == "__main__":
    unittest.main()
