# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests of maxdrop/convert/scene/, the scene description: no Blender. The smoothing-group rule, the loop reversal
of a mirrored object offset, and every committed fixture against its 3ds Max oracle (order, parents, world
matrices, world bounding boxes, counts, shared meshes, units) and its authoring script (UV channels, smoothing
groups), the shapes' curves against the oracle's knots and segment midpoints.

    python -I -m unittest discover tests
"""
import ast
import collections
import json
import math
import os
import sys
import types
import unittest

_TESTS = "maxdrop_unit_tests"  # tests/unit as a package: its files share their support modules, alone or under discover
if _TESTS not in sys.modules:
    _tests = types.ModuleType(_TESTS)
    _tests.__path__ = [os.path.dirname(os.path.abspath(__file__))]
    sys.modules[_TESTS] = _tests
from maxdrop_unit_tests.convert_scene_support import (  # noqa: E402 (after the loader)
    _name, _oracle, _shading, _world_points, BBOX_TOLERANCE, conv, FIXTURES, MATRIX_TOLERANCE, numpy,
    ROOT,
)
from maxdrop_unit_tests.stackeval_support import NOISE_REACH  # noqa: E402


# From the fixture scripts (tools/fixtures/*.ms: mapcoords:true gives channel 1); the oracle has no map channels or
# smoothing groups.
UV_LAYERS = {
    "arc_pie_reverse": ["UVMap"],  # every Extrude with Generate Mapping Coords; the two plain arcs are curves
    "box_poly_standard": ["UVMap"],
    "corona_layered": ["UVMap"],
    "corona_classes": ["UVMap"],
    "corona_mix_blends": ["UVMap"],
    "corona_mix_ops": ["UVMap"],
    "corona_more": ["UVMap"],
    "corona_legacy": ["UVMap"],
    "corona_light": ["UVMap"],
    "corona_maps": ["UVMap"],
    "corona_physical": ["UVMap"],
    "editable_mesh": ["UVMap"],
    # per mesh (named after its first node): Extrude makes channel 1 only with Generate Mapping Coords.
    "falloff_curve": ["UVMap"],
    "extrude": {"FixtureExtRect": ["UVMap"], "FixtureExtAdaptive": ["UVMap"], "FixtureExtDownStart": ["UVMap"],
                "FixtureExtDownEndReal": ["UVMap"]},
    "gamma_swatches": ["UVMap"],
    "gradients": ["UVMap"],
    "gradients_gamma": ["UVMap"],
    "hierarchy": [],
    "instances": ["UVMap"],
    "layers_flags": [],
    "layers_more": [],
    "layers_nested": [],
    "layers_render": [],
    "lookat": [],  # boxes without Generate Mapping Coords
    "modifier_pivot": ["UVMap"],  # FixtureBent's UVW Map writes channel 1 (applied, the Bend above it is not)
    "multi_uv": ["UVMap", "UVChannel_2", "UVChannel_3"],
    "pblock_animated": ["UVMap"],
    "primitives": collections.defaultdict(lambda: ["UVMap"], {"FixtureBoxNoMap": []}),  # Generate Mapping Coords
    "shapes": ["UVMap"],  # FixtureBox; the shapes are curves
    "shapes_more": ["UVMap"],  # FixtureBox; the shapes are curves
    "stack_basic": ["UVMap"],  # FixtureTurbo's UVW Map writes channel 1; no other modifier is applied
    "stack_convert": ["UVMap"],  # its modifiers become Blender modifiers: the base meshes are built
    "stack_shell": ["UVMap"],  # its Shells become Solidify: the base meshes (open boxes) are built
    "stack_wsm": ["UVMap"],  # FixtureWSM's UVW Map writes channel 1; the Map Scaler bindings are not applied
    "standard_physical": ["UVMap"],
    "standard_shaders": ["UVMap"],
    "standard_maps": ["UVMap"],
    "saved_as_2017": ["UVMap"],
    "saved_as_2018": ["UVMap"],
    "saved_as_2019": ["UVMap"],
    "texmap_rules": ["UVMap"],
    "texmap_wrappers": ["UVMap"],
    "units_cm": ["UVMap"],
    "units_in": ["UVMap"],
    "units_mm": ["UVMap"],
    "vray_basic": ["UVMap"],
    "vray_maps": ["UVMap"],
    "vray_texmaps": ["UVMap"],
    "vray_more": ["UVMap"],
    "vray_lights": [],  # lights and a target: no mesh
    "vray_dome": [],  # lights and a box without Generate Mapping Coords
    "vray_mesh_light": ["UVMap"],  # Planes, also as the emitters' meshes
    "lights_standard": [],
    "lights_photometric": [],
    "cameras": [],  # its box, without Generate Mapping Coords; the cameras are no mesh
    "controllers": [],  # boxes without Generate Mapping Coords
    "controllers_tangents": [],  # boxes without Generate Mapping Coords
    "controllers_ranges": [],  # boxes without Generate Mapping Coords
    "vray_wrappers": ["UVMap"],
    # per mesh: every box, the cylinder and the sphere have channel 1; two UVW Maps write channels 2 and 3
    "uvwmap": collections.defaultdict(lambda: ["UVMap"], {"FixtureUVWGizmo": ["UVMap", "UVChannel_2"],
                                                          "FixtureUVWTwo": ["UVMap", "UVChannel_3"]}),
    "uvwmap_oblique": ["UVMap"],
    "uvwmap_pole": ["UVMap"],
    "exposure": [],  # its box, without Generate Mapping Coords; the cameras are no mesh
    "layered": ["UVMap"],
    # per mesh: FixtureNoiseTurbulenceBox has a UVW Map on channel 2 collapsed into it
    "procedurals": collections.defaultdict(lambda: ["UVMap"], {"FixtureNoiseTurbulenceBox": ["UVMap", "UVChannel_2"]}),
    "stack_deform": ["UVMap"],  # its Smooths and FFDs are applied
    "stack_edits": collections.defaultdict(lambda: ["UVMap"], {"FixtureESplExtrude": []}),  # its Edit Meshes are
    # applied (FixtureEMeshUVW's UVW Map above too), its Edit Polys but the extrude; its Extrude makes no mapping
    "stack_contexts": ["UVMap"],  # its shared Edit Meshes and Edit Polys are applied (the UVW Maps above too)
    # per mesh: the boxes and the cylinder have channel 1; the folded grids and the extrusions none
    "stack_bases": collections.defaultdict(lambda: ["UVMap"], {"FixtureBaseSmoothMesh": [],
                                                               "FixtureBaseSmoothMeshIndirect": [],
                                                               "FixtureBaseEMeshExtrudeVerts": [],
                                                               "FixtureBaseEMeshExtrudeDelete": [],
                                                               "FixtureBaseEMeshExtrudeMatID": []}),
    "stack_select": ["UVMap"],  # boxes; its FFDs, Smooths, Edit Meshes and Edit Polys are applied
    "stack_emesh": ["UVMap"],  # boxes; its Edit Meshes are applied, channel 1 with the made faces' map faces
    "stack_ffd": ["UVMap"],  # boxes; its FFD 3x3x3s, 4x4x4s and FFD(box)s applied (the UVW Maps above too)
    "stack_ffd_b": ["UVMap"],  # boxes and a plane; its FFD 2x2x2s, FFD(box) and FFD(cyl) applied
    "stack_ffd_c": ["UVMap"],  # boxes; its FFD(box)s and FFD(cyl)s applied (the UVW Maps above too)
    "stack_xform": ["UVMap"],  # boxes; its XForms are applied (the UVW Map above too)
    "stack_epoly": ["UVMap"],  # boxes; its Edit Polys are applied: the mapping stays (dropped with deleted faces)
    "stack_rest": ["UVMap"],  # boxes; its Skins and Morphers passed, Attribute Holders applied, the UVW Maps above too
    "stack_noise": ["UVMap"],  # boxes; its Noises are applied (approximated), FixtureNoiseUVW's UVW Map above too
    "stack_smoothed": ["UVMap"],  # grids, a box and a cylinder below TurboSmooths and MeshSmooths, their polygons joined
    "stack_smoothed_caps": ["UVMap"],  # primitives and extrusions below TurboSmooths, their caps joined
    "stack_soft": ["UVMap"],  # boxes; the FFDs above a hard selection applied, above a soft one not
    "stack_rest_b": ["UVMap"],  # boxes; its Skins and Morphers passed, the UVW Maps above too
    "environment": ["UVMap"],  # a box; V-Ray current, the environment map and V-Ray's overrides set
    "environment_sky": ["UVMap"],  # a box; a VRaySky with a sun node, a VRaySun and three Skylights
    "environment_owner": ["UVMap"],  # a box; V-Ray current with its image filter, a Skylight with a map
    "corona_lights": ["UVMap"],  # a box; CoronaLights, a CoronaSun and a CoronaSky, Corona current
    # a floor and a box each, one environment source: a background color, one with V-Ray current, an environment map, a
    # dome light beside a background color, a VRaySky in use with its VRaySun
    "environment_color": ["UVMap"], "environment_vray_color": ["UVMap"], "environment_vray_map": ["UVMap"],
    "environment_dome": ["UVMap"], "daylight_vray": ["UVMap"],
    "corona_environment": ["UVMap"],  # a floor and a box; a CoronaSky in use with its CoronaSun, Corona current
    "exposure_control": ["UVMap"],  # a box; a Physical Camera Exposure Control, V-Ray current
    # the source of the .vrmesh with mapping channels 1 to 3, two boxes under displacement modifiers
    "proxies": {"FixtureProxySource": ["UVMap", "UVChannel_2", "UVChannel_3"], "FixtureDispVRay": ["UVMap"],
                "FixtureDispCorona": ["UVMap"]},
    # boxes and planes under VRayDisplacementMods or with a map in the material's displacement slot, V-Ray current
    "displacement_vray": collections.defaultdict(lambda: ["UVMap", "UVChannel_2"], {"FixtureDVMtlPlane": ["UVMap"]}),
    "displacement_vray_dense": ["UVMap"],
    "modifier_switches": ["UVMap"],  # boxes; its Edit Polys applied but where a switch is off
    "proxy_voxels": ["UVMap", "UVChannel_2", "UVChannel_3"],  # its one mesh, a box; its VRayProxies are placeholders
    "corona_proxy": ["UVMap", "UVChannel_3"],  # its one mesh, a box; its Corona proxies are placeholders
    # boxes and planes under CoronaDisplacementMods or with a map in the material's displacement slot, Corona current
    "displacement_corona": ["UVMap"], "displacement_corona_dense": ["UVMap"],
    "exposure_vray": ["UVMap"],  # a box; V-Ray's exposure control, V-Ray current
}
SHARP_EDGES_POLY_BOX = 12  # one smoothing group per side: every edge of the box
SHARP_EDGES_EDITABLE_MESH = 8  # group 1 on top and bottom, 2 on the sides: the rims of top and bottom
SHARP_EDGES_TALL_BOX = 24  # modifier_pivot's four height segments: 4 x 4 vertical side edges and both rims
# stack_shell's boxes without their top: the 4 vertical and the 4 bottom edges, and the 4 open edges a hardened Shell
# rim makes sharp
SHARP_EDGES_OPEN_BOX = 12
# stack_shell's other meshes: the plane's open edges; a TurboSmooth below the Shell clears the box's groups but its open
# edges stay sharp; above the Shell it smooths the rim too (no sharp edge)
SHARP_EDGES_SHELL = {"FixtureShellPlane": 4, "FixtureShellTurbo": 4, "FixtureShellSmoothed": 0,
                     # the half and quarter boxes below a Symmetry (2 x 2 segments): the edges between their sides
                     # and the top's open edges, not those of the cut, which the Mirror welds shut
                     "FixtureShellSymHalf": 6 + 4, "FixtureShellSymClosed": 10, "FixtureShellSymQuarter": 3 + 2,
                     # Shells below a Symmetry whose plane holds their cut: the Mirror moved below them welds it; a
                     # TurboSmooth (Smooth Result) above smooths everything; weld off: the cut's open edges sharp too
                     "FixtureShellUnderSym": 6 + 4, "FixtureShellUnderSymTurbo": 0, "FixtureShellBetweenSym": 3 + 2,
                     "FixtureShellUnderSymNoWeld": 6 + 8}
# extrude: the vertical edges at corner knots (one per level) and both rims of every capped outline
SHARP_EDGES_EXTRUDE = {"FixtureExtRect": 4 * 2 + 8, "FixtureExtL": 6 + 12, "FixtureExtHole": 4 + 8 + 56,
                       "FixtureExtIsland": 12 + 24, "FixtureExtOpen": 0, "FixtureExtMirror": 8 + 64,
                       "FixtureExtAdaptive": 256, "FixtureExtShapeIDs": 11 + 30, "FixtureExtShapeIDsRect": 4 + 8,
                       "FixtureUVWExtrude": 4 + 8,
                       # grid caps: as above (the circle smooth, one rim: Cap End off)
                       "FixtureExtGrid": 10 + 8 + 18, "FixtureExtGridCircle": 16,
                       # downwards, one cap each: 3 and 2 levels of corner columns, one rim
                       "FixtureExtDownStart": 4 * 3 + 4, "FixtureExtDownEndReal": 4 * 2 + 4,
                       # arc_pie_reverse: both rims of a pie's 23 columns and the side broken at from, the
                       # center and to in 2 segments (maxdrop-em3.111); the open arc none; the clockwise Line and
                       # the holed cap as above
                       "FixturePieRevExt": 46 + 6, "FixturePieRevWrapExt": 46 + 6, "FixturePieExt": 46 + 6,
                       "FixtureArcRevExt": 0, "FixtureClockwiseExt": 4 * 2 + 8, "FixtureHoleExt": 4 * 2 + 8 + 56,
                       # stack_shell: an open Line's two corner columns, the hardened rim but its ends on the plane
                       "FixtureShellUnderSymExtrude": 2 + 6,
                       # stack_edits: a Rectangle under an Edit Spline, extruded: its corner columns and both rims
                       "FixtureESplExtrude": 4 + 8,
                       # stack_bases: the Rectangle of one segment under an Edit Mesh: its moves refused (its caps'
                       # triangles); a side face deleted (a corner column and a rim edge open, as in 3ds Max) or
                       # given an ID
                       "FixtureBaseEMeshExtrudeVerts": 4 + 8,
                       "FixtureBaseEMeshExtrudeDelete": 3 + 7,
                       "FixtureBaseEMeshExtrudeMatID": 4 + 8,
                       # stack_smoothed_caps: below a TurboSmooth (Smooth Result): none
                       "FixtureCapExtMorph": 0, "FixtureCapExtHole": 0, "FixtureCapExtGrid": 0,
                       "FixtureCapExtGridHole": 0, "FixtureCapExtCircle": 0, "FixtureCapExtDown": 0,
                       "FixtureCapExtGridDown": 0, "FixtureCapExtIslands": 0, "FixtureCapExtGridIslands": 0}
# uvwmap: boxes of 3 x 2 x 2 segments, a group per side: 28 edges; the cylinder's two rims; the sphere is smooth
SHARP_EDGES_UVWMAP = {"FixtureUVWCyl": 32, "FixtureUVWSphere": 0, "FixtureUVWSharedB": SHARP_EDGES_POLY_BOX,
                      # uvwmap_oblique: smooth spheres, the rims of a 10-sided cylinder
                      "FixtureUVWObliqueBox": 0, "FixtureUVWObliqueMirror": 0, "FixtureUVWObliqueCap": 20,
                      "FixtureUVWObliqueBoxX": 0, "FixtureUVWObliquePlanarX": 0,
                      # uvwmap_pole: the rims of 10-sided cylinders, smooth spheres
                      "FixtureUVWPoleCylinder": 20, "FixtureUVWPoleNear": 20, "FixtureUVWPoleOff": 20,
                      "FixtureUVWPoleDiagonal": 20, "FixtureUVWPoleSphere": 0, "FixtureUVWPoleSphereCyl": 0,
                      "FixtureUVWPoleSphereNear": 0, "FixtureUVWPoleSphereOff": 0,
                      "FixtureUVWPoleCone": 10,  # its base rim
                      "FixtureUVWPoleSphereTall": 0, "FixtureUVWPoleTile": 20, "FixtureUVWPoleSphereTile": 0,
                      "FixtureUVWPoleCenter": 20}
# primitives: a group per side of a box (FixtureBox's edges in segments: 4 x 3 + 4 x 2 + 4 x 4), the rims of
# cylinders, cones and tubes, the pyramid's four ridges of 2 segments and its base outline of 10, the torus's
# alternating groups (every edge between two sides; on the odd one every edge between two segments), every edge of
# the unsmoothed GeoSphere; spheres, smooth GeoSpheres and planes have none. Slice and the hemispheres: the base's
# rim, the rims of the cut planes (their profile and the edges to the fans) and the axis between the two, and the
# torus's rows of a smoothing group each by segment
SHARP_EDGES_PRIMITIVES = {"FixtureBox": 36, "FixtureBoxDown": 12, "FixtureBoxNoMap": 12, "FixtureBoxSmooth": 0,
                          "FixturePlane": 0, "FixturePyramid": 4 * 2 + 10, "FixtureSphere": 0, "FixtureGeoSphere": 0,
                          "FixtureGeoOcta": 48, "FixtureCylinder": 20, "FixtureCone": 18, "FixtureTube": 32,
                          "FixtureTorus": 96, "FixtureBoxInside": 16, "FixturePlaneDown": 0,
                          "FixtureCylinderDown": 14, "FixtureConeTip": 14, "FixtureTubeSwap": 28,
                          "FixtureTorusOdd": 35, "FixturePlaneReal": 0, "FixturePyramidDown": 4 * 2 + 6,
                          "FixtureSphereOdd": 0, "FixtureGeoReal": 0, "FixtureCylinderReal": 14,
                          "FixtureTubeDown": 28, "FixtureSphereHemi": 12, "FixtureSphereSquash": 13,
                          "FixtureSphereSlice": 12,
                          "FixtureSphereSliceHemi": 29, "FixtureGeoHemi": 30, "FixtureGeoHemiTetra": 6,
                          "FixtureCylinderSlice": 30, "FixtureCylinderSliceDown": 19, "FixtureConeSlice": 26,
                          "FixtureTubeSlice": 36, "FixtureTorusSlice": 60}
FLAT_MESHES = {"FixtureGeoOcta"}
# meshes with some faces in no smoothing group (flat), as many as 3ds Max's: stack_emesh's extruded sides and a
# chamfer face (group 0)
PARTLY_FLAT = {"FixtureEMExtrude": 8, "FixtureEMChamfer": 1}
PARTLY_FLAT.update({"FixtureEPClearSmooth": 2})  # stack_epoly: its two polygons whose group was cleared
# the oracle's base_class_id of the primitives MaxDrop builds (convert/primitives/)
PRIMITIVE_CLASSES = {("0x00000010", "0x00000000"), ("0x00000011", "0x00000000"), ("0x00000012", "0x00000000"),
                     ("0x00000020", "0x00000000"), ("0xa86c23dd", "0x00000000"), ("0x00007b21", "0x00000000"),
                     ("0x00000000", "0x00007f9e"), ("0x081f1dfc", "0x77566f65"), ("0x76bf318a", "0x4bf37b10")}
# placeholders the fixtures hold: lookat's Point helper
PLACEHOLDERS = {"lookat": {"Point": 1},
                "stack_rest": {"Bone": 2},  # stack_rest: the bones of its Skins
                "stack_rest_b": {"Bone": 5},  # stack_rest_b: the bones of its Skins
                "proxies": {"VRayProxy": 2, "CProxy": 1},  # their meshes are in files beside the scene
                "proxy_voxels": {"VRayProxy": 10},
                "corona_proxy": {"CProxy": 6}}
NO_DECAY = "light: no decay: Blender's light falls off with the square of the distance; as bright as in 3ds Max at 1 m"
# the issues the fixtures are made to raise
ISSUES = {"uvwmap": ["uvw map: a UVW Map above Bend is not evaluated",
                     "uvw map: shrink-wrap mapping is not evaluated: the stored channel stays"],
          "stack_convert": ["modifiers: TurboSmooth above Bend is not converted"],
          # FixtureNoReceiveShadow (FixtureNoCastShadow is an object flag, no issue)
          "layers_flags": ["shadows: Receive Shadows is off: Blender has no such switch per object, it receives "
                           "shadows"],
          # FixtureByLayerNoReceive, By Layer on a layer with Receive Shadows off
          "layers_render": ["shadows: Receive Shadows is off: Blender has no such switch per object, it receives "
                            "shadows"],
          # the plane's rim corners (auto smooth), the open box's override group (auto smooth off)
          "stack_shell": ["modifiers: Shell: auto smooth: 4 corners of the rim sharper than 45 degrees shade smooth "
                          "(3ds Max splits the rim there)",
                          "modifiers: Shell: smoothing group override (group 4) not converted: 3ds Max merges the rim "
                          "into the faces along it of that group",
                          # FixtureShellUnderSymNoWeld: a Symmetry with its weld off above the Shell
                          "modifiers: Symmetry: the rim of the Shell below it along the mirror plane differs from 3ds "
                          "Max's: the Mirror is moved below the Solidify only for a rim lying on the plane, with slice "
                          "and weld on"],
          "lookat": [NO_DECAY],  # its target spot (its Perspective viewport is a note of the report, no issue)
          "cameras": ["camera: its tilt correction (0, 5) is not imported: Blender has no keystone correction"],
          "lights_standard": [
              "light: ambient only is not imported: it lights as any light",
              "light: inverse decay: Blender's light falls off with the square of the distance; as bright as in 3ds "
              "Max at 0.5 m",
              "light: its beam (0.8 m across) is not imported: the sun lights the whole scene",
              "light: its beam (1.4 m across) is not imported: the sun lights the whole scene",
              "light: its rectangular cone is drawn round",
              "light: multiplier -1 is negative: 0 W"] + [NO_DECAY] * 6 + [
              "light: overshoot is not imported: the spot lights its cone only"],
          "lights_photometric": [
              "light: its IES file fixture_web.ies is approximated by a spot of 170 degrees",
              "light: its IES file fixture_web.ies is approximated by a spot of 170 degrees",
              "light: its cylinder shape is a sphere of its radius",
              "light: its cylinder shape is a sphere of its radius",
              "light: its disc shape is a sphere of its radius",
              "light: its line shape is a rectangle 0.01 m wide",
              "light: its line shape is not imported: a point",
              "light: its photometric web fixture_web.ies is approximated by a spot of 170 degrees",
              "light: its power is taken as its flux: V-Ray scales the IES file's candelas by the power over "
              "the file's rated lumens, which are not read (the file is not found: beside the scene, in its maps "
              "or textures folder or a texture search folder it would be)",
              "light: its rectangle light shape is a sphere 0.4 m across",
              "light: its rectangle shape is not imported: a point"],
          "vray_lights": ["light: diffuse contribution 0.5: Blender's diffuse factor, which only EEVEE uses",
                          "light: double-sided: Blender's area light shines on one side, with half the power",
                          "light: not built: a mesh light without a mesh (none picked, or its node deleted): not "
                          "imported"],
          "vray_dome": ["light: a second dome light: not imported (Blender has one World, FixtureDome's)"],
          "vray_mesh_light": ["light: not built: a mesh light without a mesh (none picked, or its node deleted): not "
                              "imported"],  # FixtureEmitterOwn's Shell: a Solidify on its emitter
          # FixtureExpTint's vignetting and white balance (preset 5); the exposures and the depth of field are
          # imported
          "exposure": ["camera: its vignetting (amount 0.5) is not imported",
                       "camera: its white balance (1, 0.890094, 0.755618) is not imported"],
          # stack_deform: its Smooths and FFDs are applied, prevent indirect smoothing approximated
          # (FixtureSmoothIndirectUVW and FixtureSmoothIndirectTurbo)
          "stack_deform": ["modifiers: Smooth: prevent indirect smoothing is approximated"] * 2,
          # stack_edits: its Edit Splines, Edit Meshes and Edit Polys are applied but FixtureEPolyExtrude's (an
          # extrude)
          "stack_edits": ["modifiers: Edit Poly not applied: Extrude Face is not evaluated"],
          # stack_contexts: every Edit Spline, Edit Mesh and Edit Poly is applied under its turned and moved context,
          # and so are the UVW Maps above the meshes; the Edit Spline pair's stays a curve
          "stack_contexts": ["uvw map: a UVW Map above a shape is not evaluated: the shape is a curve"] * 2,
          # stack_bases: its Smooths are applied but FixtureBaseSmoothMeshIndirect's (prevent indirect smoothing on a
          # triangle mesh is open), its Edit Meshes on an Editable Poly and its Edit Polys on an Editable Mesh or an
          # Editable Poly with a dead vertex too, and the Edit Meshes on an extrusion's side faces; those on a Box (3ds
          # Max's order is not MaxDrop's) or that move an extrusion's vertices (its caps' triangles) are refused
          "stack_bases": ["modifiers: Edit Mesh not applied: its moves on the extrusion below are not evaluated: 3ds "
                          "Max's triangles of its caps are not known"]
          + ["modifiers: Edit Mesh not applied: the mesh below is a primitive: 3ds Max's order of its vertices and "
             "faces is not known"] * 3
          + ["modifiers: Edit Poly not applied: the mesh below is a primitive: 3ds Max's order of its vertices is not "
             "known",
             "modifiers: Smooth not applied: prevent indirect smoothing on a triangle mesh is not evaluated"],
          # stack_select: its FFDs, Smooths, UVW Maps, Edit Meshes and Edit Polys are applied, on the selection a Sub
          # node passes up as 3ds Max (docs/FORMAT.md "A sub-object selection below"), on everything on an Obj node
          "stack_select": [],
          # stack_emesh: every Edit Mesh is applied, as 3ds Max (its sidecar)
          "stack_emesh": [],
          # stack_ffd: its FFD 3x3x3s, 4x4x4s and FFD(box)s are applied (the UVW Maps and the TurboSmooth above too)
          "stack_ffd": [],
          # stack_ffd_b: its FFD 2x2x2s (all vertices, the plane's flat box, the box not stored), FFD(box) (all
          # vertices with a falloff) and FFD(cyl) are applied; FixtureFFDNoBox's UVW Map has no gizmo
          "stack_ffd_b": ["uvw map: no gizmo (reference slot 0): the stored channel stays"],
          # stack_ffd_c: its FFD(box)s (corner cells, all vertices without a falloff) and FFD(cyl)s (all vertices with
          # a falloff, a box wider than the cylinder) are applied, the UVW Maps above too
          "stack_ffd_c": [],
          # stack_xform: every XForm is applied, as 3ds Max (its sidecar), the UVW Map and the TurboSmooth above too
          "stack_xform": [],
          # stack_epoly: every Edit Poly is applied, as 3ds Max (its sidecar)
          "stack_epoly": [],
          # stack_rest: its Skins and Morphers passed, not applied (a line each; the twins' pose and channel told from
          # the file), its Attribute Holders applied; the UVW Map above the Physique (a guard) is not evaluated
          "stack_rest": ["modifiers: Morpher is not applied: channel 1 is at 50 %, the mesh is its base shape",
                         "modifiers: Morpher is not applied: the mesh is its base shape",
                         "modifiers: Skin is not applied: its bones moved since the binding, the mesh is in its bind "
                         "shape",
                         "modifiers: Skin is not applied: the mesh is in its bind shape",
                         "uvw map: a UVW Map above Physique is not evaluated"],
          # stack_noise: every Noise applied, approximated (a line each), FixtureNoiseUVW's UVW Map above it too
          "stack_noise": ["modifiers: Noise: approximated: Blender-side noise, not 3ds Max's pattern"] * 8,
          # stack_soft: an FFD above a soft selection is refused (its weights are not measured), above a hard one
          # applied
          "stack_soft": ["modifiers: FFD 2x2x2 not applied: a sub-object selection below: a soft selection (not "
                         "measured)"] * 4,
          # stack_smoothed: a polygon around a hole, a Symmetry that slices through hidden edges, a Shell's
          # rim, a Shell on bent quads below a smoother
          "stack_smoothed": [
              "modifiers: 1 polygons below a smoother meet a vertex twice (around a hole, or with hidden edges all "
              "around): Blender holds no such face, the faces they are made of are smoothed instead",
              "modifiers: Shell below a smoother on faces bent along 8 hidden edges: 3ds Max moves it along the "
              "triangles' normals, MaxDrop along the joined faces'",
              "modifiers: Shell: auto smooth: 4 corners of the rim sharper than 45 degrees shade smooth (3ds Max "
              "splits the rim there)",
              "modifiers: Symmetry slices through 3 hidden edges below a smoother: 3ds Max keeps a point at each cut, "
              "the smoothed shape differs there"],
          # stack_basic: the shared Noise's context per node is moved, not the identity (not measured)
          "stack_basic": ["modifiers: Noise not applied: its modifier context is not the identity (not measured)"]
          * 2,
          # stack_smoothed_caps: the two holed caps of each holed extrusion (morph and grid) join around the hole
          "stack_smoothed_caps": [
              "modifiers: 2 polygons below a smoother meet a vertex twice (around a hole, or with hidden edges all "
              "around): Blender holds no such face, the faces they are made of are smoothed instead",
              "modifiers: 2 polygons below a smoother meet a vertex twice (around a hole, or with hidden edges all "
              "around): Blender holds no such face, the faces they are made of are smoothed instead"],
          # stack_rest_b: its Skins and Morphers passed, not applied (a line each; the pose under an object offset
          # and the channels within their limits, switched on, told from the file)
          "stack_rest_b": ["modifiers: Morpher is not applied: channel 1 is at 150 %, channel 2 is at 30 %, channel "
                           "3 is at -10 %, the mesh is its base shape",
                           "modifiers: Morpher is not applied: channel 1 is at 60 %, channel 2 is at -20 %, channel "
                           "4 is at 50 %, the mesh is its base shape",
                           "modifiers: Morpher is not applied: the mesh is its base shape"]
          + ["modifiers: Skin is not applied: its bones moved since the binding, the mesh is in its bind shape"] * 2
          + ["modifiers: Skin is not applied: the mesh is in its bind shape"] * 3,
          "environment_sky": ["light: a second Skylight: not imported (the first that is on, FixtureSkyLight, is the "
                              "one used)"],  # its VRaySky: Use Map off
          "environment": ["light: V-Ray's secondary matte override is not imported: it showed no effect in V-Ray 5.2",
                          "light: the ambient color is not black: not imported (V-Ray does not use it, the Scanline "
                          "Renderer adds it to every surface)",
                          "light: the global light level is 1.3, not 1: not imported, the lights keep their own "
                          "strength",
                          "light: the global light tint is not white: not imported, the lights keep their own colors"],
          # corona_lights: its tone mapping, FixtureCrnTwoSided, FixtureCrnDir, FixtureCrnIes, FixtureCrnTex,
          # FixtureCrnCyl and the two switches of FixtureCrnHidden
          "corona_lights": ["Corona's tone-mapping operators are not imported: White Balance 5000 K, Green-Magenta "
                            "Tint 0.1, Contrast 2, Saturation 0.3",
                            "light: directionality 0.7: a spread of 19.1 degrees and 2.011 times the power; only "
                            "Cycles narrows it (EEVEE shines with that power over the whole hemisphere)",
                            "light: emits on both sides: Blender's area light shines on the side it faces, as bright as "
                            "in Corona",
                            "light: its IES file fixture_crn.ies is not used (not found: beside the scene, in its maps "
                            "or textures folder or a texture search folder it would be): it shines as without one",
                            "light: its cylinder shape is a sphere of its radius where the cylinder starts (Corona's "
                            "runs 0.04 m along the light's own Z from there and gives no light off its ends)",
                            "light: its texture FixtureCrnTexMap colors it through its nodes in Cycles, a 2D map laid "
                            "over its whole face; EEVEE ignores a light's nodes and draws it white; "
                            "an image that does not load leaves the light its color",
                            "light: occlude other lights off: no Blender light blocks another's light, whatever this "
                            "switch says",
                            "light: the map of Corona's reflections override is a Checker: not imported yet "
                            "(environment -> World is later work)",
                            "light: visible in caustics off is not imported"],
          "corona_environment": ["Corona's tone-mapping operators are not imported: Reinhard (highlight compression "
                                 "2.5)"],
          "environment_owner": ["light: not built: the current renderer is V-Ray, which renders nothing for a "
                                "Skylight"],
          "displacement_vray": ["modifiers: TurboSmooth above VRayDisplacementMod is not converted"] * 2,
          "displacement_corona": ["modifiers: TurboSmooth above CoronaDisplacementMod is not converted"],
          "exposure_vray": [NO_DECAY]}  # its Omni
# the oracle's base_class_id of the lights MaxDrop builds: VRayLight, VRaySun, VRayIES, CoronaLight, CoronaSun, the
# standard and the photometric lights
LIGHT_CLASSES = {("0x423045e5", "0x294c5879"), ("0x7c3a3c80", "0x09cf576f"),
                 ("0x3c5575a1", "0x5fd602df"), ("0x732c0383", "0x7d993776"), ("0x2eaf2f07", "0x7ec44f31"),
                 ("0x00001011", "0x00000000"), ("0x00001012", "0x00000000"), ("0x00001013", "0x00000000"),
                 ("0x00001014", "0x00000000"), ("0x00001015", "0x00000000"), ("0x32375fcc", "0x0b025cf0"),
                 ("0x78207401", "0x357f1d58"), ("0x36507d92", "0x105a1a47"), ("0x5bcc6d42", "0x0c4f430e"),
                 ("0x7ca93582", "0x1abb6b32"), ("0x46f634e3", "0x0a327aaf"), ("0x658d4f97", "0x72cd4259"),
                 ("0x45076885", "0x40791449"), ("0x71794f9d", "0x70ae52f2"), ("0x38732348", "0x201758b3"),
                 ("0x33fc7ae9", "0x54433dc5"), ("0x7c8b5b10", "0x4bd33e86")}
# not built as lights: vray_lights' mesh light without a mesh and the domes (a dome is the World), vray_mesh_light's
# mesh light without a mesh, lights_standard's Skylight (the World too, not in LIGHT_CLASSES)
UNBUILT_LIGHTS = {"FixtureMesh", "FixtureDome", "FixtureDomeColor", "FixtureEmitterNone",
                  "FixtureEnvDome"}  # environment_dome: its dome is the World
# mesh lights built as emitters: MESH nodes whose 3ds Max counts and box are the light's icon, not the mesh
EMITTERS = {"FixtureMeshLight", "FixtureEmitter", "FixtureEmitterW", "FixtureEmitterOwn"}
# meshes under a converted smoother with Smooth Result: no sharp edge (modifier_pivot's reference, stack_basic's box)
SHARP_EDGES_SMOOTHED = {"FixtureSmooth": 0, "FixtureTurbo": 0, "FixtureTurboOne": 0, "FixtureMeshSmooth": 0,
                        "FixtureOrder": 0, "FixtureTurboSymHalf": 0}
# stack_deform: boxes of 4 x 4 x 4 segments, a group per side: every edge of the box, 12 x 4
SHARP_EDGES_SEGMENTED_BOX = 48
# stack_deform's Smooth nodes (raised tops): auto smooth the box's edges, prevent indirect two more, the bits none
SHARP_EDGES_DEFORM = {"FixtureSmoothAutoUVW": 48, "FixtureSmoothAutoTurbo": 48, "FixtureSmoothIndirectUVW": 50,
                      "FixtureSmoothIndirectTurbo": 50, "FixtureSmoothBitsUVW": 0, "FixtureSmoothBitsTurbo": 0,
                      # the FFD nodes' TurboSmooth (Smooth Result, not by smoothing groups) smooths every edge
                      "FixtureFFDPointsTurbo": 0, "FixtureFFDLatticeTurbo": 0}
# stack_edits: boxes of 2 x 2 x 2 segments, a group per side: 12 x 2
SHARP_EDGES_TWO_SEGMENT_BOX = 24
# stack_edits' Edit Mesh nodes where the edit changes them: FixtureEMeshDelete's hole opens two box edges (open: not sharp)
# FixtureEPolyTurbo: its TurboSmooth (Smooth Result) is converted above the Edit Poly and smooths every edge
SHARP_EDGES_EDITS = {"FixtureEMeshDelete": 22, "FixtureEPolyTurbo": 0}
# stack_contexts: FixtureCtxEMeshA's deleted face opens two box edges, as FixtureEMeshDelete's
SHARP_EDGES_CONTEXTS = {"FixtureCtxEMeshA": 22}
# stack_emesh: its Edit Meshes applied, 3ds Max's hard edges (its sidecar's) where an edit changes them
SHARP_EDGES_EMESH = {"FixtureEMVertDelete": 20, "FixtureEMVertDeleteMove": 21, "FixtureEMWeld": 23,
                     "FixtureEMCollapse": 23, "FixtureEMDetach": 22, "FixtureEMExtrude": 38, "FixtureEMChamfer": 27,
                     "FixtureEMTess": 25, "FixtureEMMixedA": 18, "FixtureEMMixedB": 18, "FixtureEMStacked": 19}
# shapes under a UVW Map, which 3ds Max fills into a mesh: curves, the UVW Map not evaluated (stack_contexts' Edit
# Spline pair, its Edit Spline applied)
CURVES_UNDER_EXTRUDE = {"FixtureCtxESplUVWA", "FixtureCtxESplUVWB"}
# stack_bases: MaxDrop's vertices and triangles where the oracle's base counts do not apply: a Smooth applied on a
# primitive and an Edit Poly on an Editable Poly with a dead vertex (the counts 3ds Max gives; the oracle's base
# counts count the dead vertex and its faces); an Edit Mesh or Edit Poly refused on a primitive or an extrusion, the
# mesh below built (the oracle's are after the modifier; an applied one's are 3ds Max's)
BUILT_BELOW = {"FixtureBaseSmoothBox": (26, 48), "FixtureBaseSmoothCyl": (20, 36),
               "FixtureBaseEMeshBoxVerts": (26, 48), "FixtureBaseEMeshBoxDelete": (26, 48),
               "FixtureBaseEMeshBoxMatID": (26, 48), "FixtureBaseEMeshExtrudeVerts": (8, 12),
               "FixtureBaseEPolyBox": (26, 48), "FixtureBaseEPolyDead": (25, 40)}
# stack_bases: the folded grid under its applied Smooth (3ds Max's 9 edges) and, its Smooth refused (prevent indirect
# smoothing on a triangle mesh: how 3ds Max picks them is open, docs/FORMAT.md), in one group; the box with a dead
# vertex (its four faces gone: 24 less the 6 edges at the hole) and the box with a deleted face (two box edges open),
# as in 3ds Max; else boxes of 2 x 2 x 2 segments, and the Smooth's cylinder (3ds Max's 24 too)
SHARP_EDGES_BASES = {"FixtureBaseSmoothMesh": 9, "FixtureBaseSmoothMeshIndirect": 0, "FixtureBaseEPolyDead": 18,
                     "FixtureBaseEMeshPolyDelete": 22}
# stack_ffd_b: the plane, one group (no edge between two faces of different groups); else boxes of 4 x 4 x 4 segments
SHARP_EDGES_FFD_B = {"FixtureFFDFlat": 0}
# stack_ffd_c: FixtureFFDBoxCorners, a box of 6 x 6 x 6 segments; else boxes of 4 x 4 x 4 segments
SHARP_EDGES_FFD_C = {"FixtureFFDBoxCorners": 72}
# stack_ffd: FixtureFFD3Turbo's TurboSmooth (Smooth Result, not by smoothing groups) smooths every edge
SHARP_EDGES_FFD = {"FixtureFFD3Turbo": 0}
# stack_xform: FixtureXFormTurbo's TurboSmooth (Smooth Result) is converted above the XForm and smooths every edge
SHARP_EDGES_XFORM = {"FixtureXFormTurbo": 0}
# stack_select: a Smooth over a face selection smooths the selected faces alone, as 3ds Max: 14 hard edges (between the
# selection's two sides and around it), the faces around keep their group
SHARP_EDGES_SELECT = {"FixtureSelPolyFaceSmoothSub": 14, "FixtureSelMeshFaceSmoothSub": 14}
# stack_epoly, as its sidecar's polygons and groups give them: FixtureEPClearSmooth's two flat polygons harden three
# edges more, the three deletes leave an open corner (six open edges, three box edges gone)
SHARP_EDGES_EPOLY = {"FixtureEPClearSmooth": 27, "FixtureEPDelete": 21, "FixtureEPDeleteMove": 21,
                     "FixtureEPDeleteKeep": 21}
# stack_rest: FixtureRestSkin's TurboSmooth (Smooth Result) is converted above the Skin passed and smooths every edge
SHARP_EDGES_REST = {"FixtureRestSkin": 0}
# stack_smoothed: grids of one group, smoothed; separate by smoothing groups the edges between the joined groups (the
# Smooth's as 3ds Max's: 7 of 12), a Shell alone its rim
SHARP_EDGES_SMOOTHED_GRIDS = {"FixtureSmGroups": 3, "FixtureSmSmooth": 7, "FixtureSmShellOnly": 12}
# the floors of the World fixtures (environment_color to daylight_vray, corona_environment): one polygon, no edge inside
SHARP_EDGES_FLOORS = {p + "Floor": 0 for p in ("FixtureEnvColor", "FixtureEnvVRay", "FixtureEnvPic", "FixtureEnvDome",
                                               "FixtureDay", "FixtureCrnDay")}
# proxies: a box of groups 0 (one face), 1 and 6
SHARP_EDGES_PROXIES = {"FixtureProxySource": 9}
# displacement_vray, displacement_vray_dense: their planes, one group
SHARP_EDGES_PROXIES.update({"FixtureDVMtlPlane": 0, "FixtureDVPlane": 0})
PARTLY_FLAT.update({"FixtureProxySource": 1})
# proxy_voxels: its box has the groups of proxies' one
SHARP_EDGES_PROXIES.update({"FixtureVoxSource": 9})
PARTLY_FLAT.update({"FixtureVoxSource": 1})
SHARP_EDGES_PROXIES.update({"FixtureGeoSource": 9})  # corona_proxy: the same groups
PARTLY_FLAT.update({"FixtureGeoSource": 1})
# displacement_corona, displacement_corona_dense: a box whose top is an element of its own has no edge at its rim; a box
# without one and the planes
SHARP_EDGES_DETACHED_TOP = 8
SHARP_EDGES_PROXIES.update({"FixtureDCWelded": 12, "FixtureDCMtlPlane": 0, "FixtureDCPlane": 0})


def _run_py_table(name):
    """A module-level table of tests/blender/tables.py, whose package imports bpy: read from its source."""
    path = os.path.join(ROOT, "tests", "blender", "tables.py")
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read(), path)
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in stmt.targets):
            return ast.literal_eval(stmt.value)
    raise AssertionError("no %s in tests/blender/tables.py" % name)


def _uv_layers(fixture, mesh):
    """UV_LAYERS of one mesh: a fixture's list, or its table per mesh (a mesh not in a plain dict has none)."""
    want = UV_LAYERS[fixture]
    if isinstance(want, collections.defaultdict):
        return want[mesh]
    return want.get(mesh, []) if isinstance(want, dict) else want


