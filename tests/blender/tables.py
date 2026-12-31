# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""The fixture tables of the fixture tests: what each fixture's script makes, as literals (tests/unit/
test_convert_scene.py reads some of them with ast)."""
import math


MATRIX_TOLERANCE = 1e-4
BBOX_TOLERANCE = 1e-3
UV_LAYERS = {  # mapcoords:true in the script gives channel 1; kept literal: test_convert_scene reads it with ast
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
    "falloff_curve": ["UVMap"],
    "extrude": [],  # per mesh: EXTRUDE_UV_LAYERS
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
    "primitives": {"FixtureBoxNoMap": []},  # else UVMap: Generate Mapping Coords
    "shapes": ["UVMap"],  # FixtureBox; the shapes are curves
    "shapes_more": ["UVMap"],  # FixtureBox; the shapes are curves
    "stack_basic": ["UVMap"],  # FixtureTurbo's UVW Map writes channel 1; no other modifier is applied
    "stack_convert": ["UVMap"],  # the modifiers become Blender modifiers on the base meshes
    "stack_shell": ["UVMap"],  # the Shells become Solidify on the base meshes (open boxes)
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
    "cameras": [],  # its box, without Generate Mapping Coords
    "controllers": [],  # boxes without Generate Mapping Coords
    "controllers_tangents": [],  # boxes without Generate Mapping Coords
    "controllers_ranges": [],  # boxes without Generate Mapping Coords
    "vray_wrappers": ["UVMap"],
    "uvwmap": {"FixtureUVWGizmo": ["UVMap", "UVChannel_2"], "FixtureUVWTwo": ["UVMap", "UVChannel_3"]},  # else UVMap
    "uvwmap_oblique": ["UVMap"],
    "uvwmap_pole": ["UVMap"],
    "exposure": [],  # its box, without Generate Mapping Coords
    "layered": ["UVMap"],
    "procedurals": {"FixtureNoiseTurbulenceBox": ["UVMap", "UVChannel_2"]},  # else UVMap
    "stack_deform": ["UVMap"],  # its Smooths and FFDs are applied
    "stack_edits": ["UVMap"],  # its Edit Meshes are applied (FixtureEMeshUVW's UVW Map above too), Edit Polys but one
    "stack_contexts": ["UVMap"],  # its shared Edit Meshes and Edit Polys are applied (the UVW Maps above too)
    # else UVMap; the extrusions: EXTRUDE_UV_LAYERS
    "stack_bases": {"FixtureBaseSmoothMesh": [], "FixtureBaseSmoothMeshIndirect": []},
    # else UVMap; the Rectangle under an Extrude makes no mapping (Generate Mapping Coords off): EXTRUDE_UV_LAYERS
    "stack_material": {"FixtureMatExtrude": []},
    "stack_select": ["UVMap"],  # boxes; its FFDs, Smooths, Edit Meshes and Edit Polys are applied
    "stack_emesh": ["UVMap"],  # boxes; its Edit Meshes are applied, channel 1 with the made faces' map faces
    "stack_ffd": ["UVMap"],  # boxes; its FFD 3x3x3s, 4x4x4s and FFD(box)s applied (the UVW Maps above too)
    "stack_ffd_b": ["UVMap"],  # boxes and a plane; its FFD 2x2x2s, FFD(box) and FFD(cyl) applied
    "stack_ffd_c": ["UVMap"],  # boxes; its FFD(box)s and FFD(cyl)s applied (the UVW Maps above too)
    "stack_xform": ["UVMap"],  # boxes; its XForms are applied (the UVW Map above too)
    "stack_epoly": ["UVMap"],  # boxes; its Edit Polys are applied: the mapping stays (dropped with deleted faces)
    "stack_rest": ["UVMap"],  # boxes; its Skins and Morphers passed, Attribute Holders applied, the UVW Maps above too
    "stack_noise": ["UVMap"],  # boxes; its Noises applied (approximated), FixtureNoiseUVW's UVW Map above too
    "stack_smoothed": ["UVMap"],  # grids, a box and a cylinder below TurboSmooths and MeshSmooths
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
    "sun_lists": ["UVMap"],  # a floor and two boxes; VRaySuns with an exclude or include list each
    "corona_environment": ["UVMap"],  # a floor and a box; a CoronaSky in use with its CoronaSun, Corona current
    "exposure_control": ["UVMap"],  # a box; a Physical Camera Exposure Control, V-Ray current
    # the .vrmesh, its source and its two proxies with mapping channels 1 to 3, two boxes under displacement modifiers
    "proxies": {"FixtureDispVRay": ["UVMap"], "FixtureDispCorona": ["UVMap"],
                None: ["UVMap", "UVChannel_2", "UVChannel_3"]},
    # boxes and planes under VRayDisplacementMods or with a map in the material's displacement slot, V-Ray current
    "displacement_vray": {"FixtureDVMtlPlane": ["UVMap"], None: ["UVMap", "UVChannel_2"]},
    "displacement_vray_dense": ["UVMap"],
    "modifier_switches": ["UVMap"],  # boxes; its Edit Polys applied but where a switch is off
    # a box and the proxies of its .vrmesh; the animated box's and the plane's .vrmesh have channel 1 alone
    "proxy_voxels": {"FixtureVoxFrames": ["UVMap"], "FixtureVoxFramesAnim": ["UVMap"], "FixtureVoxCut": ["UVMap"],
                     None: ["UVMap", "UVChannel_2", "UVChannel_3"]},
    "corona_proxy": ["UVMap", "UVChannel_3"],  # a box and its Corona proxies
    # boxes and planes under CoronaDisplacementMods or with a map in the material's displacement slot, Corona current
    "displacement_corona": ["UVMap"], "displacement_corona_dense": ["UVMap"],
    "exposure_vray": ["UVMap"],  # a box; V-Ray's exposure control, V-Ray current
    # a box and a proxy of its file, channel 1 alone; the proxy of the older layout has those of proxies' file
    "proxy_layouts": {"FixtureLayoutOld": ["UVMap", "UVChannel_2", "UVChannel_3"], None: ["UVMap"]},
    # a box, an extruded Text, chamfer primitives (two with mapping off)
    "parametric_objects": {"FixtureCBoxFlat": [], "FixtureCCylFlat": [], None: ["UVMap"]},
    # boxes, those of its Booleans' operands too, and the stored results of its ProBooleans; its VRayPlanes have none
    # (check_plane)
    "compounds_helpers": ["UVMap"],
    "particle_flow": ["UVMap"],  # a box; its Particle Flow is not evaluated
    "procedurals_more": ["UVMap"],
    "vray_utility_maps": ["UVMap"],  # V-Ray current
    "realworld_maps": ["UVMap"],  # boxes; V-Ray current, the UVW Maps of two applied
    "environment_wrapped": ["UVMap"],  # a floor and a box; V-Ray current
    "stack_epoly_b": ["UVMap"],  # boxes; its Edit Polys are applied, among transforms that moved nothing
    # else UVMap, as in primitives
    "primitives_2017": {"FixtureBox17NoMap": [], "FixtureCBox17Flat": [], "FixtureCBox17Smooth": [],
                        "FixtureCCyl17Flat": [], "FixtureCCyl17Smooth": [], "FixtureCCyl17Slice": []},
    "chamfers": ["UVMap"],  # chamfer primitives, two under a TurboSmooth, and a Cylinder
}
# editable_mesh: group 1 on top and bottom, 2 on the sides; a box with a group per side: 12; modifier_pivot's box of
# four height segments: 4 x 4 vertical side edges and both rims
# a converted TurboSmooth or MeshSmooth with Smooth Result leaves no sharp edge
SHARP_EDGES = {"editable_mesh": 8, "modifier_pivot": {"FixtureSmooth": 0, None: 24},
               "stack_basic": {"FixtureTurbo": 0, None: 12},
               "stack_convert": {"FixtureTurboOne": 0, "FixtureMeshSmooth": 0, "FixtureOrder": 0,
                                 "FixtureTurboSymHalf": 0, None: 12},
               # boxes without their top: the 4 vertical and the 4 bottom edges, and the 4 open edges a hardened Shell
               # rim makes sharp; the plane's open edges; a TurboSmooth below the Shell clears the groups, not the
               # open edges; one above it smooths the rim too
               "stack_shell": {"FixtureShellPlane": 4, "FixtureShellTurbo": 4, "FixtureShellSmoothed": 0, None: 12,
                               # half and quarter boxes below a Symmetry: the edges between their sides and the
                               # top's open edges, not the cut's (on the mirror plane: the weld shuts them)
                               "FixtureShellSymHalf": 10, "FixtureShellSymClosed": 10, "FixtureShellSymQuarter": 5,
                               # below a Symmetry whose plane holds their cut: the Mirror moved below the Shell welds
                               # it; a TurboSmooth with Smooth Result above clears them; weld off: the cut's sharp too
                               "FixtureShellUnderSym": 10, "FixtureShellUnderSymTurbo": 0,
                               "FixtureShellBetweenSym": 5, "FixtureShellUnderSymNoWeld": 14},
               "vray_mesh_light": 0,  # Planes: open edges only
               # boxes of 3 x 2 x 2 segments: 28; the cylinder's rims 2 x 16; the sphere is smooth
               "uvwmap": {"FixtureUVWCyl": 32, "FixtureUVWSphere": 0, "FixtureUVWSharedB": 12, None: 28},
               # smooth spheres, the rims of a 10-sided cylinder
               "uvwmap_oblique": {"FixtureUVWObliqueCap": 20, None: 0},
               # the rims of 10-sided cylinders, smooth spheres
               "uvwmap_pole": {"FixtureUVWPoleCylinder": 20, "FixtureUVWPoleNear": 20, "FixtureUVWPoleOff": 20,
                               "FixtureUVWPoleDiagonal": 20,
                               "FixtureUVWPoleCone": 10,  # its base rim
                               "FixtureUVWPoleTile": 20, "FixtureUVWPoleCenter": 20, None: 0},
               # primitives (tests/unit/convert_scene_tables_support.py, SHARP_EDGES_PRIMITIVES); the TurboSmooth smooths
               "primitives": {"FixtureBox": 36, "FixtureBoxCopy": 36, "FixtureBoxDown": 12, "FixtureBoxNoMap": 12,
                              "FixtureBoxSmooth": 0, "FixturePyramid": 18, "FixtureGeoOcta": 48,
                              "FixtureCylinder": 20, "FixtureCone": 18, "FixtureTube": 32, "FixtureTorus": 96,
                              "FixtureBoxInside": 16, "FixtureCylinderDown": 14, "FixtureConeTip": 14,
                              "FixtureTubeSwap": 28, "FixtureTorusOdd": 35, "FixturePyramidDown": 14,
                              "FixtureCylinderReal": 14, "FixtureTubeDown": 28,
                              "FixtureSphereHemi": 12, "FixtureSphereSquash": 13, "FixtureSphereSlice": 12,
                              "FixtureSphereSliceHemi": 29, "FixtureGeoHemi": 30, "FixtureGeoHemiTetra": 6,
                              "FixtureCylinderSlice": 30, "FixtureCylinderSliceDown": 19, "FixtureConeSlice": 26,
                              "FixtureTubeSlice": 36, "FixtureTorusSlice": 60, None: 0},
               # boxes of 4 x 4 x 4 segments, a group per side; the Smooths' raised tops: auto smooth the box's
               # edges, prevent indirect two more, the bits none; the FFD nodes' TurboSmooth (Smooth Result) none
               "stack_deform": {"FixtureSmoothIndirectUVW": 50, "FixtureSmoothIndirectTurbo": 50,
                                "FixtureSmoothBitsUVW": 0, "FixtureSmoothBitsTurbo": 0,
                                "FixtureFFDPointsTurbo": 0, "FixtureFFDLatticeTurbo": 0, None: 48},
               # boxes of 2 x 2 x 2 segments, a group per side (its Edit Polys only move vertices); its Edit Meshes
               # are: FixtureEMeshDelete's hole opens two box edges (open: not sharp); FixtureEPolyTurbo's TurboSmooth
               # (Smooth Result) is converted above its Edit Poly and smooths every edge
               "stack_edits": {"FixtureEMeshDelete": 22, "FixtureEPolyTurbo": 0, None: 24},
               # the same boxes under a shared Edit Mesh and Edit Poly (applied): FixtureCtxEMeshA's deleted face
               # opens two box edges
               "stack_contexts": {"FixtureCtxEMeshA": 22, None: 24},
               # the folded grid under its Smooth (3ds Max's 9) and, its Smooth refused (prevent indirect smoothing
               # on a triangle mesh is open), in one group; the box with a dead vertex (its four faces gone: 24 less
               # the 6 edges at the hole) and the box with a deleted face (two box edges open), as in 3ds Max; else
               # boxes of 2 x 2 x 2 segments, and the Smooth's cylinder (3ds Max's 24)
               "stack_bases": {"FixtureBaseSmoothMesh": 9, "FixtureBaseSmoothMeshIndirect": 0,
                               "FixtureBaseEPolyDead": 18, "FixtureBaseEMeshPolyDelete": 22, None: 24},
               # boxes of 2 x 2 x 2 segments; the Smooth Sub nodes' Smooth acts on the selected faces alone, as
               # 3ds Max's (14 hard edges: between the selection's two sides and around it)
               "stack_select": {"FixtureSelPolyFaceSmoothSub": 14, "FixtureSelMeshFaceSmoothSub": 14, None: 24},
               # one-segment boxes, a group per side (the Material changes no edge); a TurboSmooth (Smooth Result) none,
               # whether the Material is above it unapplied (FixtureMatTurbo) or below it applied (FixtureMatUnderTurbo)
               "stack_material": {"FixtureMatTurbo": 0, "FixtureMatUnderTurbo": 0, None: 12},
               # boxes of 2 x 2 x 2 segments, a group per side; its Edit Meshes applied: 3ds Max's hard edges (its
               # sidecar's) where an edit changes them
               "stack_emesh": {"FixtureEMVertDelete": 20, "FixtureEMVertDeleteMove": 21, "FixtureEMWeld": 23,
                               "FixtureEMCollapse": 23, "FixtureEMDetach": 22, "FixtureEMExtrude": 38,
                               "FixtureEMChamfer": 27, "FixtureEMTess": 25, "FixtureEMMixedA": 18,
                               "FixtureEMMixedB": 18, "FixtureEMStacked": 19, None: 24},
               # boxes of 4 x 4 x 4 segments, a group per side (its FFDs move vertices alone); FixtureFFD3Turbo's
               # TurboSmooth (Smooth Result) none
               "stack_ffd": {"FixtureFFD3Turbo": 0, None: 48},
               # the same boxes; the plane: one group, no edge between two faces of different groups
               "stack_ffd_b": {"FixtureFFDFlat": 0, None: 48},
               # the same boxes; FixtureFFDBoxCorners of 6 x 6 x 6 segments
               "stack_ffd_c": {"FixtureFFDBoxCorners": 72, None: 48},
               # boxes of 2 x 2 x 2 segments, a group per side (its XForms move vertices alone); FixtureXFormTurbo's
               # TurboSmooth (Smooth Result) none
               "stack_xform": {"FixtureXFormTurbo": 0, None: 24},
               # boxes of 2 x 2 x 2 segments, a group per side, its Edit Polys applied (the sidecar's polygons and
               # groups): FixtureEPClearSmooth's two flat polygons harden three edges more, the deletes open a corner
               "stack_epoly": {"FixtureEPClearSmooth": 27, "FixtureEPDelete": 21, "FixtureEPDeleteMove": 21,
                               "FixtureEPDeleteKeep": 21, None: 24},
               # boxes of 2 x 2 x 2 segments, a group per side (its rest-pose modifiers change nothing at rest);
               # FixtureRestSkin's TurboSmooth (Smooth Result) above the Skin passed none
               "stack_rest": {"FixtureRestSkin": 0, None: 24},
               # boxes of 4 x 4 x 4 segments, a group per side (its Noises move positions alone)
               "stack_noise": 48,
               # grids of one group, smoothed; separate by smoothing groups the edges between the joined groups, a
               # Shell alone its rim
               "stack_smoothed": {"FixtureSmGroups": 3, "FixtureSmSmooth": 7, "FixtureSmShellOnly": 12, None: 0},
               "stack_smoothed_caps": 0,  # every node smoothed (Smooth Result)
               # boxes of 2 x 2 x 2 segments, a group per side (its FFDs move vertices alone)
               "stack_soft": 24,
               # boxes of 2 x 2 x 2 segments, a group per side (its Skins and Morphers passed)
               "stack_rest_b": 24,
               # the World fixtures: a floor of one polygon and a box each
               "environment_color": {"FixtureEnvColorFloor": 0, None: 12},
               "environment_vray_color": {"FixtureEnvVRayFloor": 0, None: 12},
               "environment_vray_map": {"FixtureEnvPicFloor": 0, None: 12},
               "environment_dome": {"FixtureEnvDomeFloor": 0, None: 12},
               "environment_wrapped": {"FixtureEnvWrapFloor": 0, None: 12},
               # boxes of 2 x 2 x 2 segments; the deletes open a corner, and a top polygon beside two box edges
               "stack_epoly_b": {"FixtureEPBBetween": 19, "FixtureEPBRecords": 21, None: 24},
               "daylight_vray": {"FixtureDayFloor": 0, None: 12}, "sun_lists": {"FixtureListFloor": 0, None: 12},
               "corona_environment": {"FixtureCrnDayFloor": 0, None: 12},
               # a box of groups 0 (one face), 1 and 6, and its proxies; the displaced boxes
               "proxies": {"FixtureDispVRay": 12, "FixtureDispCorona": 12, None: 9},
               # boxes with a group per side and a plane; below a TurboSmooth (Smooth Result): none
               "displacement_vray": {"FixtureDVMtlPlane": 0, "FixtureDVTurbo": 0, "FixtureDVRelTurbo": 0, None: 12},
               "displacement_vray_dense": 0,  # a plane
               # a box of groups 0 (one face), 1 and 6; its proxies hold a pyramid of no group too; an animated box with
               # a group per side; a plane
               "proxy_voxels": {"FixtureVoxSource": 9, "FixtureVoxFrames": 12, "FixtureVoxFramesAnim": 12,
                                "FixtureVoxCut": 0, None: 9 + 12},
               "corona_proxy": 9,  # the same groups; its proxies: what their file's normals make sharp
               # boxes with a group per side whose top is an element of its own (no edge at its rim), but one; a plane
               "displacement_corona": {"FixtureDCWelded": 12, "FixtureDCMtlPlane": 0, "FixtureDCTurbo": 0, None: 8},
               "displacement_corona_dense": 0,  # a plane
               "proxy_layouts": 9,  # a box of groups 0 (one face), 1 and 6, and its proxies
               # as SHARP_EDGES_PRIMITIVES of tests/unit/convert_scene_tables_support.py
               "primitives_2017": {"FixtureBox17": 36, "FixturePyramid17": 26, "FixtureSphere17": 143,
                                   "FixtureSphere17Slice": 29, "FixtureSphere17Squash": 10, "FixtureCylinder17": 22,
                                   "FixtureCylinder17Slice": 37, "FixtureCone17": 20, "FixtureCone17Slice": 48,
                                   "FixtureTube17": 36, "FixtureTube17Slice": 40, "FixtureTorus17": 91,
                                   "FixtureTorus17Slice": 60, "FixturePlane17": 0, "FixtureGeoSphere17": 0,
                                   "FixtureCBox17": 0, "FixtureCBox17Flat": 196, "FixtureCBox17Smooth": 0,
                                   "FixtureCCyl17": 36, "FixtureCCyl17Flat": 147, "FixtureCCyl17Smooth": 0,
                                   "FixtureCCyl17Slice": 200, None: 12},  # its boxes without segments
               # as SHARP_EDGES_CHAMFERS there; its box
               "parametric_objects": {"FixtureCBox": 0, "FixtureCBoxReal": 0, "FixtureCBoxFlat": 48,
                                      "FixtureCBoxSharp": 0, "FixtureCCyl": 0, "FixtureCCylSlice": 28,
                                      "FixtureCCylFlat": 63, "FixtureCCylSharp": 0, None: 12},
               "chamfers": {"FixtureCCylOne": 24, "FixtureCCylSliceDown": 24, "FixtureCCylSliceDownReal": 41,
                            "FixtureCCylWhole": 17, "FixtureCCylTurn": 20, "FixtureCCylHalfSlice": 20,
                            "FixtureCylinderTurn": 24, None: 0},
               # its ProBooleans: the edges the sidecar's smoothing groups make sharp; its box and its Booleans' boxes
               "compounds_helpers": {"FixtureProSubtract": 39, "FixtureProMixed": 42, None: 12}}
SHARP_EDGES_DEFAULT = 12
# the class directory's name of a placeholder (maxdrop_class) where it is not MAXScript's (the oracle's)
CLASS_NAMES = {"Targetobject": "Target", "Targetcamera": "Target",
               "BoneGeometry": "Bone",  # stack_rest: its bones
               "Boolean2": "Boolean", "Boolean3": "Boolean"}  # compounds_helpers: the older and the newer Boolean
# a GeoSphere and a Sphere not smoothed: no smoothing group, every face flat
FLAT_SHADED = {"FixtureGeoOcta", "FixtureSphere17"}
# the chamfer primitives with Smooth off
FLAT_SHADED.update({"FixtureCBoxFlat", "FixtureCCylFlat", "FixtureCBox17Flat", "FixtureCCyl17Flat", "FixtureCCyl17Slice"})
# meshes with some faces in no smoothing group (flat), as many as 3ds Max's: stack_emesh's extruded sides and a
# chamfer face (group 0)
PARTLY_FLAT = {"FixtureEMExtrude": 8, "FixtureEMChamfer": 1}
PARTLY_FLAT.update({"FixtureEPClearSmooth": 2})  # stack_epoly: its two polygons whose group was cleared
PARTLY_FLAT.update({"FixtureProxySource": 1})  # proxies: its face of group 0
PARTLY_FLAT.update({"FixtureVoxSource": 1})  # proxy_voxels: its face of group 0
PARTLY_FLAT.update({"FixtureProxy": 1, "FixtureProxyFlip": 1})  # the same face of their file
# that face and the pyramid's eight
PARTLY_FLAT.update({"FixtureVoxProxy" + k: 1 + 8 for k in ("", "A", "B", "AInst", "Flip")})
PARTLY_FLAT.update({"FixtureGeoSource": 1})  # corona_proxy: its face of group 0
# proxy_layouts: the face of group 0 of its box and of the two files
PARTLY_FLAT.update({"FixtureLayoutSource": 1, "FixtureLayoutOld": 1, "FixtureLayoutHidden": 1})
PARTLY_FLAT.update({"FixtureCone17Slice": 16})  # primitives_2017: Smooth off, all but its two cut planes
# primitives whose normals are not "away from the box center": a Plane's point up or down (by its sizes' signs), and
# a Box of width -12 keeps 3ds Max's faces, which point in
PLANE_NORMALS = {"FixturePlane": 1.0, "FixturePlaneDown": -1.0, "FixturePlaneReal": 1.0,
                 "FixtureShellPlane": 1.0,  # stack_shell's base plane (its Shell is a Solidify)
                 "FixtureEmitterSource": 1.0,  # vray_mesh_light's source
                 "FixtureBaseSmoothMesh": 1.0, "FixtureBaseSmoothMeshIndirect": 1.0,  # stack_bases' folded grids
                 "FixtureFFDFlat": 1.0,  # stack_ffd_b's plane (its FFD moves its vertices in the plane)
                 "FixtureCapPlane": 1.0}  # stack_smoothed_caps' plane
# stack_smoothed's grids (not its Box, Cylinder and Three)
PLANE_NORMALS.update({"FixtureSm" + k: 1.0 for k in (
    "Visible", "Quads", "QuadsTwo", "Nurms", "NurmsTwo", "Mixed", "Ngon", "Inner", "IDs", "Groups", "Seam", "OneSided",
    "Triangle", "TriangleOnly", "Ring", "None", "Smooth", "EditMesh", "EditMeshPoly", "EditPoly", "Shell", "ShellOnly",
    "Symmetry", "SymmetryCut", "SymmetryOnly", "Twice")})
# the floors of the World fixtures (environment_color to daylight_vray, corona_environment)
PLANE_NORMALS.update({p + "Floor": 1.0 for p in (
    "FixtureEnvColor", "FixtureEnvVRay", "FixtureEnvPic", "FixtureEnvDome", "FixtureDay",
    "FixtureCrnDay", "FixtureEnvWrap", "FixtureList")})  # sun_lists too
PLANE_NORMALS.update({"FixtureDVMtlPlane": 1.0, "FixtureDVPlane": 1.0})  # displacement_vray, displacement_vray_dense
PLANE_NORMALS.update({"FixtureVoxCut": 1.0})  # proxy_voxels: a plane
PLANE_NORMALS.update({"FixtureDCMtlPlane": 1.0, "FixtureDCPlane": 1.0})  # displacement_corona, displacement_corona_dense
PLANE_NORMALS.update({"FixturePlane17": 1.0})  # primitives_2017
INSIDE_OUT = {"FixtureBoxInside"}
# fixtures with a smoother over an Editable Mesh, whose triangles it joins
JOINED = {"stack_smoothed", "displacement_vray", "displacement_corona"}
# vray_lights (tools/fixtures/vray_lights.ms): watts of the rules source's ocbaby_exsVrayLightWatts, run in 3ds Max
# on each light; the factor MaxDrop changes them by (the disc in lm/m2/sr, measured against V-Ray; the double-sided
# plane's one side); the shape and size in meters the script made; the linear colors (the fixture is saved with the
# gamma off: swatches and the Kelvin curve decoded from sRGB); the object and light flags that are not the default
VRAY_LIGHT_WATTS = {"FixturePlane": 0.0527086444, "FixturePlaneInst": 0.0527086444, "FixturePlaneLm": 2.19619322,
                    "FixtureDisc": 0.00975400303, "FixtureSphere": 40.0, "FixtureSphereKelvin": 0.252661914,
                    "FixtureOff": 0.00439238735, "FixtureInvisible": 20.0, "FixtureTargeted": 25.0,
                    "FixtureDiscScaled": 0.00975400303,
                    "FixtureNoShadow": 15.0,  # by hand, not run in 3ds Max: in W the rules give the multiplier
                    # vray_dome (tools/fixtures/vray_dome.ms): the rules' watts by hand (W/m2/sr: pi m 4 pi r^2; W: m),
                    # which V-Ray's X-scale rule leaves as they are for these scales
                    "FixtureSphereTall": math.pi * 2.0 * 4.0 * math.pi * 0.005 ** 2, "FixtureSphereWide": 40.0,
                    "FixtureSphereWideInst": 40.0}
# the scaled disc: its area times 2 x 1.5, as V-Ray lights it (measured)
VRAY_LIGHT_POWER = {"FixtureDisc": 4.0 / math.pi, "FixturePlaneLm": 0.5, "FixtureDiscScaled": 4.0 / math.pi * 3.0}
VRAY_LIGHT_SHAPES = {"FixturePlane": ('AREA', 'RECTANGLE', 0.04, 0.02, 0.0),
                     "FixturePlaneInst": ('AREA', 'RECTANGLE', 0.04, 0.02, 0.0),
                     "FixturePlaneLm": ('AREA', 'RECTANGLE', 0.03, 0.03, 0.0),
                     "FixtureDisc": ('AREA', 'DISK', 0.03, 0.0, 0.0), "FixtureSphere": ('POINT', None, 0.0, 0.0, 0.005),
                     "FixtureSphereKelvin": ('POINT', None, 0.0, 0.0, 0.008),
                     "FixtureOff": ('AREA', 'RECTANGLE', 0.02, 0.02, 0.0), "FixtureInvisible": ('AREA', 'DISK', 0.02,
                                                                                               0.0, 0.0),
                     "FixtureTargeted": ('AREA', 'RECTANGLE', 0.02, 0.01, 0.0),
                     "FixtureDiscScaled": ('AREA', 'DISK', 0.03, 0.0, 0.0),
                     "FixtureNoShadow": ('AREA', 'RECTANGLE', 0.02, 0.02, 0.0),
                     # vray_dome: radius 5 mm times the X scale (1, 2, 1), whatever the Y and Z scale
                     "FixtureSphereTall": ('POINT', None, 0.0, 0.0, 0.005),
                     "FixtureSphereWide": ('POINT', None, 0.0, 0.0, 0.01),
                     "FixtureSphereWideInst": ('POINT', None, 0.0, 0.0, 0.005)}
VRAY_LIGHT_COLORS = {"FixturePlane": (1.0, 0.57758, 0.304987), "FixturePlaneInst": (1.0, 0.57758, 0.304987),
                     "FixtureDisc": (0.187821, 0.351533, 1.0), "FixtureDiscScaled": (0.187821, 0.351533, 1.0),
                     "FixtureSphereKelvin": (1.0, 0.5304, 0.265643)}
VRAY_LIGHT_FLAGS = {"FixtureInvisible": (False, True, False, 0.5, 0.0)}  # camera, diffuse, glossy, factors
VRAY_NO_SHADOWS = {"FixtureNoShadow"}  # the VRayLights whose own Cast shadows is off (V-Ray's default on)
# cameras (tools/fixtures/cameras.ms): Blender's shift (image widths) and sensor where they are not 0 and 36 mm
CAMERA_SHIFTS = {"CamPhysShift": (-0.1, 0.15), "CamVRayShift": (-0.1, -0.25)}
CAMERA_SENSORS = {"CamVRayTarget": 30.0}
# depth of field on (meters, f-stop): cameras.ms's two at their distance to their target, exposure.ms's FixturePhysDof
# at its specified focus distance
CAMERA_DOF = {"CamPhysShift": (2.92232784, 8.0), "CamVRayShift": (2.51793566, 8.0), "FixturePhysDof": (2.5, 2.8)}
# the scene camera's exposure in stops (docs/FORMAT.md, "Cameras", "In Blender"): exposure.ms's FixtureExpPhysical
# (None: Corona's, the file has no camera; "Corona lights, measured": corona_lights' Simple Exposure,
# corona_environment's Photographic Exposure, log2(5.6917 x 400 / 125 / 5.6^2))
SCENE_EXPOSURE = {"exposure": ("FixtureExpPhysical", -2.3308), "corona_lights": (None, 1.5),
                  "corona_environment": (None, -0.7839),
                  "exposure_control": ("FixtureCtlManual", 0.8964),  # under the Physical Camera Exposure Control
                  "exposure_vray": ("FixtureVEFree", -0.6515)}  # under V-Ray's, as its picked camera
FOV_TOLERANCE = 0.05  # degrees
KEPT_SIZE = (1234, 567, 50)  # the scene's render size before each import (empty_scene)
KEPT_EXPOSURE = -0.25  # the scene's view exposure before each import (empty_scene), kept by a scene camera without one
USER_WORLD = "UserWorld"  # the scene's World before each import (empty_scene)
# meshes a fixture leaves without a material: the mesh lights' sources (vray_dome, vray_mesh_light) and the extruded
# Text of parametric_objects
BARE_MESHES = {"FixtureMeshSource", "FixtureEmitterSource", "FixtureTextExtrude"}
# parametric_objects' chamfer primitives
BARE_MESHES.update({"FixtureCBox" + k for k in ("", "Real", "Flat", "Sharp")})
BARE_MESHES.update({"FixtureCCyl" + k for k in ("", "Slice", "Flat", "Sharp")})
# sun_lists'
BARE_MESHES |= {"FixtureListFloor", "FixtureListPlate", "FixtureListPost"}
# chamfers' (its Cylinder has a material)
BARE_MESHES.update({"FixtureCBox" + k for k in ("Segs", "Five", "Down", "DownReal", "Limit", "Past", "Thin", "Turbo")})
BARE_MESHES.update({"FixtureCCyl" + k for k in (
    "Down", "DownReal", "Real", "One", "SliceDown", "SliceDownReal", "Whole", "Turn", "Round", "Half", "HalfSlice",
    "Turbo")})
BARE_MESHES.update({"FixtureVRayPlane", "FixtureVRayPlaneBare", "FixtureProMixed"})  # compounds_helpers
# mesh lights (tools/fixtures/vray_mesh_light.ms, vray_dome.ms): the radiance in W/m2/sr by hand (docs/FORMAT.md,
# "VRayLight": default units m 1500 / (683 pi); W m / (pi a), a double-sided one over 2 a; lm m / (683 pi a); a the
# object-space mesh area), the world box of the emitter's mesh in file units from the scripts (the source's mesh at
# the light's place: its position, turn, scale and object offset), double-sided, flip, camera, shadow, diffuse, glossy.
# The box is the mesh's below the modifiers on the emitter (EMITTER_SOLIDIFY: FixtureEmitterOwn's Shell, in file units)
EMITTER_SOLIDIFY = {"FixtureEmitterOwn": 2.0}
EMITTER_SHELLED = 760.0  # FixtureEmitterOwn's evaluated area in file units squared (EMITTER_RADIANCE)
EMITTER_RADIANCE = {"FixtureEmitter": 2.0 * 1500.0 / (683.0 * math.pi),
                    "FixtureEmitterW": 5.0 / (2.0 * math.pi * 0.0008),
                    "FixtureEmitterOwn": 100.0 / 683.0 / (math.pi * 0.00076),  # the 30 x 10 plane under a 2 mm
                    # Shell: both surfaces and the rim, 2 x 300 + 80 x 2 mm^2
                    "FixtureMeshLight": 10.0 / (math.pi * 0.0016),
                    "FixtureCrnCyl": 5.0}  # corona_lights: a cylinder CoronaLight in the default unit, its intensity
EMITTER_BOXES = {"FixtureEmitter": ((-20.0, -10.0, 50.0), (20.0, 10.0, 50.0)),
                 "FixtureEmitterW": ((60.0, -10.0, 50.0), (140.0, 10.0, 50.0)),
                 "FixtureEmitterOwn": ((-80.0 - 15.0 * math.cos(math.radians(30.0)) - 2.5,
                                        -7.5 - 5.0 * math.cos(math.radians(30.0)), 40.0),
                                       (-80.0 + 15.0 * math.cos(math.radians(30.0)) + 2.5,
                                        7.5 + 5.0 * math.cos(math.radians(30.0)), 40.0)),
                 "FixtureMeshLight": ((-10.0, -70.0, 50.0), (10.0, -50.0, 60.0)),
                 # radius 4, height 40 from the light up, a corner of its 16 on +X
                 "FixtureCrnCyl": ((596.0, -4.0, 1000.0), (604.0, 4.0, 1040.0))}
EMITTER_FLAGS = {"FixtureEmitter": (False, False, True, True, True, True),
                 "FixtureEmitterW": (True, True, False, False, True, True),
                 "FixtureEmitterOwn": (False, False, True, True, True, False),
                 "FixtureMeshLight": (False, False, True, True, True, True),
                 "FixtureCrnCyl": (False, False, True, False, True, True)}

# lights_standard, lights_photometric (tools/fixtures/*.ms) and lookat's target spot: Blender's light type, spot
# size in degrees and blend, and the watts of the rules (docs/FORMAT.md, "Standard and photometric lights") from
# what the scripts set: a point or spot light 4 pi I / 683 W for I cd (a standard light's I = 1500 multiplier d^2,
# d the decay start or 1 m), a diffuse one pi I / 683, a standard Direct 1500 multiplier / 683 W/m^2, a VRaySun
# 1500 / 683 x its multiplier x the brightest channel of STOCK_SUNS, a VRayIES lm / 683
_CD, _LAMBERT = 4.0 * math.pi / 683.0, math.pi / 683.0
def _blend(falloff, hotspot):
    """Blender's spot blend whose full intensity ends at the hotspot (Blender blends in cosine space)."""
    edge = math.cos(math.radians(falloff) / 2.0)
    return (math.cos(math.radians(hotspot) / 2.0) - edge) / (1.0 - edge)


