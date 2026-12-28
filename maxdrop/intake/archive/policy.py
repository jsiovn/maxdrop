# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What a pack may hold: kinds by magic bytes, the name policy, the limits and the errors."""
import dataclasses
import errno
import os
import re
import stat
import struct
import time
import unicodedata
from typing import Optional

from ... import pathnames
from ...reader.errors import MaxFileError


KIND_ZIP = "zip"
KIND_RAR = "rar"
KIND_7Z = "7z"

# Longest first: RAR 5's signature extends RAR 4's.
_MAGIC = (
    (b"Rar!\x1a\x07\x01\x00", KIND_RAR),
    (b"Rar!\x1a\x07\x00", KIND_RAR),
    (b"7z\xbc\xaf\x27\x1c", KIND_7Z),
    (b"PK\x03\x04", KIND_ZIP),
    (b"PK\x05\x06", KIND_ZIP),  # an empty archive
)

MARKER = ".maxdrop-pack.json"
MARKER_FORMAT = 1
# Lives in a destination only while the files move in: see _stale_reservation.
RESERVATION = ".maxdrop-reserved.json"
STAGING_PREFIX = ".maxdrop-staging-"
# A folder a clear of a stale reservation took aside and could not put back: another unpack had filled it anew (it
# may hold a complete scene), so it is never removed as stale staging; only a stale reservation of the pack an
# unpack writes is cleared from it (_clear_reclaimed), as from a destination.
RECLAIM_PREFIX = ".maxdrop-reclaim-"
# The staging name a clear of a stale reservation takes a folder aside under (see _clear_stale_reservation).
_TAKEN_ASIDE = STAGING_PREFIX + "reclaim-"
# A rename that never replaces its target (_noreplace): Linux renameat2 relative to the working directory, as
# os.rename, and macOS renamex_np.
_AT_FDCWD = -100
_RENAME_NOREPLACE = 1
_RENAME_EXCL = 0x4
# Its errors when the kernel (ENOSYS) or the file system (EINVAL, ENOTSUP / EOPNOTSUPP) has no such rename.
_NOREPLACE_UNSUPPORTED = frozenset(
    e for e in (errno.ENOSYS, errno.EINVAL, getattr(errno, "ENOTSUP", None), getattr(errno, "EOPNOTSUPP", None))
    if e is not None)
_NOREPLACE = []  # [the rename, or None], loaded on first use

IMAGE_EXTENSIONS = frozenset((
    "jpg", "jpeg", "png", "tif", "tiff", "tga", "bmp", "gif", "exr", "hdr", "psd", "dds", "webp", "jp2", "tx"))
# The mesh files a VRayProxy and a Corona proxy show.
PROXY_EXTENSIONS = frozenset(("vrmesh", "cgeo"))
ASSET_EXTENSIONS = IMAGE_EXTENSIONS | {"ies"} | PROXY_EXTENSIONS
SCENE_EXTENSION = "max"

MAX_NAME_LENGTH = 200
# NTFS stores 255 UTF-16 units per name, ext4 and APFS 255 UTF-8 bytes: a name within 200 characters can still
# exceed either.
_NAME_UNITS_MAX = 255
# Besides ":" (an NTFS stream), the characters Windows cannot store in a name: refused everywhere, so that a
# flat write never fails half-way on one system and works on another.
_FORBIDDEN = frozenset(':<>"|?*')
# Likewise refused everywhere: APFS refuses a name with an unassigned code point (noncharacters included) or bytes
# that are not UTF-8 (EILSEQ), and off Windows a lone surrogate outside surrogateescape's range has no bytes.
# "Unassigned" follows this Python's Unicode tables (14.0 on 3.11, 15.1 on 3.13), older than APFS's: a map named
# with a newer character is skipped and reported, also where it could be stored.
_UNSTORABLE = frozenset(("Cn", "Cs"))

# Names of zip entries without the UTF-8 flag that are not valid UTF-8: the first of these that decodes strictly
# is taken, and the name counts as guessed. Scene packs come mostly from Chinese and Japanese sites, then from
# Western Windows tools; cp437, the format's own default, decodes anything and comes last.
ZIP_NAME_GUESSES = ("gbk", "shift_jis", "cp1252")

