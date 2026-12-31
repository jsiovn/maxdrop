# Changelog

All notable changes to **MaxDrop** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html). The version is
`version` in `maxdrop/blender_manifest.toml`; publishing a version requires its section here.

## [Unreleased]

## [1.5.0] - 2026-12-30

### Added

- V-Ray proxies: a `.vrmesh` of the older V-Ray layout, common in downloaded scenes, is read as a newer one is, out of a
  scene pack too: its proxies import as meshes where they were empties. A pack unpacked by 1.4.0, which left the older
  layout out, is unpacked once more, into a new folder, when its folder lacks a `.vrmesh` the scene's asset list names. A
  `.vrmesh` that holds 3ds Max's vertex illumination or alpha is read too, without these two; it was refused ("mapping
  channel 998 has only one of its two parts").
- Proxies: in a scene whose proxies have more than 10.5 million face corners, the V-Ray proxies past the limit come in as
  the preview V-Ray keeps in the `.vrmesh`: a simplified mesh with the material IDs, without UVs and smoothing. They were
  empties. A line in the report names each such file. A Corona proxy past the limit stays an empty: its file has no
  preview mesh. The new import option **Proxies** picks what proxies are made of: *Up to the Budget*, the default, is that
  limit; *Preview Meshes* builds every V-Ray proxy as its file's preview, light and fast, and a Corona proxy whole; *All*
  builds every proxy whole without a limit for the scene: a large one can need more memory than the computer has.
- Shapes: a Text imports as a curve, right below an Extrude as a mesh, from the letter outlines the file stores, so its
  font need not be installed. It was an empty. A Text stored the way files of about 3ds Max 2013 to 2015 do is placed by the
  same rule, with a line in the report; one that holds no outlines stays an empty, and its line says so.
- Shapes: a Helix, a Star and a Donut import as curves, with the knots 3ds Max gives them. Each was an empty.
- Primitives: a ChamferBox and a ChamferCyl import as the meshes 3ds Max builds, with their mapping and smoothing, from a
  file of any format. Each was an empty. A ChamferBox's fillet past 3ds Max's limit is cut as there.
- V-Ray: a VRayPlane imports as a large square in its plane, with its material: ten times as wide as the rest of the
  scene, at least 100 m. V-Ray's has no end; a line in the report names the side. It was an empty.
- Helpers: a Point imports as an empty with its size, drawn as a cube, arrows or plain axes and in front of the scene as
  the Point is, and is no longer counted as a placeholder.
- Compound objects: a ProBoolean imports as the mesh 3ds Max last made of it, with its smoothing, materials and mapping.
  It was an empty. One whose stored mesh does not hold at frame 0 still is, with a line in the report. Its operands are
  not imported. A V-Ray mesh light that picks a ProBoolean emits that mesh too.
- Compound objects: a Boolean of the older class imports as Blender's Boolean modifier, the other operand a hidden
  child object: the same solid as in 3ds Max, though its faces can differ. It was an empty. One MaxDrop cannot build
  still is, as are most of those in downloaded scenes, with a line in the report that says why: most often an operand
  has an Edit Mesh above a Boolean. The newer Boolean class is not read.
- Maps: a Tiles imports as a Brick Texture with 3ds Max's layout: counts, gaps, line shift, the tiles' color or map and
  the mortar's color, in a bump slot too. It was replaced by the first image below it, or left out. A fade variance on
  the tiles' color gives each tile a shade of its own, not the same one as in 3ds Max. What is not converted (a fade
  variance over a map, a color variance, a random shift, holes, rough edges, row and column edits, a map on the mortar)
  is a line in the report.
- Maps: a Gradient Ramp imports as nodes: its flags' colors or maps by position, its interpolations (Linear, Ease In,
  Ease In Out, Ease Out, Solid, Custom) and the types Linear, Radial, Box, Spiral and Normal, as 3ds Max draws them. It
  was replaced by the first image below it, or left out. Its noise is not drawn, with a line in the report; the other
  types stay as they were, now with a line that names the type.
- Maps: a VRayDirt imports as nodes: an Ambient Occlusion node at its radius mixes its two colors or maps, as V-Ray draws
  it in Cycles. It was replaced by its unoccluded side. A distribution other than 1 and a falloff are drawn
  approximately, with a line in the report. EEVEE draws a weaker occlusion. As a dome light's texture it still gives its
  unoccluded side's image.
- Maps: a VRayCompTex imports as nodes: its two maps added, subtracted, multiplied, divided, compared or laid one over the
  other, as V-Ray computes them. It was replaced by the first image below it, or left out. Its alpha is not converted:
  where that shows (subtract and difference, a VRayLightMtl) the report has a line. As a dome light's texture it still
  gives the first image below it, now with a line in the report.
- Maps: a VRayEdgesTex in a bump slot rounds the edges of the shading, as in V-Ray, by a Bevel node. It was left out. The
  node works in Cycles only and makes its renders slower; in EEVEE the edges stay sharp. A line in the report names each.
- Report: the line that counts Noise, Cellular and Tiles as "drawn with Blender's own pattern" now says "drawn
  approximately", as it also counts a Gradient Ramp without its noise. So does the line of a CoronaLight's texture.
- Report: a line names each image that alone is a material's base color and is not tiled: it is drawn once and black
  outside, as before, where the renderer may show the material's own color (V-Ray does).
- Particle Flow: the parts of a flow (its source, events, operators, groups, Particle Views) are counted by class in one
  line of the report. Each was an empty, hundreds of them in some scenes. The flow is still not evaluated: its particles
  are not imported.
- Selection sets: each named selection set imports as a collection of its objects below the collection *Selection Sets*.
  The objects stay in their layers' collections too, and Selection Sets is excluded from the view layer, so nothing shows
  or renders differently. The report counts them.
