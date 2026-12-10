# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The XForm modifier (docs/FORMAT.md "XForm"): the vertices follow its gizmo and center, as the probe proved it
(maxdrop-8gz.5.7, stack_xform).

References: slot 0 the gizmo (a Position/Rotation/Scale), slot 1 the center (a Position XYZ); no parameter block.
With C the context matrix, T(c) the translation by the center c and G the gizmo's matrix at frame 0, a vertex p goes
to p * C * T(c) * G * inverse(C) (row vectors). c is the object's offset in the gizmo's space: the panel's Center move
offsets gizmo and center alike and no vertex moves. The context's box plays no part. Positions only: the faces,
groups, material IDs, map channels and the order stay. The context matrix is in the mesh key (key_part's default):
a shared XForm gives one mesh per context (FixtureXFormSharedA and B). A context without 0x2510 (the XForm Reset
XForm makes) is the identity (reader.modifiers).

The gizmo and the center are evaluated at frame 0, as the FFD lattice and the UVW Map gizmo: their controllers'
other issues are notes. The center is read as the class the fixture shows, a Position XYZ of three float
controllers (a missing one 0, as a node's Position XYZ); without a center reference c is 0. noise.py imports gizmo()
and center() for its own slots 0 and 1: a change to either changes the Noise too.

Refused (not applied, the reason the report gives): a sub-object selection below (Selected or Unknown: no fixture
shows XForm above one); no context; a context matrix that is not a rotation and a translation (base.is_rigid: a
scaled context is open); a gizmo that is missing or cannot be evaluated (an unknown class, a damaged controller, a
value that is not finite); a center of another class or one that cannot be evaluated; a matrix that cannot be
inverted; a moved vertex that is not finite. No bpy; numpy is imported when a mesh is evaluated.
"""
import math

from ...reader import classids, controllers, geometry
from ...reader.errors import MaxFileError
from .base import is_rigid, NOT_RIGID, Refused, SUB_OBJECT

SLOT_GIZMO, SLOT_CENTER = 0, 1
_FATAL = (controllers.UNKNOWN_CLASS, controllers.DAMAGED, controllers.NON_FINITE)


def gizmo(scene, modifier):
    """(the gizmo's matrix at frame 0, notes); Refused when its controller is missing or cannot be evaluated."""
    i = modifier.refs.get(SLOT_GIZMO)
    if i is None:
        raise Refused("no gizmo (reference slot %d)" % SLOT_GIZMO)
    m, issues = controllers.matrix(scene, i)
    fatal = [x.reason for x in issues if x.reason.startswith(_FATAL)]
    if fatal:
        raise Refused("its gizmo cannot be evaluated: %s" % fatal[0])
    return m, tuple("gizmo: %s" % x.reason for x in issues)


def center(scene, modifier):
    """(the center c at frame 0, notes): (0, 0, 0) without a center reference; Refused for a controller other than a
    Position XYZ or one whose axes cannot be evaluated."""
    i = modifier.refs.get(SLOT_CENTER)
    if i is None:
        return (0.0, 0.0, 0.0), ()
    try:
        if not scene.is_a(i, classids.SC_CTRL_POSITION, classids.POSITION_XYZ):
            entry = scene.entry(i)
            raise Refused("its center is not a Position XYZ (%s: not measured)" %
                          ("no class" if entry is None else entry.name or "a class without a name"))
        axes = scene.refs(i)
    except MaxFileError as exc:
        raise Refused("its center cannot be read: %s" % exc) from None
    c, notes = [], []
    for k in range(3):
        j = axes.get(k)
        if j is None:
            c.append(0.0)
            continue
        v, issues = controllers.parameter_value(scene, j)
        if v is None or isinstance(v, tuple):
            why = issues[0].reason if issues else "no value"
            raise Refused("its center cannot be evaluated: %s" % why)
        c.append(float(v))
        notes.extend("center: %s" % x.reason for x in issues)
    if not all(math.isfinite(v) for v in c):
        raise Refused("its center is not finite")
    return tuple(c), tuple(notes)


def transform(positions, context_tm, c, gizmo_tm):
    """positions (V, 3) moved by p * C * T(c) * G * inverse(C): a new float32 array. Refused for a matrix that is
    not finite or cannot be inverted, or a moved vertex that is not finite."""
    import numpy
    ctx = numpy.asarray(context_tm, dtype=numpy.float64)
    g = numpy.asarray(gizmo_tm, dtype=numpy.float64)
    for m, what in ((ctx, "context matrix"), (g, "gizmo")):
        if not numpy.isfinite(m).all():
            raise Refused("its %s is not finite" % what)
    sv = numpy.linalg.svd(ctx[:3, :3], compute_uv=False)
    if not sv[0] > 0 or sv[-1] < 1e-12 * sv[0]:
        raise Refused("its context matrix cannot be inverted")
    shift = numpy.eye(4)
    shift[3, :3] = c
    try:
        full = ctx @ shift @ g @ numpy.linalg.inv(ctx)
    except numpy.linalg.LinAlgError:
        raise Refused("its context matrix cannot be inverted") from None
    p = numpy.asarray(positions, dtype=numpy.float64)
    with numpy.errstate(over="ignore", invalid="ignore"):
        moved = (p @ full[:3, :3] + full[3, :3]).astype(numpy.float32)
    if not numpy.isfinite(moved).all():
        raise Refused("a moved vertex is not finite")
    return moved


def evaluate(scene, modifier, carrier):
    """(the Carrier with the vertices moved, notes); Refused when it is not applied."""
    if carrier.selection is not None:
        raise Refused("%s is not evaluated (not measured)" % SUB_OBJECT)
    if modifier.context is None:
        raise Refused("no modifier context")
    if not is_rigid(modifier.context.tm):
        raise Refused("%s (not measured)" % NOT_RIGID)
    g, notes = gizmo(scene, modifier)
    c, more = center(scene, modifier)
    data = carrier.data
    positions = transform(data.positions, modifier.context.tm, c, g)
    out = geometry.MeshData(positions, data.loop_vertices, data.loop_starts, data.smoothing_groups, data.material_ids,
                            data.maps, data.stored_vertices, data.stored_faces)
    return carrier._replace(data=out), notes + more