EDIT_SPLINE = ["0x00000060", "0x00000000"]  # its ClassID as the oracle writes it
EDIT_SPLINE_REFUSED = _run_py_table("EDIT_SPLINE_REFUSED")  # the base shape is built


def _edited_splines(fixture, o):
    """The splines 3ds Max evaluates for oracle node o of fixture when an Edit Spline that renders is in its stack
    (the oracle's shape is the base shape without modifiers): its sidecar's (tests/fixtures/<fixture>.eval.jsonl:
    per knot pos, in and out, no mid; under a UVW Map, which 3ds Max fills into a mesh, its probed splines), None
    otherwise and under one refused (EDIT_SPLINE_REFUSED)."""
    if o["name"] in EDIT_SPLINE_REFUSED or not any(
            m["class_id"] == EDIT_SPLINE and m["enabled"] and m["enabled_in_renders"] for m in o["modifiers"]):
        return None
    with open(os.path.join(ROOT, "tests", "fixtures", fixture + ".eval.jsonl"), encoding="ascii") as f:
        record = next(r for r in map(json.loads, f) if r and r["name"] == o["name"])
    return (record["eval"] if "splines" in record["eval"] else record["probed"])["splines"]


def _extruded_nodes():
    """(fixture, node name) of every oracle node check_extruded (tests/blender/checks_objects.py) runs on: a shape
    under an Extrude (an Extrude that is off leaves no eval_verts; test_counts_equal_the_oracle holds that rule to the
    node kinds). The tables are keyed by node name: an extruded object with instances would need its mesh's name."""
    return [(_name(p), o["name"]) for p in FIXTURES for o in _oracle(p)["nodes"]
            if o["shape"] is not None and o["eval_verts"] is not None and o["name"] not in CURVES_UNDER_EXTRUDE]


