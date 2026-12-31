-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- The primitives in the 3ds Max 2017 format: when 3ds Max 2020 saves in it, Box, Pyramid, Sphere, Cylinder, Cone, Tube,
-- Torus, ChamferBox and ChamferCyl hold an old ParamBlock, as in older files (docs/FORMAT.md, "Primitives of files in
-- the 3ds Max 2017 format or older"), Plane and GeoSphere a ParamBlock2.
-- Left as they are (not collapsed), the parameters of each off their defaults and apart from one another:
-- FixtureBox17: length 21, width 32, height 43; 3 x 2 x 4 segments (width, length, height).
-- FixtureBox17NoMap: 11 x 13 x 17, Generate Mapping Coords off.
-- FixturePyramid17: width 22, depth 31, height 27; 2 x 3 x 4 segments, Real-World Map Size.
-- FixtureSphere17: radius 9, 13 segments, not smoothed, Base To Pivot.
-- FixtureSphere17Slice: radius 8, 12 segments, hemisphere 0.3 squashed, Slice From 25 To 245.
-- FixtureCylinder17: radius 10, height 23; 3 height and 2 cap segments, 11 sides.
-- FixtureCylinder17Slice: radius 7, height 12; 3 height and 2 cap segments, 9 sides, From 35 To 215, Real-World Map
--   Size.
-- FixtureCylinder17Anim: radius 6, its height 15 at frame 0 and 30 at frame 50; 2 height and 1 cap segments, 8 sides.
-- FixtureCone17: radius 9 and 4, height 19; 2 height and 3 cap segments, 10 sides, Real-World Map Size.
-- FixtureCone17Slice: radius 6 and 2, height 11; 2 height and 1 cap segments, 8 sides, From 40 To 160, not smoothed.
-- FixtureTube17: radius 12 and 7, height 18; 2 height and 3 cap segments, 9 sides.
-- FixtureTube17Slice: radius 6 and 4, height 9; 1 height and 2 cap segments, 7 sides, From 20 To 250, Real-World Map
--   Size.
-- FixtureTorus17: radius 14 and 4, 13 segments, 7 sides, rotation 25, twist 35, smooth 1.
-- FixtureTorus17Slice: radius 10 and 3, 9 segments, 6 sides, rotation 10, twist 45, smooth 3, From 30 To 230.
-- FixturePlane17: length 16, width 26; 3 x 2 segments. FixtureGeoSphere17: icosahedron, radius 8, 3 segments.
-- FixtureCBox17: length 14, width 24, height 19, fillet 2.5; 2 x 3 x 4 segments (length, width, height), 5 fillet
--   segments, smoothed, Real-World Map Size.
-- FixtureCBox17Flat: 11 x 13 x -9, fillet 1.5; 1 x 2 x 3 segments, 2 fillet segments, not smoothed, Generate Mapping
--   Coords off.
-- FixtureCCyl17: radius 10, height 22, fillet 2.5; 2 height, 3 fillet and 4 cap segments, 11 sides, From 33 To 211.
-- FixtureCCyl17Flat: radius 7, height -12, fillet 1.5; 1 height, 2 fillet and 3 cap segments, 7 sides, not smoothed,
--   Generate Mapping Coords off.
-- FixtureText17: "Ab" and "cde" (CR LF between them), Arial, size 18, kerning 1.25, leading 2.5, centered.
-- FixtureSlab17, a box converted to an Editable Poly, is there for the import smoke test, which expects a mesh from
-- every fixture. One Standard material on every node.
-- After it, so that no two switches of a class are equal in every object of it (a swapped pair of indexes shows):
-- FixtureSphere17Squash: radius 7, 10 segments, hemisphere 0.4 squashed, no slice.
-- FixtureCBox17Smooth: 9 x 16 x 12, fillet 2; 3 x 1 x 2 segments, 4 fillet segments, smoothed, Generate Mapping Coords
--   off.
-- FixtureCCyl17Smooth: radius 8, height 13, fillet 1.25; 1 height, 4 fillet and 2 cap segments, 9 sides, smoothed,
--   Generate Mapping Coords off.
-- FixtureCCyl17Slice: radius 9, height 16, fillet 2; 3 height, 1 fillet and 2 cap segments, 10 sides, From 40 To 290,
--   not smoothed, Generate Mapping Coords off.
-- It also writes, beside the scene (3ds Max 2020 holds a ParamBlock2 for every one of the primitives in memory):
-- - primitives_2017.mesh.jsonl: per primitive its base object's TriMesh at frame 0, as primitives.ms writes its own.
-- - primitives_2017.params.jsonl: per object "params" ([id, name, type, value], the ids of the ParamBlock2, angles in
--   radians), "interpolation" (the Text's second block) and "object", as parametric_objects.ms writes its own.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max 2020
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)
	sliderTime = 0
	local g = (dotNetClass "Autodesk.Max.GlobalInterface").Instance
	local folder = @"C:\maxdrop_fixtures\"

	fn num x = (local s = formattedPrint (x as float) format:".7g"; if s == "-0" then "0" else s)
	fn p3 p = "[" + num p.x + "," + num p.y + "," + num p.z + "]"
	fn flag b = if b then "1" else "0"
	fn joined items = (local s = ""; for i = 1 to items.count do s += (if i > 1 then "," else "") + items[i]; s)
	-- a string of printable ASCII, backslashes and line ends escaped
	fn quoted s =
	(
		s = substituteString s "\\" "\\\\"
		"\"" + (substituteString (substituteString s "\r" "\\r") "\n" "\\n") + "\""
	)

	fn dumpMesh o =
	(
		local ss = stringStream ""
		local m = o.baseObject.mesh
		local points = for i = 1 to m.numverts collect p3 (getVert m i)
		format "{\"name\":\"%\",\"class\":\"%\",\"verts\":[%],\"faces\":[" o.name ((classOf o) as string) \
			(joined points) to:ss
		local hasMap = meshop.getMapSupport m 1
		for f = 1 to m.numfaces do
		(
			local v = getFace m f
			format "%{\"v\":[%,%,%],\"vis\":[%,%,%],\"mat\":%,\"sg\":%" (if f > 1 then "," else "") \
				((v.x as integer) - 1) ((v.y as integer) - 1) ((v.z as integer) - 1) (flag (getEdgeVis m f 1)) \
				(flag (getEdgeVis m f 2)) (flag (getEdgeVis m f 3)) (getFaceMatID m f) (getFaceSmoothGroup m f) to:ss
			if hasMap do
			(
				local t = meshop.getMapFace m 1 f
				format ",\"uv\":[%,%,%]" (p3 (meshop.getMapVert m 1 t.x)) (p3 (meshop.getMapVert m 1 t.y)) \
					(p3 (meshop.getMapVert m 1 t.z)) to:ss
			)
			format "}" to:ss
		)
		format "]}" to:ss
		ss as string
	)

	-- an old ParamBlock (the Text's): names, MAXScript's properties in the order of its indexes, each checked
	fn oldBlock o block names =
	(
		if block.NumParams != names.count do throw ("primitives_2017: parameters of " + o.name)
		local items = for i = 0 to block.NumParams - 1 collect
		(
			local type = (block.GetParameterType i).value__
			local value = if type == 0 then block.GetFloat i 0 else block.GetInt i 0
			local shown = getProperty o names[i + 1]
			if classOf shown == BooleanClass do shown = if shown then 1 else 0
			if num shown != num value do throw ("primitives_2017: " + o.name + "." + names[i + 1])
			"[" + (i as string) + ",\"" + names[i + 1] + "\"," + (type as string) + "," + num value + "]"
		)
		"[" + joined items + "]"
	)
	fn newBlock block =
	(
		local items = for i = 0 to block.NumParams - 1 collect
		(
			local id = block.IndextoID i
			local def = block.GetParamDef id
			local type = def.Type.value__
			local value = if (findItem #(0, 5, 6, 7) type) > 0 then block.GetFloat id 0 0 else block.GetInt id 0 0
			"[" + ((id as integer) as string) + ",\"" + def.IntName + "\"," + (type as string) + "," + num value + "]"
		)
		"[" + joined items + "]"
	)
	fn paramsLine o =
	(
		local a = g.Animatable.GetAnimByHandle (dotNetObject "System.UIntPtr" (getHandleByAnim o.baseObject))
		local s = "{\"name\":\"" + o.name + "\",\"class\":\"" + ((classOf o.baseObject) as string) + "\",\"params\":"
		if superClassOf o.baseObject == shape then
			s += oldBlock o.baseObject (a.GetReference 1) #("size", "kerning", "leading") + ",\"interpolation\":" + \
				oldBlock o.baseObject (a.GetReference 2) #("steps", "optimize", "adaptive")
		else s += newBlock (a.GetReference 0)
		s += ",\"object\":{\"realWorldMapSize\":" + flag o.baseObject.realWorldMapSize
		if classOf o.baseObject == text do
			s += ",\"text\":" + quoted o.baseObject.text + ",\"font\":" + quoted o.baseObject.font + ",\"italic\":" + \
				flag o.baseObject.italic + ",\"underline\":" + flag o.baseObject.underline + ",\"alignment\":" + \
				(o.baseObject.alignment as string)
		s + "}}"
	)

	local primitives = #( \
		Box name:"FixtureBox17" length:21 width:32 height:43 widthsegs:3 lengthsegs:2 heightsegs:4 mapcoords:true \
			realWorldMapSize:false pos:[0, 0, 0], \
		Box name:"FixtureBox17NoMap" length:11 width:13 height:17 widthsegs:1 lengthsegs:1 heightsegs:1 mapcoords:false \
			realWorldMapSize:false pos:[40, 0, 0], \
		Pyramid name:"FixturePyramid17" width:22 depth:31 height:27 widthsegs:2 depthsegs:3 heightsegs:4 mapcoords:true \
			realWorldMapSize:true pos:[80, 0, 0], \
		Sphere name:"FixtureSphere17" radius:9 segs:13 smooth:false hemisphere:0 chop:0 recenter:true slice:false \
			mapcoords:true realWorldMapSize:false pos:[120, 0, 0], \
		Sphere name:"FixtureSphere17Slice" radius:8 segs:12 smooth:true hemisphere:0.3 chop:1 recenter:false slice:true \
			sliceFrom:25 sliceTo:245 mapcoords:true realWorldMapSize:false pos:[160, 0, 0], \
		Cylinder name:"FixtureCylinder17" radius:10 height:23 heightsegs:3 capsegs:2 sides:11 smooth:true slice:false \
			mapcoords:true realWorldMapSize:false pos:[0, 60, 0], \
		Cylinder name:"FixtureCylinder17Slice" radius:7 height:12 heightsegs:3 capsegs:2 sides:9 smooth:true slice:true \
			sliceFrom:35 sliceTo:215 mapcoords:true realWorldMapSize:true pos:[40, 60, 0], \
		Cylinder name:"FixtureCylinder17Anim" radius:6 height:15 heightsegs:2 capsegs:1 sides:8 smooth:true slice:false \
			mapcoords:true realWorldMapSize:false pos:[80, 60, 0], \
		Cone name:"FixtureCone17" radius1:9 radius2:4 height:19 heightsegs:2 capsegs:3 sides:10 smooth:true slice:false \
			mapcoords:true realWorldMapSize:true pos:[0, 110, 0], \
		Cone name:"FixtureCone17Slice" radius1:6 radius2:2 height:11 heightsegs:2 capsegs:1 sides:8 smooth:false slice:true \
			sliceFrom:40 sliceTo:160 mapcoords:true realWorldMapSize:false pos:[40, 110, 0], \
		Tube name:"FixtureTube17" radius1:12 radius2:7 height:18 heightsegs:2 capsegs:3 sides:9 smooth:true slice:false \
			mapcoords:true realWorldMapSize:false pos:[80, 110, 0], \
		Tube name:"FixtureTube17Slice" radius1:6 radius2:4 height:9 heightsegs:1 capsegs:2 sides:7 smooth:true slice:true \
			sliceFrom:20 sliceTo:250 mapcoords:true realWorldMapSize:true pos:[120, 110, 0], \
		Torus name:"FixtureTorus17" radius1:14 radius2:4 segs:13 sides:7 tubeRotation:25 tubeTwist:35 smooth:1 slice:false \
			mapcoords:true realWorldMapSize:false pos:[0, 160, 0], \
		Torus name:"FixtureTorus17Slice" radius1:10 radius2:3 segs:9 sides:6 tubeRotation:10 tubeTwist:45 smooth:3 \
			slice:true sliceFrom:30 sliceTo:230 mapcoords:true realWorldMapSize:false pos:[50, 160, 0], \
		Plane name:"FixturePlane17" length:16 width:26 widthsegs:3 lengthsegs:2 mapcoords:true realWorldMapSize:false \
			pos:[90, 160, 0], \
		GeoSphere name:"FixtureGeoSphere17" radius:8 segs:3 baseType:2 smooth:true hemisphere:false baseToPivot:false \
			mapcoords:true realWorldMapSize:false pos:[130, 160, 0], \
		ChamferBox name:"FixtureCBox17" length:14 width:24 height:19 fillet:2.5 length_segments:2 width_segments:3 \
			height_segments:4 fillet_segments:5 smooth:true mapcoords:true realWorldMapSize:true pos:[0, 210, 0], \
		ChamferBox name:"FixtureCBox17Flat" length:11 width:13 height:-9 fillet:1.5 length_segments:1 width_segments:2 \
			height_segments:3 fillet_segments:2 smooth:false mapcoords:false realWorldMapSize:false pos:[40, 210, 0], \
		ChamferCyl name:"FixtureCCyl17" radius:10 height:22 fillet:2.5 height_segments:2 fillet_segments:3 sides:11 \
			cap_segments:4 smooth_on:true slice_on:true slice_from:33 slice_to:211 mapcoords:true realWorldMapSize:false \
			pos:[80, 210, 0], \
		ChamferCyl name:"FixtureCCyl17Flat" radius:7 height:-12 fillet:1.5 height_segments:1 fillet_segments:2 sides:7 \
			cap_segments:3 smooth_on:false slice_on:false slice_from:0 slice_to:0 mapcoords:false realWorldMapSize:false \
			pos:[120, 210, 0])
	local animated = primitives[8]
	with animate on at time 50 animated.height = 30
	sliderTime = 0
	local times = for k in animated.baseObject.height.controller.keys collect (k.time.frame as integer)
	if times.count != 2 or times[1] != 0 or times[2] != 50 or animated.height != 15 do
		throw "primitives_2017: the keys of FixtureCylinder17Anim"

	local words = text name:"FixtureText17" text:"Ab\r\ncde" font:"Arial" size:18 kerning:1.25 leading:2.5 alignment:2 \
		pos:[30, 260, 0]
	local slab = Box name:"FixtureSlab17" length:10 width:10 height:2 mapcoords:true pos:[120, 260, 0]
	convertToPoly slab
	local added = #( \
		Sphere name:"FixtureSphere17Squash" radius:7 segs:10 smooth:true hemisphere:0.4 chop:1 recenter:false slice:false \
			mapcoords:true realWorldMapSize:false pos:[200, 0, 0], \
		ChamferBox name:"FixtureCBox17Smooth" length:9 width:16 height:12 fillet:2 length_segments:3 width_segments:1 \
			height_segments:2 fillet_segments:4 smooth:true mapcoords:false realWorldMapSize:false pos:[160, 210, 0], \
		ChamferCyl name:"FixtureCCyl17Smooth" radius:8 height:13 fillet:1.25 height_segments:1 fillet_segments:4 sides:9 \
			cap_segments:2 smooth_on:true slice_on:false slice_from:0 slice_to:0 mapcoords:false realWorldMapSize:false \
			pos:[200, 210, 0], \
		ChamferCyl name:"FixtureCCyl17Slice" radius:9 height:16 fillet:2 height_segments:3 fillet_segments:1 sides:10 \
			cap_segments:2 smooth_on:false slice_on:true slice_from:40 slice_to:290 mapcoords:false \
			realWorldMapSize:false pos:[240, 210, 0])

	local mat = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	for o in (objects as array) do o.material = mat

	makeDir folder all:true
	for o in (objects as array) do nodeGetBoundingBox o (matrix3 1)  -- every object evaluated before the save
	if not (saveMaxFile (folder + "primitives_2017.max") saveAsVersion:2017 quiet:true) do
		throw "primitives_2017: not saved"

	local out = createFile (folder + "primitives_2017.mesh.jsonl")
	for o in primitives + added do format "%\n" (dumpMesh o) to:out
	close out
	out = createFile (folder + "primitives_2017.params.jsonl")
	for o in primitives do format "%\n" (paramsLine o) to:out
	format "%\n" (paramsLine words) to:out
	for o in added do format "%\n" (paramsLine o) to:out
	close out
	"primitives_2017: " + (objects.count as string) + " objects"
)