# Folders of a user-extracted copy are searched this many levels below the candidate folder.
_COPY_DEPTH = 3
_COPY_VISIT_MAX = 20000
_CANDIDATES = 99
# An unpack is stopped after Limits.seconds (15 minutes by default): a staging folder untouched for this long was
# left by one that never finished.
_STALE_SECONDS = 6 * 3600
# A reservation lives only while files move within one volume (seconds): one this old was left by a crash. An hour
# leaves room for slow network shares and clock skew between the computer and a file server.
_RESERVATION_STALE_SECONDS = 3600
# Times a pack folder another unpack created first sends the destination search round again.
_RACE_RETRIES = 3
_CHUNK = 1 << 20
# A marker lists the asset names a filtered unpack wrote for: thousands of escaped CJK names fit.
_MARKER_READ_MAX = 4 << 20

_BY_HAND_TAIL = "Extract the archive by hand and import the .max from that folder."
_BY_HAND = "%s: MaxDrop cannot read it. " + _BY_HAND_TAIL


class PackError(MaxFileError):
    """The one error of this module; its message tells the user what to do."""


class Cancelled(PackError):
    """The unpack was stopped by its watch (unpack(watch=...)): the user cancelled the import."""

    def __init__(self, message="Unpacking was cancelled."):
        super().__init__(message)


class _OverLimit(PackError):
    """The files asked for are more than one pack may write or the disk holds: fewer of them may fit."""

    def __init__(self, message, limit, needs=0):
        super().__init__(message)
        self.limit = limit  # what they are over, for a line of the report
        self.needs = needs  # the free bytes the whole unpack asks for when the disk is short of them, else 0


# Why a proxy file whose data in the archive is damaged is left out. Probably: bsdtar, for one, ends with the same exit
# code for data it does not support.
DAMAGED = "probably damaged, its data cannot be unpacked"


class _DamagedEntry(PackError):
    """The data of one entry cannot be unpacked: an unpack ends with it, except for a proxy file."""


def password_message(path):
    """The one message for a pack with a password, whichever backend found it and on which entry."""
    return "%s is password-protected: MaxDrop does not ask for passwords. %s" % (os.path.basename(path),
                                                                                 _BY_HAND_TAIL)


@dataclasses.dataclass(frozen=True)
class Limits:
    entries: int = 20000            # entries listed by the archive
    files: int = 5000               # files written from one pack
    file_bytes: int = 4 << 30       # bytes of one written file
    total_bytes: int = 16 << 30     # bytes written from one pack
    seconds: float = 900.0          # wall time of one unpack
    free_margin: int = 512 << 20    # free space left on the destination volume


DEFAULT_LIMITS = Limits()


def _size_text(n):
    if n < 1024:
        return "%d bytes" % n
    for unit in ("KiB", "MiB", "GiB"):
        n /= 1024.0
        if n < 1024 or unit == "GiB":
            return "%.1f %s" % (n, unit)


class _Budget:
    """Counts what is really written: a declared size can lie."""

    def __init__(self, limits, watch=None):
        self.limits = limits
        self.watch = watch
        self.files = 0
        self.total = 0
        self.current = 0
        self.name = ""
        self.deadline = time.monotonic() + limits.seconds

    def start_file(self, name):
        if self.files >= self.limits.files:
            raise PackError("The pack holds more files to unpack than the %d MaxDrop writes from one pack. "
                            "Extract it by hand." % self.limits.files)
        self.files += 1
        self.current = 0
        self.name = name
        self.check_time()

    def add(self, n):
        if self.current + n > self.limits.file_bytes:
            raise PackError("%s is larger than %s, the most MaxDrop unpacks for one file. Extract the archive by "
                            "hand." % (self.name, _size_text(self.limits.file_bytes)))
        if self.total + n > self.limits.total_bytes:
            raise PackError("The pack unpacks to more than %s, the most MaxDrop writes from one pack. Extract it "
                            "by hand." % _size_text(self.limits.total_bytes))
        self.current += n
        self.total += n
        self.check_time()

    def check_time(self, seen=None):
        """seen: the bytes written so far when total does not count them yet (a program writing them)."""
        if self.watch is not None:
            self.watch(self.total if seen is None else seen)
        if time.monotonic() > self.deadline:
            raise PackError("Unpacking took longer than %d seconds and was stopped. Extract the archive by hand."
                            % self.limits.seconds)


_SEP = re.compile(r"[\\/]")