def _corona(kind, intensity, area):
    """A CoronaLight in the default unit."""
    return kind, 0.0, 0.0, math.pi * intensity * area


_WEB = (170.0, _blend(170.0, 100.0))


def _corona_day(height, turbidity):
    """W/m^2 of a realistic CoronaSun between 20 and 5 degrees high under a CoronaSky (docs/FORMAT.md, "Corona lights,
    measured"): ln E linear in the air mass between the two rows, dimmed from turbidity 2.5."""
    near, mass, far = (1.0 / (math.sin(math.radians(h)) + 0.50572 * (h + 6.07995) ** -1.6364)
                       for h in (20.0, height, 5.0))
    return tuple(math.exp(math.log(a) + (mass - near) / (far - near) * math.log(b / a) - k * mass * (turbidity - 2.5))
                 for a, b, k in zip((112.1, 83.78, 55.99), (29.38, 13.09, 2.906), (0.0757, 0.0966, 0.129)))


CRN_DAY = _corona_day(19.996, 3.5)  # FixtureCrnDaySun: the oracle's Z axis, in the thousandths MaxDrop keeps
# the pixel of a white surface facing each VRaySun at multiplier 1, by hand between the rows of docs/FORMAT.md,
# "Daylight, measured" (sky model 4): 54.204 degrees high (60 and 50), 15.008 (20 and 15); a
# color of STOCK_COLORS times it. A CoronaSun's row is W/m^2: only the ratios of a row are used for the color
STOCK_SUNS = {"StdSun": (77.338588, 63.445204, 54.027816), "FixtureSkySun": (77.338588, 63.445204, 54.027816),
              "FixtureDaySun": (50.32344, 33.863184, 21.373296),
              "FixtureCrnDaySun": CRN_DAY}
