# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The exposure 3ds Max's exposure control (Rendering > Environment) gives the cameras, in stops.

    of_cameras, issues = expose(scene, env, cds, params, looks)

expose() gives each CameraDescription of cds the exposure V-Ray 5.2 renders it with under the control and its
exposure_source, the control's name; a VRayPhysicalCamera with its exposure on keeps its own. of_cameras: [(node index,
line)] of one camera, issues: the lines of the control; both are the report's.

The control is reference 11 of the RenderEnvironment, whose chunk 0x4000 says that it is not active (docs/FORMAT.md,
"Exposure control"; every number here is measured, maxdrop-zuw.4.7 and maxdrop-r9a.10). An active one whose rule is
below, V-Ray the current renderer and the view 3ds Max renders through an imported camera, multiplies the image:

- Physical Camera Exposure Control, at its physical scale of 1500: by PHYSICAL 2^-EV. EV is its global exposure value;
  under a Physical camera, unless the control says that the global value counts there too, the camera's own exposure
  value less the control's compensation. The camera keeps one side of that value: the value itself (gain type 1) or
  the ISO, which with f-number N and exposure time t makes it log2(N^2 / t 100 / ISO).
- V-Ray's, by its mode. 107: a VRayPhysicalCamera's factor for the control's ISO, shutter speed and f-number, without
  the lens term. 106: VALUE 2^-EV, EV its exposure value. 105: the exposure of the VRayPhysicalCamera picked in it, the
  lens term included (none when that is off); with no camera picked, that of a new control in mode 107. A
  VRayPhysicalCamera never gets it, a Physical camera does whatever its own exposure value.

Beside an exposure, a white balance that is not neutral and a vignetting are a line each, of whichever of the camera and
the control V-Ray takes them from: a Physical camera's own, unless the global value counts (then its vignetting is the
control's, and so is a white balance of type custom or illuminant 3); V-Ray's control's own white balance, in mode 105
the picked camera's (without one not measured: the control's is named).

