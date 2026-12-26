# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Blank the creation date of a Corona proxy file, so that it can be a test file.

    python -I tools/fixtures/blank_cgeo.py <file.cgeo>...

Corona writes `Date created: YYYY-MM-DD hh:mm:ss` into the text head of every .cgeo (docs/FORMAT.md, "The .cgeo
file"). Every digit of that line becomes 0, in place and at the same length: the offsets in the file are absolute.
Corona loads the file as before. A file that is not a version-8 .cgeo with one such line is refused and left as it
is. Exit 0 when every file is blank, 1 otherwise. Standard library only.
"""
import contextlib
import os
import re
import sys

_VERSION = re.compile(rb"^Version:[^\n]*", re.MULTILINE)
_DATE = re.compile(rb"^Date created:[^\n]*", re.MULTILINE | re.IGNORECASE)
_DATE_SHAPE = re.compile(rb"Date created: \d{4}-\d\d-\d\d \d\d:\d\d:\d\d")


def blank(data):
    """The bytes of a .cgeo with the digits of its creation date at 0. ValueError when it is not one of version 8."""
    end = 5 + int.from_bytes(data[1:5], "little")
    if len(data) < 5 or data[:1] != b"C" or end > len(data):
        raise ValueError("no text head of a .cgeo")
    head = data[5:end]
    if re.search(rb"[\r\0]", head):
        raise ValueError("a text head with another line end than LF")
    if _VERSION.findall(head) != [b"Version: 8"]:
        raise ValueError("not a .cgeo of version 8")
    dates = _DATE.findall(head)
    if len(dates) != 1 or not _DATE_SHAPE.fullmatch(dates[0]):
        raise ValueError("not one creation date of the known shape")
    return data[:5] + _DATE.sub(re.sub(rb"\d", b"0", dates[0]), head) + data[end:]


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    status = 0
    for path in argv[1:]:
        try:
            with open(path, "rb") as f:
                data = f.read()
            new = blank(data)
            if new != data:
                temp = path + ".blanking"
                try:
                    with open(temp, "wb") as f:
                        f.write(new)
                    os.replace(temp, path)
                except OSError:
                    with contextlib.suppress(OSError):
                        os.remove(temp)
                    raise
        except (OSError, ValueError) as e:
            print("blank_cgeo: %s: %s" % (path, e), file=sys.stderr)
            status = 1
            continue
        print("blank_cgeo: %s: %s" % (path, "already blank" if new == data else "date blanked"))
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv))