STOCK_LIGHTS = {
    "StdOmni": ('POINT', 0.0, 0.0, 2250.0 * _CD), "StdOmniInst": ('POINT', 0.0, 0.0, 2250.0 * _CD),
    "StdOmniSquare": ('POINT', 0.0, 0.0, 1920.0 * _CD), "StdOmniInverse": ('POINT', 0.0, 0.0, 375.0 * _CD),
    "StdOmniNegative": ('POINT', 0.0, 0.0, 0.0), "StdOmniNoDiffuse": ('POINT', 0.0, 0.0, 1500.0 * _CD),
    "StdOmniAmbient": ('POINT', 0.0, 0.0, 750.0 * _CD), "StdSpot": ('SPOT', 50.0, _blend(50.0, 30.0), 4500.0 * _CD),
    "StdSpotRect": ('SPOT', 45.0, _blend(45.0, 40.0), 1500.0 * _CD),
    "StdTargetSpot": ('SPOT', 60.0, _blend(60.0, 20.0), 3000.0 * _CD),
    "StdTargetDirect": ('SUN', 0.0, 0.0, 1500.0 * 0.8 / 683.0), "StdDirect": ('SUN', 0.0, 0.0, 1500.0 * 1.2 / 683.0),
    "StdSun": ('SUN', 0.0, 0.0, 0.5 * 77.338588 * 1500.0 / 683.0),
    "FixtureSpot": ('SPOT', 45.0, _blend(45.0, 43.0), 1500.0 * _CD),
    "PhPoint": ('POINT', 0.0, 0.0, 1200.0 * _CD), "PhPointInst": ('POINT', 0.0, 0.0, 1200.0 * _CD),
    "PhSpot": ('SPOT', 70.0, _blend(70.0, 40.0), 1000.0 * _CD), "PhRect": ('AREA', 0.0, 0.0, 800.0 * _LAMBERT),
    "PhDisc": ('AREA', 0.0, 0.0, 500.0 * _LAMBERT), "PhLine": ('AREA', 0.0, 0.0, 300.0 * _LAMBERT),
    "PhSphere": ('POINT', 0.0, 0.0, 900.0 * _CD), "PhCylinder": ('POINT', 0.0, 0.0, 700.0 * _CD),
    "PhWeb": ('SPOT',) + _WEB + (400.0 * _CD,), "PhOff": ('POINT', 0.0, 0.0, 1000.0 * _CD),
    "IesPower": ('SPOT',) + _WEB + (1500.0 / 683.0,), "IesOverride": ('SPOT',) + _WEB + (300.0 / 683.0,),
    "PhTPoint": ('POINT', 0.0, 0.0, 100.0 * _CD), "PhTLine": ('POINT', 0.0, 0.0, 100.0 * _CD),
    "PhTRectangle": ('POINT', 0.0, 0.0, 100.0 * _CD), "PhTSphere": ('POINT', 0.0, 0.0, 100.0 * _CD),
    "PhTCylinder": ('POINT', 0.0, 0.0, 100.0 * _CD),
    "FixtureSkySun": ('SUN', 0.0, 0.0, 0.8 * 77.338588 * 1500.0 / 683.0),
    "FixtureDaySun": ('SUN', 0.0, 0.0, 0.6 * 50.32344 * 1500.0 / 683.0),  # daylight_vray
    # corona_lights, corona_environment: docs/FORMAT.md, "Corona lights, measured": pi I A in the default unit, I / 683
    # in lm, pi I / 683 in cd, I A / 683 in lx; A of a disk that of its 16-sided polygon; the turned one scaled 2, 1, 1
    "FixtureCrnSphere": _corona('POINT', 10.0, 4.0 * math.pi * 0.005 ** 2),
    "FixtureCrnInst": _corona('POINT', 10.0, 4.0 * math.pi * 0.005 ** 2),
    "FixtureCrnRect": _corona('AREA', 20.0, 0.03 * 0.02),
    "FixtureCrnDisk": _corona('AREA', 15.0, 8.0 * math.sin(math.pi / 8.0) * 0.008 ** 2),
    "FixtureCrnUnit1": ('AREA', 0.0, 0.0, 100.0 / 683.0), "FixtureCrnUnit2": ('AREA', 0.0, 0.0, 800.0 * _LAMBERT),
    "FixtureCrnUnit3": ('AREA', 0.0, 0.0, 50.0 * 0.0004 / 683.0), "FixtureCrnKelvin": _corona('AREA', 12.0, 0.0004),
    "FixtureCrnTex": _corona('AREA', 8.0, 0.0004),
    # directionality 0.7: the flux of the measured rows 0.5 and 0.75, linear between them
    "FixtureCrnDir": _corona('AREA', 9.0, 0.0004 * (2.905 + 2.927) / 2.0 / 1.45),
    "FixtureCrnIes": _corona('POINT', 7.0, 4.0 * math.pi * 0.005 ** 2),
    "FixtureCrnHidden": _corona('AREA', 6.0, 0.0004), "FixtureCrnTwoSided": _corona('AREA', 4.0, 0.0004),
    "FixtureCrnOff": _corona('AREA', 3.0, 0.0004), "FixtureCrnTargeted": _corona('AREA', 2.0, 0.0004),
    "FixtureCrnTurned": _corona('AREA', 11.0, 0.0008), "FixtureCrnDayLight": _corona('AREA', 5.0, 0.4 * 0.3),
    "FixtureCrnSun": ('SUN', 0.0, 0.0, 0.5 * 39.577 * math.pi), "FixtureCrnDaySun": ('SUN', 0.0, 0.0, 0.8 * CRN_DAY[0]),
    "FixtureVEOmni": ('POINT', 0.0, 0.0, 1500.0 * _CD)}  # exposure_vray