- V-Ray sun: its exclude or include list is followed. An object it leaves out is not lit by the sun, casts no shadow of it,
  or both, as V-Ray renders it (Blender's light linking). A scene whose sky dome or backdrop blocks the sun, and is left
  out of it for that reason, was black. In EEVEE from Blender 4.5; in 4.2 only Cycles follows it, with a line in the
  report. The lists of other V-Ray, standard and photometric lights are not read yet.
- Modifiers: a Material modifier is applied, giving every face below it its one material ID (so the right
  sub-material of a Multi/Sub-Object material shows), or, above a sub-object face selection, the selected faces
  alone. It was not evaluated: faces kept the IDs below it, the wrong sub-materials showed, and every modifier above
  it was dropped. A TurboSmooth, Shell or Symmetry above an applied Material is now kept as a Blender modifier.
  Refused, each a line in the report: an animated material ID, and an ID the file does not store or is not a whole
  number. A Material above a modifier that becomes a Blender modifier is also not applied (its sub-material still
  loads), counted like any unapplied modifier in the report's "Modifiers not applied" tally.

### Changed

- Proxies: a V-Ray proxy that 1.4.0 built whole can come in as its file's preview now, a simplified mesh without UVs and
  smoothing, so its textures do not lie as they did; a Corona proxy, which has no preview, as an empty, and so can a
  V-Ray proxy whose preview cannot be used. This happens only in a scene whose proxies have more than 10.5 million face
  corners: files 1.4.0 could not read, most of them of the older layout, are read now and count toward that limit. The
  report names each such file, and the import option **Proxies**: *All* builds it whole.

### Fixed

- Primitives: the Box, Pyramid, Sphere, Cylinder, Cone, Tube and Torus of a file in the 3ds Max 2017 format or older
  (every scene of 3ds Max 2018 or older seen so far) are imported, as those of a newer file are. Each was an empty, with
  the line "primitive: no parameter block (reference slot 0)". One with an animated parameter stays an empty, and its line
  names the parameter.
- Primitives: a Sphere, Cylinder, Cone, Tube or Torus with a Slice whose angles are whole turns apart has the shape 3ds
  Max gives it, most often the whole turn: from 360 to 0 degrees was a sliver without width. On a sliced Cylinder or Cone
  the mapping of the cut planes, and with Real-World Map Size that of a narrow slice's caps, sits where 3ds Max has it.
- Modifiers: an Edit Poly in which a move was begun and let go without moving anything is read. It was not applied, with
  a line that its edit cannot be read ("node data is not a container"). Its other operations now decide: it is applied
  when MaxDrop evaluates them all, else the report names the first one it does not.
- Textures: a scene saved by 3ds Max 2009 or older keeps its textures. Such a file has no list of its files, each map
  names its own; every Bitmap of it was "no file". The names are looked up as those of a newer scene are.
- Import options: the **File** line names the 3ds Max version of a file saved where Windows writes a decimal comma.
- Scene packs: an archive that changes while it is unpacked, as one still being downloaded does, is refused with a message
  that says so, and nothing of it is kept. Its files could be mixed up, or the import ended in a Python error.
- V-Ray proxies: a `.vrmesh` whose two material IDs per face differ shows its materials. MaxDrop read the first, 0 on
  most faces of such a file, so they got the first material of a Multi/Sub-Object; it now reads the second, as V-Ray
  does.
- Textures: a Bitmap, VRayBitmap, Checker or CoronaBitmap with **Use Real-World Scale** on is placed by its size and
  offset in the scene's units, as V-Ray draws it. It was drawn about the wrong point, a CoronaBitmap also at a wrong
  size, with the line "real-world scale, its tiling in scene units not converted". That line stays for what is not
  measured (a U or V angle, another plane than UV, environment or XYZ mapping, the vertex colors, a Gradient) and for a
  CoronaBitmap without a size.
- Textures: a CoronaBitmap with unequal U and V tiling and a W angle is turned before it is tiled, as V-Ray and Corona
  do. It was tiled first, so such a map now lies differently than in a scene imported before.
- Shapes: a Rectangle, Circle, Arc or NGon with an animated parameter is an empty, with a line that names the parameter,
  as an Ellipse was. It was drawn with 0 in place of that value, without a line. An animated rendering or interpolation
  setting, and an Ellipse's animated outline switch, get a line. A shape with a radius or side below 0 is drawn as
  3ds Max draws it, with 0, not as large as without the sign.
- Shading: a hard-edged mesh (a Box with one smoothing group per side, as 3ds Max makes it) is shaded flat, so a Cycles
  render draws it flat as EEVEE already did. Cycles rounded such a box by averaging its corner normals, darkening its
  corners. A mesh a modifier or Boolean reshapes keeps 3ds Max's shading. Every face is marked flat, not only the edges
  sharp, so a Subdivision Surface or Bevel added by hand in Blender afterwards can shade the box differently than before
  (not measured).

## [1.4.0] - 2026-12-26

### Added

- V-Ray proxies: a VRayProxy imports as the mesh of its `.vrmesh`, with its mapping channels, smoothing groups,
  material IDs, Flip axis and Scale, where it was an empty. The file is found as a texture is; proxies of one file
  share one mesh. An animated file gives its first frame, a line in the report says so. A file that is not found
  (listed in the report), an Alembic file, a damaged one and more than 10.5 million face corners of proxies in a scene
  leave the placeholder with a line. So does a `.vrmesh` of an older V-Ray layout than the one V-Ray 5.2 writes, common
  in downloaded scenes.
- Corona proxies: a Corona proxy imports as the mesh of its `.cgeo`, with its mapping channels and material IDs, at the
  size its file units give and with sharp edges where the file's normals break, where it was an empty. Its file is found,
  shared, counted and reported as a `.vrmesh` is; its point cloud and hair are a line in the report.
- Scene packs: the `.vrmesh` and `.cgeo` files the scene names are unpacked with its maps, so its proxies import as
  meshes from a `.zip`, `.rar` or `.7z` too; the Scene Pack panel counts them. One that is encrypted, damaged, too
  large or of a layout MaxDrop does not read, or that is not what its name says, is left out with a line in the report.
  A pack unpacked by 1.3.0 or older whose scene names a proxy file is unpacked once more, into a new folder.
- Displacement: a VRayDisplacementMod (V-Ray the renderer) or a CoronaDisplacementMod (Corona the renderer) with an
  image of its own arrives as a Displace modifier that moves the surface by the lengths V-Ray 5.2 and Corona 12 do,
  over a subdivision that gives a coarse mesh something to move, bounded per object and per scene. The report has a
  line for each one that is not built and for what is left out of one that is.
- Displacement: the displacement slot of a material arrives as its Displacement output, by the lengths V-Ray 5.2
  and Corona 12 move the surface. It is bump only, with a line, when the longest move is longer than the mean edge
  of the coarsest mesh that has the material, an object's scale is off 1 by more than 10 %, a mesh lacks the map's
  UV map or no object that has it is a mesh; else, and always where the whole surface moves by one length, it moves
  the mesh. No mesh is subdivided for a material, only for a displacement modifier. The report counts the materials
  that move, show bump only and are skipped, names what is left out of one, and counts by class the materials whose
  slot was not measured with the scene's renderer or is switched off for the whole scene. V-Ray's heights relative
  to the bounding box become one height per material, exact for instances at any scale; where its objects differ,
  the median and a line. An object that has a displacement modifier beside such a material gets a line.
- Exposure control: with V-Ray the renderer, an active Physical Camera Exposure Control at its default physical scale or
  V-Ray's own exposure control gives the cameras their exposure, as bright as V-Ray 5.2 renders it (measured). Under the
  first: a Physical camera's own exposure value or the control's global one. Under V-Ray's, every camera but a
  VRayPhysicalCamera: that of the control's ISO, shutter speed and f-number, its exposure value, or the
  VRayPhysicalCamera picked in it; such a scene arrived about five stops too bright at the control's defaults. The scene
  camera's becomes the scene's view exposure, the others are named in the report's render line. White balance and
  vignetting are a line each, and so are another physical scale, another renderer, a view through no camera, a mode or
  a picked camera that was not measured and any other exposure control, where there was none.

### Changed

- Lights: a CoronaLight of cylinder shape is a glowing mesh, the cylinder's side without its ends, scaled with its node,
  and lights the scene in Cycles as Corona 12 does (measured, within 2 %). It was a point light, which left the floor
  under a lying one 0.8 times as bright and the floor under a standing one up to 300 times. EEVEE shows the mesh glowing
  but takes no light from it, where it had the point light's; the line in the report says so. One with an IES file
  that is read stays a point light.

### Fixed

- Modifiers: the modifiers above a VRayDisplacementMod or a CoronaDisplacementMod are evaluated or kept as Blender
  modifiers, as 3ds Max applies them; they were left out.
- Modifiers: an Edit Poly that is switched off, or off in renders, is left out, as 3ds Max leaves it out: it was
  applied. The same switches of VRayDisplacementMod and CoronaDisplacementMod are read, and a name given to one of
  the three.
- Corona's Photographic Exposure under a Physical camera whose f-number or shutter is damaged in the file is a line in
  the report: the default value was taken instead.
- Scene packs: a `.rar` or `.7z` that fails to unpack is no longer called password-protected because the name of the
  archive or of a file in it holds such a word.

## [1.3.0] - 2026-12-24

### Added

- Environment: 3ds Max's environment becomes the scene's World: a background color that is not black, as bright as V-Ray
  5.2 renders it (measured) at the default Light Strength, as Corona 12 renders it (measured) at Light Strength 1; or,
  over a black background too, a map in use (Use Map) that is a Bitmap or a VRayBitmap in spherical environment mapping,
  turned (a Bitmap's U offset, a VRayBitmap's horizontal rotation) and as bright as V-Ray 5.2 and Corona 12 show it
  (measured). In a scene saved with the gamma off the light of an 8-bit image is brighter than V-Ray's. In
  another mapping, or when its image is not found or does not load, the background color stands in for the map, with a
  line in the report. Under the Scanline Renderer the environment, a VRaySky too, is seen but lights nothing in Cycles
  (EEVEE is lit by it). The World before is kept, with a fake user.
- Environment: beside a dome light, the rays the dome leaves (the camera's and those through glass of an invisible
  dome, the diffuse or glossy ones it does not affect) see what they would without it, as in V-Ray: the override that
  serves them, else the environment's map, sky or a background color that is not black, where 1.2.0 left the
  environment out. The report's "World:" line names each source with its rays.
- Environment: V-Ray's environment overrides, with V-Ray the current renderer: the GI override lights the scene, the
  reflection / refraction override is what mirrors and glass show, the refraction override what glass shows while that
  one is on, at their color times their multiplier or by their map alone, turned as in the environment, as V-Ray 5.2
  renders them (measured). A scene lit through its GI override imported dark. A dome light comes first; the secondary
  matte override is a line in the report. In the EEVEE of Blender 4.2 and 4.5 neither the GI override nor a Skylight
  (next line) lights the scene.
- Lights: a Skylight lights the scene through its World when the Scanline Renderer is current: its color, its sky color
  map laid over it by its amount, or the scene environment, times its multiplier, as bright and from the sides as 3ds Max
  renders it (measured). The camera, mirrors and glass see the environment, as there. A scene lit by a Skylight imported
  dark. V-Ray and Corona render nothing for a Skylight: a line in the report there.
- Environment: a VRaySky as the environment map (Use Map on) becomes the scene's World: Blender's Sky Texture, its sun
  where the VRaySun it follows is (or its manual sun node), as bright on the ground as V-Ray 5.2 renders it (measured)
  times the intensity multiplier. Preetham and Hosek are the same models; PRG Clear Sky (V-Ray's default) and the CIE
  skies become Blender's physical sky, with a line in the report. A daylight scene had a sun and a black sky. Blend
  angle, horizon offset and other settings without a counterpart are a line each.
- Lights: a CoronaLight becomes a point light (a sphere, or a cylinder as a sphere of its radius) or an area light
  (rectangle, disk) with the power Corona 12 renders in each intensity unit (measured) at Light Strength 1, its color
  or temperature, on / off, its visibility directly, in reflections and in refractions, its target and instances. Its
  IES file shines through an IES Texture in Cycles (the file gives the shape, the intensity the amount, turned and shed
  by a flat light's two faces as in Corona 12), its directionality is the area light's spread with the power Corona
  gives it (measured), a scaled one gives as much more as its emitting area grows, and its texture map colors a
  rectangle or disk through the light's nodes in Cycles (a map of one color a light of any shape). A cylinder without an
  IES file has Corona's power but sheds it evenly, where Corona's shines from its side only: at Light Strength 1 the
  floor under a lying one is about a fifth too dark, straight under a standing one far too bright (19 and about 300
  times in the two sizes measured). The cylinder, an IES file, a directionality and a texture are a line each in the
  report, which says what Blender does otherwise and names a file or map not imported and a map that is simplified; so
  are the exclude list, both sides, and visible in caustics or occlude other lights off. A Corona scene imported without
  its lights.
- Lights: a CoronaSun becomes a sun with the strength and color Corona 12 renders (measured) at Light Strength 1: in
  color mode realistic by its height and the turbidity of the CoronaSky in use, in direct and Kelvin its color or
  temperature; its size as the angle, its switches and target. A sun below the horizon and a turbidity outside
  1.7 to 5 are a line in the report.
- Environment: with Corona the current renderer the World is the environment Corona 12 uses: 3ds Max's, or Corona's own
  color or map when the render settings say so, at 1 W/m²/sr for white as Corona renders it (measured) at Light Strength
  1. Corona's visibility overrides are what the camera (direct), mirrors (reflections) and glass (refractions) see, over
  either one; they light nothing in Cycles (in the EEVEE of Blender 4.2 and 4.5 the reflections' does). A Corona scene
  imported without its environment. LightMix's multiple maps are a line in the report; the overrides over them are kept.
- Environment: a CoronaSky in use (as the environment map, or as Corona's own) becomes the scene's World with Corona the
  current renderer: Blender's Sky Texture, its sun where the CoronaSun it follows is, as bright on the ground as Corona 12
  renders it (measured down to a sun below the horizon) times the intensity multiplier. Of several suns it follows the
  one Corona took at its last render. Preetham and Hosek & Wilkie are the same models; PRG Clear Sky (Corona's default)
  and Rawa-fake become Blender's physical sky, with a line in the report. A Corona daylight scene imported without its
  sky. Horizon blur, altitude, clouds and other settings without a counterpart are a line each.
- Cameras: with Corona the current renderer and its tone mapping on, its Simple Exposure or Photographic Exposure
  becomes the scene's view exposure, as bright as Corona 12 renders it (measured) at Light Strength 1; a scene camera
  with an exposure of its own comes first. A file without a camera sets it too, unless it is 0 stops. The report's
  render line names the stops and their source; the other operators (White Balance, Contrast, Reinhard and the rest)
  are named in one line when they are not at Corona's defaults. A Corona scene imported without its exposure.
- Report: an environment map in use of another class (not imported yet), an ambient color, a global light tint and a
  global light level are a line each. A VRaySky switched off (Use Map) no longer is.

### Changed

- Lights: a VRaySun has the strength and color V-Ray 5.2 renders at its height above the horizon (measured), times its
  filter color or as its color mode says, where 1.2.0 gave every sun the strength of the zenith and its filter color.
  A scene with a VRaySun looks different: with the default sky model (PRG Clear Sky) and a white filter the sun has 1.03
  times the light it had when it stands straight above, 0.93 times at 45 degrees, 0.81 at 30, 0.53 at 15, 0.11 at 5 and
  none at or below the horizon (a line in the report), and it turns from slightly to deeply orange; the other sky models
  have a sun of their own, which turbidity dims; in color mode direct it has 0.015 times (V-Ray's 1500 lx per unit).
  Its two lines in the report are gone.
- Import options: the tooltip of Light Strength says that it scales the World too, and that 1 gives Corona's
  brightness.

### Fixed

- V-Ray dome light: the U offset of its Bitmap turns the World, as V-Ray 5.2 turns it on a dome (measured). It was a line
  in the report, and the light came from another side.
- Modifiers: a TurboSmooth or MeshSmooth on a primitive or an extrusion smooths 3ds Max's polygons: the cap of a
  Cylinder or Cone of one cap segment, the cut planes of a sliced Cylinder or Cone, the ends of a sliced Tube or Torus
  and an Extrude's caps (morph or grid: a grid cap's inner points go) are each one polygon, as 3ds Max joins them,
  where 1.2.0 smoothed their triangles (other counts and a slightly other shape there, no line in the report). A cap
  with a hole, which Blender cannot hold as one polygon, keeps its faces (a line in the report).

## [1.2.0] - 2026-12-11

### Added

- Modifiers: the modifier stack is evaluated from the bottom up, in 3ds Max's order, to the first modifier MaxDrop
  neither evaluates nor passes, where 1.1.0 applied Extrude and UVW Map alone: Smooth, Edit Mesh, Edit Spline, Edit
  Poly, the FFDs, XForm and Noise, each within the limits its line below names. On a mesh, a UVW Map above them is
  applied and a TurboSmooth, MeshSmooth, Shell or Symmetry above them is kept as a Blender modifier (1.1.0 left both
  out there). The report names modifiers not applied as "the object arrives as evaluated below it".
- Modifiers: a Smooth is applied: auto smooth (regions under its threshold), explicit smoothing groups and Prevent
  Indirect Smoothing (every edge over the threshold hard, a line in the report: 3ds Max may harden fewer) give the
  hard edges and flat faces 3ds Max gives an Editable Poly; on an Editable Mesh by its triangles' normals, as 3ds Max,
  and on a primitive by its polygons where they are flat. A Smooth above an Extrude, with an edge exactly at its
  threshold, a face of zero area or more than 32 groups needed, with Prevent Indirect Smoothing on an Editable Mesh or
  a primitive, or on a primitive's polygon that is not flat is not applied (a line in the report).
- Modifiers: an Edit Mesh on an Editable Mesh, or on an Editable Poly cut into 3ds Max's triangles along the diagonals
  it stores, is applied as 3ds Max replays it: moved, deleted, welded and collapsed vertices, cloned, detached,
  extruded, chamfered, broken and tessellated vertices and faces with their mapping on map channel 1, flipped faces,
  material IDs and smoothing groups set per face, deleted faces (map channels follow), also when one Edit Mesh is
  shared by several objects and for an Edit Mesh above an Edit Mesh. On the extrusion of one closed spline in one
  segment its changes to side faces are applied too. Not applied, each a line in the report (another kind of edit
  named by its record): other kinds of edit (Turn, Divide and faces made in Create mode among them), made or remapped
  faces on a mesh with a map channel other than 1, an index naming a made vertex or face, made vertices under a
  modifier context other than the object's own, an Edit Mesh on a primitive (one that only hides faces passes it as it
  is), moving an extrusion's vertices or changing its caps, an Edit Mesh on an Editable Poly with deleted vertices or
  faces or one cut otherwise, or under a modifier context with a scale, a shear or a mirror, and an edit made on other
  counts than the mesh below.
- Modifiers: an Edit Spline on a shape is applied as 3ds Max replays it: its moved knots and vectors follow a change
  below it (a Rectangle widened after the edit), and after a topology edit the shape it stores is drawn; an Extrude
  right above it is made from the edited shape (it stayed a curve before); one Edit Spline shared by several shapes
  moves each one's knots. An Edit Spline on more than one spline, on another knot count than its edit was made on,
  under a modifier context with a scale, a shear or a mirror, or a shared one after a topology edit is not applied (a
  line in the report).
- Modifiers: an Edit Poly is applied as 3ds Max replays it, in the order its operations were made: one that only moved
  vertices on an Editable Poly (also one with deleted vertices) or an Editable Mesh, and on an Editable Poly also
  several moves, set material ID, set and clear smoothing groups, flipped polygons and deleted polygons (with or
  without their isolated vertices; map channel 1 follows), and an extrude or a material ID on nothing selected, also
  when one Edit Poly is shared by several objects. An Edit Poly with any other operation is not applied, and the line
  in the report names the operation ("Extrude Face is not evaluated"), as it does for a flip or a delete above a map
  channel other than 1 or a smoothing change on nothing selected. An Edit Poly on a primitive, an extrusion or an
  Editable Poly with deleted faces only, or under a modifier context with a scale, a shear or a mirror is not applied
  (a line in the report).
- Modifiers: the FFDs deform as 3ds Max does: FFD 2x2x2, 3x3x3 and 4x4x4 the vertices inside their lattice (their 8,
  27 or 64 control points, the lattice's position, rotation and scale, each object's own box when one FFD is shared),
  FFD 2x2x2 also with Deform All Vertices, over a flat object (a plane) and in a file saved before 3ds Max computed
  its box; FFD(box) and FFD(cyl) with any number of points per axis, Tension and Continuity, the cells at the
  lattice's corners and edges, and Deform All Vertices with or without a Falloff. Animated control points, a lattice
  that cannot be evaluated, Deform All Vertices, a flat object or a box not saved on FFD 3x3x3 and 4x4x4, a flat
  object or a box not saved on FFD(box) and FFD(cyl), and either of these two above a sub-object selection are not
  applied (a line in the report).
- Modifiers: an XForm moves the vertices as 3ds Max does (its gizmo's position, rotation and scale and its center,
  each object's own modifier context when one XForm is shared, also the XForm Reset XForm makes). An XForm above a
  sub-object selection, under a modifier context with a scale, a shear or a mirror, or with a gizmo or center that
  cannot be evaluated is not applied (a line in the report).
- Modifiers: an object left in a sub-object level with a selection (an Editable Poly or Editable Mesh, an Edit Mesh or
  an Edit Poly) passes it up the stack as in 3ds Max: an FFD 2x2x2, 3x3x3 or 4x4x4 above a vertex selection moves the
  selected vertices alone and a Smooth above a face selection smooths the selected faces alone (the others keep their
  groups). Above a selection no test file shows (another level, an empty selection, one passed up through another
  modifier, an Edit Mesh or Edit Poly above one, a level not stored, a modifier added before the level was set) or one
  with soft selection on (or its switch not read) the FFD or Smooth is not applied, with a line in the report naming
  "a sub-object selection below" or its soft selection. An Edit Mesh or Edit Poly replays its own edits whatever is
  selected below it; a TurboSmooth, MeshSmooth, Shell or Symmetry above a selection is applied to the whole object, as
  in 1.1.0 (not measured).
- Modifiers: an Attribute Holder, a Skin or a Morpher no longer stops what sits above it: the mesh goes on as it is
  below (3ds Max's own result at rest), a UVW Map above is applied and a TurboSmooth, MeshSmooth, Shell or Symmetry
  above is kept as a Blender modifier. The Attribute Holder counts as applied; Skin and Morpher stay not applied, with
  a line in the report per object that says the mesh is the bind shape or the base shape, and where the file shows a
  pose at frame 0 (a Morpher channel switched on and not at 0 % within its limits, named at the value 3ds Max uses; a
  Skin with one bone that moved against its object since the binding, also with the object's or the bone's pivot
  moved) says so too. Physique still stops the modifiers above it.
- Modifiers: the Noise modifier is approximated: evaluated with 3ds Max's strength, scale, seed, fractal, gizmo and
  center on a gradient noise of MaxDrop's own, so the surface has 3ds Max's size and character but not the same spots
  (a line in the report); the modifiers above it are applied or converted. Animate Noise, a parameter held by a
  controller (but the phase), a turned or scaled gizmo, a gizmo and a center both moved, a Noise shared by several
  objects (its modifier context), a fractal iteration count that is not a whole number from 1 to 10, a roughness
  outside 0 to 1, a scale of 0 or below and a Noise above a sub-object selection are not applied (a line in the
  report).

### Changed

- Modifiers: a UVW Map right above an Editable Poly or Editable Mesh left in a sub-object level with a selection other
  than faces (vertices, an empty one, any no test file shows), or with soft selection on (or its switch not read), is
  not applied, where 1.1.0 mapped every face: the object keeps its stored coordinates, with a line in the report
  naming the selection.

### Fixed

- Cameras: a VRayPhysicalCamera of the cinematic or video type gets the exposure V-Ray renders for it (the shutter
  angle, or the latency, at the scene's frame rate) instead of a still camera's from its shutter speed; an unknown
  camera type gives no exposure and a line in the report.
- Lights: a VRayIES's own rotation (rotation X, Y and Z) turns its IES file's distribution in Cycles as V-Ray 5.2
  turns it (measured), instead of being left out with a line in the report.
- Modifiers: a UVW Map on a shape without an Extrude (3ds Max makes a closed shape a filled mesh, MaxDrop draws the
  curve) is a line in the report saying why, instead of only being counted under the modifiers not applied.
- Modifiers: a TurboSmooth or MeshSmooth on an Editable Mesh, or above an Edit Mesh, smooths 3ds Max's polygons: the
  triangles joined across their hidden edges (with their smoothing groups, material IDs and map channels), where 1.1.0
  smoothed an Editable Mesh's triangles themselves, which gave a denser and differently shaped mesh. Also on a mesh
  light's mesh. A mesh without a smoother stays triangles. An auto smooth of a whole object hands out 3ds Max's own
  group numbers, which the joined polygons unite (not with Prevent Indirect Smoothing). A polygon around a hole, and a
  Shell on bent faces or a Symmetry that cuts through hidden edges below the smoother, still differ from 3ds Max (a
  line in the report).
- Modifiers: a UVW Map above an object left at face or polygon level maps the selected faces alone, as 3ds Max does;
  the other faces keep their stored coordinates (1.1.0 mapped every face, with the gizmo fitted to the selection).

## [1.1.0] - 2026-11-30

### Added

- Maps: a Checker is drawn as nodes in color, data and bump slots (its two colors or maps mixed by the pattern on its
  placement), instead of "no bitmap below"; in a normal map's normal slot it is left out, a line in the report. Its
  squares, the color at the UV origin, the order of its tiling and angle and its soften follow 3ds Max's renderMap
  (measured); a soft Checker is blended on the stored colors when the scene's gamma is off.
- Maps: a Noise is drawn with Blender's own Noise Texture on its coordinate source (the object's, the world's or a
  map channel's, its size and offset in UV units there; vertex color coordinates on UV channel 1, a line in the
  report), its offset, tiling and angle in the order 3ds Max applies them, at 3ds Max's size, levels and
  thresholds (its two colors or maps mixed by it, the pattern as the height in a bump slot), instead of "no bitmap
  below", and counted under Approximated in the report; Blender's noise is another pattern than 3ds Max's, at 3ds
  Max's scale and contrast (measured on its statistics).
- Maps: a Cellular is drawn with Blender's Voronoi Texture on its coordinates (circular or chips, fractal, its size,
  spread and thresholds ramping its cell color and its two division colors or maps), instead of "no bitmap below",
  and counted under Approximated in the report; Blender's cells are another pattern than 3ds Max's, at 3ds Max's
  scale and shading (measured on its statistics).
- Maps: a Gradient is drawn exactly as nodes, linear or radial on its placement (the UV turned about the map's center
  before it tiles, as 3ds Max's placement does): a Color Ramp of its three colors (color 2 at its position), or with
  a map on a side its three sides mixed along the gradient, instead of "no bitmap below"; with the gamma off it is
  interpolated on the stored colors, as 3ds Max renders it (measured). Its noise is not converted and a Gradient in a
  normal map's normal slot is left out, each a line in the report; how a tiled Gradient repeats and a Gradient with
  the gamma on are not measured. Gradient Ramp is not converted yet.
- Materials: a VRayBlendMtl with coats is drawn as its base with each coat that is on over it (a Principled BSDF per
  coat, mixed, or added in additive mode, by its blend color or blend map), instead of its base alone; a colored
  blend color is drawn as its mean (a line in the report). The coats' weights follow V-Ray 5.2's renders (measured):
  the stored values mixed by the map multiplier (past 100 % too), then the scene's swatch rule.
- Materials: a VRay2SidedMtl whose translucency is not black lets light through: its front material with a
  Translucent BSDF mixed in by the translucency (its color or map), and its back material, when switched on (also at
  a black translucency), on back faces, instead of its front material alone; a colored translucency is drawn as
  its mean (a line in the report). The translucency is weighted as VRayBlendMtl's coats are (measured), a
  translucency map counts with its checkbox off, as in V-Ray, and Force 1-sided sub-materials off over a
  double-sided VRayMtl lets no light through. EEVEE shows the light from behind as Cycles does, on Blender 4.2, 4.5
  and 5.2 (a thickness of 0 on its Material Output, measured); such a material renders Dithered, also at an opacity
  below 1, as EEVEE's Blended method lets no light through from behind.
- Materials: a Blend material is drawn as its material 1 with material 2 mixed over it by its mask (Use Curve on the
  mask) or its mix amount, as V-Ray 5.2 renders it (measured; then the scene's swatch rule, as for VRayBlendMtl's
  coats), instead of grey; with one material unset or switched off it gives the other one.
- Cameras: a VRayPhysicalCamera's exposure is imported in stops, as bright as V-Ray 5.2 renders it (its f-number,
  shutter speed and ISO, or its exposure value, with the lens's focus; measured): the scene camera's becomes the
  scene's view exposure, the others are named in the report's render line. The camera type is not read: a cinematic
  or video camera gets a still camera's exposure, which is wrong for it. Its vignetting and a white balance that is
  not neutral are lines in the report.
- Cameras: a Physical or VRayPhysicalCamera with depth of field on has it in Blender, focused at its focus or target
  distance with its f-number, instead of a line in the report.
- Lights: a V-Ray plane or disc light's directional narrows its beam: Blender's area light spread, with the power
  V-Ray gives the narrower beam (measured against V-Ray 5.2), instead of "directional is not imported". Cycles only:
  EEVEE ignores the spread, a line in the report.

### Changed

- Report: a material class MaxDrop has no rule for is named as the file's class directory names it, not by a bare
  ClassID; the Approximated block has a line for the procedural maps drawn with Blender's own pattern, by class
  (Noise and Cellular).
- Lights: a VRayIES or photometric web light whose IES file is found and read shines with the file's distribution in
  Cycles (an IES Texture node on a point light, the file kept inside the .blend), instead of a spot of 170 degrees; a
  VRayIES as bright as V-Ray 5.2 lights it (V-Ray's and Blender's rules measured apart), a web light too, and both
  read the file where V-Ray does: its azimuth and a web light's X, Y, Z rotation (measured: within 0.5 % on Blender
  5.2, but where Blender reads a file between its last two planes, and on 4.2 and 4.5 also next to its first); a
  VRayIES's own rotation is not read, a line in the report. EEVEE draws a plain point light of the light's flux,
  without the file's beam, with a custom distance of 100 m so that EEVEE's light threshold does not cut it off a
  couple of meters away (measured on 4.2, 4.5 and 5.2; Cycles ignores the setting, measured on 4.2 and 5.2).
- Maps: a Bitmap's and a VRayBitmap's placement turns the UV about the map's center before it tiles, as 3ds Max's
  placement does for a Checker and a Gradient Ramp (measured there), where the tiling came first: a different picture
  only with unequal U / V tiling and an angle. A CoronaBitmap keeps the order it had.

## [1.0.2] - 2026-11-25

### Added

- Transforms: a keyframe controller's out-of-range types (Cycle, Loop, Ping Pong, Linear, Relative Repeat) and its
  range are read, so an object whose keys start after frame 0 or end before it is placed as 3ds Max places it at
  frame 0, instead of at the nearest key; a list controller with Average on (Float, Position, Rotation, Scale List)
  averages its entries by their weights. An unknown out-of-range type, a Scale List weight after a turned scale axis
  and a few rarer cases are a line in the report.
- Objects: a mesh or curve with Cast Shadows off in 3ds Max (Object Properties) casts no shadows in Blender. Receive
  Shadows off, which Blender cannot set per object, is a line in the report.
- Objects: Rendering Control By Layer (Object Properties) is read: such an object renders, casts and receives shadows
  as its own layer says, as 3ds Max renders it, instead of by its own flags. A layer that does not render no longer
  turns rendering off for every object on it and on the layers below it (Disable in Renders on its collection): 3ds
  Max renders those objects unless they are set By Layer, and then only their own layer counts.
- Extrude: grid caps (Cap Type Grid) are made as 3ds Max makes them, with the grid of points 3ds Max puts inside each
  cap, so an extruded shape gets 3ds Max's vertex and triangle counts, instead of morph caps and a line in the
  report.
- Lights: a V-Ray light (plane, disc, sphere) whose own Cast shadows is off in 3ds Max casts no shadow in Blender; a
  dome light with it off is a line in the report (Blender's World has no such switch).
- Lights: a V-Ray mesh light is imported as an emissive mesh (the mesh it emits, at the light's place) instead of an
  empty: its strength in every units mode as bright as V-Ray 5.2 (measured) times Light Strength, one side or both,
  Flip normals, invisible (not seen by the camera, no shadow), affect diffuse, specular and reflections, on / off.
  Also a mesh light made with "Replace mesh with light", which keeps the mesh itself. Its mesh keeps its modifiers as
  V-Ray emits them: TurboSmooth, MeshSmooth, Shell and Symmetry become Blender modifiers on the emitter as on any
  mesh, an Extrude on a picked shape is made, and in lm and W the strength is spread over the mesh under them (a 5 mm
  Shell on a 200 mm plane about halves it, as in V-Ray). Other modifiers are left out (the mesh below them emits, a
  line in the report); a mesh light without a mesh stays an empty with a line in the report.
- CoronaMix: the Screen, Overlay, Color Dodge, Color Burn, Linear Burn, Linear Light, Hard Light and Exclusion
  operations are imported as nodes, in gamma 2.2 with "mix in sRGB" on as Corona does it, Color Dodge, Color Burn and
  Exclusion over maps by Corona's formulas, not clamped to 0..1 (Color Dodge of black under white gives white, as in
  Corona), and Gamma when its top is a grey color or a map that is a color (CoronaColor, VRayColor); a colored top
  over a bottom map that is a color is folded per channel. These were the first bitmap below and a line in the
  report; Soft Light, Vivid Light, Pin Light and Hard Mix keep that, the line now naming the operation.
- Corona materials: CoronaHairMtl is imported as a surface with the color Corona 12 renders a mesh with its melanin,
  pheomelanin, tint and transmission color (its diffuse color mixed in as Corona mixes it), its glossiness, IOR,
  opacity and bump, instead of grey; its tint map is named in the report; a CoronaShadowCatcherMtl makes its object a
  shadow catcher (Cycles) when the object has no other material. A CoronaScannedMtl or CoronaSlicerMtl stays grey,
  now with a line in the report naming what is left out, no longer listed as a material class without a rule.
- Corona media, measured against Corona 12 renders: a CoronaVolumeMtl is imported as a volume (Volume Absorption,
  Volume Scatter and Emission on the material's Volume output) instead of a grey box; the volumetric absorption and
  scattering of a CoronaPhysicalMtl and the absorption of a CoronaMtl, until now lines in the report, and a
  CoronaMtl's scattering are imported as a volume inside the glass. The absorption color is the color reached at its
  distance, the scattering color the share of that light scattered, the directionality the scattering's anisotropy,
  the emission its color over its distance. A CoronaVolumeMtl box has no surface at all, so more than four stacked or
  nested boxes render in Cycles (an invisible surface would spend two of its 8 transparent bounces per box), and a
  room-sized fog box is see-through in Solid view. A material whose medium scatters is named in the report, with
  Cycles' Volume Bounces to raise for multiple scattering (0, Blender's default, scatters once; not with Corona's
  single bounce on, which that default renders); the import changes no scene setting. Their maps, single bounce and a
  CoronaMtl's media mode 0 are lines in the report.
- Corona materials, measured against Corona 12 renders: a CoronaMtl with PBR mode off gets the roughness Corona
  renders for its glossiness (a glossiness of 0.4 is roughness 0.32, not 0.6), no longer a line in the report (a
  glossiness map still is: the curve is not applied to it); a CoronaPhysicalMtl in IOR mode Specular reads its base
  and clearcoat IORs as specular levels (0.5 is IOR 1.5) instead of IORs with a line in the report; CoronaPhysicalMtl
  translucency is a line in the report only in thin mode, the one mode Corona renders it in.

### Fixed

- Animation: an object animated through frame 0, in a file saved with the time slider elsewhere, is placed where 3ds
  Max places it at frame 0: between two Bezier, TCB or Smooth Rotation keys the value follows their tangents (Bezier
  handles, step keys, tension, continuity, bias and ease), instead of a straight line and a line in the report. A
  smooth, fast, slow, Linear or auto tangent is drawn a third of the segment long, as 3ds Max draws it, whatever
  length the key stores; a Linear tangent beside a custom or auto key follows the line to that key instead of a stale
  stored slope (up to 1.5 units off at frame 0 in a probe); a free tangent handle takes its length in frames of the
  scene's frame rate. Constant velocity on a Bezier Position key, scale keys along turned axes that differ, a TCB
  rotation of a whole revolution or more and a Linear Rotation of more than half a revolution (the long way round, as
  in 3ds Max) or a whole turn are placed as in 3ds Max too. A turn just short of a whole revolution, and a few rarer
  cases, still interpolate linearly with a line in the report.
- Objects: a LookAt Constraint target weight MaxDrop cannot read (an animated weight whose controller is missing,
  holds no value or is of an unknown class, a Float List none of whose entries gives a value, a weight that is not a
  number or not stored) counts as 50, the weight 3ds Max gives a new target, instead of 1 (0 for the Float List),
  which beside a weight of 100 almost dropped that target; a missing or value-less controller is now a line in the
  report too.
- Objects: a damaged or hostile file whose Editable Mesh or Editable Poly stores points that are not numbers, or
  points past Blender's single precision once the object offset and the unit scale are applied, imports that object
  as an empty with a line in the report, instead of a mesh with infinite or NaN points (a V-Ray mesh light with such
  a mesh stays an empty, a line in the report); stored UV coordinates that are not numbers become 0, a line in the
  report, and the mesh is kept. A shape whose curve points are past single precision (an NGon radius near the float
  range, say) imports as an empty with a line in the report; a rectangular section or round thickness that large is
  left out, a line in the report.
- Modifiers: a TurboSmooth or MeshSmooth on an open mesh keeps its corners (a boundary vertex of one face) where 3ds
  Max keeps them, instead of rounding them off: a half-modelled object smoothed below its Symmetry now welds at the
  seam with 3ds Max's vertex count, without a sliver or gap where the cut meets an open edge. MeshSmooth quad output,
  which is not Catmull-Clark, is a line in the report, as classic is.
- Modifiers: the rim a Shell builds on an open mesh (a panel, a wall, a box without its top), also above a Symmetry
  (a half-modelled object, mirrored, then shelled), shades hard against both surfaces, as in 3ds Max, instead of
  smooth into them, without a seam on the mirror plane: the mesh's open edges are marked sharp before the Solidify.
  Where Blender still differs, the report says so: auto smooth splitting the rim's sharper corners (a plane's), or
  the smoothing-group override with auto smooth off.
- Modifiers: a Shell below a Symmetry that cuts it where its rim lies on the slice plane (a half model shelled before
  its mirror) is now one closed shell as in 3ds Max, instead of keeping the rim's faces inside the seam and a false
  line about auto smooth corners: its Mirror goes below the Solidify (an open half box: 64 triangles, was 72). With
  the weld or slice off, or a rim that leaves the plane, the order stays and the report says so.
- Extrude: a shape extruded downwards (a negative amount) with only one of its caps on gets that cap where 3ds Max
  puts it, facing out with its material ID: Cap Start at the far end (Cap End at the shape), instead of at the other
  end; its sides map as 3ds Max maps them, V from the far end (0) to the shape (1), so a texture on the sides is no
  longer upside down (with Real-World Map Size V runs from the amount at the shape to 0 at the far end).
- Extrude: the sides of an extruded pie Arc shade sharp at its corners (the arc's ends and the center), as in 3ds
  Max, instead of round across the arc and both straight sides: the smoothing also breaks at a Bezier knot with a
  handle on its point.
- Extrude: a curved segment of a shape interpolated Adaptive gets its points where 3ds Max puts them, split at its
  middle piece by piece until each piece is nearly straight, so an uneven curve (an S, a hook, a tight bend) gets 3ds
  Max's vertex and face counts instead of more or fewer, and a clearly curved segment no longer becomes its chord.
  Curves next to a cusp or far from their object's origin can still differ (3ds Max rounds in float32).
- Extrude: a closed spline whose own edges cross, touch or run over each other (a bowtie, a slit drawn over itself, a
  knot moved without its handles, two knots on one spot, also its last knot on its first, right after a straight
  segment) gets no cap, morph or grid, as in 3ds Max, also when a curve leaves those knots and without Optimize,
  instead of caps 3ds Max does not make; it is no longer taken as a hole in another spline's cap (or as its
  container) and keeps its own direction. One line in the report counts them. A curve segment from a knot back to the
  same spot gets no interpolation steps under Optimize, as in 3ds Max.
- Extrude: a curve segment drawn almost straight (a vector a little off the line between its knots, up to about 2 %
  of its length) gets no interpolation steps under Optimize, as in 3ds Max, instead of its steps; one whose vectors
  run far past its ends on that line gets its steps under Optimize, as in 3ds Max (a rounded Rectangle with very
  short sides: no cap), instead of none.
- Shapes: a Multi/Sub-Object on a shape built as a curve gives each spline the entry for its segments' material ID,
  instead of ID 1's on every spline. A spline whose segments have different IDs takes its first segment's (a curve
  has one material per spline); the report says so when that changes its material.
- Shapes: an open shape that renders in 3ds Max with a round section (a Line, an Arc or an open Editable Spline with
  Enable In Renderer) is capped at both ends, as 3ds Max renders it, instead of a hollow tube with open ends.
- UVW Map: on a cylindrical or spherical map with a U tile that is not a whole number (2.5, say), the faces across
  the seam show the part of the image 3ds Max shows, instead of one half an image off; a vertex at a spherical map's
  center gets 3ds Max's coordinates (V 0.5, U of its face), instead of arbitrary ones from a rounding error.
- Materials: a material or map parameter animated in 3ds Max (a color, a glossiness, a multiplier, a Color
  Correction's custom rewiring, a map's Coordinates tiling, offset, angle or blur, an Output's amount, level or
  offset, a dome light VRayBitmap's rotation) takes its value at frame 0 from its controller (Bezier, Linear or TCB
  Float, Float List, Bezier Color) instead of the class's default, and that rewiring is no longer a line in the
  report. A parameter a controller holds that is approximated (a color between two keys) or left at its default
  (another controller class) is a line in the report naming the parameter, and marks the map's graph approximated.
- Materials: in a file saved in the 3ds Max 2012 format, an Output map (also the second side of a Falloff) keeps its
  map where the file stores no index for it, instead of being drawn as over a white map.
- Materials: a Standard material with the Anisotropic, Multi-Layer, Oren-Nayar-Blinn, Translucent or Strauss shader
  takes each map from its shader's own map slot, instead of Blinn's: a Strauss glossiness map no longer arrives as
  the diffuse map, an Anisotropic self-illumination map as the bump. A Strauss metalness map drives the metallic.
  Each map, its on switch and its amount are taken where 3ds Max keeps them, also on a material whose shader was
  switched from Blinn after it was created (3ds Max creates every Standard material as Blinn): a bump map whose
  amount was never set afterwards imports at 30 % instead of 100 %, a self-illumination map at 100 % instead of 30 %,
  and a map set before the switch (an Anisotropic bump map, for one) lands in its own input.
- Materials: a Standard material with the Anisotropic, Multi-Layer, Oren-Nayar-Blinn or Translucent shader takes its
  Diffuse Level into account, on the diffuse color and on a diffuse map, as 3ds Max renders it: a diffuse at a
  Diffuse Level of 40 % arrives as dark as 3ds Max renders it, instead of at full brightness; its Diffuse Level map
  is imported: it replaces the level by its amount, the mean of its colors, as 3ds Max does. A missing or animated
  diffuse, glossiness or specular level takes its own shader's default instead of Blinn's.
- Materials: a VRayMtl with reflection Fresnel off reflects its reflection color or map as it is at every angle over
  its diffuse, as V-Ray does, instead of that amount times a Fresnel curve (a 0.2 reflection reflected about 0.011
  facing the camera instead of 0.2, and the usual black to white Falloff in reflection reached a tenth of its
  brightness near the silhouette) or a metal in the reflection color that dropped the diffuse. Outside the metal rule
  below, a reflection below white, grey or colored, or a reflection map is drawn as a mirror (tinted by a bright
  colored reflection, mixed by its brightest channel) mixed by the amount over the material without reflection
  (checked against V-Ray 5.2 in Cycles: a 0.5 grey over a red diffuse within about 0.2 % facing the camera; where a
  colored reflection is saturated less diffuse shows than in V-Ray: 230 128 26 over a blue diffuse is 0.916 0.534
  0.178 facing the camera, V-Ray 0.918 0.658 0.806, the metal gave 0.900 0.503 0.102); EEVEE does not mirror
  neighbouring objects. A reflection map at full amount hides the swatch, so the bright swatch behind the usual
  Falloff no longer makes the material a metal; below full amount the swatch counts in proportion, and a map at 0 %
  amount is left out (the swatch alone). It is still a metal when that share of the swatch is bright (a mean of about
  137 grey or more) and the reflection has a channel at full or a reflection map beside it; a refracting one below
  that stays glass instead of an opaque metal. A constant metalness on a material that does not refract dims the
  diffuse by 1 - metalness and leaves the reflection color as it is, as V-Ray 5.2 renders it, instead of a metal in
  the diffuse color at metalness 1 (which dropped the reflection color) and no change at all below 1.
- Materials: a CoronaMtl (CoronaLegacyMtl) with a Fresnel IOR of 10 or more and a reflection map at full amount keeps
  its diffuse instead of becoming a metal colored by the map: as for VRayMtl, only the share of the reflection color
  the map leaves (times the reflection level) can make it a metal.
- Materials: a grey reflection (a VRayMtl's reflection color, a Standard, Physical or Corona reflection level below
  full) or a reflection map no longer brightens toward the silhouette: the whole Fresnel curve is scaled by it, as
  V-Ray does, through a Mix Shader over a copy of the Principled BSDF without reflection (a grey 128 sphere at IOR
  1.6 was about 50 % too bright near its rim in Cycles; it now matches V-Ray 5.2; the other renderers' materials
  follow the same rule, not checked against them). Such a material shades two Principled BSDFs instead of one: a
  scene of many may render somewhat slower (not measured).
- Glass: a grey or black reflection (or a reflection map) on refracting glass reflects that share of a white one and
  refracts the rest, as V-Ray does, instead of reflecting as much as a white reflection; with reflection Fresnel off
  (a VRayMtl) it reflects its reflection color or map at every angle and refracts the rest, instead of Blender's
  glass reflection (a 0.2 reflection on black glass gave 0.05 facing the camera rising toward the rim; it now gives
  0.2 everywhere in Cycles).
- Materials: a CoronaPhysicalMtl, a Standard material with the Strauss shader and the grey material of an unsupported
  class reflect their IOR's full Fresnel (Specular IOR Level 0.5, Blender's default) instead of half of it (0.25),
  which made every non-metal CoronaPhysicalMtl reflect too little.
- Materials: a CoronaPhysicalMtl that does not refract reflects as Corona 12 renders it when its IOR is outside 1 to
  3: an IOR below 1 as its reciprocal (0.5 as 2, was no reflection) and one above 3 as 3 (4 reflected 0.36, Corona
  0.25). A refracting one keeps its IOR (one below 1 is drawn as 1), with a line in the report.
- Materials: a CoronaMtl's diffuse, reflection, refraction and opacity levels scale the map in their slot as well as
  the color, as Corona's documentation says: a diffuse map at level 0.5 is drawn at half strength instead of full.
- Materials: the maps of a VRayFastSSS2, VRayCarPaintMtl and VRayCarPaintMtl2 take their slot's multiplier as their
  amount, as VRayMtl's do (a bump at 30 % no longer arrives at full strength), and a VRayFastSSS2's specular amount
  scales its specular.
- Materials: a wrapper whose first sub-material is empty no longer takes the next one where the renderer does not
  (rendered with V-Ray 5.2 and Corona 12): a VRayOverrideMtl without a base (V-Ray renders black), a Double Sided
  without a facing material or a VRay2SidedMtl without a front (that side is not rendered, or only half at a
  VRay2SidedMtl's default translucency) and a CoronaRaySwitchMtl whose direct material is empty or switched off
  (Corona renders nothing to the camera, it took the GI material) are the grey material with the reason in the
  report. A VRayBlendMtl without a base still gives its coat, with a report line (V-Ray renders the coat over
  nothing); a Shellac without a base gives its coat, as rendered. A Double Sided whose facing material is switched
  off is a line in the report: MaxDrop draws that material, as V-Ray 5.2 renders it (measured; V-Ray does the same
  for a VRayOverrideMtl's base switched off), but the 3ds Max scanline renders that side black.
- Materials: in a scene saved with the gamma on (3ds Max's default), an image map on a glossiness, roughness,
  metallic or opacity input, or as a mask, is decoded by its gamma as 3ds Max and V-Ray read it, instead of taken as
  stored: a 128 grey glossiness map with automatic gamma gives glossiness 0.22 as in V-Ray 5.2, not 0.50, and image
  masks are no longer too bright. With the gamma off a mask image is decoded like the colors it mixes (a mask between
  black and white now shows as in 3ds Max).
- Materials: a color map's constant (VRayColor, CoronaColor, a Mix color) on a glossiness, roughness, metallic or
  opacity input, and a Corona material's opacity color, are taken as stored in a scene saved with the gamma off, as
  V-Ray 5.2 renders them (a grey 64 glossiness map is glossiness 0.25, not 0.05).
- Materials: an RGB Tint, Output or Color Correction on a roughness, metallic, opacity or bump input works on the
  color below it instead of on its grey mean (a tint over a colored VRayColor or over an empty VRayColor2Bump), and
  an RGB Tint's colors there are taken as stored, so a tint of (128, 0, 0), (0, 64, 0), (0, 0, 32) on opacity gives
  V-Ray's measured 0.293 in a scene saved with the gamma off, not 0.094. A constant color in a normal map's normal
  slot (an empty Output or RGB Tint, a VRayColor) now tilts the normal as V-Ray renders a white map there, instead of
  a line in the report or a flat normal.
- Materials: an RGB Tint or an Output with levels as the mask of a Mix, CoronaMix or Composite on a color map tints
  the color below it and masks by the mean of the result, as V-Ray 5.2 renders it (measured, gamma on and off),
  instead of tinting the grey of that color: a tint of (128, 0, 0), (0, 64, 0), (0, 0, 32) over a (200, 100, 50)
  color now masks 0.172 with the gamma on (was 0.134); with the gamma off that mean is shown decoded, so an Output of
  level 0.5 over white masks 0.218 linear where V-Ray shows 0.214 (was 0.5). A Color Correction there is unchanged.
- Materials: in a scene saved with the gamma off, a colored image (a Bitmap, a VRayBitmap From 3ds Max) as the mask
  of a Mix between black and white masks by the mean of its pixel as stored, shown decoded, as V-Ray 5.2 renders it:
  a (200, 100, 50) PNG masks 0.177 linear, as in V-Ray (was 0.246); a grey image is unchanged. A Color Correction
  directly as such a mask now gives 0.177 where V-Ray shows 0.191 (was 0.412). The same rule now holds for such an
  image inside a mask, as a Corona layer mask and as a Standard material's Diffuse Level map (not measured); a Color
  Correction that rewires channels there picks them from the stored color and masks by the mean of the result.
- Materials: a constant color below 0 (an HDR CoronaColor, a CoronaMix layer with a negative offset or multiplier)
  over a map in a Mix, a CoronaMix mix or multiply, an RGB Multiply or a Composite is no longer taken as 0; with "mix
  in sRGB" off, every CoronaMix operation drawn as a Mix node keeps such a color too.
- Materials: in a scene saved with Corona as its renderer, an Output map whose map is switched off keeps that map, as
  Corona 12 renders it, instead of white (V-Ray and Scanline scenes keep white, as V-Ray renders it). An unset Output
  or RGB Tint, an RGB Tint switched off and an unset VRayColor2Bump are now measured in Corona and with the gamma on:
  the same as before.
- Maps: in a scene saved with the gamma off, color maps are mixed on the stored colors and shown decoded, as V-Ray
  5.2 and Corona 12 render them (measured), instead of mixing decoded colors: a Mix or Composite on a color input (a
  Mix of greys 40 and 220 at 50 % is 0.223 linear, not 0.369, and by a 50 % grey mask 0.225, not 0.171; a Composite
  layer at 50 % or in Addition, Screen and the other blend modes likewise), a Falloff (greys 40 and 220 gave 0.37 for
  V-Ray's 0.22), Color Correction, Output or RGB Tint on a color map, a map's amount below 1 on a color input, and a
  Mix, Composite, CoronaMix, Falloff or Color Correction inside a mask. Their images below are read as stored and the
  result goes through a Gamma node of 2.2. A Mix between black and white by a mask stays exact as before, and its mix
  amount is now decoded too (50 % is 0.214, not 0.5). An RGB Multiply was already within 0.005 and is unchanged.
- Maps: in a scene saved with the gamma off, a VRayBitmap (transfer function Auto, sRGB, None or Inverse gamma) and
  an EXR or HDR image (a Bitmap, a VRayBitmap From 3ds Max or Auto) on a color map or a mask show as V-Ray 5.2
  renders them, their own decode decoded once more for the display-referred scene, instead of brighter (a 128 grey
  VRayBitmap in sRGB: 0.038 linear instead of 0.216, measured). A dome light's texture gamma is now drawn (a Gamma
  node in the World) instead of a line in the report, so a gamma-off dome with an 8-bit VRayBitmap is darker; an EXR
  or HDR dome texture stays linear for the light it gives (a line in the report; measured as a light with V-Ray 5.2:
  no decode of each texel matches, and the material's would make a sun orders of magnitude too bright), while the
  camera sees the sky (such a texture, or an untextured dome's color) decoded, as V-Ray 5.2 shows it (a uniform 0.5
  sky was 0.5 for V-Ray's 0.21).
- Maps: a normal map or bump map image is read as V-Ray 5.2 and Corona 12 read it (measured) instead of always as
  stored: in a scene saved with the gamma on (or whose gamma setting is not found) a Bitmap at automatic gamma (or
  2.2) is decoded, which bends the normals of a map whose author left it so, as those renderers do; a CoronaBitmap at
  automatic gamma is decoded with the gamma on and off, and so is a VRayBitmap height at sRGB or Auto. A Bitmap at
  gamma 1.0, any Bitmap in a scene saved with the gamma off and a VRayBitmap below a normal map stay as stored (one
  V-Ray reading not followed: a VRayBitmap From 3ds Max directly in a bump slot with the gamma off). A CoronaNormal's
  Add gamma to input over an image is now applied (with the gamma on; with it off it changes nothing) instead of
  being a line in the report.
- Maps: a Bitmap that tiles or mirrors in one direction and not in the other, or a placed image that tiles, no longer
  shows a thin dark line at each tile and mirror line (EEVEE and Cycles): what it clips is now cut by a mask instead
  of Blender's Clip extension, which faded the image's border toward black.
- Color Correction: its saturation is drawn as 3ds Max and V-Ray 5.2 compute it (in HSL, towards the mean of the
  brightest and darkest channel), instead of Blender's HSV saturation, which kept a saturated color too bright; a
  saturation above 0 % leaves no channel below 0, as 3ds Max computes it (measured against V-Ray 5.2, with the hue,
  on six colors); a custom rewiring in a mask picks its channel instead of the mean.
- CoronaMix: in sRGB mode (the default) a layer below 0 (a negative offset or multiplier, or a bottom map below 0
  under Gamma) is taken by its magnitude before the operation, as Corona 12 does, for every operation run in gamma
  2.2 and Gamma, instead of left negative.
- Corona maps in a scene saved with the gamma off: a CoronaBitmap on a color map or mask and a CoronaColor's HDR
  color show as Corona 12 renders them there (measured), decoded once more for the display-referred scene as a
  VRayBitmap is, instead of too bright (a 128 grey CoronaBitmap was 0.216 linear where Corona shows 0.040; an HDR
  color of 2.0 now 4.95). A CoronaMix on a color map is computed on the values Corona holds and then decoded, as a
  Mix is, so its operations match Corona's. Data, normal and bump maps and scenes with the gamma on are unchanged.
- Corona materials: a colored opacity color, which Corona 12 renders per channel, is named in the report (the
  material keeps its mean as the alpha).
- VRayDirt in a scene that renders with Corona is white, as Corona 12 renders it, instead of its unoccluded color or
  map.
- Lights: a VRayIES whose intensity is not overridden is as bright as V-Ray 5.2 renders it (measured) when its IES
  file is found (by the texture lookup's rules): its power is scaled by the file's own flux over its rated lumens, as
  V-Ray scales the file (a relative-photometry file whose rated lumens exceed its luminaire's flux no longer arrives
  too bright). The file's header counts as V-Ray reads it: the ballast factor and the number of lamps (the report
  line about a file of more lamps is gone), type A and B files are read, with horizontal angles from -180 to 180 (of
  which only -90 to 90 gives light) and vertical angles from 0 that go on below 0 as V-Ray extends them, instead of
  being mirrored, and the candelas integrated linearly in angle (a coarse file's flux was over a third too high). A
  type A file with horizontal angles from 0 to 90 is dark, as is a file without light rated -1, as V-Ray renders
  them. A file not found, or one MaxDrop does not read (damaged, a type A or B file with 4 or more such vertical
  angles that vary, or another range V-Ray renders by no rule found), keeps the power as the flux, a line in the
  report.
- Lights: a VRayIES whose IES file is not found because the texture search stopped in a crowded folder says where it
  stopped, and the report lists that stop also when materials are not imported. The IES, dome and material lookups
  now walk the texture folders once per scene, not once each.
- Import: an AttributeError while reading a file (a defect in MaxDrop's reader) reports the file as not imported,
  with the traceback in the console, as a TypeError or KeyError already did, instead of ending the import.
- Scene packs: a map whose name holds an unassigned Unicode character, or bytes the archive's encoding cannot read,
  is skipped with a line in the report on every system, instead of failing the whole unpack on macOS (which cannot
  store such a name) while Windows and Linux wrote it; a `.max` so named is not offered as a scene.

## [1.0.1] - 2026-11-22

### Added

- Maps: a Falloff's edited mix curve is drawn as a Float Curve on its ratio, as 3ds Max evaluates it (a curve that
  bends a reflection or sheen ramp no longer renders linear), and a Mix's Use Curve as its transition zone (a Map
  Range over the mask, or folded into the mix amount) instead of a line in the report.
- Shapes: an NGon's corner radius and an Ellipse's outline are drawn as 3ds Max draws them, and a shape that renders
  with a rectangular section gets that section (a hidden bevel object beside it) instead of a round one; none of
  them is a line in the report any more, but a rectangular section on a shape that is not flat, which may turn
  otherwise than in 3ds Max.
- Shapes: a shape imported as a curve gets its material (a renderable railing, cable or frame no longer renders with
  Blender's default material); with a Multi/Sub-Object, the entry for material ID 1.
- Extrude: Use Shape IDs is read: each side face gets the material ID of the shape segment it comes from, as in
  3ds Max, so a Multi/Sub-Object puts its sub-materials on the right sides; it is no longer a line in the report.
- Primitives: Slice on a Sphere, Cylinder, Cone, Tube or Torus and the hemisphere of a Sphere (chopped or squashed)
  or a GeoSphere are imported as the mesh 3ds Max builds, cut planes and bases with their material IDs, smoothing
  groups and UVs, instead of a placeholder with a line in the report.
- LookAt Constraint: Keep Initial Offset and Set Orientation are applied, so a constrained object keeps the turn
  it was given in 3ds Max instead of facing its target straight; neither is a line in the report any more.
- Lights: a standard, photometric or VRayIES light whose shadows are off in 3ds Max casts no shadow in Blender;
  a VRayIES with an overridden light shape gets a spot radius from it (soft shadows), a shape other than a sphere
  drawn as a sphere of its largest size, a line in the report.
- Corona: a CoronaLayeredMtl mixes its layers over its base (each by its amount and mask, a Mix Shader per layer)
  instead of giving the base alone. CoronaPhysicalMtl brings its sheen, subsurface scattering and a metal's complex
  IOR, CoronaMtl its subsurface scattering; CoronaSkinMtl is imported (simplified: one subsurface layer), and a
  CoronaRaySwitchMtl or CoronaSelectMtl gives the material the camera sees or the one selected, instead of grey.
  Translucency, volumetric absorption, a metal edge color and CoronaMtl's glossiness with PBR mode off are named in
  the report.
- Lights: a VRayLight dome becomes the scene's World instead of an empty: its color or temperature, or its
  spherical texture (VRayBitmap or Bitmap) turned and locked as V-Ray shows it, its strength as bright as V-Ray 5.2
  times Light Strength, a hemisphere when spherical is off, invisible and the affect switches. The World before is
  kept (with a fake user, so saving keeps it) and the report names both; a second dome, also one in a later file of
  the same import, is a line in the report. A mesh light's report line names the node whose mesh it emits.
- CoronaMix: the Add, Subtract, Divide, Minimum, Maximum and Difference operations are imported as nodes, in gamma
  2.2 when "mix in sRGB" is on as Corona does it, and the layer multipliers and offsets are applied, instead of the
  first bitmap below and a line in the report.

### Changed

- CoronaColor: a temperature takes Corona's own color (measured) instead of an approximate curve that was up to
  0.04 off.
- Materials: an Output or RGB Tint map without a map of its own (or with it switched off) is drawn as 3ds Max and
  V-Ray 5.2 render it, white through its own output levels or tint, and a VRayColor2Bump without a map as the
  color (0.5, 0.5, 1) it renders (flat in a bump slot), instead of being left out with a line in the report.
  Measured in 3ds Max 2020 and V-Ray 5.2; Corona not measured. In a normal map's normal slot such an empty map is
  still left out with a line in the report (V-Ray tilts the normal by that white).
- Import: Esc while a windowed import reads a very large mesh stops the reading inside that mesh, so the next
  import can start at once (one mesh of 5.6 million face corners kept it busy for about a second more).

### Fixed

- Lights: a VRayIES whose intensity is overridden in cd is as bright as V-Ray renders it: its stored power is
  already the flux in lumens, it was taken as candelas (4π times too bright). Without the override, a line in the
  report says the power is taken as the flux (V-Ray scales the IES file by the power over the file's rated lumens,
  which are not read), and power 0 says the light is dark in V-Ray too, not that V-Ray takes the file's own
  intensity. Measured in V-Ray 5.2.
- Lights: a scaled V-Ray sphere light takes its X scale alone, as V-Ray does: its radius grows with it (Blender's
  point light keeps its radius whatever its object's scale), its power in the area units with its square; a
  larger Y or Z scale no longer makes it brighter.
- Colored data maps: a colored map on roughness, metallic or opacity, a Mix or layer mask or a bump height
  gives the mean of its channels, where Blender's own conversion weighed them by luminance (red 0.21, green 0.72,
  blue 0.07), so such a map rendered too rough or too smooth, too opaque or too clear. Measured in V-Ray 5.2 on a
  Mix mask, a glossiness map and an opacity map: pure red, green or blue gives 1/3.
- Images and the scene's gamma: in a scene saved with the gamma on and a file input gamma other than 2.2, a Bitmap
  with automatic gamma (and a VRayBitmap whose transfer function is From 3ds Max) is read with that input gamma, as
  3ds Max reads it (input gamma 1.0: linear, where MaxDrop read it as sRGB). In a scene saved with the gamma off, a
  Bitmap's gamma override does nothing, as in 3ds Max: the image is read as sRGB (an override of 1.0 made it too
  bright). Measured in V-Ray 5.2 renders; the report names an input gamma other than 2.2.
- CoronaColor: a temperature in a scene saved with the gamma off is decoded from sRGB like every other color there
  (and like VRayColor's temperature), as V-Ray renders it: 3000 K showed too pale.
- Maps in a scene saved with the gamma off: a colored constant on a mask (a VRayColor, a CoronaColor, a Mix's or
  Falloff's own color) takes the mean of its swatch before the sRGB curve, as V-Ray renders a mask: a red mask over
  a black-to-white Mix gives 0.09 instead of 0.33, which showed much too bright. Other data inputs (roughness,
  metallic) follow the same rule, not yet checked against V-Ray. Grey constants and scenes with the gamma on are
  unchanged.
- Bitmap, CoronaBitmap, VRayBitmap: Mirror is drawn as 3ds Max draws it, two copies per tile with the second one
  mirrored (a cropped image too), and it wins over Tile: a mirrored map with the default tiling is no longer drawn
  as a plain repeat. Tile, mirror and neither are kept per direction also without a crop (Tile U only no longer
  repeats in V).
- Shapes: an Arc with both Pie Slice and Reverse on starts where 3ds Max starts it (at its From angle, then the
  center), so its first vertex and an Extrude's side UVs on it are 3ds Max's.
- Extrude: the side UVs of a closed spline drawn the other way round (a clockwise outline, a counter-clockwise hole)
  start where 3ds Max starts them, instead of one step along.
- UVW Map: a corner on the axis of a cylindrical or spherical map (the pole of a sphere, the center of a cap) gets
  the U 3ds Max gives it: a turned gizmo no longer gives it an arbitrary angle (a texture smeared at the pole), and
  on a cylindrical map it takes U 0.5 as in 3ds Max instead of the mean of its face.
- Shapes: an Arc whose from and to angles are equal is a point, not a full circle, and angles below 0 or past 360
  are held there as 3ds Max holds them (from 10 to 370 ends at 360 instead of going round to 10).
- Modifiers: an object with a world-space modifier (a Map Scaler or another space-warp binding) on its stack arrives
  as its mesh, with the binding named in the report among the modifiers not applied, instead of as a placeholder of
  an unnamed class.
- Materials: the report names a peeled Double Sided material as 3ds Max does (it said "DoubleSided"), and a
  VRayFastSSS2 whose subsurface color cannot be read (animated, damaged) takes V-Ray's default grey instead of white.
- Modifiers: a Shell whose inner and outer surfaces both lie on one side of the original (inner -1 and outer 2, for
  one) arrives as a Solidify there instead of being left out, and one whose amounts add up to less than zero is
  turned inside out as 3ds Max makes it (both amounts negative used to face the wrong way). The report no longer
  names a Shell's smoothing-group override while auto smooth is on, which ignores it.
- Materials: a material or map with an animated parameter beside maps of its own (a VRayBlendMtl with an animated
  blend color, a VRayNormalMap with an animated multiplier) gets its maps from the right place instead of one
  shifted or lost (the bump map of such a VRayNormalMap was dropped).
- Import: a defect in MaxDrop's reader (a TypeError or KeyError while reading a file) reports that file as not
  imported, with the error in the reason and its traceback in the console for a bug report, instead of ending the
  import with a Python error. The other files of the run are still imported.
- Scene packs on Linux and macOS: a folder another program creates at the name of the unpack's folder in the
  instant before it is put in place is no longer taken over (renamed with a rename that never replaces; Windows
  already refused).
- Transforms: a NaN rotation stored in the file (a TCB, Linear or Bezier rotation, the axis of a scale) or a NaN
  or infinite pivot rotation is reported as a non-finite transform instead of read as no rotation without a word;
  a non-finite pivot position or pivot scale is now reported too. Such a node is placed without its transform (its
  children still placed under it), or for a pivot, without its object offset, as other non-finite transforms are.
- Transforms: an animated object in a file saved with the time slider away from frame 0 stands where 3ds Max shows
  it at frame 0, read from its keys, instead of where it was at the saved frame. Linear Float, TCB Float and Float
  List controllers (under Position XYZ, Euler XYZ or ScaleXYZ) are read instead of left at their default; list
  controllers use their weights (they were taken as 100 % unless animated); the Euler orders other than XYZ are
  applied instead of read as XYZ.

## [1.0.0] - 2026-11-21

### Added

- **Version 1.0**: an import shows its progress and Esc cancels it, large scenes stay within a time and memory
  budget (see `docs/BASELINE.md`), the Falloff, Output and RGB Tint maps, Composite's blend modes and masks and
  Color Correction's rewiring are drawn as nodes, files of 3ds Max 2012 and older are read with their names
  (checked on made-up data), and hostile files are refused by limits instead of running Blender out of memory.
  Checked on two commercial interior scenes on Blender 4.2 and 5.2, as for 0.1.0. What is not imported yet stays
  listed in `docs/SUPPORT.md`.
- Import: started from a window (a drop, or File > Import), an import runs in steps: the status bar shows what it
  does (unpacking with the bytes written, reading, building with the count) and Blender keeps drawing. Esc
  cancels it and removes everything that import made (objects, meshes, materials, images, collections, the report
  text it created; the scene camera and render size are put back), also the scenes of the run it had finished; an
  unpack is stopped and its staging folder removed, a finished pack folder stays. A finished import is one undo step.
  An undo or a file load from another window during the import cancels it the same way.
  Imports from scripts (`bpy.ops.import_scene.maxdrop(filepath=...)`) and without a window stay synchronous.

- Materials: the map wrappers that were simplified to their first bitmap are drawn as nodes, from what 3ds Max
  2020 renders (measured): a Falloff (Perpendicular / Parallel, Fresnel, Towards / Away in the viewing direction)
  as its two sides mixed by Layer Weight, Fresnel or the facing ratio, each side mixed with its color by the map
  amount; a Composite with its blend modes (all but linear burn, soft light, pin light and hard mix) and layer
  masks; Color Correction's rewiring; an Output map's levels; an RGB Tint's channel mix. Other Falloff types and
  directions and the four blend modes left out are simplified as before.

- Import: files of 3ds Max 2012 and older, whose names are 8-bit text in the code page of the computer that saved
  them, are read with their names: in the code page the file records, else as UTF-8, else Western (1252). The new
  option **Text Encoding** picks another code page (Central European, Cyrillic, Greek, Turkish, Japanese,
  Simplified and Traditional Chinese, Korean, UTF-8); Unicode files of 3ds Max 2013 and later ignore it. The File
  line of the popup says which code page Auto reads such a file in. No file of those versions has been imported
  yet: checked on made-up data.
- Tests: files saved by 3ds Max 2020 in the 2017, 2018 and 2019 formats, with accented and Chinese names; docs/
  SUPPORT.md lists which 3ds Max versions are tested, expected to work or not supported.
- Landing page: three short videos (a scene pack chosen in File > Import, the same pack dropped from File Explorer,
  the unpacked .max chosen in File > Import), recorded in Blender 5.2 with the scene's contents blurred, and
  pictures of the options and the report. The page and the README no longer say Blender stops responding during
  an import.
- Landing page in Vietnamese (`vi.html`), with the same pictures and videos; a link in the header switches between
  English and Tiếng Việt.

### Changed

- Import: Esc while a windowed import reads its file stops the reading at the next object (it ran to the end of
  the file, and a new import was refused until then), and a very large mesh is built in several steps, so Blender
  keeps drawing and Esc answers during it.
- Primitives: a primitive is built with array operations instead of one Python step per face corner, the same mesh
  about ten times faster: one with segments in the thousands (up to the cap of 2,097,152 face corners) takes a few
  tenths of a second instead of up to 4 s, and a scene of many such primitives no longer stalls the reading.
- Materials: an inverted Output (of a Bitmap or an Output map) with an RGB offset subtracts the offset, as 3ds Max
  renders it (it was added).
- Report: a scene saved with a view through no camera active (common) names its scene camera, the first camera, in
  the render line instead of raising a warning; a damaged Config stream is named as such, not as "no saved view".
- Materials: an Output, RGB Tint or VRayColor2Bump map without a map of its own (or an Output or RGB Tint with it
  switched off) is named in the report; it is drawn as before (directly in a slot, the material keeps its own color
  or value), but no longer silently.
- Report: a VRaySky as the environment map is named under "environment" instead of "object N" (the number was the
  map's, not an object's).
- Materials: a color map read as linear (an EXR or HDR file under automatic gamma, a VRayBitmap transfer function
  None, a gamma override other than 2.2) is loaded in the Linear Rec.709 color space instead of Non-Color, so its
  colors keep their primaries in a scene whose working space is not Linear Rec.709 (Non-Color where Blender's color
  management config lacks it). Data maps stay Non-Color.
- Import: a scene with more than 1,048,576 objects is refused, and a mesh with more than 67,108,864 vertices (or map
  vertices in one channel) or 134,217,728 face corners is skipped with an issue naming the counts, instead of
  running Blender out of memory. A file whose reading runs out of memory or recursion depth ends in "Not imported"
  with a reason, like any other damaged file.
- Scene packs: `.7z` and `.rar` need 7-Zip 26.02 or newer (was 25.01) or bsdtar 3.8.8 or newer (was 3.7.4), the
  first versions with the vendors' fixes of overflows in their RAR and 7-Zip readers; UnRAR stays at 7.23. On
  Windows this applies to its own `tar.exe` too: an older one is not used (install WinRAR or 7-Zip instead).

### Fixed

- Scene pack popup: when every name the pack folder could take is already someone else's folder, the popup says so
  (what the import would stop with) instead of "Unpacks into a folder named after the archive"; a pack replaced at
  the same path while the popup is open no longer shows the folder of the old one. "No free folder" and "Cannot
  write into" put the folder on a line of its own, so a long path no longer cuts off the end of the message.
- Primitives: a standard primitive whose Real-World Map Size data is damaged is built with that option off instead
  of as a placeholder.
- Scene packs: Blender closing at the moment an unpack creates its folder (or the folder of a pack with several
  scenes) no longer leaves an empty folder behind that makes the next unpack use `<name> (2)`.
- Scene packs: the hidden folders left by rare crashes or by several unpacks of one pack at once are cleaned up by
  a later unpack of that pack (a half-filled `.maxdrop-reclaim-*` folder once stale; a leftover beside the folder
  of a pack with several scenes by every unpack of that pack that writes), and a folder holding a scene is kept
  instead of removed; a folder name freed from a stale unpack is taken again when its folder cannot be renamed
  into place.

## [0.1.0] - 2026-11-19

### Added

- **First open of a whole scene**: a dropped V-Ray interior scene now opens through its own camera, lit by its own
  lights, at its real size. Checked on two commercial interior scenes on Blender 4.2 and 5.2 (see
  `docs/BASELINE.md`).
- Target cameras, target lights and other objects aimed by a Look At controller or a LookAt Constraint point where
  they point in 3ds Max (they kept the rotation of no controller before); their targets arrive as empties, not
  placeholders. The new import option **Keep Targets** aims the ones with a Look At controller at their targets
  with a Track To constraint, so they follow when a target moves (a roll or the Y axis keeps the fixed rotation).
- V-Ray lights: plane and disc lights arrive as area lights, sphere lights as point lights, with their size, color
  or color temperature, on / off, invisibility and diffuse / specular / reflection switches, and a power in watts
  from their units. The new import option **Light Strength** (default 1.43, calibrated so that Cycles matches V-Ray's
  brightness) scales every light. A scaled light is as bright as in V-Ray. Instances share one light. Mesh and dome lights are not imported yet (a line in
  the report).
- Standard lights (Omni, Spot, Direct), photometric lights (every shape and distribution), VRaySun and VRayIES
  arrive as Blender point, spot, area and sun lights, as bright as V-Ray 5.2 renders them (measured), with their
  cones, colors, Kelvin temperatures, on / off and diffuse / specular switches. What Blender cannot hold is a line
  in the report: decay other than inverse square, a Direct's beam, IES and web distributions (a wide spot, the file
  named), the sky model's sun color. A Skylight and a VRaySky environment are not imported yet (a line each).
- Cameras: Free, Target, Physical and VRayPhysicalCamera arrive as Blender cameras with 3ds Max's framing: the
  horizontal field of view whatever the render aspect (zoom, lens breathing and a specified FOV included, as 3ds Max
  and V-Ray render them), lens shift, clipping and orthographic width. For a file with a camera, the camera of the view 3ds
  Max renders (the locked render view, else the active viewport), else the first, becomes the scene camera and the
  file's render size Blender's; a file without a camera leaves the scene's render settings alone. Depth of field, distortion, tilt correction and V-Ray's exposure are lines in the report.

### Changed

- Scene packs: the import popup names the exact folder a pack unpacks into (`<archive> (2)` when that name is
  taken, `<archive>/<scene>` for a pack with several scenes), and names it again when the Scene field picks
  another scene.
- Scene packs: a password-protected pack gives one message, naming the archive, whether it is a `.zip`, a `.rar`
  with a password on its data or one with encrypted names; entry names in messages and the Scene field are shown
  with `/` on every backend, and no message says "drop the .max" any more.
- Materials: importing a scene again, or a scene that shares texture files with one already imported, uses the
  images already in the `.blend` for the same file and color space instead of loading copies (`name.001`); an
  image that was painted on, packed, linked from a library or given another alpha mode is left alone and the file
  loaded anew.

### Fixed

- Materials: a Bitmap or CoronaBitmap with automatic gamma reads an EXR or HDR file as linear, as 3ds Max and
  Corona do, instead of as sRGB (too dark); a VRayBitmap already did.
- A damaged `.max` whose objects reference objects that do not exist no longer risks crashing Blender 4.2 and 4.5
  (Python 3.11) after the import is refused.
- Scene packs: a hidden `.maxdrop-staging-*` folder left by an unpack that never finished (Blender closed or crashed
  mid-way) is removed by the next unpack into that folder once it is hours old; two imports of the same pack at
  once no longer make the second fail or replace a folder made in between: it takes the next free folder name (or
  reuses the first one's folder); a `.zip` listing more entries than MaxDrop reads is refused before its directory
  is loaded into memory; a Windows junction is no longer searched or written into, like a link.
- Texture lookup: a folder with millions of files no longer slows an import down. Each search place reads at most
  200,000 files and folders, the listing of the `.max` file's folder and its parent for `maps` / `textures`
  folders included, instead of reading every entry of a huge folder before stopping; the report names the folder
  where a search stopped.
- Import report: the status line names material problems on their own ("2 material problems, 1 issue") and the text
  MaxDrop Report states their total; a texture file that was found but did not load is listed under the material
  issues instead of the other issues.
- Import report: a Falloff, VRayDirt, Output, RGB Tint or VRayColor2Bump over a map that converts to nothing is no
  longer listed as a simplified map (it draws nothing; its lost map is reported), and no longer marks a Mix that
  hides it as approximated.
- Import report: the Unpacker line of a `.rar` or `.7z` scene pack names the program that wrote the files when the
  first one failed and another took over, not the one that only listed the pack.
- Materials: a cropped or placed Bitmap with tiling off no longer repeats over the whole surface, and its mirror
  setting now applies, per direction; a map on map channel 0 (vertex colors) is drawn on UV channel 1 and named in
  the import report instead of sampling a UV map that does not exist; a texture file that holds no image is named
  in the report instead of rendering magenta; a material whose conversion or build fails no longer stops the whole
  scene from importing: the scene comes in without it and the report says so.

## [0.0.5] - 2026-11-18

### Added

- **Shapes as curves**: Line, Editable Spline, Rectangle, Circle, Ellipse, Arc and NGon arrive as Blender curve
  objects with their splines, knots and handles as 3ds Max draws them, straight segments straight, open or closed,
  at their place in the hierarchy. A shape set to render in 3ds Max gets its thickness as a round bevel. The import
  report counts the curves.
- **Extrude**: a shape with an Extrude arrives as the mesh 3ds Max makes of it: walls, floors and ceilings drawn as
  outlines are closed, with caps (holes where one outline lies inside another), outward normals, material IDs,
  sharp corners and mapping coordinates. The import report counts it as applied.
- **UVW Map**: planar, box, cylindrical (with cap) and spherical UVW Map modifiers give the mesh the mapping the
  artist set, in their map channel, with the gizmo's place, turn and size, tiling, flips, alignment and Real-World
  Map Size, also on an extruded shape and with several UVW Maps on one stack. Faces across the seam of a round map
  do not smear. Shrink-wrap, face and XYZ-to-UVW keep the stored coordinates, as does a UVW Map above a modifier
  MaxDrop does not apply (each a line in the report).
- **TurboSmooth, MeshSmooth, Shell and Symmetry as Blender modifiers**: they arrive as Subdivision Surface, Solidify
  and Mirror in 3ds Max's order, with their iterations, Smooth Result and smoothing-group creases, inner and outer
  amounts, axis, flip, slice, weld threshold and a moved or turned mirror gizmo (an empty), so the evaluated mesh
  matches 3ds Max's. New import option **Modifiers: Keep as Blender Modifiers / Ignore**. One above a modifier
  MaxDrop does not evaluate stays off (a line in the report); the report counts the converted ones.
- **Primitives**: Box, Plane, Pyramid, Sphere, GeoSphere, Cylinder, Cone, Tube and Torus arrive as the meshes 3ds
  Max builds from their parameters (segments, smoothing, material IDs, mapping coordinates, Real-World Map Size,
  negative sizes) instead of empties, and take UVW Maps and the modifiers kept as Blender modifiers like any mesh.
  Slice and hemispheres are not built yet: such a primitive stays an empty, with a line in the report.

### Changed

- **Import report, modifiers**: the line of modifiers not applied says what that means, "ignored: the object
  arrives as its base object, or as its Extrude makes it", and the report lists the modifiers applied (Extrude,
  UVW Map) apart from those converted to a Blender modifier.

### Fixed

- **Multi/Sub-Object material IDs past the list**: a face whose material ID has no entry gets the sub-material
  3ds Max renders it with instead of no material: the list repeats every *highest ID* IDs (with IDs 3 and 7,
  face ID 10 takes 3 and 14 takes 7), in nested Multi/Sub-Objects too.

## [0.0.4] - 2026-11-17

### Added

- **Materials by MaxDrop's own rules**: VRayMtl, VRayLightMtl, VRayFastSSS2, the V-Ray car paints, Standard (every
  shader) and Physical Material become a Principled BSDF with their colors converted to Blender's linear colors,
  roughness, metalness, IOR, transmission, emission with its strength, coat, subsurface, bump and normal maps.
  Every IOR is kept between 1 and 100, the coat IOR of VRayCarPaintMtl too (a full coat_strength gives 100).
  Wrappers (VRay2SidedMtl, VRayBlendMtl, VRayOverrideMtl, VRayMtlWrapper, Double Sided, Shellac, Shell Material)
  give their sub-material; Multi/Sub-Object gives one slot per material ID. Each 3ds Max material is one Blender
  material, also when instances carry different materials.
- **Texture maps as nodes**: a Bitmap keeps its tiling, offset, rotation, tile and mirror, cropping and map
  channel; Mix, RGB Multiply, Color Correction and Composite become nodes; Falloff, VRayDirt and other wrappers
  give the map below them. Color maps load as sRGB, data maps as Non-Color. A map MaxDrop cannot convert is named
  in the report and never replaced by the color its wrapper holds for that slot: below a Color Correction the
  material keeps its own color (not the Color Correction's black); a Mix, RGB Multiply or CoronaMix uses its other
  map, or the material keeps its own color.
- **Corona materials by MaxDrop's own rules**: CoronaPhysicalMtl, CoronaMtl (CoronaLegacyMtl) and CoronaLightMtl
  become a Principled BSDF (roughness or glossiness mode, metalness, refraction, opacity, self-illumination,
  clearcoat, bump); CoronaLayeredMtl gives its base material. CoronaBitmap is imported like a Bitmap, CoronaColor as a
  color, CoronaMix (mix and multiply) as nodes, CoronaNormal as a Normal Map node.
- **VRayBitmap (VRayHDRI) as an image texture**, like a Bitmap: its coordinates, cropping, transfer function (None,
  Inverse gamma, sRGB, Auto) and multipliers; a Composite, Color Correction or Mix above it keeps its image.
- **Color swatches follow the scene's gamma**: a scene saved with 3ds Max's gamma on (2.2, the default) takes
  every swatch as linear, as V-Ray renders it, instead of decoding it from sRGB, which made flat colors one display
  gamma too dark (a 128 grey swatch 0.216 instead of 0.502); a scene saved with the gamma off keeps the sRGB decode.
  This covers material colors and the colors of Mix, Falloff, Color Correction, VRayDirt, RGB Multiply, CoronaMix,
  VRayColor and CoronaColor's color and hex value. The import report names the rule; a file without the setting is
  taken as gamma on.
- **VRayColor as a color**: RGB or temperature, times its RGB multiplier, with its color gamma; a Falloff, Color
  Correction or Mix mask above it now gives its color instead of a wrong one.
- In a scene saved in the 3ds Max 2012 format, a map whose stored reference is stale (a Falloff's map, a Normal
  Bump's normal map) now gets the map 3ds Max shows.
- **The import report covers the materials**: materials built and converted by class, wrappers and maps that
  were simplified, material and map classes without a rule, textures found per lookup step and the ones not found
  by file name (for a scene pack: whether the archive held the file), the material inputs this Blender version
  lacks (Thin Wall on 4.2 and 4.5) and what a rule could not convert. The status bar line counts the materials and
  warns when anything was simplified or left out. The bug report form asks for the report.

### Removed

- io_scene_max's engine (`import_max.py`), which still made the materials: Arnold Standard Surface, Raytrace and
  Architectural materials now arrive as a grey material with their name until MaxDrop converts them.

### Changed

- **Faster, with far less memory**: the file is read once, by MaxDrop's reader. Two large interior scenes that
  needed 3.7 GB and 14.4 GB of memory in 0.0.3 now need about 1.3 and 1.4 GB, and import up to four times faster (see
  `docs/BASELINE.md`).
- **Textures are found in more places**: the scene's folder, then `maps` or `textures` folders beside the scene,
  then the **Texture Search Folders** of the preferences (now searched, with their subfolders), and last the path
  stored in the scene, only when it is on a local drive. Network and device paths stored in a scene are never
  opened. Texture paths are read from the scene's asset list, where 3ds Max keeps them.
- **Scene packs unpack only the maps the scene uses**: of a pack's image and `.ies` files, only those the chosen
  scene's asset list names are written (every one when that list cannot be read); the import report counts the
  files left out. A map the scene does not use no longer stops the unpack for being encrypted or unreadable.

## [0.0.3] - 2026-11-15

### Added

- **Units** in the import options: **Auto** (default) takes the unit the scene was saved with, so a scene in
  millimeters, centimeters, inches or feet arrives at its real size in meters; Millimeters, Centimeters, Meters,
  Inches and Feet override it. A file that does not state its unit is imported at one meter per unit, with a
  warning.
- A **File** line in the options popup of a dropped `.max` (or of a scene pack already unpacked): the 3ds Max
  version, the renderer, the number of objects and the unit.
- Smoothing groups (sharp edges, flat faces), instances as shared meshes, every UV channel, the whole parent chain
  matched by the file's object references, layers as nested collections, and the hidden, frozen and renderable
  flags of objects and layers.
- An **import report** after every import: the unit, the objects and meshes built, layers, hidden and frozen
  objects, groups, and what was not converted (placeholders by class, modifiers not applied, unknown controllers,
  geometry errors), plus the unpack of a scene pack. It is printed to the system console and kept in the text
  **MaxDrop Report** (Text Editor); importing several files at once keeps all their reports there. The status
  line says whether anything was left out.
- A shear inside an object's transform (a scale along a rotated axis) is kept: Blender's world matrix is the one
  3ds Max computes. The rest of the transform goes into the object's parent inverse; an object without a parent
  that needs it gets the empty **MaxDrop Shear** (at the origin, custom property `maxdrop_helper`) as its parent.

### Changed

- Nodes, meshes and transforms are read by MaxDrop's own reader instead of io_scene_max's engine; only the
  materials still come from that engine. An object it cannot convert arrives as an empty with its 3ds Max class in
  the custom property `maxdrop_class`.
- **Scale** is now an extra factor on top of **Units**: a preset or script that set it to `0.001` for a
  millimeter scene now shrinks the scene a thousand times more; set it back to `1`.
- Every import makes a collection named after the file in the active collection, with one collection per layer.
- A damaged or hostile `.max` reports "Not imported" and the other files of the run still import; an import that
  fails while building removes the objects, collections and meshes it made.
- Box, Sphere, Cylinder, Cone, Torus and Plane primitives, Boolean objects and Bipeds arrive as empties until a
  later version converts them (0.0.2 rebuilt the primitives as Blender primitives).
- Each mesh gets the material of its first object: instances share one mesh, so they share its material.
- A large scene imports in about two thirds of the time 0.0.2 took ([docs/BASELINE.md](docs/BASELINE.md)); peak
  memory drops only a little while the materials are read by the old engine.

### Removed

- The **Apply Matrix** option (`use_apply_matrix`): node transforms are always applied.
- The **Collection** option (`use_collection`): a collection named after the file is always made.
- The **Primitive**, **Empty** and **Armature** items of **Object Filter**, which keeps **Material** and **UV Maps**.
  A preset or script that names a removed option or item fails with an error until it is edited.

## [0.0.2] - 2026-11-15

### Added

- **Scene packs**: *File › Import › MaxDrop* also takes the `.zip`, `.rar` or `.7z` a scene was downloaded as, and
  a `.rar` or `.7z` can be dropped onto the 3D Viewport (a dropped `.zip` goes to Blender's extension installer).
  The chosen `.max` is unpacked with the pack's image and `.ies` files into a folder named after the archive and
  imported from there; nothing else in the pack is written or run. A pack with several scenes asks which one in
  the options popup (**Scene**). An unpacked pack is used again, and so is a folder you extracted yourself.
- `.rar` and `.7z` are unpacked by a program already installed (UnRAR, 7-Zip or bsdtar), from fixed paths and,
  except for a bsdtar of macOS or Linux itself, only in versions without known extraction problems. MaxDrop bundles
  none.
- **Unpack Scene Packs Into** in the add-on preferences: next to the archive (default) or a folder of your choice,
  which is also used when the archive's folder cannot be written.

### Changed

- The file handler is labelled `MaxDrop (.max, .rar, .7z)` and the menu entry `MaxDrop (.max, .zip, .rar, .7z)`;
  their ids are unchanged.
- The extension's file permission says that scene archives are unpacked.
- Several `.max` files chosen at once are imported one after the other, each on its own: an object can no longer
  be parented to an object of the same name from another file.

## [0.0.1] - 2026-11-14

First release: a fork of [io_scene_max](https://github.com/nrgsille76/io_scene_max) 1.9.2 by Sebastian Schrand,
made installable next to the original. It imports what io_scene_max 1.9.2 imports, nothing more yet;
[docs/SUPPORT.md](docs/SUPPORT.md) lists it. Free software under the GNU General Public License, either version 3
of the License, or (at your option) any later version (GPL-3.0-or-later); the license text is in the extension
zip.

### Added

- **Import of 3ds Max `.max` scenes without 3ds Max**: drop a file onto the 3D Viewport, or *File › Import ›
  MaxDrop (.max)*. Editable Mesh and Editable Poly objects with UVs and material IDs, six primitives, transforms
  and parenting, and materials (Standard, Physical, Multi/Sub-Object, V-Ray, Corona, Arnold Standard Surface) as
  a Principled BSDF with one image per channel.
- **Check for Updates** in the add-on preferences: compares with the published repository and lets Blender
  install the newer version.
- **Texture search folders** in the add-on preferences. The list is stored from this version on; the importer
  starts using it in a later one.

### Changed (from io_scene_max 1.9.2)

- The extension id is `maxdrop`, the operator `import_scene.maxdrop` and the file handler `MaxDrop (.max)`, so
  both importers can be enabled together.
- The file handler no longer names an export operator that never existed.
