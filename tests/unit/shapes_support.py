# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What the tests of maxdrop/reader/shapes.py and shapes_text.py share: the reader loaded without Blender, a fixture's
shapes and its oracle, and the bytes of synthetic shape objects."""
import importlib
import json
import math
import os
import struct
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_PKG = "maxdrop_convert_test"  # the package the convert tests make: maxdrop/__init__.py (bpy) never runs
if _PKG not in sys.modules:
    _pkg = types.ModuleType(_PKG)
    _pkg.__path__ = [os.path.join(ROOT, "maxdrop")]
    sys.modules[_PKG] = _pkg
cfb = importlib.import_module(_PKG + ".reader.cfb")
chunks = importlib.import_module(_PKG + ".reader.chunks")
classdir = importlib.import_module(_PKG + ".reader.classdir")
scene = importlib.import_module(_PKG + ".reader.scene")
shapes = importlib.import_module(_PKG + ".reader.shapes")
TOLERANCE = 1e-4


def _oracle(path):
    with open(path[:-4] + ".oracle.json", encoding="ascii") as f:
        return json.load(f)


def _close(test, got, want, msg):
    test.assertEqual(len(got), len(want), msg)
    for g, w in zip(got, want):
        test.assertTrue(math.isclose(g, w, rel_tol=1e-5, abs_tol=TOLERANCE), "%s: %r vs %r" % (msg, got, want))


def read_fixture(path):
    """{node name: Shape or None} of a fixture, the base object of each node's stack."""
    with cfb.CompoundFile(path) as cf:
        s = scene.Scene.from_file(cf)
        out = {}
        for n in s.nodes():
            base = s.object_stack(n.object).base if n.object is not None else None
            out[n.name] = shapes.read_shape(s, base) if base is not None else None
        return out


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


def _old_block(*values, more=()):
    """An old ParamBlock: index k holds values[k] (a float, an int, a bool or a point3 tuple; None: a controller);
    more: entries of any bytes."""
    entries = []
    for k, v in enumerate(values):
        if v is None:
            value = leaf(0x0200)
        elif isinstance(v, tuple):
            value = leaf(0x0103, struct.pack("<3f", *v))
        elif isinstance(v, float):
            value = leaf(0x0100, struct.pack("<f", v))
        else:
            value = leaf(0x0101, struct.pack("<i", int(v)))
        entries.append(node(0x0002, leaf(0x0003, struct.pack("<I", k)), value))
    return node(0, leaf(0x0001, struct.pack("<I", len(values))), leaf(0x0005, b"\x02\x00"), *entries, *more)


def _knot(kind, segment, point, in_vec, out_vec, flags=0):
    return struct.pack("<iif9fI", kind, segment, 0.5, *point, *in_vec, *out_vec, flags)


def _spline(knots, closed=True, count=None):
    data = b"".join(knots)
    return node(0x1010, leaf(0x2900, struct.pack("<I", len(knots) if count is None else count)),
                leaf(0x2904, b"\0\0\0\0"), leaf(0x290A, data), leaf(0x290D, struct.pack("<I", int(closed))))


def _spline_shape(cls, splines, steps=6, inner=6, optimize=1):
    body = node(0x1010, *splines, leaf(0x1050, struct.pack("<i", inner)), leaf(0x1060, struct.pack("<I", optimize)))
    return node(cls, _refs(0, -1), leaf(0x204B, b"\x2e"), body, leaf(0x1060, struct.pack("<i", steps)))


RENDER = (1.0, 12, 0.0, 1.0, 12, 0.0, 0, 0, 0, 0, 1, 0, 2.0, 6.0)


def _scene(*objects, render=_old_block(*RENDER)):
    """Class indices: 0 ParamBlock, 1 SplineShape, 2 Line, 3 NGon, 4 Ellipse (here with an old block), 5 Rectangle,
    6 Arc, 7 Circle, 8 Text, 9 Helix, 10 Star, 11 Donut. Object 0 is a rendering block."""
    classes = classdir.ClassDirectory.parse(
        _entry(8, 0, 8, "ParamBlock") + _entry(0xA, 0, 0x40, "SplineShape") + _entry(0x1040, 0, 0x40, "Line") +
        _entry(0x1050, 0, 0x40, "NGon") + _entry(0x1097, 0, 0x40, "Ellipse") + _entry(0x1065, 0, 0x40, "Rectangle") +
        _entry(0x1996, 0, 0x40, "Arc") + _entry(0x1999, 0, 0x40, "Circle") +
        _entry(0x1993, 0, 0x40, "Text") + _entry(0x1994, 0, 0x40, "Helix") + _entry(0x1995, 0, 0x40, "Star") +
        _entry(0x1060, 0, 0x40, "Donut"))
    return scene.Scene(node(0x2025, render, *objects), classes)


def _parametric(cls, params, interp=(6, 1, 0), children=()):
    """Objects 1, 2, 3: the parameter block, the interpolation block, the shape (class cls; children: its chunks)."""
    return _scene(_old_block(*params), _old_block(*interp), node(cls, _refs(0, 1, 2), leaf(0x204B, b"\x2e"), *children))


GOOD = _knot(1, 0, (0, 0, 0), (0, 0, 0), (1, 0, 0))


def _children(body):
    """The chunks of a container payload, as bytes, in order."""
    out, pos = [], 0
    while pos < len(body):
        size = struct.unpack_from("<I", body, pos + 2)[0] & 0x7FFFFFFF
        out.append(body[pos:pos + size])
        pos += size
    return out