# swatches (0..255, decoded from sRGB: the fixtures are saved with the gamma off), the Kelvin colors 3ds Max computed
# with the rules source's ocbaby_exsKelvinRGB; white when not listed
STOCK_COLORS = {"StdOmni": (255, 200, 150), "StdOmniInst": (255, 200, 150), "StdSpot": (120, 160, 255),
                "StdDirect": (255, 240, 220), "StdSun": (255, 230, 200), "PhOff": (255, 128, 0),
                "PhPoint": (255, 177.2, 109.917), "PhPointInst": (255, 177.2, 109.917),
                "IesOverride": (255, 205.816, 166.081),
                "FixtureSkySun": (255, 240, 210),
                "FixtureCrnSphere": (255, 220, 200), "FixtureCrnInst": (255, 220, 200),
                "FixtureCrnRect": (200, 220, 255), "FixtureCrnDisk": (220, 255, 200),
                "FixtureCrnCyl": (255, 255, 200),  # an emitter
                "FixtureCrnDayLight": (255, 220, 180), "FixtureCrnSun": (255, 200, 150),
                "FixtureCrnKelvin": (255, 189.906866, 122.381077)}  # 1, 0.5144, 0.1959 linear: Corona's 3200 K
STOCK_GREY = ("StdOmniSquare", "StdOmniInverse", "StdOmniNegative", "StdOmniNoDiffuse", "StdOmniAmbient",
              "StdSpotRect", "StdTargetSpot", "StdTargetDirect", "FixtureSpot")  # a standard light's default 180
