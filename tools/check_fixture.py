# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Refuse a test file that holds a user name, a computer name or a user path, before it enters the repository.

    python -I tools/check_fixture.py "tests/fixtures/**/*"

A pattern (`**` included, for any depth) expands to the files it matches, hidden ones too from Python 3.11 on; the
folders it matches are left out.

The repository is public and its history permanent, and 3ds Max writes the Windows user and computer name into
every file it saves (tools/sanitize_fixture.py blanks them). A file fails when its bytes, or any of its streams
put back together (gzip streams unpacked), hold in ASCII, UTF-8 or UTF-16LE, ignoring case:

- `user name`: the name of the user running this check;
- `computer name`: the name of this computer;
- `user folder`: `Users\\` or `Users/` followed by a name (`C:\\Users\\...`, `/Users/...`);
- `drive path`: a drive letter path (`X:\\` or `X:/` and two more path characters);
- `network path`: `\\\\server\\` and a share name;

the three paths not in the picture of the SummaryInformation thumbnail (property 17, a clipboard value: pixels,
never a name, whose bytes can read as a path; maxdrop-6n0.6.13), the names there too.

A file that is not a compound file (a .vrmesh, a .cgeo, a picture) is scanned as it is and inside every zlib stream
it holds: each offset that reads as a zlib header is tried, whatever the format, and the finding says at which
offset the stream starts. The packed bytes of a stream are left out for the three paths (random bytes spell one by
chance); a damaged or cut stream is skipped. What is over a limit (a stream, all of them, the offsets tried) is
refused as `unreadable: too large to scan`, never called clean. gzip streams, raw deflate and a stream inside a
stream are not opened in such a file. The numbers of a dense mesh can spell a `drive path` by chance: look at the
printed offset. A .cgeo also fails on its `creation date`, a line of its text head that holds a date or a time with a
digit other than 0, and when that head is not found (`text head not found`): its version is not the one known here.

A .max also fails when a value tools/sanitize_fixture.py blanks is not blank (`identity property not blank`), which
catches a file saved under another account, or when it has no `User Name=` slot (`identity slots not found`): its
3ds Max version stores the names in a way the tools do not know.

Only the kind of string is printed, never the string. Exit 0 when every file is clean, 1 otherwise. Standard library
only.
"""
import getpass
import glob
import importlib.util
import os
import re
import socket
import sys
import zlib

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("sanitize_fixture", os.path.join(_HERE, "sanitize_fixture.py"))
sanitize_fixture = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sanitize_fixture)
cfb = sanitize_fixture.cfb

MIN_NAME = 3  # shorter names would match by chance anywhere in binary data
SUMMARY = sanitize_fixture.SUMMARY
PIDSI_THUMBNAIL, VT_CF = 17, 0x47  # the summary section's thumbnail: a clipboard value (its size, format, picture)
GZIP_CAP = 64 << 20  # the unpacked size of one stream, gzip or zlib
INFLATE_CAP = 256 << 20  # of all zlib streams of a file
ZLIB_TRIES = 1 << 20  # offsets tried as the start of a zlib stream
_FEED, _PIECE = 1 << 12, 1 << 16  # bytes in and out of one zlib call
# The two-byte headers of a zlib stream (RFC 1950): method 8, a multiple of 31, no preset dictionary
_ZLIB_HEADER = re.compile(b"|".join(
    re.escape(bytes((cmf, flags))) for cmf in range(0x08, 0x80, 0x10) for flags in range(256)
    if (cmf * 256 + flags) % 31 == 0 and not flags & 0x20))
_PATH_CHAR = r'[^\x00-\x1f\\/:*?"<>|\ufffd]'
PATTERNS = (
    ("user folder", re.compile(r"users[\\/]" + _PATH_CHAR)),
    ("drive path", re.compile(r"(?<![a-z0-9])[a-z]:[\\/]" + _PATH_CHAR + "{2}")),
    ("network path", re.compile(r"(?<!\\)\\\\[a-z0-9][a-z0-9._$-]+\\" + _PATH_CHAR)),
)
# A line with a date or a time. The word "time" is no sign of one: a .cgeo states the time per snapshot
_DATED = re.compile(
    r"\b(?:date|created)\b|(?<![a-z])(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)(?![a-z])"
    r"|\d[-/.]\d{1,2}[-/.]\d|\d:\d\d", re.IGNORECASE)


def _local():
    users = {os.environ.get("USERNAME"), os.environ.get("USER")}
    try:
        users.add(getpass.getuser())
    except (KeyError, OSError):
        pass
    host = socket.gethostname()
    computers = {host, host.split(".")[0], os.environ.get("COMPUTERNAME")}
    return (("user name", {n for n in users if n}), ("computer name", {n for n in computers if n}))


def local_names():
    """{kind: names} of the user and computer running the check, casefolded, without the too short ones."""
    return {kind: sorted({n.casefold() for n in names if len(n) >= MIN_NAME}) for kind, names in _local()}


def too_short():
    """The kinds whose local name is too short to be searched for."""
    return [kind for kind, names in _local() if any(len(n) < MIN_NAME for n in names)]


def _views(data):
    """(encoding label, text) views of bytes: one byte per character, UTF-8, UTF-16LE at both byte alignments."""
    yield "ASCII", data.decode("latin-1").casefold()
    yield "UTF-8", data.decode("utf-8", "replace").casefold()
    for start in (0, 1):
        chunk = data[start:len(data) - (len(data) - start) % 2]
        yield "UTF-16LE", chunk.decode("utf-16-le", "replace").casefold()


def thumbnail(stream):
    """(start, stop) of the picture in a SummaryInformation stream: the bytes of PIDSI_THUMBNAIL (VT_CF) after its
    size field, in the summary section (FMTID_SUMMARY). None without one, or when its property set cannot be walked,
    the value is not after the section's property table or runs past the section: then nothing is skipped."""
    u32 = sanitize_fixture._u32
    try:
        if len(stream) < 28 or stream[:2] != b"\xfe\xff":
            return None
        total = len(stream)
        for k in range(u32(stream, 24, total)):
            head = 28 + 20 * k
            if head + 20 > total:
                return None
            if stream[head:head + 16] != sanitize_fixture.FMTID_SUMMARY:
                continue
            base = u32(stream, head + 16, total)
            end = min(total, base + u32(stream, base, total))
            count = u32(stream, base + 4, end)
            for j in range(count):
                if u32(stream, base + 8 + 8 * j, end) != PIDSI_THUMBNAIL:
                    continue
                at = base + u32(stream, base + 12 + 8 * j, end)
                if at < base + 8 + 8 * count or u32(stream, at, end) & 0xFFFF != VT_CF:
                    return None
                start = at + 8
                stop = start + u32(stream, at + 4, end)
                return (start, stop) if stop <= end else None
    except ValueError:
        return None
    return None