Everything else is one line and no exposure: another control (Logarithmic when it is not active too, as it works then
as well), another physical scale or mode, a picked camera that is cinematic, video or no VRayPhysicalCamera, another
renderer, another view, a parameter that is animated, damaged, missing or no number. A control that is not active
changes nothing and has no line. The file comes from anywhere. No bpy.
"""
import math

from ..reader import classids, pblock
from ..reader.chunks import ChunkError
from . import cameras, environment
from .params import finite

SLOT, INACTIVE = 11, 0x4000  # of the RenderEnvironment object: the control's reference, the chunk "not active"
# no fixture holds it: not in classids
_LOGARITHMIC = classids.SC_EXPOSURE_CONTROL, classids.ClassId(0x58B4684B, 0x507F76E9)
PHYSICAL = 526.49  # the factor of the Physical Camera control at EV 0
SCALE = 1500.0  # the physical scale it was measured at, the default
VALUE = 0.093897  # the factor of V-Ray's control at EV 0 in mode 106
PICKED, FROM_VALUE, FROM_SETTINGS = 105, 106, 107  # the modes of V-Ray's control
NEW = 100.0, 200.0, 8.0  # ISO, shutter speed and f-number of a new one
OWN, GLOBAL = 0, 1  # whose exposure value a Physical camera gets
MANUAL, TARGET = 0, 1  # a Physical camera's exposure gain type
ILLUMINANT, KELVIN, CUSTOM = 0, 1, 2  # the types of a white balance
DAYLIGHT, FROM_CONTROL = 0, 3  # illuminants: 6500 K; the one V-Ray takes the control's white balance for

UNREAD = "the exposure control cannot be read (%s): not imported"
OF = "%s: %s"  # the control's name, one of the lines below
NOT_IMPORTED = "not imported: 3ds Max may show the scene brighter, darker or in other colors"
NO_EXPOSURE = "its exposure is not imported: %s"
SOME = "its exposure is not imported for some cameras: %s"  # the others have it
SCANLINE = "the Scanline Renderer is current, which applies it as a tone curve"
RENDERER = "the current renderer is %s, under which it was not measured"
VIEW = "the view 3ds Max renders is not stored or looks through no imported camera, which was not measured"
ELSEWHERE = "this 3ds Max holds its settings elsewhere"
NO_NUMBER = "its %s is animated, not stored or no number"
UNKNOWN = "its %s %g is not known"
RGB_SCALE = "its physical scale is the RGB unit, not 1500"
OTHER_SCALE = "its physical scale is %g, not 1500"
MODE = "its mode is %d, which V-Ray renders nearly black or which was not measured"
NO_SETTINGS = "its ISO %g, shutter speed 1/%g s and f-number %g give none"
PICK_UNREAD = "the camera picked in it cannot be read"
PICK_OTHER = "the camera picked in it is not imported or no VRayPhysicalCamera"
PICK_MOVING = "the camera picked in it is a cinematic or video one, which was not measured"
PICK_NONE = "that of the camera picked in it cannot be computed"
NO_VALUE = "its exposure value (f-number %g, exposure time %g s, ISO %g) cannot be computed"
WHITE_BALANCE = "its white balance (%s) is not imported"
VIGNETTING = "its vignetting cannot be read: not imported"


class _Refused(Exception):
    """Why the control gives no exposure."""


class _CameraRefused(Exception):
    """Why a camera gets no exposure under the control."""


def expose(scene, env, cds, params, looks):
    """([(node index, line)], [line]) of the exposure control of a reader Scene, whose exposure goes to the
    CameraDescriptions cds. env: its convert.environment Environment or None; params: {camera base object index: the
    values of convert.cameras.read_params}; looks: the view 3ds Max renders looks through one of cds."""
    if env is None:
        return [], []
    try:
        i = scene.refs(env.index).get(SLOT)
        if i is None:
            return [], []
        entry = scene.entry(i)
        if entry is None:
            raise ChunkError("object %d has no class" % i)
        off = scene.chunk(env.index).first(INACTIVE) is not None
        name = entry.name or "an exposure control without a name"
        kind = entry.superclass, entry.class_id
        if off and kind != _LOGARITHMIC:
            return [], []
        known = _RULES.get(kind)
        if known is None:
            return [], [OF % (name, NOT_IMPORTED)]
        if env.renderer != classids.VRAY_RENDERER:
            curve = known is _PhysicalCamera and env.renderer == classids.SCANLINE_RENDERER
            raise _Refused(SCANLINE if curve else RENDERER % (env.renderer_name or "not known"))
        if not looks:
            raise _Refused(VIEW)
        block = environment._renderer_block(scene, i, 0, known.BLOCK)
        if block is None:
            raise _Refused(ELSEWHERE)
        rule = known(block, cds, params)
    except ChunkError as exc:
        return [], [UNREAD % exc]
    except _Refused as exc:
        return [], [OF % (name, NO_EXPOSURE % exc)]
    of_cameras, issues, refused = [], [], []
    for cd in cds:
        values = params[cd.key[0]]
        if values[cameras.CLASS] == cameras.VRAY and values["exposure"]:
            continue
        theirs, its = [], []
        try:
            stops = rule.stops(values)
            if stops is None:
                continue
            stops = cameras.in_range(stops, theirs)
            rule.left_out(values, theirs, its)
            cd.exposure, cd.exposure_source = stops, name
        except _CameraRefused as exc:
            theirs = [NO_EXPOSURE % exc]
        except _Refused as exc:
            refused.append(str(exc))
        of_cameras.extend((cd.users[0], x) for x in theirs)
        issues.extend(OF % (name, x) for x in its)
    line = SOME if any(cd.exposure_source for cd in cds) else NO_EXPOSURE
    issues.extend(OF % (name, line % x) for x in refused)
    return of_cameras, list(dict.fromkeys(issues))


def _number(block, pid, what):
    """The number the control's block holds as parameter pid; _Refused without one."""
    value = block.get(pid)
    if not finite(value):
        raise _Refused(NO_NUMBER % what)
    return value


class _PhysicalCamera:
    """The Physical Camera Exposure Control."""
    BLOCK = 0

    def __init__(self, block, _cds, _params):
        self.block = block
        kind = _number(block, 4, "type of physical scale")
        if kind == 0:
            raise _Refused(RGB_SCALE)
        if kind != 1:
            raise _Refused(UNKNOWN % ("type of physical scale", kind))
        scale = _number(block, 5, "physical scale")
        if not math.isclose(scale, SCALE, rel_tol=1e-6):
            raise _Refused(OTHER_SCALE % scale)

    def _own(self, values):
        """Whether the camera is a Physical one that gets its own exposure value."""
        if values[cameras.CLASS] != cameras.PHYSICAL:
            return False
        whose = _number(self.block, 6, "choice of the exposure value")
        if whose not in (OWN, GLOBAL):
            raise _Refused(UNKNOWN % ("choice of the exposure value", whose))
        return whose == OWN

    def stops(self, values):
        if self._own(values):
            ev = _own_value(values) - _number(self.block, 8, "exposure compensation")
        else:
            ev = _number(self.block, 7, "global exposure value")
        return math.log2(PHYSICAL) - ev

    def left_out(self, values, theirs, its):
        """What V-Ray applies beside the exposure: a camera's own in theirs, the control's in its."""
        own, physical = self._own(values), values[cameras.CLASS] == cameras.PHYSICAL
        balance, lines = cameras.balance_of(self.block, 12, 13, 15, 17), its
        if physical:
            kind, illuminant = values["balance"][:2]
            if own or kind != CUSTOM and (kind, illuminant) != (ILLUMINANT, FROM_CONTROL):
                balance, lines = values["balance"], theirs
            on, amount = values["edges"] if own else cameras.edges_of(self.block, 18, 19)
            if on is None or on and amount is None:
                (theirs if own else its).append(VIGNETTING)
            elif on and amount:
                (theirs if own else its).append(cameras.VIGNETTING % amount)
        shown = _balance(*balance)
        if shown:
            lines.append(WHITE_BALANCE % shown)