STOCK_FLAGS = {"StdOmniNoDiffuse": (True, False, True, 0.0, 1.0), "StdSpotRect": (True, True, False, 1.0, 0.0),
               "PhCylinder": (True, True, False, 1.0, 0.0), "IesOverride": (True, True, False, 1.0, 0.0),
               "FixtureCrnHidden": (False, True, False, 1.0, 0.0), "FixtureCrnSun": (True, True, False, 1.0, 0.0)}
STOCK_NO_TRANSMISSION = {"FixtureCrnHidden"}  # not visible in refractions
# the stock lights that cast shadows (Light.use_shadow): a light MAXScript makes has them off, the scripts switch these
# on; a VRayIES has them on but IesOverride; a VRaySun and Corona's lights have no switch
STOCK_SHADOWS = {"StdOmni", "StdOmniInst", "StdSpot", "StdTargetDirect", "StdSun", "PhPoint", "PhPointInst",
                 "PhSpot", "IesPower",
                 "FixtureSkySun", "FixtureDaySun"} | {name for name in STOCK_LIGHTS if name.startswith("FixtureCrn")}
# sun_lists: suns of multiplier 1 at the zenith; the lists, by its script: (include, light, shadows, the objects that count)
SUN_LISTS = {"FixtureSunPlain": None, "FixtureSunGone": None,
             "FixtureSunShadow": (False, False, True, {"FixtureListPlate"}),
             "FixtureSunLight": (False, True, False, {"FixtureListPlate"}),
             "FixtureSunBoth": (False, True, True, {"FixtureListPlate", "FixtureListGroup", "FixtureListPost"}),
             "FixtureSunOnly": (True, True, False, {"FixtureListGroup", "FixtureListPost"}),
             "FixtureSunCast": (True, False, True, {"FixtureListFloor"}), "FixtureSunNone": (True, True, True, set())}
