# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of a Text's splines (maxdrop/reader/shapes_text.py and shapes.py): no Blender. test_shapes.py holds the
fixtures' Texts to 3ds Max's own splines; here are the older layout, which no file made here has (the fixtures' glyphs
written that way must give the same splines), the rules only scratch Texts showed (docs/FORMAT.md), and damaged files.

    python -I -m unittest discover tests
"""
import importlib
import os
import re
import struct
import sys
import types
import unittest
from unittest import mock

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
_support = importlib.import_module(_TESTS + ".shapes_support")
cfb, scene, shapes, ROOT = _support.cfb, _support.scene, _support.shapes, _support.ROOT
shapes_text = shapes.shapes_text
from maxdrop_unit_tests.shapes_support import _close, _knot, _parametric, _spline, leaf, node  # noqa: E402

PARAMETRIC = os.path.join(ROOT, "tests", "fixtures", "parametric_objects.max")
TEXT = 8  # its class index in _scene
CRLF = ((13, 3), (10, 5))
A, B = (65, 0), (66, 0)


def _string(text):
    data = (text + "\0").encode("utf-16-le")
    return leaf(0x1015, struct.pack("<I", len(data)) + data)


def _old_string(raw):
    return leaf(0x1010, struct.pack("<I", len(raw) + 1) + raw + b"\0")


def _characters(*pairs, count=None):
    return leaf(0x1035, struct.pack("<I", len(pairs) if count is None else count)
                + b"".join(struct.pack("<IB", *p) for p in pairs))


def _outline(*corners):
    return _spline([_knot(3, 1, (x, y, 0), (x, y, 0), (x, y, 0)) for x, y in corners])


def _glyph(key, advance=600.0, splines=None):
    """A glyph record; by default a rectangle, x 100 to 500 and y 0 to 700 of a pen that moves 600."""
    if splines is None:
        splines = (_outline((100, 0), (500, 0), (500, 700), (100, 700)),)
    return node(0x1030, leaf(0x1000, struct.pack("<I", key)), leaf(0x1010, struct.pack("<f", advance)),
                node(0x1020, *splines))


def _alignment(value):
    return leaf(0x1080, struct.pack("<I", value))


UNDERLINE, ITALIC = leaf(0x1060), leaf(0x1050)
LEFT, CENTER, RIGHT, JUSTIFY = (_alignment(k) for k in range(4))


def _read(*children, params=(10.0, 0.0, 0.0)):
    return shapes.read_shape(_parametric(TEXT, params, children=children), 3)


def _text(*pairs, glyphs=(_glyph(65),), more=(), params=(10.0, 0.0, 0.0)):
    """The Shape of a newer Text of these characters ((glyph index, flags) each)."""
    return _read(_string("x" * len(pairs)), *glyphs, _characters(*pairs), *more, params=params)


def _boxes(sh):
    """(x from, x to, y from, y to) of each spline."""
    out = []
    for sp in sh.splines:
        xs, ys = [k.point[0] for k in sp.knots], [k.point[1] for k in sp.knots]
        out.append((min(xs), max(xs), min(ys), max(ys)))
    return out


class Placement(unittest.TestCase):
    """The rule on a rectangle for a glyph, the numbers by hand: size 10, so a pen move of 6, x 1 to 5, y 0 to 7."""

    def check(self, sh, want):
        got = _boxes(sh)
        self.assertEqual(len(got), len(want), got)
        for k, (g, w) in enumerate(zip(got, want)):
            _close(self, g, w, "spline %d of %r" % (k, got))
        self.assertEqual(sh.issues, ())
        self.assertTrue(all(sp.closed for sp in sh.splines))

    def test_kerning_leading_and_the_middle_at_zero(self):
        # the pen at 0 and 6.5, line 2 at y -13; the extent 1 to 11.5
        self.check(_text(A, A, *CRLF, A, params=(10.0, 0.5, 3.0)),
                   [(-5.25, -1.25, 0, 7), (1.25, 5.25, 0, 7), (-5.25, -1.25, -13, -6)])

    def test_italic_leans_each_glyph_from_its_own_baseline(self):
        sh = _text(A, *CRLF, A, more=(ITALIC,))
        shift = (1 + 5 + 0.3 * 7) / 2
        for sp, y in zip(sh.splines, (0, -10)):
            _close(self, [c for k in sp.knots for c in k.point[:2]],
                   [1 - shift, y, 5 - shift, y, 5 + 2.1 - shift, y + 7, 1 + 2.1 - shift, y + 7], "italic")

    def test_a_lone_line_feed_is_no_line_end_and_no_gap(self):
        # widths 12 and 18: the 6 lacking go into the one gap between the two letters
        self.check(_text(A, (10, 5), A, *CRLF, A, A, A, more=(JUSTIFY,)),
                   [(-8, -4, 0, 7), (4, 8, 0, 7), (-8, -4, -10, -3), (-2, 2, -10, -3), (4, 8, -10, -3)])

    def test_only_the_low_bits_mark_a_line_end(self):
        self.check(_text((65, 248), (13, 251), (10, 253), (65, 168)), [(-2, 2, 0, 7), (-2, 2, -10, -3)])

    def test_the_underline_of_a_justified_line_is_as_wide_as_the_widest(self):
        self.check(_text(A, A, *CRLF, *CRLF, A, more=(JUSTIFY, UNDERLINE)),
                   [(-5, -1, 0, 7), (1, 5, 0, 7), (-6, 6, -1, -0.5), (-6, 6, -11, -10.5),
                    (-5, -1, -20, -13), (-6, 6, -21, -20.5)])

    def test_the_underline_of_another_line_is_its_own(self):
        self.check(_text(A, A, *CRLF, *CRLF, A, more=(CENTER, UNDERLINE)),
                   [(-5, -1, 0, 7), (1, 5, 0, 7), (-6, 6, -1, -0.5), (0, 0, -11, -10.5),
                    (-2, 2, -20, -13), (-3, 3, -21, -20.5)])

    def test_a_last_line_without_a_character_is_underlined_below_the_first(self):
        for alignment, x in ((LEFT, (-6, -6)), (CENTER, (0, 0)), (RIGHT, (6, 6)), (JUSTIFY, (-6, 6))):
            with self.subTest(alignment=alignment):
                sh = _text(A, A, *CRLF, A, A, *CRLF, more=(alignment, UNDERLINE))
                self.assertEqual(sh.issues, ())
                _close(self, _boxes(sh)[-1], x + (-1, -0.5), "the last underline")

    def test_a_size_below_0_is_drawn_as_0(self):
        """Every glyph a point, kerning and leading still counted: what 3ds Max draws."""
        self.check(_text(A, A, *CRLF, A, params=(-20.0, 4.0, 3.0)), [(-2, -2, 0, 0), (2, 2, 0, 0), (-2, -2, -3, -3)])

    def test_an_unknown_alignment_starts_left(self):
        sh = _text(A, A, *CRLF, A, more=(_alignment(7),))
        self.assertEqual(sh.issues, ("alignment 7 is not known: its lines start left",))
        _close(self, _boxes(sh)[2], (-5, -1, -10, -3), "line 2")


    def test_an_unknown_line_end_mark_is_named(self):
        sh = _text(A, (65, 6), (65, 249), A)
        self.assertEqual(sh.issues, ("line-end mark 1, 6 is not known: drawn as characters",))
        self.assertEqual(len(sh.splines), 4)

    def test_a_glyph_list_of_another_length_than_the_string_is_named(self):
        """What is listed is drawn. An escape is one character; one past U+FFFF may be listed as one or two."""
        for string, listed, issues in (
                ("ABC", 1, ("3 characters in the string, 1 in its glyph list, which is drawn",)),
                ("A", 2, ("1 characters in the string, 2 in its glyph list, which is drawn",)),
                ("A\\U+00c4B", 3, ()), ("A\U0001F600", 2, ()), ("A\U0001F600", 3, ())):
            with self.subTest(string=ascii(string), listed=listed):
                sh = _read(_string(string), _glyph(65), _characters(*[A] * listed))
                self.assertEqual((len(sh.splines), sh.issues), (listed, issues))


class OlderLayout(unittest.TestCase):
    """The fixtures' own glyphs, written as an older file has them, by the older layout's branch of the reader."""

    @staticmethod
    def rewritten(name):
        """(the Shape the reader gives of a fixture's Text, the Shape of the same Text in the older layout)."""
        with cfb.CompoundFile(PARAMETRIC) as cf:
            s = scene.Scene.from_file(cf)
            i = next(s.object_stack(n.object).base for n in s.nodes() if n.name == name)
            chunk = s.chunk(i)
            params = shapes._block(s, s.refs(i), shapes.SLOT_PARAMS, (shapes.classids.SC_PARAMETER_BLOCK,))
            string = bytes(chunk.first(0x1015).view()[4:]).decode("utf-16-le").rstrip("\0")
            codes = [ord(c) if len(c) == 1 else 0x10000000 + int(c[3:], 16)
                     for c in re.findall(r"\\U\+[0-9A-F]{4}|(?s:.)", string)]
            indices = [k for k, _flags in struct.iter_unpack("<IB", chunk.first(0x1035).view()[4:])]
            code_of = {k: c for k, c in zip(indices, codes) if c not in (13, 10)}
            children = [leaf(0x1000, b"\6\0\0\0Arial\0"), _old_string(string.encode("ascii"))]
            for record in chunk.find_all(0x1030):
                key = record.first(0x1000).unpack("<I")[0]
                if key in code_of:
                    outline = bytes(record.first(0x1020).view())
                    children.append(node(0x1030, leaf(0x1000, struct.pack("<I", code_of[key])),
                                         leaf(0x1010, bytes(record.first(0x1010).view())), node(0x1020, outline)))
            # a line end has a glyph of its own there: its box and its width must not be drawn
            children += [_glyph(c) for c in (13, 10) if c in codes]
            children += [leaf(c.id, bytes(c.view())) for c in chunk.children if c.id in (0x1050, 0x1060, 0x1080)]
            return shapes.read_shape(s, i), _read(*children, params=tuple(float(params.get(k)) for k in range(3)))

    def test_the_same_splines_as_the_newer_layout(self):
        for name, splines in (("FixtureTextLine", 9), ("FixtureTextLines", 12), ("FixtureTextExtrude", 5),
                              ("FixtureTextJustify", 13)):
            with self.subTest(name=name):
                newer, older = self.rewritten(name)
                self.assertEqual(older.issues, ("an older Text layout: placed by the newer layout's rule, not compared "
                                                "with 3ds Max",))
                self.assertEqual(len(newer.splines), splines)
                self.assertEqual(older.splines, newer.splines)

    def test_characters(self):
        chunk = _parametric(TEXT, (1.0,), children=(_old_string(b"A\\U+00c4\\U+12\xe9\r\n"),)).chunk(3)
        got = shapes_text._old_characters(chunk.first(0x1010), True)
        self.assertEqual(got, [(65, None), (0x100000C4, None)] + [(ord(c), None) for c in "\\U+12"]
                         + [(0xE9, None), (13, 13), (10, 10)])


class Refused(unittest.TestCase):
    def refusal(self, *children, params=(10.0, 0.0, 0.0)):
        with self.assertRaises(shapes.ShapeError) as caught:
            _read(*children, params=params)
        return str(caught.exception)

    def test_no_outlines(self):
        """The words the report shows after "shape: ": an older file that holds the string alone."""
        want = "object 3 (Text): no outlines stored: only its font could draw them"
        self.assertEqual(self.refusal(_old_string(b"AB")), want)
        self.assertEqual(self.refusal(_string("AB")), want)
        self.assertEqual(self.refusal(_string("AB"), _characters(A, B)), want)

    def test_an_empty_string_draws_nothing(self):
        """No spline and no line, underlined too (3ds Max's rectangle has no width there); it is an empty curve."""
        conv = importlib.import_module("maxdrop_convert_test.convert.scene")
        for children in ((_string(""),), (_string(""), UNDERLINE), (_old_string(b""),), (_old_string(b""), UNDERLINE)):
            with self.subTest(children=children):
                sh = _read(*children)
                self.assertEqual((sh.splines, sh.issues), ((), ()))
                cd, issues = conv.curve_description("k", "n", sh, None, 1.0)
                self.assertEqual((list(cd.splines), issues), ([], []))

    def test_damaged_strings_and_lists(self):
        glyph = _glyph(65)
        for words, children in (
                ("no string (0x1015 or 0x1010)", (glyph, _characters(A))),
                ("no glyph list (0x1035)", (_string("A"), glyph)),
                ("an empty glyph list (0x1035)", (_string("A"), glyph, _characters())),
                ("9 characters announced, 5 bytes of them", (_string("A"), glyph, _characters(A, count=9))),
                ("a string of 99 bytes, 2 stored",
                 (leaf(0x1015, struct.pack("<I", 99) + b"A\0"), glyph, _characters(A))),
                ("a string of 99 bytes, 2 stored", (leaf(0x1010, struct.pack("<I", 99) + b"A\0"), glyph)),
                ("glyph 66 is not stored", (_string("AB"), glyph, _characters(A, B))),
                ("glyph 66 is not stored", (_old_string(b"AB"), glyph))):
            with self.subTest(words=words):
                self.assertEqual(self.refusal(*children), "object 3 (Text): " + words)
        for cut in (leaf(0x1015), leaf(0x1015, b"\1\0")):
            self.refusal(cut, glyph, _characters(A))
        self.refusal(_string("A"), glyph, leaf(0x1035, b"\1"))
        self.refusal(_string("A"), glyph, _characters(A), leaf(0x1080))

    def test_parameters(self):
        """A size, kerning or leading a controller holds, or no finite number: 0 in its place would be a wrong Text."""
        children = (_string("A"), _glyph(65), _characters(A))
        for k in range(3):
            for bad, words in ((None, "parameter %d is animated (a controller)" % k),
                               ((1.0, 2.0, 3.0), "parameter %d is not a number" % k),
                               (float("nan"), "parameter %d is not a number" % k)):
                with self.subTest(index=k, value=bad):
                    params = [10.0, 0.0, 0.0]
                    params[k] = bad
                    self.assertIn(words, self.refusal(*children, params=params))


class DamagedGlyphs(unittest.TestCase):
    """A glyph record that cannot be read costs its own characters: they draw nothing."""

    def test_the_others_stay_where_they_were(self):
        good = [_outline((0, 0), (1, 0), (0, 1))]
        nan = _spline([_knot(1, 0, (float("nan"), 0, 0), (0, 0, 0), (0, 0, 0))])
        key, advance = leaf(0x1000, struct.pack("<I", 66)), leaf(0x1010, struct.pack("<f", 600.0))
        for what, record, width in (
                ("a knot that is not finite, in one spline of two", _glyph(66, splines=good + [nan]), 6),
                ("more knots announced than stored", _glyph(66, splines=[_spline([], count=9)]), 6),
                ("no outline", node(0x1030, key, advance), 6),
                ("an outline that is no container", node(0x1030, key, advance, leaf(0x1020, b"\0")), 6),
                ("no advance", node(0x1030, key, node(0x1020, *good)), 0),
                ("an advance cut short", node(0x1030, key, leaf(0x1010, b"\0"), node(0x1020, *good)), 0),
                ("an advance that is not finite", _glyph(66, float("inf"), good), 0)):
            with self.subTest(what=what):
                sh = _text(A, B, A, glyphs=(_glyph(65), record))
                self.assertEqual(len(sh.issues), 1, sh.issues)
                self.assertTrue(sh.issues[0].startswith("glyph 66 left out: "), sh.issues)
                half = (4 + 6 + width) / 2
                self.assertEqual(len(sh.splines), 2)
                _close(self, _boxes(sh)[0] + _boxes(sh)[1], (-half, 4 - half, 0, 7, half - 4, half, 0, 7), what)

    def test_a_record_without_an_index(self):
        sh = _text(A, glyphs=(node(0x1030, leaf(0x1010, b"\0\0\0\0")), _glyph(65)))
        self.assertEqual((len(sh.splines), len(sh.issues)), (1, 1))
        self.assertTrue(sh.issues[0].startswith("glyph record 0 left out: "), sh.issues)

    def test_a_blank_has_a_width_and_no_spline(self):
        sh = _text(A, (32, 0), A, glyphs=(_glyph(65), _glyph(32, 300.0, ())))
        self.assertEqual(sh.issues, ())
        _close(self, _boxes(sh)[1], (2.5, 6.5, 0, 7), "after the blank")


class Limits(unittest.TestCase):
    def test_more_knots_than_the_limit_are_refused_before_any_is_made(self):
        count = shapes_text.MAX_CHARACTERS
        corners = [(k, 0) for k in range(shapes.MAX_KNOTS // count + 1)]
        with mock.patch.object(shapes, "_spline", side_effect=AssertionError("a knot was made")):
            with self.assertRaises(shapes.ShapeError) as caught:
                _text(*[A] * count, glyphs=(_glyph(65, splines=[_outline(*corners)]),))
        self.assertEqual(str(caught.exception), "object 3 (Text): more than %d knots" % shapes.MAX_KNOTS)

    def test_underlines_count_too(self):
        with mock.patch.object(shapes, "MAX_KNOTS", 11), self.assertRaises(shapes.ShapeError):
            _text(A, *CRLF, more=(UNDERLINE,))  # 4 of the glyph, 4 for each of two lines
        with mock.patch.object(shapes, "MAX_KNOTS", 12):
            self.assertEqual(len(_text(A, *CRLF, more=(UNDERLINE,)).splines), 3)

    def test_splines_without_knots_are_not_multiplied(self):
        empty = [_spline([])] * 50
        sh = _text(*[A] * 20, glyphs=(_glyph(65, splines=empty + [_outline((0, 0), (1, 0), (0, 1))]),))
        self.assertEqual(len(sh.splines), 20)

    def test_more_characters_than_the_limit(self):
        count = shapes_text.MAX_CHARACTERS + 1
        for children in ((_string("A"), _glyph(65), _characters(*[A] * count)),
                         (_old_string(b"A" * count), _glyph(65)),
                         (_old_string(b"\\U+0041" * count), _glyph(0x10000041))):
            with self.assertRaises(shapes.ShapeError) as caught:
                _read(*children)
            self.assertIn("more than %d characters" % shapes_text.MAX_CHARACTERS, str(caught.exception))

    def test_more_glyphs_than_the_limit_are_refused_before_one_is_read(self):
        find_all = shapes.chunks.Chunk.find_all

        def guarded(chunk, cid):
            self.assertNotEqual(cid, 0x1030, "the glyph records were made")
            return find_all(chunk, cid)
        with mock.patch.object(shapes_text, "MAX_CHARACTERS", 3), \
                mock.patch.object(shapes.chunks.Chunk, "find_all", guarded), \
                self.assertRaises(shapes.ShapeError) as caught:
            _text(A, glyphs=(_glyph(65),) * 4)
        self.assertIn("more than 3 glyphs", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