class _VRay:
    """V-Ray's exposure control: one exposure and white balance for every camera but a VRayPhysicalCamera."""
    BLOCK = 1

    def __init__(self, block, cds, params):
        self.exposure, self.balance = None, block.get(54)
        mode = _number(block, 50, "mode")
        if mode == FROM_SETTINGS:
            self.exposure = _settings_stops(*(_number(block, pid, what) for pid, what in (
                (3, "ISO"), (1, "shutter speed"), (2, "f-number"))))
        elif mode == FROM_VALUE:
            self.exposure = math.log2(VALUE) - _number(block, 52, "exposure value")
        elif mode == PICKED:
            self._picked(block, cds, params)
        else:
            raise _Refused(MODE % mode)

    def _picked(self, block, cds, params):
        node = block.get(51)
        if not isinstance(node, pblock.Reference) or node.index is None and block.issues:  # a lost one reads as empty
            raise _Refused(PICK_UNREAD)
        if node.index is None:
            self.exposure = _settings_stops(*NEW)
            return
        cd = next((cd for cd in cds if node.index in cd.users), None)
        values = params[cd.key[0]] if cd is not None else {cameras.CLASS: None}
        if values[cameras.CLASS] != cameras.VRAY:
            raise _Refused(PICK_OTHER)
        if values["camera_type"] in (cameras.CINEMATIC, cameras.VIDEO):
            raise _Refused(PICK_MOVING)
        if cd.exposure is None and values["exposure"]:
            raise _Refused(PICK_NONE)
        self.exposure, self.balance = cd.exposure, values["white_balance"]

    def stops(self, values):
        return None if values[cameras.CLASS] == cameras.VRAY else self.exposure

    def left_out(self, _values, _theirs, its):
        """The white balance, a line of the control's in its."""
        color = self.balance
        if not isinstance(color, (tuple, list)) or len(color) != 3 or not all(finite(c) for c in color):
            its.append(WHITE_BALANCE % "not known")
        elif cameras.white_balance_shows(color):
            its.append(WHITE_BALANCE % ("color %g, %g, %g" % tuple(color)))


def _settings_stops(iso, shutter, n):
    """The exposure of a VRayPhysicalCamera with these settings, without its lens term."""
    if not all(x > 0 for x in (iso, shutter, n)):
        raise _Refused(NO_SETTINGS % (iso, shutter, n))
    return math.log2(12.5 / math.pi) + math.log2(iso) - math.log2(shutter) - 2.0 * math.log2(n)


def _own_value(values):
    """The exposure value of a Physical camera (values of convert.cameras.read_params), its compensation not in it."""
    kind = values["exposure_gain"]
    held = {"exposure value": values["exposure_value"]} if kind == TARGET else {
        "f-number": values["exposure_f_number"], "exposure time": values["exposure_time"],
        "ISO": values["exposure_iso"]} if kind == MANUAL else {"exposure gain type": None}
    for what, value in held.items():
        if value is None:
            raise _CameraRefused(NO_NUMBER % what)
    if kind == TARGET:
        return values["exposure_value"]
    n, t, iso = held.values()
    if not all(x > 0 for x in (n, t, iso)):
        raise _CameraRefused(NO_VALUE % (n, t, iso))
    return 2.0 * math.log2(n) - math.log2(t) + math.log2(100.0) - math.log2(iso)


def _balance(kind, illuminant, kelvin, custom):
    """What the report calls a white balance of 3ds Max's (convert.cameras.balance_of), "" for one that leaves the
    colors as they are."""
    if kind == ILLUMINANT and illuminant is not None:
        return "" if illuminant == DAYLIGHT else "illuminant %d" % illuminant
    if kind == KELVIN and kelvin is not None:
        return "" if math.isclose(kelvin, 6500.0, rel_tol=1e-6) else "%g K" % kelvin
    if kind == CUSTOM and custom is not None:
        return "color %g, %g, %g" % custom if cameras.white_balance_shows(custom) else ""
    return "not known"


_RULES = {(classids.SC_EXPOSURE_CONTROL, classids.PHYSICAL_CAMERA_EXPOSURE): _PhysicalCamera,
          (classids.SC_EXPOSURE_CONTROL, classids.VRAY_EXPOSURE): _VRay}