STOCK_SUNS.update(dict.fromkeys(SUN_LISTS, (80.39, 66.54, 58.52)))
STOCK_LIGHTS.update(dict.fromkeys(SUN_LISTS, ('SUN', 0.0, 0.0, 80.39 * 1500.0 / 683.0)))
STOCK_SHADOWS |= set(SUN_LISTS)
# hollow: a tube's inner side and a torus's inner half face the box center; closed, they enclose a positive volume
# the oracle's base_class_id of the primitives MaxDrop builds (convert/primitives/)
PRIMITIVE_CLASSES = {("0x00000010", "0x00000000"), ("0x00000011", "0x00000000"), ("0x00000012", "0x00000000"),
                     ("0x00000020", "0x00000000"), ("0xa86c23dd", "0x00000000"), ("0x00007b21", "0x00000000"),
                     ("0x00000000", "0x00007f9e"), ("0x081f1dfc", "0x77566f65"), ("0x76bf318a", "0x4bf37b10"),
                     ("0x1ad73f40", "0x48ea0f97"), ("0x7b9a546e", "0x21a446a1")}  # ChamferBox, ChamferCyl
# closed meshes checked by their volume: tubes and tori have no inside point, a Slice's cut planes run through the
# axis (beside the box center), a chopped hemisphere has a ring of flat faces; stack_epoly's FixtureEPScale leans (its
# Edit Poly scales the top about the world origin: four +x sides face the box center, as in 3ds Max's mesh)
HOLLOW = {"FixtureTube", "FixtureTubeSwap", "FixtureTubeDown", "FixtureTorus", "FixtureTorusOdd", "FixtureSphereHemi",
          "FixtureSphereSquash", "FixtureSphereSlice", "FixtureSphereSliceHemi", "FixtureGeoHemi",
          "FixtureGeoHemiTetra", "FixtureCylinderSlice", "FixtureCylinderSliceDown", "FixtureConeSlice",
          "FixtureTubeSlice", "FixtureTorusSlice", "FixtureEPScale"}
HOLLOW.update({"FixtureCap" + k for k in ("Tube", "TubeSlice", "TubeSliceTwo", "TubeSliceDown", "Torus",
                                          "TorusSlice")})  # stack_smoothed_caps' tubes and tori
HOLLOW.update({"FixtureVoxProxy" + k for k in ("", "A", "B", "AInst", "Flip")})  # a box, a sphere and a pyramid
HOLLOW.update({"Fixture" + k for k in ("Sphere17Slice", "Sphere17Squash", "Cylinder17Slice", "Cone17Slice", "Tube17",
                                       "Tube17Slice", "Torus17", "Torus17Slice")})  # primitives_2017
HOLLOW.update({"FixtureCCylSlice", "FixtureCCyl17", "FixtureCCyl17Slice"})  # sliced ChamferCyls
HOLLOW.update({"FixtureCCyl" + k for k in ("SliceDown", "SliceDownReal", "Whole", "Turn", "HalfSlice", "Turbo")})
HOLLOW.update({"FixtureCylinderTurn"})  # a Cylinder's slice of a whole turn: its cut planes meet on the axis
HOLLOW.update({"FixtureProSubtract", "FixtureProMixed"})  # boxes cut by and joined with others
HOLLOW.update({"FixtureBoolUnion", "FixtureBoolIntersect", "FixtureBoolSubtract", "FixtureBoolReverse",
               "FixtureBoolNested"})  # the box each carries: the oracle's box is the result's
