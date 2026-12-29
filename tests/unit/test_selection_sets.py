# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of named selection sets, no Blender: maxdrop/reader/selsets.py against the sets 3ds Max gives of
compounds_helpers (its params.jsonl) and on scenes built from bytes: references by slot, a wrong count, references that
are no node, names, the limit, damage; what the scene description keeps of them.

    python -I -m unittest discover tests
"""
import importlib
import json
import os
import struct
import sys
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.controllers_support import (  # noqa: E402 (after the loader)
    _CLASSES, _PKG, Build, C_NODE, C_PRS, cfb, class_entry, classdir, FIXTURES, leaf, node, refs34, ROOT, scene,
)
from maxdrop_unit_tests.convert_scene_support import conv, numpy  # noqa: E402 (after the loader)
selsets = importlib.import_module(_PKG + ".reader.selsets")
strings = importlib.import_module(_PKG + ".reader.strings")

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "compounds_helpers.max")


def expected():
    """[(name, [the members' names])] of the fixture's sets, as 3ds Max gave them to its script."""
    with open(FIXTURE[:-4] + ".params.jsonl", encoding="ascii") as f:
        rows = [json.loads(line) for line in f]
    return [(row["set"], row["members"]) for row in rows if "set" in row]


class Fixtures(unittest.TestCase):
    def test_the_sets_of_every_fixture(self):
        """The two of compounds_helpers with their names, nodes and order; the list of every other one is empty."""
        self.assertEqual([len(members) for _name, members in expected()], [3, 2])
        for path in FIXTURES:
            with self.subTest(fixture=os.path.basename(path)), cfb.CompoundFile(path) as cf:
                sc = scene.Scene.from_file(cf)
                sets, reasons = selsets.read(sc)
                self.assertEqual([(s.name, [sc.node(i).name for i in s.nodes]) for s in sets],
                                 expected() if path == FIXTURE else [])
                self.assertEqual(reasons, [])
                del sc


# The classes of the scenes built here, after those of controllers_support: name -> class index.
_MORE = [("NamedSelSetList", 0x8D52, 0, 0x100), ("NodeNamedSelSet", 0x8D51, 0, 0x100),
         ("a list of another superclass", 0x8D52, 0, 0x200), ("a set of another superclass", 0x8D51, 0, 0x200),
         ("Dummy", 0x00876234, 0, 0x50), ("Event", 0x74F93B03, 0x1EB34300, 0x50)]
C = {name: len(_CLASSES) + k for k, (name, _a, _b, _s) in enumerate(_MORE)}
DIRECTORY = classdir.ClassDirectory.parse(b"".join(
    [class_entry(*c) for c in _CLASSES] + [class_entry(a, b, s, name) for name, a, b, s in _MORE]))


def refs35(*pairs):
    """A 0x2035 chunk of (slot, object index) pairs."""
    return leaf(0x2035, struct.pack("<I%di" % (2 * len(pairs)), 16, *(v for pair in pairs for v in pair)))


class Sets(Build):
    """A synthetic scene with selection sets."""

    def place(self, name="n", base="Dummy"):
        """A node at the top level over an object of its own of class base."""
        return self.add(node(C_NODE, refs35((0, self.simple_prs()), (1, self.add(node(C[base], refs34())))),
                             leaf(0x0960, struct.pack("<iI", 0, 0x800)), leaf(0x0962, name.encode("utf-16-le"))))

    def set(self, name, *members, refs=None, count=None, cls="NodeNamedSelSet"):
        """A set of members; name a text, bytes as they are, a chunk or None; refs another chunk in place of 0x2034."""
        parts = [refs34(*members) if refs is None else refs] if members or refs is not None else []
        parts.append(leaf(0x0100, struct.pack("<I", len(members) if count is None else count)))
        if name is not None:
            raw = name.encode("utf-16-le") if isinstance(name, str) else name
            parts.append(raw if raw[:2] == b"\x10\x01" else leaf(0x0110, raw))
        return self.add(node(C[cls], *parts))

    def list(self, *sets, cls="NamedSelSetList"):
        return self.add(node(C[cls], refs34(*sets), leaf(0x0100, struct.pack("<I", len(sets)))))

    def scene(self, codec=None):
        """codec: of 8-bit names, "" for the Auto rule; None: the names are UTF-16."""
        return scene.Scene(node(0x2025, *self.objects), DIRECTORY,
                           strings=None if codec is None else strings.Strings(False, codec or None))

    def read(self, codec=None):
        """([(name, nodes)], reasons)"""
        sets, reasons = selsets.read(self.scene(codec))
        return [(s.name, s.nodes) for s in sets], reasons

    def describe(self):
        """([(name, members)] of the scene description, its issues, its nodes' indices)"""
        desc = conv.describe(self.scene())
        return [tuple(s) for s in desc.selection_sets], desc.issues, [n.index for n in desc.nodes]


class Bytes(unittest.TestCase):
    """What no fixture has."""

    def test_pairs_by_slot(self):
        """References in 0x2035, as one local set has them: their slots give the order."""
        b = Sets()
        n = [b.place() for _ in range(3)]
        b.list(b.set("pairs", refs=refs35((7, n[0]), (2, n[1]), (5, n[2]))))
        self.assertEqual(b.read(), ([("pairs", (n[1], n[2], n[0]))], []))

    def test_the_references_count(self):
        b = Sets()
        n = b.place()
        b.list(b.set("deleted since", n, count=129), b.set("too few", n, count=0))
        self.assertEqual(b.read(), ([("deleted since", (n,)), ("too few", (n,))], []))

    def test_references_that_are_no_node(self):
        b = Sets()
        n = b.place()
        b.list(b.set("mixed", None, b.add(node(C_PRS)), n, 0))  # an empty slot, a controller, the RootNode
        self.assertEqual(b.read(), ([("mixed", (n,))], []))

    def test_a_node_referenced_twice_is_one_member(self):
        b = Sets()
        n, other = b.place(), b.place()
        b.list(b.set("twice", other, n, other))
        self.assertEqual(b.read(), ([("twice", (other, n))], []))

    def test_an_empty_set(self):
        b = Sets()
        b.list(b.set("empty"))
        self.assertEqual(b.read(), ([("empty", ())], []))

    def test_names(self):
        b = Sets()
        long = "x" * 254 + "\u4e2d" * 40
        b.list(*(b.set(name) for name in (long, "L\xe4\u4e2d", None, "", "cut\0here", b"o\0d\0d", b"a\0\0\xd8b\0",
                                          "\U0001f600" * 300, "\U00030000" * 300)))
        sets, reasons = b.read()
        self.assertEqual([name for name, _nodes in sets],
                         [long[:255], "L\xe4\u4e2d", "", "", "cut", "od", "a\ufffdb", "\U0001f600" * 255,
                          "\U00030000" * 255])
        self.assertEqual(reasons, [])

    def test_names_of_an_older_file(self):
        """8-bit names, in the file's code page as its other names."""
        b = Sets()
        b.list(b.set("\u041b\u0430\u043c\u043f\u044b".encode("cp1251") + b"\0"))
        self.assertEqual(b.read("cp1251"), ([("\u041b\u0430\u043c\u043f\u044b", ())], []))

    def test_a_long_name_is_not_cut_inside_a_character(self):
        """The Auto rule reads 8-bit text as UTF-8 only when all of it is."""
        for text in ("x" + "\u4e2d" * 400, "xx" + "\u4e2d" * 400, "x" + "\U0001f600" * 400, "\xe4" * 900):
            with self.subTest(ascii(text[:3])):
                b = Sets()
                b.list(b.set(text.encode("utf-8")))
                self.assertEqual(b.read(""), ([(text[:255], ())], []))

    def test_the_limit(self):
        b = Sets()
        b.list(*(b.set("s%d" % k) for k in range(4099)))
        sets, reasons = b.read()
        self.assertEqual([name for name, _nodes in sets], ["s%d" % k for k in range(4096)])
        self.assertEqual(reasons, ["the file lists 4099, MaxDrop reads the first 4096"])

    def test_a_damaged_set_costs_itself(self):
        for label, broken, why in (
                ("references cut short", dict(refs=leaf(0x2034, b"\1\0\0")), "not a whole number of i32"),
                ("pairs cut short", dict(refs=leaf(0x2035, b"\1\0\0")), "0x2035 of 3 bytes"),
                ("a reference past the objects", dict(refs=refs34(9999)), "references 9999, outside"),
                ("a name that is no text", dict(name=node(0x0110, leaf(1))), "its name is no text")):
            with self.subTest(label):
                b = Sets()
                n = b.place()
                bad = b.set(broken.pop("name", "bad"), **broken)
                b.list(b.set("before", n), bad, b.set("after", n))
                sets, reasons = b.read()
                self.assertEqual(sets, [("before", (n,)), ("after", (n,))])
                self.assertEqual(len(reasons), 1)
                self.assertIn("a set is not read: ", reasons[0])
                self.assertIn(why, reasons[0])

    def test_a_set_that_is_a_leaf(self):
        b = Sets()
        b.list(b.add(leaf(C["NodeNamedSelSet"], b"\1\2\3")), b.set("good"))
        sets, reasons = b.read()
        self.assertEqual((sets, len(reasons)), ([("good", ())], 1))

    def test_a_damaged_list_costs_its_sets(self):
        b = Sets()
        good = b.set("good", b.place())
        b.add(node(C["NamedSelSetList"], leaf(0x2034, struct.pack("<i", good) + b"\0")))
        sets, reasons = b.read()
        self.assertEqual((sets, len(reasons)), ([], 1))
        self.assertIn("the list of the sets is not read: ", reasons[0])
        b.objects[-1] = leaf(C["NamedSelSetList"], b"\1\2\3")
        sets, reasons = b.read()
        self.assertEqual((sets, len(reasons)), ([], 1))

    def test_only_the_sets_of_the_list(self):
        """Each once; an entry that is no set and a set no list names are left out."""
        b = Sets()
        n = b.place()
        a, _lost, c = b.set("a", n), b.set("in no list"), b.set("c")
        b.list(c, n, None, a, c)
        self.assertEqual(b.read(), ([("c", ()), ("a", (n,))], []))

    def test_the_superclass_counts(self):
        b = Sets()
        b.list(b.set("a"), cls="a list of another superclass")
        self.assertEqual(b.read(), ([], []))
        b.list(b.set("b", cls="a set of another superclass"))
        self.assertEqual(b.read(), ([], []))


@unittest.skipIf(numpy is None, "numpy missing")
class Description(unittest.TestCase):
    """SceneDescription.selection_sets."""

    def test_the_fixture(self):
        desc = conv.read(FIXTURE)
        names = {n.index: n.name for n in desc.nodes}
        self.assertEqual([(s.name, [names[i] for i in s.members]) for s in desc.selection_sets], expected())
        self.assertNotIn(conv.SELECTION_SETS, [where for where, _reason in desc.issues])

    def test_members_that_are_placed_each_once(self):
        b = Sets()
        flow, n, other = b.place(base="Event"), b.place(), b.place()
        b.list(b.set("mixed", other, flow, n, other), b.set("flow", flow), b.set(None, n), b.set("empty"))
        self.assertEqual(b.describe(), ([("mixed", (other, n)), ("flow", ()), ("Selection Set", (n,)), ("empty", ())],
                                        [], [n, other]))

    def test_damage_is_an_issue(self):
        b = Sets()
        n = b.place()
        b.list(b.set("bad", refs=refs34(9999)), b.set("good", n))
        sets, issues, nodes = b.describe()
        self.assertEqual((sets, nodes, [where for where, _reason in issues]),
                         ([("good", (n,))], [n], [conv.SELECTION_SETS]))
        b.objects[-1] = leaf(C["NamedSelSetList"], b"\1")
        sets, issues, nodes = b.describe()
        self.assertEqual((sets, nodes, [where for where, _reason in issues]), ([], [n], [conv.SELECTION_SETS]))


if __name__ == "__main__":
    unittest.main()