def _masked(stream):
    """A SummaryInformation stream with its thumbnail's picture zeroed (thumbnail), else the stream itself."""
    span = thumbnail(stream)
    if span is None:
        return stream
    return stream[:span[0]] + bytes(span[1] - span[0]) + stream[span[1]:]


def _inflate(view, start, room):
    """(unpacked size, stop, bytes) of the zlib stream at start. Without the last two (None) when it is cut or
    damaged, or when it unpacks to more than room bytes: then the size is over room."""
    d, at, size, out = zlib.decompressobj(), start, 0, []
    try:
        while not d.eof and size <= room:
            feed = d.unconsumed_tail
            if not feed:
                feed = view[at:at + _FEED]
                at += len(feed)
            piece = d.decompress(feed, _PIECE)
            if not feed and not piece and not d.eof:
                return size, None, None
            size += len(piece)
            out.append(piece)
    except zlib.error:
        return size, None, None
    if size > room:
        return size, None, None
    return size, at - len(d.unused_data), b"".join(out)


def _zlib_streams(data):
    """(start, stop, bytes) of every whole zlib stream in data; (start, None, None) for one too large to scan, and
    for the offset where the search ended because a limit of the whole file was reached."""
    view, at, spent, tries = memoryview(data), 0, 0, 0
    while True:
        header = _ZLIB_HEADER.search(data, at)
        if header is None:
            return
        start = header.start()
        if tries >= ZLIB_TRIES or spent >= INFLATE_CAP:
            yield start, None, None
            return
        room = min(GZIP_CAP, INFLATE_CAP - spent)
        size, stop, content = _inflate(view, start, room)
        tries += 1
        spent += size
        at = start + 1 if stop is None else stop
        if stop is not None or size > room:
            yield start, stop, content


def cgeo_head(data):
    """The lines of the text head a .cgeo starts with: C, a u32 length, Key: value lines. Empty when data has none.
    A length has 0 as its last byte (under 16 MB), where a text file has a character."""
    if len(data) < 5 or data[:1] != b"C" or data[4]:
        return []
    head = data[5:5 + int.from_bytes(data[1:5], "little")].decode("utf-8", "replace")
    lines = re.split(r"[\r\n\0]+", head)
    return lines if any(re.match(r"[^:]+:", line) for line in lines) else []