# faces that face the box center, as in 3ds Max's mesh, where every other face points out: stack_contexts' node B, whose
# Edit Mesh lifts a bottom corner by [3.23205, 1.59808, 4] (its object space; the sidecar's vertices within 1e-4)
FACING_IN = {"FixtureCtxEMeshB": 1, "FixtureCtxEMeshUVWB": 1}
# stack_emesh (its sidecar's mesh gives the same): FixtureEMFlip's flipped face, FixtureEMExtrude's two extruded sides
# toward the box's axis (four triangles)
FACING_IN.update({"FixtureEMFlip": 1, "FixtureEMExtrude": 4})
FACING_IN.update({"FixtureEPFlip": 1})  # stack_epoly: its flipped polygon (the sidecar's mesh gives the same)
# stack_ffd_b: FixtureFFDBoxFalloff's lattice turned and all vertices deformed bend four faces toward the box's
# centre (3ds Max's mesh in its sidecar: seven of its triangles)
FACING_IN.update({"FixtureFFDBoxFalloff": 4})
# stack_ffd_c: all vertices deformed bend faces of FixtureFFDBoxAll (nine) and FixtureFFDCylAll (seven) toward the
# box's centre (3ds Max's mesh in its sidecar: 20 and 10 of its triangles)
FACING_IN.update({"FixtureFFDBoxAll": 9, "FixtureFFDCylAll": 7})
# stack_smoothed: three triangles on one edge through the middle of their box, the two joined ones facing up
FACING_IN.update({"FixtureSmThree": 2})
FACING_IN.update({"FixtureEPBRecords": 1})  # stack_epoly_b: its flipped polygon
# chamfers: the box of 0.008 grows by 0.001 all round, so its fillets' quads fold over (3ds Max's mesh in its sidecar: 64
# of its triangles)
FACING_IN.update({"FixtureCBoxThin": 32})
# extrude (Generate Mapping Coords on two nodes); sharp edges: the vertical edges at corner knots, one per level, and
# both rims of every capped outline; V - E + F: a solid 2, one with a round tunnel 0, a ring and its island 0 + 2
EXTRUDE_UV_LAYERS = {"FixtureExtRect": ["UVMap"], "FixtureExtAdaptive": ["UVMap"],
                     "FixtureUVWExtrude": ["UVMap"],  # uvwmap: no mapping from the Extrude, the UVW Map's
                     "FixturePieRevExt": ["UVMap"], "FixturePieRevWrapExt": ["UVMap"], "FixturePieExt": ["UVMap"],
                     "FixtureArcRevExt": ["UVMap"], "FixtureClockwiseExt": ["UVMap"], "FixtureHoleExt": ["UVMap"],
                     "FixtureShellUnderSymExtrude": ["UVMap"],
                     "FixtureExtDownStart": ["UVMap"], "FixtureExtDownEndReal": ["UVMap"],
                     "FixtureCapExtMorph": ["UVMap"], "FixtureCapExtHole": ["UVMap"], "FixtureCapExtGrid": ["UVMap"],
                     "FixtureCapExtGridHole": ["UVMap"], "FixtureCapExtCircle": ["UVMap"],
                     "FixtureCapExtDown": ["UVMap"], "FixtureCapExtGridDown": ["UVMap"],
                     "FixtureCapExtIslands": ["UVMap"], "FixtureCapExtGridIslands": ["UVMap"],
                     "FixtureTextExtrude": ["UVMap"]}
EXTRUDE_SHARP_EDGES = {"FixtureExtRect": 16, "FixtureExtL": 18, "FixtureExtHole": 68, "FixtureExtIsland": 36,
                       "FixtureExtOpen": 0, "FixtureExtMirror": 72, "FixtureExtAdaptive": 256,
                       "FixtureExtShapeIDs": 41, "FixtureExtShapeIDsRect": 12, "FixtureUVWExtrude": 12,
                       "FixtureExtGrid": 36, "FixtureExtGridCircle": 16,
                       "FixturePieRevExt": 52, "FixturePieRevWrapExt": 52, "FixturePieExt": 52,
                       "FixtureArcRevExt": 0, "FixtureClockwiseExt": 16, "FixtureHoleExt": 72,
                       # stack_shell: an open Line's two corner columns and the rim the Shell above hardens (top and
                       # bottom, not the ends on the Symmetry's plane, which its Mirror welds below the Shell)
                       "FixtureShellUnderSymExtrude": 8,
                       "FixtureExtDownStart": 16, "FixtureExtDownEndReal": 12,
                       "FixtureESplExtrude": 12,  # stack_edits: a Rectangle under an Edit Spline
                       # stack_bases: the Rectangle of one segment under an Edit Mesh: its moves refused (its caps'
                       # triangles), a side face deleted (a corner column and a rim edge open, as in 3ds Max) or
                       # given an ID
                       "FixtureBaseEMeshExtrudeVerts": 12, "FixtureBaseEMeshExtrudeDelete": 10,
                       "FixtureBaseEMeshExtrudeMatID": 12,
                       # stack_smoothed_caps: below a TurboSmooth (Smooth Result): none
                       "FixtureCapExtMorph": 0, "FixtureCapExtHole": 0, "FixtureCapExtGrid": 0,
                       "FixtureCapExtGridHole": 0, "FixtureCapExtCircle": 0, "FixtureCapExtDown": 0,
                       "FixtureCapExtGridDown": 0, "FixtureCapExtIslands": 0, "FixtureCapExtGridIslands": 0,
                       "FixtureTextExtrude": 135,  # parametric_objects: the letters A, I and O
                       "FixtureMatExtrude": 12}  # stack_material: a Rectangle extruded to a closed box
EXTRUDE_EULER = {"FixtureExtRect": 2, "FixtureExtL": 2, "FixtureExtHole": 0, "FixtureExtIsland": 2,
                 "FixtureExtOpen": None, "FixtureExtMirror": 2, "FixtureExtAdaptive": 2, "FixtureExtShapeIDs": 0,
                 "FixtureExtShapeIDsRect": 2, "FixtureUVWExtrude": 2, "FixturePieRevExt": 2,
                 "FixtureExtGrid": 0, "FixtureExtGridCircle": None,  # grid caps: a holed solid; one cap
                 "FixturePieRevWrapExt": 2, "FixturePieExt": 2, "FixtureArcRevExt": None, "FixtureClockwiseExt": 2,
                 "FixtureHoleExt": 0, "FixtureShellUnderSymExtrude": None,
                 "FixtureExtDownStart": None, "FixtureExtDownEndReal": None,  # one cap each
                 "FixtureESplExtrude": 2,
                 # stack_bases: the extrusion below the Edit Mesh, its side quads cut in two; a side face deleted
                 "FixtureBaseEMeshExtrudeVerts": 2, "FixtureBaseEMeshExtrudeDelete": None,
                 "FixtureBaseEMeshExtrudeMatID": 2,
                 # stack_smoothed_caps: the base meshes, caps joined (the holed ones kept: a hole through each)
                 "FixtureCapExtMorph": 2, "FixtureCapExtHole": 0, "FixtureCapExtGrid": 2, "FixtureCapExtGridHole": 0,
                 "FixtureCapExtCircle": None, "FixtureCapExtDown": 2, "FixtureCapExtGridDown": 2,
                 "FixtureCapExtIslands": 4, "FixtureCapExtGridIslands": 4,
                 "FixtureTextExtrude": 2,  # parametric_objects: A and O 0 each (a hole), I 2
                 "FixtureMatExtrude": 2}  # stack_material: a closed box
# stack_bases: the extrusion under an Edit Mesh whose moves are refused (3ds Max's triangles of the caps are not
# known), the oracle's values after it: the checks it changes (the moved vertices the box)
EXTRUDE_BELOW_EDITS = {"FixtureBaseEMeshExtrudeVerts": {"box"}}
# Edit Splines refused: the base shape is built (none since stack_contexts' are applied under their turned contexts)
EDIT_SPLINE_REFUSED = set()
# stack_bases: an Editable Poly with a dead vertex (and its four faces): the oracle's base counts count them, the mesh
# and 3ds Max's evaluated one not
LIVE_COUNTS = {"FixtureBaseEPolyDead": (25, 20)}
# (vertices, faces) of each proxy whose file is beside the scene (proxies, proxy_voxels, corona_proxy, proxy_layouts),
# from the sidecars' meshes: the oracle has no base mesh of a proxy
PROXY_COUNTS = {"FixtureProxy": (8, 12), "FixtureProxyFlip": (8, 12), "FixtureVoxFrames": (8, 12),
                "FixtureVoxFramesAnim": (8, 12), "FixtureVoxCut": (40, 48)}
PROXY_COUNTS.update({"FixtureVoxProxy" + k: (40, 68) for k in ("", "A", "B", "AInst", "Flip")})
PROXY_COUNTS.update({"FixtureGeo" + k: (8, 12) for k in ("Proxy", "Inches", "Millimeters", "Anim", "Pair", "PairInst")})
PROXY_COUNTS.update({"FixtureLayoutOld": (8, 12), "FixtureLayoutHidden": (8, 12)})
# (vertices, faces) of the stored results of compounds_helpers' ProBooleans, from the sidecar as well
COMPOUND_COUNTS = {"FixtureProSubtract": (26, 56), "FixtureProMixed": (28, 52)}
# compounds_helpers' older Booleans: the operation of each Boolean modifier, the object's own first, then its operands'
# (checks_booleans.py), and (vertices, faces) of the box each carries
BOOLEANS = {"FixtureBoolUnion": ('UNION',), "FixtureBoolIntersect": ('INTERSECT',),
            "FixtureBoolSubtract": ('DIFFERENCE',), "FixtureBoolReverse": ('DIFFERENCE',),
            "FixtureBoolNested": ('DIFFERENCE', 'UNION')}
