# SPDX-FileCopyrightText: 2026 jsiovn
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""What test_convert_scene.py expects of each committed fixture: its UV layers, sharp edges, flat faces, placeholders
and issues. A new fixture gets its lines here.
"""
import collections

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
    # boxes, an Editable Mesh, a primitive and an extrusion; the Material modifier keeps the stored channel. Its
    # Rectangle under an Extrude makes no mapping (Generate Mapping Coords off); the others have channel 1
    "stack_material": collections.defaultdict(lambda: ["UVMap"], {"FixtureMatExtrude": []}),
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
    # and a cylinder's emitter; CoronaLights, a CoronaSun and a CoronaSky, Corona current
    "corona_lights": {"FixtureCrnBox": ["UVMap"]},
    # a floor and a box each, one environment source: a background color, one with V-Ray current, an environment map, a
    # dome light beside a background color, a VRaySky in use with its VRaySun
    "environment_color": ["UVMap"], "environment_vray_color": ["UVMap"], "environment_vray_map": ["UVMap"],
    "environment_dome": ["UVMap"], "daylight_vray": ["UVMap"],
    "sun_lists": ["UVMap"],  # a floor and two boxes; VRaySuns with an exclude or include list each
    "corona_environment": ["UVMap"],  # a floor and a box; a CoronaSky in use with its CoronaSun, Corona current
    "exposure_control": ["UVMap"],  # a box; a Physical Camera Exposure Control, V-Ray current
    # the .vrmesh, its source and its two proxies with mapping channels 1 to 3, two boxes under displacement modifiers
    "proxies": collections.defaultdict(lambda: ["UVMap", "UVChannel_2", "UVChannel_3"], {
        "FixtureDispVRay": ["UVMap"], "FixtureDispCorona": ["UVMap"]}),
    # boxes and planes under VRayDisplacementMods or with a map in the material's displacement slot, V-Ray current
    "displacement_vray": collections.defaultdict(lambda: ["UVMap", "UVChannel_2"], {"FixtureDVMtlPlane": ["UVMap"]}),
    "displacement_vray_dense": ["UVMap"],
    "modifier_switches": ["UVMap"],  # boxes; its Edit Polys applied but where a switch is off
    # a box and the proxies of its .vrmesh; the animated box's and the plane's .vrmesh have channel 1 alone
    "proxy_voxels": collections.defaultdict(lambda: ["UVMap", "UVChannel_2", "UVChannel_3"], {
        "FixtureVoxFrames": ["UVMap"], "FixtureVoxCut": ["UVMap"]}),
    "corona_proxy": ["UVMap", "UVChannel_3"],  # a box and its Corona proxies
    # boxes and planes under CoronaDisplacementMods or with a map in the material's displacement slot, Corona current
    "displacement_corona": ["UVMap"], "displacement_corona_dense": ["UVMap"],
    "exposure_vray": ["UVMap"],  # a box; V-Ray's exposure control, V-Ray current
    # a box and a proxy of its file, channel 1 alone; the proxy of the older layout has those of proxies' file
    "proxy_layouts": collections.defaultdict(lambda: ["UVMap"], {
        "FixtureLayoutOld": ["UVMap", "UVChannel_2", "UVChannel_3"]}),
    # a box, an extruded Text, chamfer primitives (two with mapping off)
    "parametric_objects": collections.defaultdict(lambda: ["UVMap"], {"FixtureCBoxFlat": [], "FixtureCCylFlat": []}),
    # a box, the stored results of its two ProBooleans and the boxes of its older Booleans' operands; its VRayPlanes:
    # UVs not known
    "compounds_helpers": {"Fixture" + k: ["UVMap"] for k in (
        "Box", "ProSubtract", "ProMixed", "BoolUnion", "BoolIntersect", "BoolSubtract", "BoolReverse", "BoolNested")},
    "particle_flow": ["UVMap"],  # a box; its Particle Flow is not evaluated
    "procedurals_more": ["UVMap"],
    "vray_utility_maps": ["UVMap"],  # V-Ray current
    "realworld_maps": ["UVMap"],  # boxes; V-Ray current, the UVW Maps of two applied
    "environment_wrapped": ["UVMap"],  # a floor and a box; V-Ray current
    "stack_epoly_b": ["UVMap"],  # boxes; its Edit Polys are applied, among transforms that moved nothing
    "primitives_2017": collections.defaultdict(lambda: ["UVMap"], {  # as in primitives; five chamfer primitives
        "FixtureBox17NoMap": [], "FixtureCBox17Flat": [], "FixtureCBox17Smooth": [], "FixtureCCyl17Flat": [],
        "FixtureCCyl17Smooth": [], "FixtureCCyl17Slice": []}),
    "chamfers": ["UVMap"],  # chamfer primitives, two under a TurboSmooth, and a Cylinder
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
                       "FixtureCapExtGridDown": 0, "FixtureCapExtIslands": 0, "FixtureCapExtGridIslands": 0,
                       # parametric_objects: the letters A, I and O, as many as 3ds Max has (hard_edges of its sidecar)
                       "FixtureTextExtrude": 135,
                       # stack_material: a Rectangle extruded to a closed box, a group per side, the Material above it
                       # applied (its ID changes no edge)
                       "FixtureMatExtrude": 12}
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
# primitives_2017, from its sidecar's triangles and groups (FixtureSphere17 and FixtureCone17Slice: Smooth off); its
# box, an Editable Poly
SHARP_EDGES_PRIMITIVES.update({"FixtureBox17": 36, "FixtureBox17NoMap": 12, "FixturePyramid17": 26,
                               "FixtureSphere17": 143, "FixtureSphere17Slice": 29, "FixtureSphere17Squash": 10,
                               "FixtureCylinder17": 22, "FixtureCylinder17Slice": 37, "FixtureCone17": 20,
                               "FixtureCone17Slice": 48, "FixtureTube17": 36, "FixtureTube17Slice": 40,
                               "FixtureTorus17": 91, "FixtureTorus17Slice": 60, "FixturePlane17": 0,
                               "FixtureGeoSphere17": 0, "FixtureSlab17": 12})
# the chamfer primitives of primitives_2017 and parametric_objects, from their sidecars' triangles and groups: none on a
# smoothed one but the outlines of a slice's cut planes and the axis between the two, every edge of one not smoothed
SHARP_EDGES_PRIMITIVES.update({"FixtureCBox17": 0, "FixtureCBox17Flat": 196, "FixtureCBox17Smooth": 0,
                               "FixtureCCyl17": 36, "FixtureCCyl17Flat": 147, "FixtureCCyl17Smooth": 0,
                               "FixtureCCyl17Slice": 200})
SHARP_EDGES_CHAMFERS = {"FixtureCBox": 0, "FixtureCBoxReal": 0, "FixtureCBoxFlat": 48, "FixtureCBoxSharp": 0,
                        "FixtureCCyl": 0, "FixtureCCylSlice": 28, "FixtureCCylFlat": 63, "FixtureCCylSharp": 0}
# chamfers, from its sidecar's triangles and groups, all Smooth: also the rims of a side and its fillets where these have
# one segment (FixtureCCylOne, FixtureCCylSliceDownReal); below a TurboSmooth (Smooth Result) none; a Cylinder's slice
SHARP_EDGES_CHAMFERS.update({"FixtureCBox" + k: 0 for k in (
    "Segs", "Five", "Down", "DownReal", "Limit", "Past", "Thin", "Turbo")})
SHARP_EDGES_CHAMFERS.update({"FixtureCCyl" + k: 0 for k in ("Down", "DownReal", "Real", "Round", "Half", "Turbo")})
SHARP_EDGES_CHAMFERS.update({"FixtureCCylOne": 24, "FixtureCCylSliceDown": 24, "FixtureCCylSliceDownReal": 41,
                             "FixtureCCylWhole": 17, "FixtureCCylTurn": 20, "FixtureCCylHalfSlice": 20,
                             "FixtureCylinderTurn": 24})
FLAT_MESHES = {"FixtureGeoOcta", "FixtureSphere17"}
# the chamfer primitives with Smooth off, a slice's cut planes too
FLAT_MESHES.update({"FixtureCBoxFlat", "FixtureCCylFlat", "FixtureCBox17Flat", "FixtureCCyl17Flat", "FixtureCCyl17Slice"})
# meshes with some faces in no smoothing group (flat), as many as 3ds Max's: stack_emesh's extruded sides and a
# chamfer face (group 0)
PARTLY_FLAT = {"FixtureEMExtrude": 8, "FixtureEMChamfer": 1}
PARTLY_FLAT.update({"FixtureEPClearSmooth": 2})  # stack_epoly: its two polygons whose group was cleared
PARTLY_FLAT.update({"FixtureCone17Slice": 16})  # primitives_2017: Smooth off, all but its two cut planes
# the oracle's base_class_id of the primitives MaxDrop builds (convert/primitives/)
PRIMITIVE_CLASSES = {("0x00000010", "0x00000000"), ("0x00000011", "0x00000000"), ("0x00000012", "0x00000000"),
                     ("0x00000020", "0x00000000"), ("0xa86c23dd", "0x00000000"), ("0x00007b21", "0x00000000"),
                     ("0x00000000", "0x00007f9e"), ("0x081f1dfc", "0x77566f65"), ("0x76bf318a", "0x4bf37b10"),
                     ("0x1ad73f40", "0x48ea0f97"), ("0x7b9a546e", "0x21a446a1")}  # ChamferBox, ChamferCyl
# placeholders the fixtures hold
PLACEHOLDERS = {"stack_rest": {"Bone": 2},  # stack_rest: the bones of its Skins
                "stack_rest_b": {"Bone": 5},  # stack_rest_b: the bones of its Skins
                "proxies": {"CProxy": 1},  # its file does not exist
                "proxy_voxels": {"VRayProxy": 2},  # a file that does not exist and an Alembic one
                "compounds_helpers": {"Boolean": 1},  # compounds_helpers: the newer Boolean class
                "primitives_2017": {"Cylinder": 1}}  # the animated one (UNREAD_PRIMITIVES)
NO_DECAY = "light: no decay: Blender's light falls off with the square of the distance; as bright as in 3ds Max at 1 m"
# fixtures with a smoother over an Editable Mesh, whose triangles it joins
JOINED = {"stack_smoothed", "displacement_vray", "displacement_corona"}
# displacement modifiers, each named once per node (convert/displace.py)
_V, _C = "modifiers: VRayDisplacementMod is not applied: ", "modifiers: CoronaDisplacementMod is not applied: "
_OTHER_RENDERER = "%s alone displaces with it, and the scene has another renderer"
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
          # stack_material: FixtureMatAnim's animated ID refused; the Material above a converted TurboSmooth, Shell or
          # Symmetry not applied (its ID would set the base mesh below the conversion, which MaxDrop does not do)
          "stack_material": ["modifiers: Material above Shell is not applied",
                             "modifiers: Material above Symmetry is not applied",
                             "modifiers: Material above TurboSmooth is not applied",
                             "modifiers: Material not applied: its material ID is animated (a controller)"],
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
                            "light: its cylinder shape is a glowing mesh, the cylinder's side without its ends: it "
                            "lights the scene in Cycles; EEVEE shows it glowing and takes no light from it",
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
          "displacement_vray": [_V + "it has no map", _V + "it takes the map of the material's displacement",
                                _V + "vector displacement"],  # the others' lines: test_displace_wire.py
          "displacement_corona": [_C + "it has no map"] + [
              _C + "it takes the map of the material's displacement"] * 2,
          # one of its four is off, one off in renders
          "modifier_switches": [_C + _OTHER_RENDERER % "Corona"] * 2,
          "exposure_vray": [NO_DECAY],  # its Omni
          "exposure_control": ["camera: its white balance (4000 K) is not imported"],  # FixtureCtlManual's
          "proxies": [_C + _OTHER_RENDERER % "Corona", _V + _OTHER_RENDERER % "V-Ray",
                      "proxy: 'proxies.cgeo' not found"],
          "corona_proxy": ["proxy: 'corona_proxy.cgeo': its point cloud, what the viewport shows, is not read"],
          "proxy_voxels": ["proxy: 'fixture_missing.abc' not read: an Alembic file",
                           "proxy: 'fixture_missing.vrmesh' not found"] + [
                               "proxy: 'proxy_frames.vrmesh' is animated (2 frames): its first frame is built, its "
                               "playback is not followed"],
          "environment_wrapped": ["light: %s is a Color Correction: not imported yet (environment -> World is later "
                                  "work)" % m for m in ("the environment map", "the map of V-Ray's GI override")],
          "stack_epoly_b": [],
          # FixtureBoolNew; its two VRayPlanes, over a scene smaller than the floor of their size
          "compounds_helpers": ["boolean: not built: the newer Boolean class is not read"] +
                               ["plane: a VRayPlane has no end in 3ds Max: built as a square of 100 m"] * 2,
          "primitives_2017": ["primitive: parameter 1 is animated (a controller)"]}  # its animated Cylinder's height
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
EMITTERS = {"FixtureMeshLight", "FixtureEmitter", "FixtureEmitterW", "FixtureEmitterOwn", "FixtureCrnCyl"}
# meshes under a converted smoother with Smooth Result: no sharp edge (modifier_pivot's reference, stack_basic's box)
SHARP_EDGES_SMOOTHED = {"FixtureSmooth": 0, "FixtureTurbo": 0, "FixtureTurboOne": 0, "FixtureMeshSmooth": 0,
                        "FixtureOrder": 0, "FixtureTurboSymHalf": 0}
# displacement_vray, displacement_corona: a TurboSmooth above a displacement modifier
SHARP_EDGES_SMOOTHED.update({"FixtureDVTurbo": 0, "FixtureDVRelTurbo": 0, "FixtureDCTurbo": 0})
# stack_material: a box below a TurboSmooth (Smooth Result) clears the sharp edges -- FixtureMatTurbo has the Material
# above the TurboSmooth (unapplied), FixtureMatUnderTurbo has it below (applied); the Symmetry and Shell nodes keep the
# box's groups (the default 12)
SHARP_EDGES_SMOOTHED.update({"FixtureMatTurbo": 0, "FixtureMatUnderTurbo": 0})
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
# stack_epoly_b: a corner opened by a delete (as stack_epoly's); FixtureEPBBetween's second delete opens two box edges
SHARP_EDGES_EPOLY_B = {"FixtureEPBBetween": 19, "FixtureEPBRecords": 21}
# stack_rest: FixtureRestSkin's TurboSmooth (Smooth Result) is converted above the Skin passed and smooths every edge
SHARP_EDGES_REST = {"FixtureRestSkin": 0}
# stack_smoothed: grids of one group, smoothed; separate by smoothing groups the edges between the joined groups (the
# Smooth's as 3ds Max's: 7 of 12), a Shell alone its rim
SHARP_EDGES_SMOOTHED_GRIDS = {"FixtureSmGroups": 3, "FixtureSmSmooth": 7, "FixtureSmShellOnly": 12}
# the floors of the World fixtures (environment_color to daylight_vray, corona_environment): one polygon, no edge inside
SHARP_EDGES_FLOORS = {p + "Floor": 0 for p in ("FixtureEnvColor", "FixtureEnvVRay", "FixtureEnvPic", "FixtureEnvDome",
                                               "FixtureDay", "FixtureCrnDay", "FixtureEnvWrap",
                                               "FixtureList")}  # sun_lists too
# proxies: a box of groups 0 (one face), 1 and 6
SHARP_EDGES_PROXIES = {"FixtureProxySource": 9}
# displacement_vray, displacement_vray_dense: their planes, one group
SHARP_EDGES_PROXIES.update({"FixtureDVMtlPlane": 0, "FixtureDVPlane": 0})
PARTLY_FLAT.update({"FixtureProxySource": 1})
SHARP_EDGES_PROXIES.update({"FixtureCrnCyl": 0})  # corona_lights: a cylinder CoronaLight's side, one group
# proxy_voxels: its box has the groups of proxies' one
SHARP_EDGES_PROXIES.update({"FixtureVoxSource": 9})
PARTLY_FLAT.update({"FixtureVoxSource": 1})
SHARP_EDGES_PROXIES.update({"FixtureGeoSource": 9})  # corona_proxy: the same groups
PARTLY_FLAT.update({"FixtureGeoSource": 1})
# displacement_corona, displacement_corona_dense: a box whose top is an element of its own has no edge at its rim; a box
# without one and the planes
SHARP_EDGES_DETACHED_TOP = 8
SHARP_EDGES_PROXIES.update({"FixtureDCWelded": 12, "FixtureDCMtlPlane": 0, "FixtureDCPlane": 0})
# the proxies: the box of FixtureProxySource; proxy_voxels' box, sphere and pyramid (a pyramid of no group: 12 edges, 8
# flat faces); its animated box, one group per side; its plane, one group
SHARP_EDGES_PROXIES.update({"FixtureProxy": 9, "FixtureProxyFlip": 9, "FixtureVoxCut": 0})
PARTLY_FLAT.update({"FixtureProxy": 1, "FixtureProxyFlip": 1})
SHARP_EDGES_PROXIES.update({"FixtureVoxProxy": 9 + 12, "FixtureVoxProxyFlip": 9 + 12})
PARTLY_FLAT.update({"FixtureVoxProxy": 1 + 8, "FixtureVoxProxyFlip": 1 + 8})
# corona_proxy: the edges its file's normals make sharp (tests/unit/test_proxies_corona.py: which)
SHARP_EDGES_PROXIES.update({"FixtureGeoProxy": 9, "FixtureGeoInches": 9, "FixtureGeoMillimeters": 9})
# proxy_layouts: its box, and that of its two proxies, has the groups of proxies' one
SHARP_EDGES_PROXIES.update({"FixtureLayoutSource": 9, "FixtureLayoutOld": 9, "FixtureLayoutHidden": 9})
PARTLY_FLAT.update({"FixtureLayoutSource": 1, "FixtureLayoutOld": 1, "FixtureLayoutHidden": 1})
# (vertices, faces) of each proxy with a file, from the sidecars: the oracle has none (base_verts null)
PROXY_COUNTS = {"FixtureProxy": (8, 12), "FixtureProxyFlip": (8, 12), "FixtureVoxFrames": (8, 12),
                "FixtureVoxFramesAnim": (8, 12), "FixtureVoxCut": (40, 48)}
PROXY_COUNTS.update({"FixtureVoxProxy" + k: (40, 68) for k in ("", "A", "B", "AInst", "Flip")})
PROXY_COUNTS.update({"FixtureGeo" + k: (8, 12) for k in ("Proxy", "Inches", "Millimeters", "Anim", "Pair", "PairInst")})
PROXY_COUNTS.update({"FixtureLayoutOld": (8, 12), "FixtureLayoutHidden": (8, 12)})
# (vertices, faces) of the ProBooleans' stored results (compounds_helpers), from the sidecar too, and the edges its
# smoothing groups make sharp
COMPOUND_COUNTS = {"FixtureProSubtract": (26, 56), "FixtureProMixed": (28, 52)}
SHARP_EDGES_PROXIES.update({"FixtureProSubtract": 39, "FixtureProMixed": 42})
# its older Booleans: each node carries a box and its operand objects are boxes; their result is Blender's
BOOLEANS = {"FixtureBool" + k for k in ("Union", "Intersect", "Subtract", "Reverse", "Nested")}
COMPOUND_COUNTS.update({name: (8, 6) for name in BOOLEANS})
SHARP_EDGES_PROXIES.update({name: 12 for name in BOOLEANS})
# (vertices, faces) of the squares VRayPlanes are built as (convert/scene/helpers.py): the oracle has none, and its box is
# that of their icons
PLANE_COUNTS = {"FixtureVRayPlane": (4, 1), "FixtureVRayPlaneBare": (4, 1)}
SHARP_EDGES_FLOORS.update({name: 0 for name in PLANE_COUNTS})
FLAT_MESHES.update(PLANE_COUNTS)  # no smoothing group
# the proxies of an animated file: the oracle's box is that of the frame V-Ray plays at frame 0, the import builds the
# file's first (tests/unit/test_proxies.py holds it to the sidecar)
PLAYED_PROXIES = {"FixtureVoxFrames", "FixtureVoxFramesAnim"}
# the proxies that show one file with one flip and scale: objects of their own in 3ds Max, one mesh here
ONE_FILE_PROXIES = [{"FixtureVoxProxy", "FixtureVoxProxyA", "FixtureVoxProxyB", "FixtureVoxProxyAInst"},
                    {"FixtureVoxFrames", "FixtureVoxFramesAnim"},
                    {"FixtureGeoProxy", "FixtureGeoAnim", "FixtureGeoPair", "FixtureGeoPairInst"}]
# the oracle's base_class_id of the shape classes a fixture holds and MaxDrop does not read: none now. The oracle holds
# their splines; a node of one is a placeholder, also under an Extrude
UNREAD_SHAPES = set()
# the nodes of a class of PRIMITIVE_CLASSES that arrive as placeholders: primitives_2017's Cylinder whose height a
# controller holds. It stays one: the old ParamBlock has no value there, and animated parameters are not evaluated
UNREAD_PRIMITIVES = {"FixtureCylinder17Anim"}


def _shape(o):
    """The oracle's shape of node o, None for a class of UNREAD_SHAPES: MaxDrop has none for it."""
    return None if tuple(o["base_class_id"] or ()) in UNREAD_SHAPES else o["shape"]