def _haystacks(data):
    """(where, bytes, the bytes for the path patterns): the whole file, then every stream put back together, gzip
    streams unpacked. The sectors of a stream need not follow each other in the file, so a string can be whole only
    in the stream. The thumbnail's picture is zeroed for the patterns, in the file through its stream's runs. Of a
    file that is not a compound file, its zlib streams, zeroed in the file for the patterns; the bytes of one too
    large to scan are None."""
    if not cfb.is_cfb(data):
        streams = list(_zlib_streams(data))
        file_view = bytearray(data)
        for start, stop, _content in streams:
            if stop is not None:
                file_view[start:stop] = bytes(stop - start)
        yield None, data, bytes(file_view) if streams else data
        for start, _stop, content in streams:
            yield "at offset %d" % start, content, content
        return
    c = cfb.Compound(data)
    file_view = data
    if SUMMARY in c.names():
        span = thumbnail(c.read(SUMMARY))
        if span is not None:
            buf = bytearray(data)
            sanitize_fixture._write(buf, c.runs(SUMMARY), span[0], bytes(span[1] - span[0]))
            file_view = bytes(buf)
    yield None, data, file_view
    for name, stream in c.streams():
        if stream[:2] == b"\x1f\x8b":
            d = zlib.decompressobj(16 + zlib.MAX_WBITS)
            stream = d.decompress(stream, GZIP_CAP)
            if d.unconsumed_tail:
                raise cfb.CfbError("compressed stream %r is too large to scan" % name)
        yield name, stream, _masked(stream) if name == SUMMARY else stream


def problems(data, names=None):
    """Sorted (kind, encoding, stream, "at offset <n>" or None) found in the bytes of a file; empty when clean."""
    names = local_names() if names is None else names
    found = set()
    try:
        stacks = list(_haystacks(data))
    except (ValueError, zlib.error) as e:
        found.add(("unreadable: %s" % e, "-", None))
        stacks = [(None, data, data)]
    if any(_DATED.search(line) and re.search("[1-9]", line) for line in cgeo_head(data)):
        found.add(("creation date", "-", None))
    for where, blob, for_paths in stacks:
        if blob is None:
            found.add(("unreadable: too large to scan", "-", where))
            continue
        views = list(_views(blob))
        for enc, text in views:
            utf8 = enc == "UTF-8"  # adds only what the byte view cannot see: names with non-ASCII letters
            for kind, values in names.items():
                if any(v in text for v in values if not utf8 or not v.isascii()):
                    found.add((kind, enc, where))
        for enc, text in views if for_paths is blob else _views(for_paths):
            for kind, pattern in () if enc == "UTF-8" else PATTERNS:
                if pattern.search(text):
                    found.add((kind, enc, where))
    if cfb.is_cfb(data):
        try:
            targets = sanitize_fixture.identity_values(data)
            if not sanitize_fixture.slots_found(targets):
                found.add(("identity slots not found", "-", None))
            if any(t.raw != t.fill_bytes() for t in targets):
                found.add(("identity property not blank", "-", None))
        except ValueError as e:
            found.add(("unreadable: %s" % e, "-", None))
    return sorted(found, key=lambda p: (p[0], p[1], p[2] or ""))


def _expand(arg):
    """The files a command-line argument names: a pattern expands to the files it matches, directories left out;
    anything else is taken as it is."""
    if not glob.has_magic(arg):
        return [arg]
    # Hidden names too (a pack's .maxdrop-pack.json holds the archive name); glob can only from Python 3.11 on.
    hidden = {"include_hidden": True} if sys.version_info >= (3, 11) else {}
    return [p for p in sorted(glob.glob(arg, recursive=True, **hidden)) if os.path.isfile(p)]


def main(argv):
    paths = [p for arg in argv[1:] for p in _expand(arg)]
    if not paths:
        print(__doc__)
        return 2
    for kind in too_short():
        print("check_fixture: the local %s is shorter than %d characters and is not searched for" % (kind, MIN_NAME),
              file=sys.stderr)
    status = 0
    for path in paths:
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError as e:
            print("check_fixture: %s: cannot read (%s)" % (path, e.strerror), file=sys.stderr)
            status = 1
            continue
        found = problems(data)
        if path.lower().endswith(".cgeo") and not cgeo_head(data):
            found.append(("text head not found", "-", None))
        if not found:
            print("check_fixture: %s: clean" % path)
            continue
        status = 1
        for kind, enc, where in found:
            detail = enc if where is None else "%s, stream %s" % (enc, "".join(c for c in where if c.isprintable()))
            print("check_fixture: %s: %s (%s)" % (path, kind, detail), file=sys.stderr)
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv))