COMPOUND_COUNTS.update({name: (8, 6) for name in BOOLEANS})
BARE_MESHES.update(BOOLEANS)
# (vertices, faces, side in meters) of the squares compounds_helpers' VRayPlanes are built as (checks_objects.check_plane):
# the oracle has no counts, and its box is that of their icons
PLANE_COUNTS = {"FixtureVRayPlane": (4, 1, 100.0), "FixtureVRayPlaneBare": (4, 1, 100.0)}
# of an animated file: the oracle's box is that of the frame V-Ray plays at frame 0, the import builds the file's first
PLAYED_PROXIES = {"FixtureVoxFrames", "FixtureVoxFramesAnim"}
# the proxies that show one file with one flip and scale: objects of their own in 3ds Max, one mesh here
ONE_FILE_PROXIES = [{"FixtureVoxProxy", "FixtureVoxProxyA", "FixtureVoxProxyB", "FixtureVoxProxyAInst"},
                    {"FixtureVoxFrames", "FixtureVoxFramesAnim"},
                    {"FixtureGeoProxy", "FixtureGeoAnim", "FixtureGeoPair", "FixtureGeoPairInst"}]
# the nodes under an approximated Noise (convert/stackeval/noise.py), from tools/fixtures/stack_noise.ms: the Noise's
# reach per axis in file units, its strength (|N| < 1), with fractal times the sum of the octave weights 2^(-i H).
# MaxDrop's pattern is not 3ds Max's: such a node's counts and layout are compared exactly, each side of its world
# box within this reach, never a vertex (tests/unit/stackeval_support.py holds the same table)
_XYZ = (4.0, 3.0, 5.0)
NOISE_REACH = {name: _XYZ for name in ("FixtureNoiseXYZ", "FixtureNoiseSeed", "FixtureNoiseScale", "FixtureNoiseGizmo",
                                       "FixtureNoiseCenter", "FixtureNoiseUVW")}
NOISE_REACH["FixtureNoiseZ"] = (0.0, 0.0, 5.0)
NOISE_REACH["FixtureNoiseFractal"] = tuple(v * sum(2.0 ** (-i * (1.0 - 0.3)) for i in range(4)) for v in _XYZ)
VALUE_TOLERANCE = 1e-4
SPECULAR_LEVEL = 0.5  # the IR's specular is a reflection weight: 1 is Blender's Specular IOR Level 0.5
TWIN_LABEL, WEIGHT_LABEL = "Without reflection", "Reflection weight"  # a weight between 0 and 1 (maxdrop-em3.119)
MIRROR_LABEL = "Mirror reflection"  # the metal (white, or tinted) of a weight without Fresnel (maxdrop-em3.120)
MIRROR_INPUTS = {"Metallic": 1.0, "Base Color": (1.0, 1.0, 1.0, 1.0), "Specular IOR Level": SPECULAR_LEVEL}
REFRACTION_LABEL = "Refraction without reflection"  # refracting glass's twin (maxdrop-em3.135)
TIR_LABEL = "Total internal reflection"  # the weight's mask where glass reflects totally (maxdrop-em3.135)
COAT_WEIGHT_LABEL = "Coat weight"  # an added layer's Mix Shader from nothing by its weight (maxdrop-o53.1.6)
TRANSLUCENCY_LABEL = "Translucency"  # the Translucent BSDF's Mix Shader by the translucency (maxdrop-o53.1.7)
TRANSLUCENCY_ALPHA_LABEL = "Translucency alpha"  # its Mix Shader from a Transparent BSDF by the alpha (maxdrop-o53.1.7)
THIN_LABEL = "Thin surface"  # a Value of 0 on the Material Output's Thickness: EEVEE's thin surface (maxdrop-o53.1.10)
DEG = math.pi / 180.0
MM = 0.001  # meters per scene unit of the displacement fixtures
# materials that displace: {fixture: {material: (its node in <fixture>.heights.jsonl, None where the material's own move was
# not measured alone; method; space; Scale in scene units; Midlevel; the constant Height in scene units, None for the
# image)}}, by hand: V-Ray's slot of 0.5 x the diagonal of the box / 10 (10 x 10 x 10: the square root of 3), Corona's
# levels -0.5 to 2. BUMP: the planes of 64 x 64 squares, 0.625 a side, move by more than that; the others are on objects
# scaled by 2 (an instance) or 1, 1.5, 2
_BOX = 0.5 * 3.0 ** 0.5
_VRAY = ("BOTH", "OBJECT", _BOX, 0.0, None)
_CORONA = ("BOTH", "WORLD", 2.5, 0.2, None)
DISPLACED_MATERIALS = {
    "displacement_vray": {
        "FixtureDVObjectMtlMtl": (None,) + _VRAY, "FixtureDVNoMapMtl": (None,) + _VRAY,
        "FixtureDVMtlShared": (None, "BOTH", "WORLD", 1.5 * _BOX, 0.0, None),  # boxes of 10 and 20: the median
        "FixtureDVMtlInst": ("FixtureDVMtlInstA", "BUMP", "OBJECT", _BOX, 0.0, None),
        "FixtureDVMtlUnevenMtl": ("FixtureDVMtlUneven", "BUMP", "WORLD", 725.0 ** 0.5 / 20.0, 0.0, None),
        "FixtureDVMtlPlaneMtl": ("FixtureDVMtlPlane", "BUMP", "OBJECT", 8.0 ** 0.5, 0.0, None),
        "FixtureDVMtlConstMtl": ("FixtureDVMtlConst", "BOTH", "OBJECT", 1.0 / MM, 0.0, _BOX),
        "FixtureDVMtlStandardMtl": ("FixtureDVMtlStandard",) + _VRAY,
        "FixtureDVMtlPhysicalMtl": ("FixtureDVMtlPhysical",) + _VRAY,
        "FixtureDVMtlLightMtl": ("FixtureDVMtlLight",) + _VRAY,
        "FixtureDVMultiDisplacing": ("FixtureDVMtlMulti",) + _VRAY},
    "displacement_corona": {
        "FixtureDCObjectMtlMtl": (None,) + _CORONA, "FixtureDCNoMapMtl": (None,) + _CORONA,
        "FixtureDCMtlPhysicalMtl": ("FixtureDCMtlPhysical",) + _CORONA,
        "FixtureDCMtlLegacyMtl": ("FixtureDCMtlLegacy",) + _CORONA,
        "FixtureDCMtlConstMtl": ("FixtureDCMtlConst", "BOTH", "WORLD", 1.0 / MM, 0.0, 2.5),
        "FixtureDCMtlWaterMtl": (None,) + _CORONA,
        "FixtureDCMtlStdPhysicalMtl": ("FixtureDCMtlStdPhysical", "BOTH", "WORLD", 2.0, 0.0, None),
        "FixtureDCMultiDisplacing": ("FixtureDCMtlMulti",) + _CORONA,
        "FixtureDCMtlShared": ("FixtureDCMtlSharedA",) + _CORONA,
        "FixtureDCMtlUnevenMtl": (None, "BUMP", "WORLD", 2.5, 0.2, None),  # Corona's move there depends on the direction
        "FixtureDCMtlPlaneMtl": ("FixtureDCMtlPlane", "BUMP", "WORLD", 2.5, 0.2, None)}}
# the oracle's base_class_id of the shape classes a fixture holds and MaxDrop does not read: none now. A node of one is
# a placeholder, also under an Extrude (tests/unit/convert_scene_tables_support.py holds the same table)
UNREAD_SHAPES = set()
# fixtures whose Principled inputs name an image of tests/fixtures/ (fixture_dome.png): drawn, where the others' are not
# found
IMAGE_BESIDE = {"realworld_maps"}
# the nodes of a class of PRIMITIVE_CLASSES that arrive as placeholders: primitives_2017's Cylinder whose height a
# controller holds. It stays one: the old ParamBlock has no value there, and animated parameters are not evaluated
# (tests/unit/convert_scene_tables_support.py holds the same table)
UNREAD_PRIMITIVES = {"FixtureCylinder17Anim"}