@dataclasses.dataclass
class Entry:
    """One entry of an archive, as a backend lists it."""
    name: str                       # the path stored in the archive, decoded
    size: Optional[int] = None      # declared size, None when unknown
    is_dir: bool = False
    regular: bool = True            # False for links and other non-regular files
    encrypted: bool = False
    unsupported: str = ""           # why the backend cannot read it, "" when it can
    guessed: bool = False           # the name's encoding was guessed
    key: object = None              # the backend's own handle

    @property
    def base(self):
        return _SEP.split(self.name)[-1]

    @property
    def dirs(self):
        return [p for p in _SEP.split(self.name)[:-1] if p not in ("", ".")]


def kind(path):
    """zip / rar / 7z from the first bytes of the file, None for anything else (the extension is not read)."""
    try:
        with open(path, "rb") as f:
            head = f.read(8)
    except OSError:
        return None
    for magic, k in _MAGIC:
        if head.startswith(magic):
            return k
    return None


# A .cgeo starts with "C", the length of its text head and the head: lines, most of them "Key: value".
_CGEO_LEAD = struct.Struct("<cI")
_CGEO_HEAD_MAX = 1 << 16
_CGEO_LINE = re.compile(rb"^Version:", re.MULTILINE)
_VRMESH_MAGIC = b"vrmesh\0"
_VRMESH_OLD_MAGIC = b"vray"
_VRMESH_OLD_HEAD = struct.Struct("<4sQ")  # the magic, the offset of the voxel table
_VRMESH_UNREADABLE = "not a .vrmesh file MaxDrop can read: "


def is_proxy(base):
    return extension(base) in PROXY_EXTENSIONS


def _vrmesh_fault(head, size):
    """proxy_fault() of a .vrmesh of size bytes that starts with head, in the reader's words, but led by what
    _refuse_proxy's sentence needs: "the copy nearer the scene is ..."."""
    if head.startswith(_VRMESH_MAGIC):
        return None
    if not head.startswith(_VRMESH_OLD_MAGIC):
        return "not a .vrmesh file of a layout MaxDrop reads"
    if len(head) < _VRMESH_OLD_HEAD.size:
        return _VRMESH_UNREADABLE + "the file ends inside its head"
    _magic, tables = _VRMESH_OLD_HEAD.unpack(head)
    # four bytes are a weak sign, a text can start so: the table, a u32 at least, has to lie in the file
    if not len(head) <= tables <= size - 4:
        return _VRMESH_UNREADABLE + "its voxel tables are at %d, outside the file's %d bytes" % (tables, size)
    return None


def proxy_fault(path):
    """Why the file at path is not the proxy file its name says, None when it starts as one does. Never stricter than
    the reader of its kind (reader/vrmesh.py, reader/cgeo.py), which judges the rest. Anything but a regular file with
    one link is not opened, and no fault: _check_staging refuses it."""
    st = os.lstat(path)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
        return None
    with open(path, "rb") as f:
        if extension(os.path.basename(path)) == "vrmesh":
            return _vrmesh_fault(f.read(_VRMESH_OLD_HEAD.size), st.st_size)
        lead = f.read(_CGEO_LEAD.size)
        if len(lead) == _CGEO_LEAD.size:
            first, length = _CGEO_LEAD.unpack(lead)
            if first == b"C" and length <= min(_CGEO_HEAD_MAX, st.st_size - len(lead)) and _CGEO_LINE.search(
                    f.read(length)):
                return None
    return "not a .cgeo file"


def refused_reason(base):
    """Why a base name is never written, or None when it may be."""
    if base in ("", ".", ".."):
        return "empty or a folder reference"
    if any(unicodedata.category(c) == "Cc" for c in base):
        return "control character"
    if any(unicodedata.category(c) in _UNSTORABLE for c in base):
        return "unassigned or unpaired Unicode character"
    if any(c in _FORBIDDEN for c in base):
        return "character Windows cannot store"
    if pathnames.is_reserved(base):
        return "reserved device name"
    if base[-1] in ". ":
        return "ends in a dot or a space"
    if (len(base) > MAX_NAME_LENGTH or len(base.encode("utf-16-le", "surrogatepass")) // 2 > _NAME_UNITS_MAX
            or len(base.encode("utf-8", "surrogatepass")) > _NAME_UNITS_MAX):
        return "longer than %d characters" % MAX_NAME_LENGTH
    return None


def extension(base):
    return base.rsplit(".", 1)[1].casefold() if "." in base else ""


def name_key(base):
    """Equal for names a case-insensitive file system treats as the same file."""
    return unicodedata.normalize("NFC", base).casefold()


def _skip_key(base):
    ext = extension(base)
    return "." + ext if ext else "(no extension)"
