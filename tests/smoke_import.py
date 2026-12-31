# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Import test for the MaxDrop dev package: every .max given, through the operator a user runs, also as a pack.

Run headless with an isolated profile so your own preferences are never touched:
  $env:BLENDER_USER_RESOURCES="<scratch>\\profile"
  & blender --background --factory-startup --python-exit-code 1 --python tests\\smoke_import.py -- <file or folder> ...

Without arguments it takes tests/fixtures/*.max; with no file at all it prints `IMPORT SKIPPED` and exits 0.
Each file is imported into an emptied scene with the default options and must bring at least one mesh with faces
and one material (a fixture of lights only, LIGHTS_ONLY, in tests/fixtures, named or not: a light); the counts are
printed so that runs on different Blender versions can be compared.

Every .max is then packed into a .zip in a scratch folder (the scene with the image, .ies and proxy files of its folder
tree, plus one image no scene names) and imported from it: same checks, no fewer images, unpacked beside the zip;
when the scene's asset list is read, that image stays in the zip and the report counts it (`Files the scene does
not use, left out: N`, N computed: that image and the files of other fixtures). A zip holding it twice under two
names must be refused in EXEC mode with both names in the message, then import once the scene is named; its Scene
Pack panel names the exact folder of the scene the Scene field names, and the reused one after the import. The same
files are also chosen through directory + files, as the file browser and a drop pass them: a .max with a
one-scene zip, a two-scene zip with another pack (refused), a good zip then one with a damaged scene (refused,
nothing imported, the message names the good one, which stays unpacked), a file named .zip that is not one
(refused). A .zip, .rar or .7z given as argument is imported through the operator as it is.

Without arguments, the units fixtures: with Units = Auto the box (10 x 20 x 30 system units in each file) measures
that many millimeters, centimeters and inches; with Units = Millimeters all three measure the same; Scale 2 doubles
it; Up Y turns it; a file that does not state its unit takes Scale as meters per unit, with a note. The pre-flight
line of a fixture names its 3ds Max version, its object count and its unit. Object Filter without UV Maps leaves
no UV layer, without Material no material slot. A file that is not a .max beside a fixture: the fixture is imported
and the other named in a warning; that file alone: cancelled with its name in the message.
After every import the text "MaxDrop Report" exists and its first line names the .max (and the archive of a pack);
for the fixtures the operator reported INFO with the report's summary, nothing left out, or WARNING when the
only things listed are on the material side: wrappers and maps approximated, map classes without a map below
(Dent, Speckle, Smoke, Splat and Stucco: the other procedural maps are drawn), texture files not found (the fixtures carry
no images), material issues or, on
Blender 4, Principled inputs that Blender lacks; and the modifiers not applied, as many as the oracle lists, in a
fixture whose oracle lists some (modifier_pivot; the ones converted to Blender modifiers are not counted), the
issues a fixture is made to raise (uvwmap, stack_convert, stack_shell, vray_lights), the placeholders of classes
not built yet (compounds_helpers' new Boolean) and the nodes of a Particle Flow, not placed (particle_flow). lookat, saved
with a Perspective viewport active, names its first camera as the scene camera in the report's render line, not as an
issue. Two scenes in one run: the text holds both reports;
a file that was not imported is named after them.
Prints `IMPORT PASSED` (exit 0) or `IMPORT FAILED` (exit 1).
"""
import contextlib
import glob
import json
import os
import shutil
import struct
import sys
import tempfile
import traceback
import zipfile

import bpy

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ARCHIVES = (".zip", ".rar", ".7z")
SECOND = "second.max"
UNUSED = "maxdrop_smoke_unused.png"  # an image in every generated zip that no scene names
TEXT_NAME = "MaxDrop Report"
failures = []
REPORTS = []  # (level, message) of each scene the operator imported, while record_reports() wraps it
EXTRUDE = ("0x000000a0", "0x00000000")  # its ClassID as the oracle writes it
UVW_MAP = ("0x000f72b1", "0x00000000")
# the classes MaxDrop evaluates on a shape, below its Extrude (convert/stackeval/ SHAPES): Edit Spline
SHAPE_EVALUATED = {("0x00000060", "0x00000000")}
# the classes MaxDrop evaluates in the run above the base (convert/stackeval/): Smooth, Edit Mesh, Edit Poly,
# FFD 2x2x2, FFD 3x3x3, FFD 4x4x4, XForm
EVALUATED = {("0x000f8613", "0x00000000"), ("0x00000050", "0x00000000"), ("0x79aa6e1d", "0x71a075b7"),
             ("0x21325596", "0x2cd10bd0"), ("0x21325596", "0x2cd10bd9"), ("0x21325596", "0x2cd10bd8"),
             ("0x25215824", "0x00000000")}
EVALUATED.add(("0x000f8612", "0x00000000"))  # Material: one material ID per face (convert/stackeval/material.py)
# Attribute Holder: it changes nothing, applied (convert/stackeval/rest.py)
EVALUATED.add(("0x6335c722", "0x86dab700"))
NOISE = ("0xf997b124", "0x00000000")
EVALUATED.add(NOISE)  # Noise: applied, approximated (convert/stackeval/noise.py)
# FFD(box), FFD(cyl): applied (convert/stackeval/ffd_spline.py)
EVALUATED.update({("0x8ab36cc5", "0x82d7fe74"), ("0x98f37a63", "0x3ffe9bca")})
# Skin, Morpher: passed (the run goes on above them), not applied (convert/stackeval/rest.py)
PASSED = {("0x0095c723", "0x00015666"), ("0x17bb6854", "0xa5cba2a3")}
# VRayDisplacementMod, CoronaDisplacementMod: passed too, also among the converted ones (convert/displace.py)
DISPLACEMENT = {("0x765f3fe6", "0x15716c20"), ("0xab654816", "0x55168506")}
PASSED.update(DISPLACEMENT)
# evaluated classes refused above an extrusion (not measured): Smooth; an Edit Poly with an operation (not measured;
# one without passes: no fixture has it). An Edit Mesh there is applied on the side faces of one closed spline's
# extrusion (stack_bases), its moves refused: REFUSED names them
REFUSED_ON_EXTRUSION = {("0x000f8613", "0x00000000"), ("0x79aa6e1d", "0x71a075b7")}
# TurboSmooth, MeshSmooth, Shell, Symmetry: kept as Blender modifiers (convert/modifiers.py)
CONVERTIBLE = {("0x0d727b3e", "0x491d29a7"), ("0x00000032", "0x00007f9e"), ("0x3b9b1a16", "0x6d84e8d0"),
               ("0x2d7e702b", "0x0be41a6e")}
# the shape classes a fixture holds and MaxDrop does not read, none now: a placeholder, nothing on it applied
UNREAD_SHAPES = set()
# modifiers the current fixture's report must name as not applied (modifier_pivot: 2), issues it must list
FIXTURE = {"modifiers": 0, "issues": 0, "placeholders": 0, "unfound": 0, "not_placed": 0, "lights_only": False}
# What the oracle does not tell: a UVW Map of a type MaxDrop does not evaluate (shrink-wrap), and the issues each
# fixture is made to raise (ISSUES in tests/unit/convert_scene_tables_support.py)
NOT_EVALUATED = {"FixtureUVWShrink",
                 "FixtureFFDNoBox"}  # stack_ffd_b: its UVW Map has no gizmo (the stored channel stays)
SMOOTH = ("0x000f8613", "0x00000000")
EDIT_MESH = ("0x00000050", "0x00000000")
EDIT_POLY = ("0x79aa6e1d", "0x71a075b7")
# node name -> the ClassID of the evaluated modifier its run is refused at (nothing above it applied or converted)
REFUSED = {"FixtureEPolyExtrude": EDIT_POLY}  # stack_edits: an extrude
# stack_bases: an Edit Mesh or an Edit Poly on a Box (3ds Max's order of its vertices and faces is not known), the
# Edit Mesh moving an extrusion's vertices (its caps' triangles), a Smooth with prevent indirect smoothing on a
# triangle mesh
REFUSED.update({"FixtureBaseEMeshBox%s" % k: EDIT_MESH for k in ("Verts", "Delete", "MatID")})
REFUSED.update({"FixtureBaseEPolyBox": EDIT_POLY, "FixtureBaseEMeshExtrudeVerts": EDIT_MESH,
                "FixtureBaseSmoothMeshIndirect": SMOOTH})
# stack_basic: the shared Noise's context per node is moved, not the identity (not measured)
REFUSED.update({"FixtureSharedA": NOISE, "FixtureSharedB": NOISE})
# stack_soft: an FFD 2x2x2 above a soft selection (its weights are not measured)
FFD_2X2X2 = ("0x21325596", "0x2cd10bd0")
REFUSED.update({"FixtureSoft%sVertFFDSoft" % k: FFD_2X2X2 for k in ("Poly", "Mesh", "EMesh", "EPoly")})
# stack_material: the Material with an animated ID is refused (convert/stackeval/material.py), so it is not applied
MATERIAL = ("0x000f8612", "0x00000000")
REFUSED["FixtureMatAnim"] = MATERIAL
FIXTURE_ISSUES = {"uvwmap.max": 2, "stack_convert.max": 1, "vray_lights.max": 3, "vray_dome.max": 1, "lookat.max": 1,
                  "lights_standard.max": 14, "lights_photometric.max": 11, "cameras.max": 1,
                  "stack_shell.max": 3,  # stack_shell: three Shell rims Blender cannot match
                  "shapes_more.max": 1,  # shapes_more: FixtureCurveMixed's spline mixes material IDs
                  "layers_flags.max": 1,  # layers_flags: FixtureNoReceiveShadow (no such switch in Blender)
                  "layers_render.max": 1,  # layers_render: FixtureByLayerNoReceive (its layer)
                  "vray_mesh_light.max": 1,  # vray_mesh_light: a mesh light without a mesh
                  "exposure.max": 2,  # exposure: FixtureExpTint's vignetting and white balance
                  # stack_deform: two Smooths' prevent indirect approximated
                  "stack_deform.max": 2,
                  # stack_edits: FixtureEPolyExtrude's Edit Poly refused
                  "stack_edits.max": 1,
                  # stack_contexts: the UVW Maps above its Edit Spline pair (the shape stays a curve)
                  "stack_contexts.max": 2,
                  # stack_bases: FixtureBaseSmoothMeshIndirect's Smooth (prevent indirect smoothing on a triangle
                  # mesh), the Edit Meshes on a Box, the one moving an extrusion's vertices and the Edit Poly on a
                  # Box refused
                  "stack_bases.max": 6,
                  # stack_material: FixtureMatAnim's animated ID is refused (one issue line). A Material above a
                  # converted TurboSmooth/Shell/Symmetry is not applied, but adds no issue line -- only the class tally.
                  "stack_material.max": 1,
                  "stack_select.max": 0,  # stack_select: its modifiers applied, on the selection a Sub node passes up
                  "stack_emesh.max": 0,  # stack_emesh: every Edit Mesh applied
                  "stack_ffd.max": 0,  # stack_ffd: every FFD applied, and the UVW Maps above them
                  "stack_ffd_b.max": 1,  # stack_ffd_b: FixtureFFDNoBox's UVW Map (no gizmo)
                  "stack_xform.max": 0,  # stack_xform: every XForm applied, and what sits above them
                  "stack_epoly.max": 0,  # stack_epoly: every Edit Poly applied
                  # stack_rest: its Skins and Morphers passed (a line each), the UVW Map above its Physique
                  "stack_rest.max": 5,
                  "stack_noise.max": 8,  # stack_noise: every Noise approximated (a line each)
                  # stack_smoothed: a polygon around a hole, a Symmetry through hidden edges, a Shell's rim, a Shell
                  # on bent quads
                  "stack_smoothed.max": 4,
                  "stack_smoothed_caps.max": 2,  # stack_smoothed_caps: the holed caps join around their holes
                  "stack_soft.max": 4,  # stack_soft: the FFDs above a soft selection refused (a line each)
                  "stack_rest_b.max": 8,  # stack_rest_b: its Skins and Morphers passed (a line each)
                  "stack_basic.max": 2,  # stack_basic: the shared Noise refused on each node (its context)
                  "environment_sky.max": 1,  # a second Skylight (its VRaySky is not in use)
                  # its environment Bitmap's and GI override's missing files, ambient color, light tint and level,
                  # V-Ray's secondary matte override
                  "environment.max": 6,
                  # its reflections override's Checker, both sides, directionality, IES file not found, map, cylinder,
                  # two switches of the hidden one, Corona's tone-mapping operators
                  "corona_lights.max": 9,
                  # its CoronaSky's ground color, horizon blur and altitude, Corona's Reinhard
                  "corona_environment.max": 4,
                  "environment_owner.max": 1,  # its Skylight (V-Ray current)
                  "daylight_vray.max": 1,  # its VRaySky's sky model
                  "sun_lists.max": int(bpy.app.version < (4, 3, 0)),  # its suns' lists, which EEVEE of 4.2 ignores
                  # the displacement modifiers not built, what is left out of the others, their lowered subdivision,
                  # two of them each on an object whose material displaces
                  "displacement_vray.max": 11, "displacement_corona.max": 12,
                  "modifier_switches.max": 2,  # its CoronaDisplacementMods that count, the scene not Corona's
                  "proxies.max": 2,  # its two displacement modifiers, of renderers the scene does not have
                  "exposure_vray.max": 1,  # its Omni without decay
                  "exposure_control.max": 1,  # FixtureCtlManual's white balance
                  "proxy_voxels.max": 2,  # its animated file, its .abc
                  "corona_proxy.max": 1,  # the point cloud of its file
                  "proxy_layouts.max": 0,  # its two files read: the older layout, 3ds Max's hidden map channels
                  "environment_wrapped.max": 2,  # its Color Corrections, in the slot and in the GI override
                  "stack_epoly_b.max": 0,  # stack_epoly_b: every Edit Poly applied
                  "compounds_helpers.max": 3,  # the squares its VRayPlanes are built as; its newer Boolean
                  "primitives_2017.max": 1}  # its Cylinder with an animated height
# issues a fixture adds when imported from a pack without its maps (two_scenes): vray_dome's dome texture and
# environment_vray_map's environment map not found
MAPLESS_ISSUES = {"vray_dome.max": 1, "environment_vray_map.max": 1}
# displacement modifiers built (tests/unit/test_displace_wire.py), and those of them that read an image: without it each
# is not applied, with a line instead of its notes, and nothing is left to lower the subdivision of; the materials do not
# displace either, so the two lines of the objects that have both go
DISPLACED = {"displacement_vray.max": (21, 20), "displacement_vray_dense.max": (1, 1),
             "displacement_corona.max": (11, 10), "displacement_corona_dense.max": (1, 1)}
MAPLESS_ISSUES.update({"displacement_vray.max": 20 - 4 - 2, "displacement_vray_dense.max": 1,
                       "displacement_corona.max": 10 - 2 - 2, "displacement_corona_dense.max": 1})
# placeholders of classes MaxDrop does not build yet: stack_rest's and stack_rest_b's bones
FIXTURE_PLACEHOLDERS = {"stack_rest.max": 2, "stack_rest_b.max": 5,
                        "proxies.max": 1,  # a Corona proxy of a file that does not exist
                        "proxy_voxels.max": 2,  # two VRayProxy, one of a file that does not exist, one of an .abc
                        "compounds_helpers.max": 1,  # its newer Boolean
                        "primitives_2017.max": 1}  # an animated Cylinder
# nodes of a Particle Flow, counted in the report and not placed
NOT_PLACED = {"particle_flow.max": 13}
# "not found" lines of a fixture's proxy files: listed among the other issues, counted as their placeholders alone
UNFOUND = {"proxies.max": 1, "proxy_voxels.max": 1}  # a file that does not exist
# (placeholders, issues, "not found" lines) of a fixture imported from a pack without its proxy files (two_scenes):
# every proxy is a placeholder, with such a line per file, flip and scale (a CProxy's forced unit); proxy_voxels' .abc
# has its own, proxies its displacement modifiers' two
PROXYLESS = {"proxies.max": (3, 2, 3), "proxy_voxels.max": (10, 1, 5), "corona_proxy.max": (6, 0, 3)}
PROXYLESS.update({"proxy_layouts.max": (2, 0, 2)})
# fixtures of lights (without a mesh, or vray_dome's box and sun_lists' floor and boxes without a material): a light
# must arrive instead of a mesh with a material. Decided by the file (committed_fixture): naming tests/fixtures gives the
# same verdict as no argument
LIGHTS_ONLY = {"vray_lights.max", "vray_dome.max", "lights_standard.max", "lights_photometric.max",
               "sun_lists.max"}


def oracle_modifiers(path):
    """How many modifiers the report of path names as not applied (each class once per node whose stack holds it),
    from path's oracle (tests/fixtures/<name>.oracle.json); 0 without one. The rule is gather() in
    maxdrop/convert/report.py. A shape has the run of SHAPE_EVALUATED classes at the bottom of its stack applied
    (curve or not; a modifier in REFUSED ends it) and an Extrude right above them (convert/extrude/), and so are the
    UVW Maps that render right above it, or right above a mesh (convert/uvwmap.py), and the run above them goes on
    through the EVALUATED classes (convert/stackeval/; a UVW Map in NOT_EVALUATED is left unapplied and the run goes
    on, and so does a class of PASSED, not applied; a modifier in REFUSED or of REFUSED_ON_EXTRUSION above an
    Extrude ends it); the run of TurboSmooth, MeshSmooth, Shell and Symmetry right above the run is converted to
    Blender modifiers (convert/modifiers.py), a DISPLACEMENT between them stepped over: those are not counted. A
    DISPLACEMENT is, whether it is built (DISPLACED) or not."""
    try:
        with open(path[:-4] + ".oracle.json", encoding="ascii") as f:
            nodes = json.load(f)["nodes"]
    except OSError:
        return 0
    def counted(n):
        mods = [m for m in reversed(n["modifiers"]) if m["enabled"] and m["enabled_in_renders"]]  # bottom first
        applied = []
        if tuple(n["base_class_id"] or ()) in UNREAD_SHAPES:
            mods = []
        elif n["shape"] is not None:
            k = 0
            while (k < len(mods) and tuple(mods[k]["class_id"]) in SHAPE_EVALUATED
                   and REFUSED.get(n["name"]) != tuple(mods[k]["class_id"])):
                k += 1
            applied = mods[:k]
            if not (k < len(mods) and tuple(mods[k]["class_id"]) == EXTRUDE):
                mods = []  # no Extrude right above them: a curve, nothing else applied
            applied, mods = applied + mods[k:k + 1], mods[k + 1:]
        k = 0
        while k < len(mods):
            cid = tuple(mods[k]["class_id"])
            if cid == UVW_MAP:
                if n["name"] not in NOT_EVALUATED:
                    applied.append(mods[k])
            elif cid in PASSED:
                pass
            elif cid not in EVALUATED or REFUSED.get(n["name"]) == cid or (
                    n["shape"] is not None and cid in REFUSED_ON_EXTRUSION):
                break
            else:
                applied.append(mods[k])
            k += 1
        while k < len(mods) and tuple(mods[k]["class_id"]) in CONVERTIBLE | DISPLACEMENT:
            if tuple(mods[k]["class_id"]) in CONVERTIBLE:
                applied.append(mods[k])
            k += 1
        return {tuple(m["class_id"]) for m in n["modifiers"] if not any(m is a for a in applied)}

    return sum(len(counted(n)) for n in nodes)


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("  [%s]" % detail if detail else ""))
    if not cond:
        failures.append(name)


def fixtures():
    found = []
    for path in (argv or [os.path.join(ROOT, "tests", "fixtures")]):
        found += sorted(glob.glob(os.path.join(path, "*.max"))) if os.path.isdir(path) else [path]
    return found


def empty_scene():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.texts):
        for item in list(block):
            block.remove(item)


def record_reports(cls):
    """Wrap the operator's _import_scene so that the (level, line) pairs execute() reports for each scene land in
    REPORTS. Operator.report itself is an RNA function, which a Python attribute of the class cannot shadow, so
    this checks what execute() is given to report, not the call itself. The original, to put back."""
    original = cls._import_scene

    def import_scene(self, *args, **kwargs):
        lines, rep = original(self, *args, **kwargs)
        REPORTS.extend(lines)
        return lines, rep

    cls._import_scene = import_scene
    return original


def check_report(name, max_name, pack_name=None):
    """The text MaxDrop Report after an import: it names the .max (and the archive of a pack); for the fixtures the
    operator reported INFO with the report's summary, nothing left out."""
    text = bpy.data.texts.get(TEXT_NAME)
    body = text.as_string() if text is not None else ""
    check("%s: the text %s exists" % (name, TEXT_NAME), text is not None)
    if max_name is not None:
        first = body.split("\n", 1)[0]
        check("%s: the report's first line names the file" % name, first == "MaxDrop import report: " + max_name,
              first)
    if pack_name is not None:
        check("%s: the report names the scene pack" % name, ("\nScene pack: %s\n" % pack_name) in body)
    if not argv:
        summaries = [(kind, m) for kind, m in REPORTS if m.startswith("Imported ")]
        modified, issues, held = FIXTURE["modifiers"], FIXTURE["issues"], FIXTURE["placeholders"]
        not_placed = FIXTURE["not_placed"]
        clean = not modified and not issues and not held and not not_placed and summaries \
            and all(kind == 'INFO' and m.endswith("nothing left out.") for kind, m in summaries) \
            and "\nNothing was left out." in body
        missing = summaries and all(kind == 'WARNING' for kind, _m in summaries) and only_known_gaps(body) \
            and (not modified or all(" %d modifier%s not applied" % (modified, "" if modified == 1 else "s") in m
                                     for _k, m in summaries)) \
            and (not issues or all(" %d issue%s." % (issues, "" if issues == 1 else "s") in m
                                   for _k, m in summaries)) \
            and (not held or all("; %d placeholder%s" % (held, "" if held == 1 else "s") in m for _k, m in summaries)) \
            and (not not_placed or all(" %d Particle Flow nodes not placed" % not_placed in m for _k, m in summaries))
        check("%s: the operator reported INFO, nothing left out (or only the known gaps of the fixtures)" % name,
              clean or missing, str(summaries))
        if max_name == "lookat.max":  # saved with a Perspective viewport active: a note, no issue
            check("%s: the render line names the first camera as the scene camera" % name,
                  "; scene camera: FixtureCam, the first camera: " in body)


def _block_heads(lines, title):
    """The entries ("  ..." lines, without their "    ..." items) of the report block that starts with title."""
    if title not in lines:
        return []
    heads = []
    for line in lines[lines.index(title) + 1:]:
        if not line.startswith("  "):
            break
        if not line.startswith("    "):
            heads.append(line)
    return heads


def only_known_gaps(body):
    """True when the report's only gaps are on the material side, which the fixtures have on purpose: wrappers and
    maps approximated, map classes without a map below (Dent, Speckle, Smoke, Splat and Stucco: the other procedural maps
    are drawn), proxy files not found where they are expected (UNFOUND, PROXYLESS), material classes without a rule
    (none in the fixtures), texture files not found (the fixtures carry no images), material issues and,
    on Blender 4, the Principled inputs it lacks (vray_basic is thin-walled: Thin Wall exists from Blender 5);
    modifiers only in a fixture whose oracle lists
    them (modifier_pivot), and the issues, placeholders and Particle Flow nodes a fixture is made to have
    (FIXTURE_ISSUES, FIXTURE_PLACEHOLDERS, NOT_PLACED). Other placeholders, geometry errors and other issues are no
    known gap."""
    lines = body.split("\n")
    approximated, left_out = _block_heads(lines, "Approximated:"), _block_heads(lines, "Not converted:")
    known = ("  Map classes without a map below ", "  Material classes without a rule ",
             "  Material displacement not converted ", "  Textures not found: ",
             "  Material issues: ")
    if FIXTURE["unfound"]:
        known += ("  Proxy files not found: ",)
    if bpy.app.version < (5, 0, 0):
        known += ("  Principled inputs not on Blender ",)
    if FIXTURE["modifiers"]:
        known += ("  Modifiers not applied ",)
    if FIXTURE["issues"] or FIXTURE["unfound"]:
        known += ("  Other issues: %d" % (FIXTURE["issues"] + FIXTURE["unfound"]),)
    if FIXTURE["placeholders"]:
        known += ("  Placeholders (empties) by class: ",)
    if FIXTURE["not_placed"]:
        known += ("  Particle Flow nodes not placed (a flow is not evaluated), by class: ",)
    return bool(approximated or left_out) and all(head.startswith(known) for head in left_out)


@contextlib.contextmanager
def without_proxy_files(name):
    """The counts of fixture name in FIXTURE are those without its proxy files (PROXYLESS) meanwhile."""
    before = dict(FIXTURE)
    if not argv and name in PROXYLESS:
        FIXTURE["placeholders"], FIXTURE["issues"], FIXTURE["unfound"] = PROXYLESS[name]
    try:
        yield
    finally:
        FIXTURE.update(before)


def import_one(path, label=None, max_name=None, pack_name=None, **options):
    """Import into an emptied scene and check it; the number of images. max_name: the .max the report must name,
    the file's own name by default when it is a .max; pack_name: the archive the report must name."""
    name = label or os.path.basename(path)
    if max_name is None and path.lower().endswith(".max"):
        max_name = os.path.basename(path)
    empty_scene()
    REPORTS.clear()
    result = bpy.ops.import_scene.maxdrop(filepath=path, **options)
    meshes = [ob for ob in bpy.data.objects if ob.type == 'MESH']
    check("%s: the operator finishes" % name, result == {'FINISHED'}, str(result))
    check_report(name, max_name, pack_name)
    if FIXTURE["lights_only"]:
        check("%s: a light arrives" % name, any(ob.type == 'LIGHT' for ob in bpy.data.objects))
    else:
        check("%s: a mesh with faces arrives" % name, any(len(ob.data.polygons) for ob in meshes))
        check("%s: a material arrives on a mesh" % name,
              any(slot.material for ob in meshes for slot in ob.material_slots))
    print("COUNTS %s: objects=%d meshes=%d vertices=%d polygons=%d materials=%d images=%d" % (
        name, len(bpy.data.objects), len(meshes), sum(len(ob.data.vertices) for ob in meshes),
        sum(len(ob.data.polygons) for ob in meshes), len(bpy.data.materials), len(bpy.data.images)))
    return len(bpy.data.images)


def inside(path, folder):
    path, folder = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(folder))
    return os.path.commonpath([path, folder]) == folder


def committed_fixture(path):
    """True for a file of the repository's tests/fixtures folder (not a subfolder), with or without arguments.
    Compares the parent folder: os.path.commonpath raises for paths on two drives."""
    folder = os.path.normcase(os.path.abspath(os.path.join(ROOT, "tests", "fixtures")))
    return os.path.normcase(os.path.dirname(os.path.abspath(path))) == folder


def maps_of(max_path, extensions):
    """(path in the zip, file) of the image, .ies and proxy files of the scene's folder tree."""
    root = os.path.dirname(os.path.abspath(max_path))
    for folder, _dirs, names in os.walk(root):
        for n in sorted(names):
            if n.rsplit(".", 1)[-1].casefold() in extensions:
                full = os.path.join(folder, n)
                yield os.path.relpath(full, root).replace(os.sep, "/"), full


def make_zip(path, entries):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as zf:
        for arcname, source in entries:
            zf.write(source, arcname)
    return path


def damage(zip_path):
    """Flip one byte of the first member's stored data: the directory still lists it, unpacking fails its CRC."""
    with zipfile.ZipFile(zip_path) as zf:
        info = zf.infolist()[0]
    with open(zip_path, "r+b") as f:
        f.seek(info.header_offset + 26)
        name_len, extra_len = struct.unpack("<HH", f.read(4))
        f.seek(info.header_offset + 30 + name_len + extra_len + info.file_size // 2)
        byte = f.read(1)[0]
        f.seek(-1, os.SEEK_CUR)
        f.write(bytes([byte ^ 0xFF]))


def as_pack(max_path, scratch, images_of_max, archive, ops):
    from maxdrop import packs
    name = os.path.basename(max_path)
    stem = os.path.splitext(name)[0]
    folder = os.path.join(scratch, "one")
    entries = [(stem + "/" + name, max_path)]
    entries += [(stem + "/" + arc, full) for arc, full in maps_of(max_path, archive.ASSET_EXTENSIONS)]
    # An image no scene names: the operator's filter (packs._referenced_maps) must leave it in the zip.
    unused = os.path.join(scratch, UNUSED)
    os.makedirs(scratch, exist_ok=True)
    with open(unused, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n not used")
    entries.append((stem + "/unused/" + UNUSED, unused))
    zip_path = make_zip(os.path.join(folder, stem + ".zip"), entries)
    images = import_one(zip_path, "%s in a .zip (%d map and proxy files)" % (name, len(entries) - 2), max_name=name,
                        pack_name=os.path.basename(zip_path))
    check("%s in a .zip: no fewer images than from the .max" % name, images >= images_of_max,
          "%d from the .zip, %d from the .max" % (images, images_of_max))
    proxies = len({archive.name_key(arc.rsplit("/", 1)[-1]) for arc, _full in entries if archive.is_proxy(arc)})
    labels = [s for s in pack_panel(ops, zip_path, "") if "proxy file" in s]
    check("%s in a .zip: the Scene Pack panel counts its proxy files apart" % name,
          labels == ([packs._plural(proxies, "proxy file")] if proxies else []), str(labels))
    pack = os.path.join(folder, stem)
    check("%s in a .zip: unpacked beside the zip with its marker" % name,
          os.path.isfile(os.path.join(pack, name)) and os.path.isfile(os.path.join(pack, archive.MARKER)), pack)
    outside = [img.filepath for img in bpy.data.images
               if img.filepath and not inside(bpy.path.abspath(img.filepath), pack)]
    check("%s in a .zip: every image comes from the pack folder" % name, not outside, ", ".join(outside[:5]))
    referenced = packs._referenced_maps(max_path)
    if referenced is None:
        if argv:
            print("NOTE %s in a .zip: no readable asset list, every map unpacked: unused-map check skipped" % name)
        else:
            check("%s in a .zip: its asset list is read (every fixture has one)" % name, False)
        return
    wanted = {archive.name_key(n) for n in referenced}
    bases = [arc.rsplit("/", 1)[-1] for arc, _full in entries[1:]]
    expected = sum(1 for b in bases if archive.refused_reason(b) is None and archive.name_key(b) not in wanted)
    text = bpy.data.texts.get(TEXT_NAME)
    body = text.as_string() if text is not None else ""
    on_disk = sorted(os.listdir(pack)) if os.path.isdir(pack) else []
    check("%s in a .zip: the image the scene does not use is not unpacked" % name,
          os.path.isdir(pack) and UNUSED.casefold() not in {n.casefold() for n in on_disk}, ", ".join(on_disk))
    line = "\n  Files the scene does not use, left out: %d\n" % expected
    check("%s in a .zip: the report says %r" % (name, line.strip()), line in body + "\n",
          [s for s in body.split("\n") if "does not use" in s])


def attempt(**options):
    """(result, error message) of the operator in an emptied scene."""
    empty_scene()
    try:
        return bpy.ops.import_scene.maxdrop(**options), ""
    except RuntimeError as e:  # bpy.ops raises with the message when the operator reports an error
        return {'CANCELLED'}, str(e)


def two_scenes(max_path, scratch, ops):
    from maxdrop import packs
    name = os.path.basename(max_path)
    folder = os.path.join(scratch, "two")
    zip_path = make_zip(os.path.join(folder, "two.zip"), [("a/" + name, max_path), ("b/" + SECOND, max_path)])
    result, message = attempt(filepath=zip_path)
    check("two scenes in a .zip, none named: cancelled in EXEC mode", result == {'CANCELLED'}, str(result))
    check("two scenes in a .zip, none named: the message names both",
          ("a/" + name) in message and ("b/" + SECOND) in message, message.strip())
    check("two scenes in a .zip, none named: nothing unpacked", not os.path.exists(os.path.join(folder, "two")))
    no_free_folder(ops, zip_path, folder, "a/" + name)
    parent_problem(ops, zip_path)
    # What invoke() stores (it needs a window): the popup then previews whichever scene the Scene field names.
    remember_target(ops, zip_path, folder)
    first = os.path.join(folder, "two", os.path.splitext(name)[0])
    labels = pack_panel(ops, zip_path, "a/" + name)
    check("Scene Pack panel: names the folder of the scene chosen", labels[-2:] == ["Unpacks into", first],
          str(labels))
    second = os.path.join(folder, "two", "second")
    labels = pack_panel(ops, zip_path, SECOND)
    check("Scene Pack panel: names it again when the Scene field changes", labels[-2:] == ["Unpacks into", second],
          str(labels))
    check("Scene Pack panel: the preview wrote nothing", not os.path.exists(os.path.join(folder, "two")))
    with without_proxy_files(name):
        if not argv:  # the pack holds the two .max files, no map
            FIXTURE["issues"] += MAPLESS_ISSUES.get(name, 0)
            FIXTURE["modifiers"] += DISPLACED.get(name, (0, 0))[1]
        import_one(zip_path, "two scenes in a .zip, %s named" % SECOND, max_name=SECOND, pack_name="two.zip",
                   pack_scene=SECOND)
    check("two scenes in a .zip: the named scene is unpacked into its own folder",
          os.path.isfile(os.path.join(folder, "two", "second", SECOND)))
    check("two scenes in a .zip: the unpack drops the popup's previews", packs._norm(zip_path) not in packs._TARGETS)
    remember_target(ops, zip_path, folder)
    labels = pack_panel(ops, zip_path, SECOND)
    check("Scene Pack panel: the scene unpacked before is read from its folder",
          labels[-2:] == ["Unpacked before: imports from", second], str(labels))
    labels = pack_panel(ops, zip_path, "a/" + name)
    check("Scene Pack panel: the other scene unpacks beside it", labels[-2:] == ["Unpacks into", first], str(labels))
    make_zip(zip_path, [("a/" + name, max_path), ("b/" + SECOND, max_path), ("b/notes.txt", max_path)])
    labels = pack_panel(ops, zip_path, SECOND)
    check("Scene Pack panel: a pack replaced at the same path since invoke() keeps none of the old previews",
          labels[-1] == "Unpacks into a folder named after the archive", str(labels))
    packs._TARGETS.pop(packs._norm(zip_path), None)


def remember_target(ops, zip_path, folder):
    from maxdrop import packs
    packs._TARGETS[packs._norm(zip_path)] = (packs._key(zip_path), folder, None, {})


def no_free_folder(ops, zip_path, folder, scene):
    """Every name the pack folder could take is someone else's folder: the panel says so, as the unpack would."""
    from maxdrop import packs
    archive = packs._archive()
    taken = os.path.join(folder, "two")
    os.makedirs(taken)
    with open(os.path.join(taken, "notes.txt"), "wb"):
        pass
    remember_target(ops, zip_path, folder)
    saved, archive.folders._CANDIDATES = archive._CANDIDATES, 1
    # The preview's message is no .max path: it must never be read as one (packs._ON_DISK gates both reads).
    asked = []
    remember, preflight_of = packs._remember_preflight, packs._preflight_of
    # the first is read in packs.py (the preview) and ops.py (invoke), the second in ops.py (the File panel)
    packs._remember_preflight = ops._remember_preflight = lambda path: asked.append(path) or remember(path)
    ops._preflight_of = lambda path: asked.append(path) or preflight_of(path)
    try:
        layout = FakeLayout()
        operator = FakeOperator(zip_path, scene)
        ops.import_pack(layout, operator, [(zip_path, packs._listing(zip_path))])
        ops.import_files(FakeLayout(), operator)
        preview = packs._target_of(zip_path)[2].get(scene)
    finally:
        packs._remember_preflight = ops._remember_preflight = remember
        ops._preflight_of = preflight_of
        archive.folders._CANDIDATES = saved
        packs._TARGETS.pop(packs._norm(zip_path), None)
        shutil.rmtree(taken)
    check("Scene Pack panel: no free folder name is said, with an error icon, the folder on its own line",
          layout.labels[-3:] == ["No free folder for two.zip in", folder, "Too many folders of that name exist."]
          and layout.icons[-3:] == ['ERROR', 'NONE', 'NONE'],
          str(list(zip(layout.labels, layout.icons))))
    check("Scene Pack panel: a preview with no free folder never reaches the pre-flight read",
          preview is not None and preview[0] == "none" and asked == [zip_path], "%s, asked %s" % (preview, asked))


def parent_problem(ops, zip_path):
    """The archive's folder cannot be written and no other is chosen: the panel says so, the folder on its own
    line."""
    from maxdrop import packs
    prefs = ops.prefs
    saved, prefs.writable = prefs.writable, lambda folder: False
    try:
        parent, problem = packs._target(zip_path, bpy.context)
    finally:
        prefs.writable = saved
    beside = os.path.dirname(os.path.abspath(zip_path))
    check("a folder that cannot be written: no parent, the reason as labels",
          parent is None and problem == ("Cannot write into", beside) + prefs._CHOOSE_LINES,
          "%s %s" % (parent, problem))
    packs._TARGETS[packs._norm(zip_path)] = (packs._key(zip_path), parent, problem, {})
    try:
        layout = FakeLayout()
        ops.import_pack(layout, FakeOperator(zip_path), [(zip_path, packs._listing(zip_path))])
    finally:
        packs._TARGETS.pop(packs._norm(zip_path), None)
    check("Scene Pack panel: a folder that cannot be written is said line by line, the first with an error icon",
          layout.labels[-4:] == list(problem) and layout.icons[-4:] == ['ERROR', 'NONE', 'NONE', 'NONE'],
          str(list(zip(layout.labels, layout.icons))))


def selections(max_path, scratch):
    """directory + files, as the file browser and a drop fill them."""
    name = os.path.basename(max_path)
    folder = os.path.join(scratch, "selection")
    os.makedirs(folder)
    shutil.copy(max_path, os.path.join(folder, name))
    make_zip(os.path.join(folder, "one.zip"), [("x/" + SECOND, max_path)])
    make_zip(os.path.join(folder, "two.zip"), [("a/" + name, max_path), ("b/" + SECOND, max_path)])
    with open(os.path.join(folder, "fake.zip"), "wb") as f:
        f.write(b"not an archive, whatever its name says")

    result, message = attempt(directory=folder, files=[{"name": name}, {"name": "one.zip"}])
    made = [ob for ob in bpy.data.objects if ob.type == 'MESH' and len(ob.data.polygons) or ob.type == 'LIGHT']
    check("a .max and a one-scene .zip chosen together: both imported", result == {'FINISHED'} and len(made) >= 2,
          "%s, %d meshes or lights %s" % (result, len(made), message.strip()))
    check("a .max and a one-scene .zip chosen together: the pack is unpacked",
          os.path.isfile(os.path.join(folder, "one", SECOND)))
    text = bpy.data.texts.get(TEXT_NAME)
    body = text.as_string() if text is not None else ""
    check("a .max and a one-scene .zip chosen together: the text holds both reports, in import order",
          body.startswith("MaxDrop import report: %s\n" % name) and body.count("MaxDrop import report: ") == 2
          and ("\n\nMaxDrop import report: %s\nScene pack: one.zip\n" % SECOND) in body, body[:200])

    result, message = attempt(directory=folder, files=[{"name": "two.zip"}, {"name": "one.zip"}])
    check("a two-scene .zip chosen with another pack: cancelled, import it alone",
          result == {'CANCELLED'} and "import that pack alone" in message, message.strip())
    check("a two-scene .zip chosen with another pack: nothing of it unpacked",
          not os.path.exists(os.path.join(folder, "two")))

    make_zip(os.path.join(folder, "first.zip"), [("x/" + SECOND, max_path)])
    damage(make_zip(os.path.join(folder, "broken.zip"), [("y/" + name, max_path)]))
    result, message = attempt(directory=folder, files=[{"name": "first.zip"}, {"name": "broken.zip"}])
    check("a good pack, then a damaged one: cancelled, nothing imported, the unpacked pack named",
          result == {'CANCELLED'} and "Nothing was imported" in message and "first.zip into " in message
          and not bpy.data.objects, "%s, %d objects %s" % (result, len(bpy.data.objects), message.strip()))
    check("a good pack, then a damaged one: the good pack stays unpacked, the damaged one leaves nothing",
          os.path.isfile(os.path.join(folder, "first", SECOND)) and not os.path.exists(os.path.join(folder, "broken")))

    result, message = attempt(directory=folder, files=[{"name": "fake.zip"}])
    check("a file named .zip that is not an archive: cancelled with a message",
          result == {'CANCELLED'} and "is not a .zip, .rar or .7z archive" in message, message.strip())


def box_size():
    """The world bounding box size of the only mesh object after an import of units_*.max."""
    ob = next(ob for ob in bpy.data.objects if ob.type == 'MESH')
    world = [ob.matrix_world @ v.co for v in ob.data.vertices]
    return [max(p[k] for p in world) - min(p[k] for p in world) for k in range(3)]


def close(a, b, tolerance=1e-6):
    return all(abs(x - y) <= tolerance * max(1.0, abs(y)) for x, y in zip(a, b))


class FakeLayout:
    """Records the labels a draw function puts into a panel (no window in the background)."""

    def __init__(self):
        self.labels, self.icons = [], []

    def panel(self, idname, default_closed=False):
        return self, self

    def label(self, text="", icon='NONE'):
        self.labels.append(text)
        self.icons.append(icon)

    def prop(self, data, name):
        pass

    def row(self):
        return self


class FakeOperator:
    def __init__(self, path, pack_scene=""):
        self.files, self.directory, self.filepath, self.pack_scene = [], "", path, pack_scene


def pack_panel(ops, zip_path, scene):
    """The labels of the Scene Pack panel, as draw() shows them for the Scene field set to scene."""
    from maxdrop import packs
    layout = FakeLayout()
    ops.import_pack(layout, FakeOperator(zip_path, scene), [(zip_path, packs._listing(zip_path))])
    return layout.labels


def preflight_panel(ops, path):
    """The File panel of the popup: invoke() remembers the line of a dropped .max, draw shows it."""
    from maxdrop import packs
    packs._PREFLIGHT.clear()
    layout = FakeLayout()
    ops.import_files(layout, FakeOperator(path))
    check("File panel: nothing before invoke() read the file", layout.labels == [], str(layout.labels))
    packs._remember_preflight(path)
    ops.import_files(layout, FakeOperator(path))
    check("File panel: the file name, then its pre-flight line",
          layout.labels == ["File", os.path.basename(path), packs._preflight(path)], str(layout.labels))


def units_and_preflight(ops):
    from maxdrop import packs
    fixtures_dir = os.path.join(ROOT, "tests", "fixtures")
    box = (10.0, 20.0, 30.0)
    sizes = {}
    for name, meters in (("units_mm", 0.001), ("units_cm", 0.01), ("units_in", 0.0254)):
        path = os.path.join(fixtures_dir, name + ".max")
        import_one(path, "%s, Units Auto" % name)
        got = box_size()
        check("%s, Units Auto: the box measures 10 x 20 x 30 of its unit" % name,
              close(got, [v * meters for v in box]), str(got))
        import_one(path, "%s, Units Millimeters" % name, units='MILLIMETERS')
        sizes[name] = box_size()
    check("units_mm, units_cm, units_in with Units Millimeters: the same box size in meters",
          close(sizes["units_cm"], sizes["units_mm"]) and close(sizes["units_in"], sizes["units_mm"])
          and close(sizes["units_mm"], [v * 0.001 for v in box]), str(sizes))
    import_one(os.path.join(fixtures_dir, "units_cm.max"), "units_cm, Units Auto, Scale 2", scale_objects=2.0)
    got = box_size()
    check("units_cm, Scale 2: twice the size", close(got, [v * 0.02 for v in box]), str(got))
    import_one(os.path.join(fixtures_dir, "units_mm.max"), "units_mm, Up Y, Forward -Z", axis_up='Y',
               axis_forward='-Z')
    got = box_size()
    check("units_mm, Up Y: the top-level object is turned, Y up becomes Z up",
          close(got, [0.01, 0.03, 0.02]), str(got))
    meters, note = packs._meters('AUTO', None, 0.5)
    check("a file without a unit: Scale is the meters per unit, with a note", meters == 0.5 and "0.5" in note, note)
    check("Units Feet ignores the file's unit", packs._meters('FEET', None, 1.0) == (0.3048, ""))
    line = packs._preflight(os.path.join(fixtures_dir, "hierarchy.max"))
    check("pre-flight line: 3ds Max version, object count, unit",
          line.startswith("3ds Max 2020, ") and ", 5 objects, millimeters" in line, line)
    line = packs._preflight(os.path.join(fixtures_dir, "units_in.max"))
    check("pre-flight line of units_in: 1 object, inches", line.endswith(", 1 object, inches"), line)
    preflight_panel(ops, os.path.join(fixtures_dir, "hierarchy.max"))
    with open(os.path.join(tempfile.gettempdir(), "maxdrop-not-a-max.max"), "wb") as f:
        f.write(b"not a 3ds Max file")
        bad = f.name
    try:
        line = packs._preflight(bad)
    finally:
        os.remove(bad)
    check("pre-flight line of a file that is not a .max: says so", line.startswith("Not readable as a .max file"),
          line)


def filters_and_failures(scratch):
    fixtures_dir = os.path.join(ROOT, "tests", "fixtures")
    path = os.path.join(fixtures_dir, "multi_uv.max")
    attempt(filepath=path, object_filter={'MATERIAL'})
    meshes = [ob.data for ob in bpy.data.objects if ob.type == 'MESH']
    check("Object Filter without UV Maps: meshes without UV layers, with materials",
          meshes and not any(m.uv_layers for m in meshes) and all(m.materials for m in meshes))
    attempt(filepath=path, object_filter={'UV'})
    meshes = [ob.data for ob in bpy.data.objects if ob.type == 'MESH']
    check("Object Filter without Material: meshes with UV layers, without material slots",
          meshes and all(m.uv_layers for m in meshes) and not any(m.materials for m in meshes))
    folder = os.path.join(scratch, "failures")
    os.makedirs(folder)
    shutil.copy(path, os.path.join(folder, "good.max"))
    with open(os.path.join(folder, "junk.max"), "wb") as f:
        f.write(b"not a 3ds Max file" * 200)
    result, message = attempt(directory=folder, files=[{"name": "good.max"}, {"name": "junk.max"}])
    check("a good .max and a file that is not one: the good one imported", result == {'FINISHED'}
          and "good" in bpy.data.collections and any(ob.type == 'MESH' for ob in bpy.data.objects),
          "%s %s" % (result, message.strip()))
    check("a good .max and a file that is not one: no collection of the bad one", "junk" not in bpy.data.collections)
    text = bpy.data.texts.get(TEXT_NAME)
    body = text.as_string() if text is not None else ""
    check("a good .max and a file that is not one: the text holds the report, then the file not imported",
          body.startswith("MaxDrop import report: good.max\n") and "\n\nNot imported: junk.max: " in body,
          body[-200:])
    result, message = attempt(directory=folder, files=[{"name": "junk.max"}])
    check("only a file that is not a .max: cancelled, named in the message",
          result == {'CANCELLED'} and "Nothing imported" in message and "junk.max" in message, message.strip())


def run():
    files = fixtures()
    if not files:
        return False
    sys.path.insert(0, ROOT)
    import maxdrop
    maxdrop.register()
    ops = sys.modules[maxdrop.__name__ + ".ops"]
    import_scene = record_reports(ops.IMPORT_SCENE_OT_maxdrop)
    scratch = tempfile.mkdtemp(prefix="maxdrop-smoke-")
    try:
        from maxdrop.intake import archive
        for n, path in enumerate(files):
            check("%s exists" % path, os.path.isfile(path))
            if not os.path.isfile(path):
                continue
            # set for every file, an archive too: nothing of the file before may carry over
            FIXTURE["modifiers"] = 0 if argv else oracle_modifiers(path) - DISPLACED.get(
                os.path.basename(path), (0, 0))[0]
            FIXTURE["issues"] = 0 if argv else FIXTURE_ISSUES.get(os.path.basename(path), 0)
            FIXTURE["placeholders"] = 0 if argv else FIXTURE_PLACEHOLDERS.get(os.path.basename(path), 0)
            FIXTURE["unfound"] = 0 if argv else UNFOUND.get(os.path.basename(path), 0)
            FIXTURE["not_placed"] = 0 if argv else NOT_PLACED.get(os.path.basename(path), 0)
            FIXTURE["lights_only"] = committed_fixture(path) and os.path.basename(path) in LIGHTS_ONLY
            if path.lower().endswith(ARCHIVES):
                import_one(path, pack_name=os.path.basename(path))
                continue
            images = import_one(path)
            work = os.path.join(scratch, str(n))
            as_pack(path, work, images, archive, ops)
            two_scenes(path, work, ops)
            selections(path, work)
        FIXTURE["modifiers"] = FIXTURE["issues"] = FIXTURE["placeholders"] = FIXTURE["unfound"] = 0
        FIXTURE["not_placed"] = 0
        FIXTURE["lights_only"] = False
        if not argv:
            units_and_preflight(ops)
            filters_and_failures(scratch)
    finally:
        ops.IMPORT_SCENE_OT_maxdrop._import_scene = import_scene
        maxdrop.unregister()
        shutil.rmtree(scratch, ignore_errors=True)
    return True


try:
    ran = run()
except Exception:
    traceback.print_exc()
    failures.append("exception")
    ran = True

print("IMPORT FAILED: %s" % ", ".join(failures) if failures else "IMPORT PASSED" if ran
      else "IMPORT SKIPPED: no .max file given and none in tests/fixtures")
sys.stdout.flush()
if failures:
    sys.exit(1)
