# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""A Text's own chunk: its string, the glyphs the file stores for it, and where each of them goes.

    text = read(chunk, issues)                      # Text: its characters, {key: Glyph}, italic, underline, alignment
    for line in lines(text, size, kerning, leading):
        line.baseline, line.glyphs                  # y; [(glyph key, x)], the pen's place at each glyph
        line.start, line.width, line.under          # the underline: from x start, width long, below the baseline under

No font is looked up: the file holds one outline per distinct glyph (0x1030: 0x1000 u32 key, 0x1010 f32 advance, 0x1020
a BezierShape as an Editable Spline's, read by shapes.py), UNITS units to the size. Two layouts: the newer one has the
string in 0x1015 (UTF-16) and the glyphs by their index in the font, listed per character in 0x1035 (u32 count, then u32
index and a u8 whose low three bits mark a line end); the older one the string in 0x1010 (8-bit, other characters as
\\U+XXXX) and the glyphs by character code. An older file may hold no glyph at all: only the font could draw that Text,
a ChunkError. The older layout is placed by the newer one's rule, which is checked against 3ds Max's own splines
(docs/FORMAT.md "Text, Helix, Star and Donut").

The file comes from anywhere: counts are checked against the payload and MAX_CHARACTERS; a glyph record that cannot be
read costs that glyph (an issue), a character without a stored glyph the Text. No bpy.
"""
import collections
import math
import re
import struct

from . import chunks
from .errors import MaxFileError

ChunkError = chunks.ChunkError

MAX_CHARACTERS = 1 << 16  # per Text; its glyphs have the same limit
UNITS = 1000.0  # of a glyph's outline and advance, to the size
SLANT = 0.3  # italic: x per y (the stored outline is upright)
UNDERLINE = (0.05, 0.1)  # its upper and lower edge below the baseline, times the size
LEFT, CENTER, RIGHT, JUSTIFY = range(4)
CR, LF = 13, 10
NO_OUTLINES = "no outlines stored: only its font could draw them"
OLDER = "an older Text layout: placed by the newer layout's rule, not compared with 3ds Max"

_OLD_STRING, _STRING, _GLYPH, _CHARACTERS = 0x1010, 0x1015, 0x1030, 0x1035
_ITALIC, _UNDERLINE, _ALIGNMENT = 0x1050, 0x1060, 0x1080
_KEY, _ADVANCE, _OUTLINE = 0x1000, 0x1010, 0x1020
_ESCAPED = 0x10000000  # the older layout: added to the code of a character written as \U+XXXX
_ESCAPE_SIZE = 8  # bytes of the longest character of an 8-bit string, an escape
_ESCAPE = re.compile(r"\\U\+[0-9A-Fa-f]{4}")
_OLD_CHARACTER = re.compile(rb"\\U\+([0-9A-Fa-f]{4})|[\x00-\xff]")
_ENTRY = struct.Struct("<IB")
_ENDS = {3: CR, 5: LF}  # the low three bits of a character's u8


class Glyph(collections.namedtuple("Glyph", "advance outline")):
    """A glyph's width and its BezierShape chunk (None: it cannot be read), in UNITS to the size."""
    __slots__ = ()


class Text(collections.namedtuple("Text", "characters glyphs italic underline alignment")):
    """characters: [(glyph key, None, CR or LF)], glyphs: {key: Glyph}, one for every key but a line end's."""
    __slots__ = ()


class Line(collections.namedtuple("Line", "baseline glyphs start width under")):
    __slots__ = ()


def _string_size(chunk):
    """The byte count of a string chunk's text, its NUL included."""
    size, = chunk.unpack("<I")
    if size > chunk.payload_size - 4:
        raise ChunkError("a string of %d bytes, %d stored" % (size, chunk.payload_size - 4))
    return size


def _new_characters(string, listed, stored, issues):
    """[(glyph index, line end)] from the list; [] for an empty string, which has none."""
    if _string_size(string) < 2 or string.unpack("<H", 4) == (0,):
        return []
    if not stored:
        raise ChunkError(NO_OUTLINES)
    if listed is None:
        raise ChunkError("no glyph list (0x1035)")
    count, = listed.unpack("<I")
    if not count:
        raise ChunkError("an empty glyph list (0x1035)")
    if count > MAX_CHARACTERS:
        raise ChunkError("more than %d characters" % MAX_CHARACTERS)
    if count * _ENTRY.size > listed.payload_size - 4:
        raise ChunkError("%d characters announced, %d bytes of them" % (count, listed.payload_size - 4))
    entries = list(_ENTRY.iter_unpack(listed.view()[4:4 + count * _ENTRY.size]))
    odd = {flags & 7 for _key, flags in entries} - {0, *_ENDS}
    if odd:
        issues.append("line-end mark %s is not known: drawn as characters" % ", ".join(map(str, sorted(odd))))
    size = min(_string_size(string), 2 * (MAX_CHARACTERS * _ESCAPE_SIZE + 1))  # past it: more than are listed
    text = _ESCAPE.sub("x", str(string.view()[4:4 + size // 2 * 2], "utf-16-le", "replace").split("\0", 1)[0])
    if not len(text) <= count <= len(text) + sum(c > "\uffff" for c in text):  # such a one may be listed as two
        issues.append("%d characters in the string, %d in its glyph list, which is drawn" % (len(text), count))
    return [(key, _ENDS.get(flags & 7)) for key, flags in entries]


def _old_characters(string, stored):
    """[(glyph key, line end)] from the 8-bit string itself."""
    size = min(_string_size(string), MAX_CHARACTERS * _ESCAPE_SIZE + 1)  # past it: too many characters
    raw = bytes(string.view()[4:4 + size]).split(b"\0", 1)[0]
    if raw and not stored:
        raise ChunkError(NO_OUTLINES)
    out = []
    for m in _OLD_CHARACTER.finditer(raw):
        key = m[0][0] if m[1] is None else _ESCAPED + int(m[1], 16)
        out.append((key, key if key in (CR, LF) else None))
        if len(out) > MAX_CHARACTERS:
            raise ChunkError("more than %d characters" % MAX_CHARACTERS)
    return out


def _glyphs(records, wanted, issues):
    """{key: Glyph} of the glyphs in wanted, the first record of each."""
    def value(record, cid, fmt, what):
        c = record.first(cid)
        if c is None:
            raise ChunkError("no %s (0x%04X)" % (what, cid))
        return c.unpack(fmt)[0]

    out = {}
    for n, record in enumerate(records):
        try:
            key = value(record, _KEY, "<I", "glyph index")
        except MaxFileError as exc:
            issues.append("glyph record %d left out: %s" % (n, exc))
            continue
        if key not in wanted or key in out:
            continue
        try:
            advance = value(record, _ADVANCE, "<f", "advance")
            if not math.isfinite(advance):
                raise ChunkError("its advance is not finite")
            out[key] = Glyph(advance, None)
            outline = record.first(_OUTLINE)
            if outline is None or not outline.container:
                raise ChunkError("no outline (0x%04X)" % _OUTLINE)
            out[key] = Glyph(advance, outline)
        except MaxFileError as exc:  # it draws nothing and keeps its width, if that is known
            issues.append("glyph %d left out: %s" % (key, exc))
            out.setdefault(key, Glyph(0.0, None))
    missing = wanted - out.keys()
    if missing:
        raise ChunkError("glyph %d is not stored" % min(missing))
    return out


def read(chunk, issues):
    """The Text of a Text object's chunk; what was left out or is not compared goes to issues."""
    string, old_string = chunk.first(_STRING), chunk.first(_OLD_STRING)
    if chunk.children.ids.tolist().count(_GLYPH) > MAX_CHARACTERS:
        raise ChunkError("more than %d glyphs" % MAX_CHARACTERS)
    records = chunk.find_all(_GLYPH)
    if string is not None:
        characters = _new_characters(string, chunk.first(_CHARACTERS), records, issues)
    elif old_string is not None:
        characters = _old_characters(old_string, records)
        if characters:
            issues.append(OLDER)
    else:
        raise ChunkError("no string (0x%04X or 0x%04X)" % (_STRING, _OLD_STRING))
    glyphs = _glyphs(records, {key for key, end in characters if end is None}, issues)
    stored = chunk.first(_ALIGNMENT)
    alignment = LEFT if stored is None else stored.unpack("<I")[0]
    if alignment > JUSTIFY:
        issues.append("alignment %d is not known: its lines start left" % alignment)
        alignment = LEFT
    return Text(characters, glyphs, chunk.first(_ITALIC) is not None, chunk.first(_UNDERLINE) is not None, alignment)


def lines(text, size, kerning, leading):
    """[Line] of a Text, before it is centered. A CR ends a line, an LF does not; neither has a width."""
    rows = [[]]
    for key, end in text.characters:
        if end == CR:
            rows.append([])
        elif end is None:
            rows[-1].append(key)
    moves = {key: glyph.advance * size / UNITS + kerning for key, glyph in text.glyphs.items()}
    widths = [math.fsum(moves[key] for key in row) for row in rows]
    widest, out = max(widths), []
    for n, (row, width) in enumerate(zip(rows, widths)):
        lacking = widest - width
        start = {CENTER: lacking / 2.0, RIGHT: lacking}.get(text.alignment, 0.0)
        gap = 0.0
        if text.alignment == JUSTIFY:
            width = widest  # the underline's, also of an empty line
            gap = lacking / (len(row) - 1) if len(row) > 1 else 0.0
        x, placed = start, []
        for key in row:
            placed.append((key, x))
            x += moves[key] + gap
        baseline = -n * (size + leading)
        # 3ds Max underlines a last line without a character below the first line
        out.append(Line(baseline, placed, start, width, 0.0 if not row and n == len(rows) - 1 else baseline))
    return out