class FixtureTables(unittest.TestCase):
    """Every committed fixture has an entry in the per-fixture tables, here and in tests/blender/tables.py, and every
    extruded object one in tables.py's per-object extrude tables, so a new fixture or object fails the plain suite
    instead of only the Blender run."""

    def _same_names(self, table, where):
        names = {_name(p) for p in FIXTURES}
        self.assertTrue(names)
        self.assertEqual(sorted(names - set(table)), [], "fixtures without an entry in " + where)
        self.assertEqual(sorted(set(table) - names), [], "entries without a fixture in " + where)

    def test_uv_layers_lists_every_fixture(self):
        self._same_names(UV_LAYERS, "UV_LAYERS of tests/unit/test_convert_scene.py")

    def test_blender_run_uv_layers_lists_every_fixture(self):
        self._same_names(_run_py_table("UV_LAYERS"), "UV_LAYERS of tests/blender/tables.py")

    def test_blender_run_extrude_tables_list_every_extruded_object(self):
        nodes = _extruded_nodes()
        names = {n for _f, n in nodes}
        self.assertTrue(names)
        self.assertEqual(len(names), len(nodes), "extruded node names repeat across fixtures: " + str(nodes))
        for table in ("EXTRUDE_EULER", "EXTRUDE_SHARP_EDGES"):  # indexed by check_extruded
            keys = set(_run_py_table(table))
            self.assertEqual(sorted(names - keys), [], "extruded objects without an entry in %s of "
                             "tests/blender/tables.py" % table)
            self.assertEqual(sorted(keys - names), [], "entries without an extruded object in %s of "
                             "tests/blender/tables.py" % table)
        self.assertEqual(_run_py_table("EXTRUDE_SHARP_EDGES"), SHARP_EDGES_EXTRUDE,
                         "EXTRUDE_SHARP_EDGES of tests/blender/tables.py differs from SHARP_EDGES_EXTRUDE")
        uv = _run_py_table("EXTRUDE_UV_LAYERS")  # read with .get(name, []): no entry is no UV layer
        self.assertEqual(sorted(set(uv) - names), [], "entries without an extruded object in EXTRUDE_UV_LAYERS "
                         "of tests/blender/tables.py")
        for fixture, name in nodes:
            self.assertEqual(uv.get(name, []), _uv_layers(fixture, name),
                             "%s: EXTRUDE_UV_LAYERS of tests/blender/tables.py differs from UV_LAYERS" % name)


@unittest.skipIf(numpy is None, "numpy missing")
class Fixtures(unittest.TestCase):
    """Every committed fixture against its 3ds Max oracle."""

    @classmethod
    def setUpClass(cls):
        cls.cases = [(_name(p), conv.read(p), _oracle(p)) for p in FIXTURES]

    def test_units_follow_the_file(self):
        meters = {name: desc.meters for name, desc, _o in self.cases}
        self.assertEqual(meters["units_mm"], 0.001)
        self.assertEqual(meters["units_cm"], 0.01)
        self.assertEqual(meters["units_in"], 0.0254)
        self.assertEqual(meters["box_poly_standard"], 0.001)

    def test_order_names_and_parents_equal_the_oracle(self):
        for name, desc, oracle in self.cases:
            position = {n["handle"]: n["index"] for n in oracle["nodes"]}
            ours = {node.index: k for k, node in enumerate(desc.nodes)}
            self.assertEqual([n.name for n in desc.nodes], [n["name"] for n in oracle["nodes"]], name)
            self.assertEqual([None if n.parent is None else ours[n.parent] for n in desc.nodes],
                             [None if n["parent"] is None else position[n["parent"]] for n in oracle["nodes"]],
                             name)

    def test_world_matrices_equal_the_oracle(self):
        for name, desc, oracle in self.cases:
            for node, o in zip(desc.nodes, oracle["nodes"]):
                w = node.world
                rows = [[w[c][r] for c in range(3)] for r in range(3)] + [[w[c][3] / desc.meters for c in range(3)]]
                expected = [o["transform"][k:k + 3] for k in range(0, 12, 3)]
                for got_row, want_row in zip(rows, expected):
                    for got, want in zip(got_row, want_row):
                        self.assertAlmostEqual(got, want, delta=MATRIX_TOLERANCE, msg="%s %s" % (name, node.name))

    def test_local_matrices_compose_to_the_world(self):
        for name, desc, _o in self.cases:
            by_index = {n.index: n for n in desc.nodes}
            for node in desc.nodes:
                m = numpy.asarray(node.matrix)
                if node.parent is not None:
                    m = numpy.asarray(by_index[node.parent].world) @ m
                numpy.testing.assert_allclose(m, numpy.asarray(node.world), atol=1e-9, err_msg=name)

    def test_world_bounding_boxes_equal_the_oracle(self):
        for name, desc, oracle in self.cases:
            for node, o in zip(desc.nodes, oracle["nodes"]):
                # the oracle's box is after every modifier: a UVW Map left as it is moves nothing
                if node.kind != conv.MESH or any(m != "UVW Map" for m in node.modifiers) or node.converted or \
                        (o["modifiers"] and not node.applied) or node.emitter is not None:
                    continue
                if any(not m["enabled_in_views"] for m in o["modifiers"]):  # the oracle's box is the viewport's
                    continue  # test_modifier_switches.py
                p = _world_points(node, desc.meshes[node.mesh]) / desc.meters
                # under an approximated Noise: each side within the Noise's reach (its pattern is not 3ds Max's)
                reach = NOISE_REACH.get(node.name) if name == "stack_noise" else None
                tolerance = numpy.asarray(reach or (0.0, 0.0, 0.0)) + BBOX_TOLERANCE
                for got, want in ((p.min(axis=0), o["bbox_min"]), (p.max(axis=0), o["bbox_max"])):
                    self.assertTrue((numpy.abs(got - numpy.asarray(want)) <= tolerance).all(),
                                    "%s %s: %s vs %s" % (name, node.name, got.tolist(), want))

    def test_counts_equal_the_oracle(self):
        for name, desc, oracle in self.cases:
            for node, o in zip(desc.nodes, oracle["nodes"]):
                extruded = o["shape"] is not None and o["eval_verts"] is not None \
                    and o["name"] not in CURVES_UNDER_EXTRUDE  # an Extrude on the shape
                primitive = tuple(o["base_class_id"]) in PRIMITIVE_CLASSES
                light = tuple(o["base_class_id"] or ()) in LIGHT_CLASSES and o["name"] not in UNBUILT_LIGHTS | EMITTERS
                kind = conv.MESH if o["base_verts"] is not None or extruded or primitive or o["name"] in EMITTERS else \
                    conv.CURVE if o["shape"] else conv.LIGHT if light else \
                    conv.CAMERA if o["camera"] is not None else conv.EMPTY
                self.assertEqual(node.kind, kind, "%s %s" % (name, node.name))
                self.assertEqual(node.emitter is not None, o["name"] in EMITTERS, "%s %s" % (name, node.name))
                if node.kind == conv.MESH and node.emitter is None:
                    md = desc.meshes[node.mesh]
                    if o["name"] in BUILT_BELOW:
                        self.assertEqual((len(md.positions), int((md.loop_totals - 2).sum())),
                                         BUILT_BELOW[o["name"]], "%s %s" % (name, node.name))
                    elif name == "stack_smoothed" and any(c.kind == "SUBSURF" for c in node.converted):
                        pass  # its triangles joined: test_polygons.py, against the sidecar's polygons
                    elif primitive and o["modifiers"]:  # 3ds Max's counts are after the TurboSmooth
                        self.assertTrue(node.converted, "%s %s" % (name, node.name))
                    elif extruded or primitive:  # 3ds Max's counts are of triangles, after converted modifiers
                        if not node.converted:
                            self.assertEqual((len(md.positions), int((md.loop_totals - 2).sum())),
                                             (o["eval_verts"], o["eval_faces"]), "%s %s" % (name, node.name))
                    elif not node.modifiers and ("Edit Mesh" in node.applied
                                                 or ("Edit Poly" in node.applied and not node.converted)):
                        # 3ds Max's counts are of triangles, as the edit left them (an Edit Poly's delete)
                        self.assertEqual((len(md.positions), int((md.loop_totals - 2).sum())),
                                         (o["eval_verts"], o["eval_faces"]), "%s %s" % (name, node.name))
                    else:
                        self.assertEqual((len(md.positions), len(md.loop_starts)), (o["base_verts"], o["base_faces"]),
                                         "%s %s" % (name, node.name))
                    self.assertEqual(int(md.loop_totals.sum()), len(md.loop_vertices))

    def test_shared_meshes_equal_the_oracle_instances(self):
        """The nodes sharing a base object and the same object offset share one mesh (the offset is baked)."""
        for name, desc, oracle in self.cases:
            handle = {node.index: o["handle"] for node, o in zip(desc.nodes, oracle["nodes"])}
            by_handle = {o["handle"]: o for o in oracle["nodes"]}

            def offset(o):
                return o["offset_pos"], o["offset_rot"], o["offset_scale"]

            shading = {o["handle"]: _shading(node) for node, o in zip(desc.nodes, oracle["nodes"])}
            for node, o in zip(desc.nodes, oracle["nodes"]):
                if node.kind == conv.MESH:
                    # a converted smoother's shading is the mesh's own: an instance without it has another mesh
                    want = [h for h in o["instances"] if offset(by_handle[h]) == offset(o)
                            and shading[h] == shading[o["handle"]]]
                    self.assertEqual(sorted(handle[u] for u in desc.meshes[node.mesh].users), want,
                                     "%s %s" % (name, node.name))

    def test_rotated_pivot_leaves_the_object_in_place(self):
        """modifier_pivot: FixtureBent's pivot alone is turned 30 degrees about Z. Its baked base mesh is the
        source's, moved by the 30 units between the two nodes: the offset rotation undoes the pivot's."""
        desc = dict((n, d) for n, d, _o in self.cases)["modifier_pivot"]
        by_name = {n.name: n for n in desc.nodes}
        src, bent = by_name["FixtureSource"], by_name["FixtureBent"]
        self.assertNotEqual(src.mesh, bent.mesh)
        self.assertIsNotNone(bent.mesh[1])
        a = _world_points(src, desc.meshes[src.mesh]) / desc.meters
        b = _world_points(bent, desc.meshes[bent.mesh]) / desc.meters - [30, 0, 0]
        numpy.testing.assert_allclose(b, a, atol=BBOX_TOLERANCE)

    def test_instances_share_one_mesh_and_the_copy_has_its_own(self):
        desc = dict((n, d) for n, d, _o in self.cases)["instances"]
        self.assertEqual(len(desc.meshes), 2)
        self.assertEqual(sorted(len(md.users) for md in desc.meshes.values()), [1, 4])

    def test_mirrored_flag(self):
        desc = dict((n, d) for n, d, _o in self.cases)["hierarchy"]
        self.assertEqual([n.name for n in desc.nodes if n.mirrored], ["FixtureLeaf"])

    def test_object_offset_is_baked_into_the_mesh(self):
        desc = dict((n, d) for n, d, _o in self.cases)["hierarchy"]
        root = desc.nodes[0]
        self.assertEqual(root.name, "FixtureRoot")
        self.assertIsNotNone(root.mesh[1])
        self.assertIsNone(desc.nodes[2].mesh[1])  # FixtureLeaf: no offset

    def test_uv_layers_follow_the_map_channels(self):
        for name, desc, _o in self.cases:
            for md in desc.meshes.values():
                want = _uv_layers(name, md.name)
                self.assertEqual([n for n, _uv in md.uv_layers], want, name)
                for _n, uv in md.uv_layers:
                    self.assertEqual(uv.shape, (len(md.loop_vertices), 2))
                    self.assertEqual(uv.dtype, numpy.float32)

    def test_sharp_edges_from_smoothing_groups(self):
        for name, desc, _o in self.cases:
            want = {"editable_mesh": SHARP_EDGES_EDITABLE_MESH,
                    "modifier_pivot": SHARP_EDGES_TALL_BOX, "uvwmap": 28,
                    "stack_shell": SHARP_EDGES_OPEN_BOX, "vray_mesh_light": 0,
                    "stack_deform": SHARP_EDGES_SEGMENTED_BOX,
                    "stack_edits": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "stack_contexts": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "stack_bases": SHARP_EDGES_TWO_SEGMENT_BOX,
                    # but the Smooth Sub nodes (SHARP_EDGES_SELECT)
                    "stack_select": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "stack_emesh": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "stack_ffd": SHARP_EDGES_SEGMENTED_BOX,
                    "stack_ffd_b": SHARP_EDGES_SEGMENTED_BOX,
                    "stack_ffd_c": SHARP_EDGES_SEGMENTED_BOX,
                    "stack_xform": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "stack_epoly": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "stack_rest": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "stack_noise": SHARP_EDGES_SEGMENTED_BOX,
                    "stack_smoothed": 0,
                    "stack_smoothed_caps": 0,
                    "stack_soft": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "stack_rest_b": SHARP_EDGES_TWO_SEGMENT_BOX,
                    "displacement_corona": SHARP_EDGES_DETACHED_TOP}.get(name, SHARP_EDGES_POLY_BOX)
            for md in desc.meshes.values():
                if name == "primitives":  # FixtureBox is a name of other fixtures too
                    want = SHARP_EDGES_PRIMITIVES[md.name]
                want_here = SHARP_EDGES_SMOOTHED.get(md.name, SHARP_EDGES_EXTRUDE.get(
                    md.name, SHARP_EDGES_UVWMAP.get(md.name, want)))
                if name == "stack_shell":
                    want_here = SHARP_EDGES_SHELL.get(md.name, want_here)
                if name == "stack_deform":
                    want_here = SHARP_EDGES_DEFORM.get(md.name, want_here)
                if name == "stack_edits":
                    want_here = SHARP_EDGES_EDITS.get(md.name, want_here)
                if name == "stack_bases":
                    want_here = SHARP_EDGES_BASES.get(md.name, want_here)
                if name == "stack_contexts":
                    want_here = SHARP_EDGES_CONTEXTS.get(md.name, want_here)
                if name == "stack_ffd_b":
                    want_here = SHARP_EDGES_FFD_B.get(md.name, want_here)
                if name == "stack_ffd_c":
                    want_here = SHARP_EDGES_FFD_C.get(md.name, want_here)
                if name == "stack_select":
                    want_here = SHARP_EDGES_SELECT.get(md.name, want_here)
                if name == "stack_emesh":
                    want_here = SHARP_EDGES_EMESH.get(md.name, want_here)
                if name == "stack_ffd":
                    want_here = SHARP_EDGES_FFD.get(md.name, want_here)
                if name == "stack_xform":
                    want_here = SHARP_EDGES_XFORM.get(md.name, want_here)
                if name == "stack_epoly":
                    want_here = SHARP_EDGES_EPOLY.get(md.name, want_here)
                if name == "stack_smoothed":
                    want_here = SHARP_EDGES_SMOOTHED_GRIDS.get(md.name, want_here)
                if name == "stack_rest":
                    want_here = SHARP_EDGES_REST.get(md.name, want_here)
                want_here = SHARP_EDGES_FLOORS.get(md.name, want_here)
                want_here = SHARP_EDGES_PROXIES.get(md.name, want_here)
                self.assertEqual(len(md.sharp_edges), want_here, "%s %s" % (name, md.name))
                if md.name in PARTLY_FLAT:
                    self.assertEqual(int(md.sharp_faces.sum()), PARTLY_FLAT[md.name], md.name)
                    continue
                # an unsmoothed GeoSphere has no smoothing group: every face flat
                self.assertEqual(bool(md.sharp_faces.any()), md.name in FLAT_MESHES, "%s %s" % (name, md.name))
                if md.name in FLAT_MESHES:
                    self.assertTrue(md.sharp_faces.all(), name)

    def test_placeholders(self):
        for name, desc, _o in self.cases:
            # the group head is a Dummy: converted, an empty
            self.assertEqual(dict(desc.placeholders), PLACEHOLDERS.get(name, {}), name)
            self.assertEqual(sorted(r for _i, r in desc.issues), ISSUES.get(name, []), name)
            self.assertEqual(dict(desc.unknown_controllers), {}, name)
        desc = dict((n, d) for n, d, _o in self.cases)["layers_flags"]
        head = next(n for n in desc.nodes if n.kind == conv.EMPTY)
        self.assertEqual((head.name, head.class_name, head.mesh), ("FixtureGroup", "Dummy", None))

    def test_flags_and_layers_equal_the_oracle(self):
        for name, desc, oracle in self.cases:
            names = {la.index: la.name for la in desc.layers}
            used = []
            for node, o in zip(desc.nodes, oracle["nodes"]):
                self.assertEqual((node.hidden, node.frozen, node.renderable, names[node.layer]),
                                 (o["hidden"], o["frozen"], o["renderable"], o["layer"]), o["name"])
                self.assertEqual((node.cast_shadows, node.receive_shadows), (o["cast_shadows"], o["receive_shadows"]),
                                 o["name"])
                if o["layer"] not in used:
                    used.append(o["layer"])
            parents = {la["name"]: la["parent"] for la in oracle["layers"]}
            for layer in list(used):  # a parent layer is kept, nodes or not
                while parents[layer] is not None and parents[layer] not in used:
                    layer = parents[layer]
                    used.append(layer)
            # the Layer Manager's order: every fixture makes a parent layer before its children, so it is also the
            # converter's parents-first order (test_a_parent_listed_later_is_moved_before_its_child covers the other)
            order = [la["name"] for la in oracle["layers"]]
            self.assertEqual([la.name for la in desc.layers], sorted(used, key=order.index), name)
            flags = {la["name"]: (la["hidden"], la["frozen"], la["renderable"], la["parent"])
                     for la in oracle["layers"]}
            by_index = {la.index: la for la in desc.layers}

            def inherited(la, flag):  # the oracle's hidden and frozen hold for the layers below too (layers_nested)
                while la is not None:
                    if getattr(la, flag):
                        return True
                    la = by_index.get(la.parent)
                return False
            for la in desc.layers:
                parent = None if la.parent is None else names[la.parent]
                self.assertEqual((inherited(la, "hidden"), inherited(la, "frozen"), la.renderable, parent),
                                 flags[la.name], la.name)

    def test_layers_flags_organisation(self):
        desc = dict((n, d) for n, d, _o in self.cases)["layers_flags"]
        self.assertEqual([la.name for la in desc.layers], ["FixtureLayerA", "FixtureLayerB"])
        by_name = {n.name: n for n in desc.nodes}
        self.assertEqual([k for k, n in by_name.items() if n.hidden], ["FixtureHidden"])
        self.assertEqual([k for k, n in by_name.items() if not n.renderable], ["FixtureNoRender"])
        self.assertEqual([k for k, n in by_name.items() if not n.cast_shadows], ["FixtureNoCastShadow"])
        self.assertEqual([k for k, n in by_name.items() if not n.receive_shadows], ["FixtureNoReceiveShadow"])
        self.assertEqual(desc.issues, [(by_name["FixtureNoReceiveShadow"].index, conv.NO_RECEIVE)])
        self.assertEqual([k for k, n in by_name.items() if n.group_head], ["FixtureGroup"])
        head = by_name["FixtureGroup"].index
        self.assertEqual(sorted(k for k, n in by_name.items() if n.group_member),
                         sorted(k for k, n in by_name.items() if n.parent == head))
        self.assertEqual(len([n for n in desc.nodes if n.parent == head]), 2)

    def test_layers_more_organisation(self):
        """The layer flags live on the layers, not on their nodes; a parent layer without a node is kept."""
        desc = dict((n, d) for n, d, _o in self.cases)["layers_more"]
        names = {la.index: la.name for la in desc.layers}
        self.assertEqual([(la.name, la.hidden, la.frozen, la.renderable, names.get(la.parent)) for la in desc.layers],
                         [("0", False, False, True, None), ("FixtureHiddenLayer", True, False, True, None),
                          ("FixtureFrozenLayer", False, True, True, None),
                          ("FixtureNoRenderLayer", False, False, False, None),
                          ("FixtureParentLayer", False, False, True, None),
                          ("FixtureChildLayer", False, False, True, "FixtureParentLayer"),
                          ("FixtureLäyer中", False, False, True, None)])
        by_name = {n.name: n for n in desc.nodes}
        self.assertEqual([k for k, n in by_name.items() if n.hidden], ["FixtureHiddenParent"])
        self.assertEqual([k for k, n in by_name.items() if n.frozen], ["FixtureFrozen"])
        self.assertTrue(all(n.renderable for n in desc.nodes))
        self.assertEqual(by_name["FixtureVisibleChild"].parent, by_name["FixtureHiddenParent"].index)
        self.assertEqual(names[by_name["FixtureNested"].layer], "FixtureChildLayer")

    def test_layers_render_organisation(self):
        """Rendering Control By Layer: a By Layer node renders, casts and receives as its own layer says (its own
        flags off on FixtureByLayerOwnOff, a parent layer with all three off above FixtureByLayerChild); a By Object
        node on the same layer keeps its own."""
        desc = dict((n, d) for n, d, _o in self.cases)["layers_render"]
        by_name = {n.name: n for n in desc.nodes}
        got = {k: (n.renderable, n.cast_shadows, n.receive_shadows) for k, n in by_name.items()}
        self.assertEqual(got, {"FixtureByLayerNoCast": (True, False, True),
                               "FixtureByObjectOnNoCast": (True, True, True),
                               "FixtureByLayerNoReceive": (True, True, False),
                               "FixtureByLayerNoRender": (False, True, True),
                               "FixtureByObjectOnNoRender": (True, True, True),
                               "FixtureByLayerOwnOff": (True, True, True),
                               "FixtureByLayerChild": (True, True, True)})
        self.assertEqual(desc.issues, [(by_name["FixtureByLayerNoReceive"].index, conv.NO_RECEIVE)])

    def test_curves_equal_the_oracle(self):
        """Every shape node's curve: splines, points and cyclic flags as 3ds Max converts the shape, each segment's
        Bezier midpoint where 3ds Max interpolates it (straight segments included), resolution and bevel."""
        for name, desc, oracle in self.cases:
            for node, o in zip(desc.nodes, oracle["nodes"]):
                if o["shape"] is None or node.kind == conv.MESH:  # an extruded shape is a mesh
                    self.assertIsNone(node.curve)
                    continue
                label = "%s %s" % (name, node.name)
                cd = desc.curves[node.curve]
                self.assertIn(node.index, cd.users, label)
                self.assertIsNone(node.curve[1], label)  # no object offset in the fixtures: object space = curve's
                want = _edited_splines(name, o) or o["shape"]["splines"]
                self.assertEqual([(len(sp.points), sp.cyclic) for sp in cd.splines],
                                 [(len(w["knots"]), w["closed"]) for w in want], label)
                for sp, w in zip(cd.splines, want):
                    n = len(sp.points)
                    for k, knot in enumerate(w["knots"]):
                        numpy.testing.assert_allclose(numpy.asarray(sp.points[k]) / desc.meters, knot["pos"],
                                                      atol=1e-4, err_msg=label)
                        if "mid" not in knot:  # the sidecar: curved segments, whose handles are the vectors
                            numpy.testing.assert_allclose(numpy.asarray([sp.left[k], sp.right[k]]) / desc.meters,
                                                          [knot["in"], knot["out"]], atol=1e-4, err_msg=label)
                            continue
                        if knot["mid"] is None:
                            continue
                        j = (k + 1) % n
                        mid = (numpy.asarray(sp.points[k]) + 3 * numpy.asarray(sp.right[k]) +
                               3 * numpy.asarray(sp.left[j]) + numpy.asarray(sp.points[j])) / 8 / desc.meters
                        numpy.testing.assert_allclose(mid, knot["mid"], atol=1e-4, err_msg="%s knot %d" % (label, k))
                s = o["shape"]
                self.assertEqual(cd.resolution, conv.ADAPTIVE if s["adaptive"] else s["steps"] + 1, label)
                if s["renderable"] and s["rectangular"]:
                    self.assertEqual(cd.bevel_depth, 0.0, label)
                    x, y = s["width"] / 2 * desc.meters, s["length"] / 2 * desc.meters
                    numpy.testing.assert_allclose(sorted(numpy.hypot(*numpy.transpose(cd.section))),
                                                  [math.hypot(x, y)] * 4, rtol=1e-9, err_msg=label)
                elif s["renderable"]:
                    self.assertAlmostEqual(cd.bevel_depth, s["thickness"] / 2 * desc.meters, places=9)
                    self.assertEqual(cd.bevel_resolution, (s["sides"] - 4) // 2, label)
                    self.assertIsNone(cd.section, label)
                else:
                    self.assertEqual((cd.bevel_depth, cd.section), (0.0, None), label)

    def test_shapes_are_not_placeholders(self):
        desc = dict((n, d) for n, d, _o in self.cases)["shapes"]
        self.assertEqual([n.kind for n in desc.nodes], [conv.CURVE] * 13 + [conv.MESH])
        self.assertEqual(len(desc.curves), 13)
        line = next(n for n in desc.nodes if n.name == "FixtureLine")
        self.assertEqual(desc.curves[line.curve].bevel_resolution, 2)  # 8 sides

    def test_rectangular_sections(self):
        """FixtureSection (width 4, length 1, angle 30): the corners of 3ds Max's render mesh at its first point,
        (Y, Z) = (-1.48205, 1.43301), (1.98205, -0.566987), ..., in Blender's profile, whose x is the line's -Y."""
        desc = dict((n, d) for n, d, _o in self.cases)["shapes_more"]
        by_name = {n.name: desc.curves[n.curve] for n in desc.nodes if n.kind == conv.CURVE}
        m = desc.meters
        numpy.testing.assert_allclose(by_name["FixtureSection"].section,
                                      numpy.array([(1.48205, 1.43301), (-1.98205, -0.566987), (-1.48205, -1.43301),
                                                   (1.98205, 0.566987)]) * m, atol=1e-5 * m)
        loop = by_name["FixtureSectionLoop"].section
        numpy.testing.assert_allclose(loop, numpy.array([(1.5, 0.75), (-1.5, 0.75), (-1.5, -0.75), (1.5, -0.75)]) * m,
                                      atol=1e-12)
        self.assertEqual(sum(1 for cd in desc.curves.values() if cd.section is not None), 2)

    def test_fixture_spline_material_ids(self):
        """shapes_more: FixtureCurveIds' splines at IDs 2 and 1, FixtureCurveMixed's at 2, 1, 1 (zero-based 1 and 0);
        every other curve at ID 1."""
        desc = dict((n, d) for n, d, _o in self.cases)["shapes_more"]
        got = {n.name: [(sd.material, sd.material_ids) for sd in desc.curves[n.curve].splines]
               for n in desc.nodes if n.kind == conv.CURVE}
        self.assertEqual(got.pop("FixtureCurveIds"), [(1, (1,)), (0, (0,))])
        self.assertEqual(got.pop("FixtureCurveMixed"), [(1, (1, 0))])
        names = {n.index: n.name for n in desc.nodes}  # the mixed spline's issue comes from convert.materials
        self.assertEqual([r for i, r in desc.issues if names.get(i, "").startswith("FixtureCurve")], [])
        self.assertEqual({sp for v in got.values() for sp in v}, {(0, (0,))})

    def test_material_indices_from_the_reader(self):
        desc = dict((n, d) for n, d, _o in self.cases)["box_poly_standard"]
        md = next(iter(desc.meshes.values()))
        self.assertEqual(sorted(md.material_indices.tolist()), [0, 1, 2, 3, 4, 5])
        self.assertEqual(md.material_indices.dtype, numpy.int32)


if __name__ == "__main__":
    unittest.main()
