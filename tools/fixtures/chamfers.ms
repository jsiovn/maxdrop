-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- ChamferBox and ChamferCyl where parametric_objects and primitives_2017 show nothing (docs/FORMAT.md, "ChamferBox and
-- ChamferCyl"): the UVs around a ChamferBox in several segments, heights below 0, whole turns, fillets at and past their
-- limit. Left as they are (not collapsed), smoothed and with Generate Mapping Coords on; Real-World Map Size off where
-- nothing is said. Sizes: length x width x height or radius, height; segments: length x width x height or height, cap.
-- FixtureCBoxSegs: 22 x 31 x 17, fillet 3; 3 x 2 x 2 segments, 2 fillet segments.
-- FixtureCBoxFive: 14 x 9 x 18, fillet 2; 1 x 2 x 1 segments, 5 fillet segments.
-- FixtureCBoxDown: 13 x 16 x -11, fillet 1.5; 2 x 1 x 3 segments, 2 fillet segments.
-- FixtureCBoxDownReal: 12 x 8 x -7, fillet 1; 1 x 2 x 1 segments, 1 fillet segment, Real-World Map Size.
-- FixtureCBoxLimit: 15 x 6 x 9, a fillet of 50, which 3ds Max stores as 3, half the width; 2 x 1 x 2 segments, 2 fillet
--   segments.
-- FixtureCBoxPast: 16 x 21 x 19, fillet 5, then the height set to 4: 3ds Max leaves the fillet as it is; 1 x 2 x 1
--   segments, 3 fillet segments.
-- FixtureCBoxThin: 10 x 7 x 0.008, fillet 0; 2 x 1 x 1 segments, 2 fillet segments.
-- FixtureCBoxTurbo: 17 x 23 x 12, fillet 2; 2 x 1 x 1 segments, 2 fillet segments, under a TurboSmooth of one iteration.
-- FixtureCCylDown: 8, -13, fillet 1.5; 2 and 2 segments, 2 fillet segments, 7 sides.
-- FixtureCCylDownReal: 6, -9, fillet 1; 1 and 1 segments, 2 fillet segments, 5 sides, Real-World Map Size.
-- FixtureCCylReal: 11, 16, fillet 2.5; 2 and 2 segments, 3 fillet segments, 9 sides, Real-World Map Size.
-- FixtureCCylOne: 9, 15, fillet 2; 2 and 2 segments, 1 fillet segment, 6 sides.
-- FixtureCCylSliceDown: 9, -14, fillet 2; 2 and 2 segments, 2 fillet segments, 8 sides, Slice From 33 To 211.
-- FixtureCCylSliceDownReal: 7, -10, fillet 1; 1 and 2 segments, 1 fillet segment, 6 sides, From 300 To 120, Real-World
--   Map Size.
-- FixtureCCylWhole: 10, 12, fillet 1.5; 1 and 1 segments, 2 fillet segments, 8 sides, From 40 To 40.
-- FixtureCCylTurn: 7, 11, fillet 1; 2 and 1 segments, 2 fillet segments, 7 sides, From 360 To 0.
-- FixtureCCylRound: 5, 14, a fillet of 5, the radius; 2 and 1 segments, 3 fillet segments, 8 sides.
-- FixtureCCylHalf: 9, 12, a fillet of 6, half the height; 1 and 2 segments, 2 fillet segments, 7 sides.
-- FixtureCCylHalfSlice: 8, 10, a fillet of 5, half the height; 2 and 1 segments, 2 fillet segments, 6 sides, From 20 To
--   250.
-- FixtureCCylTurbo: 9, 13, fillet 1.5; 1 and 2 segments, 2 fillet segments, 7 sides, From 25 To 230, under a TurboSmooth
--   of one iteration.
-- FixtureCylinderTurn: a Cylinder, 8, 15; 2 and 1 segments, 7 sides, From 360 To 0, with a Standard material: the import
--   smoke test expects a mesh and a material from every fixture.
-- It runs in 3dsmaxbatch. It also writes, beside the scene:
-- - chamfers.mesh.jsonl: per object its base object's TriMesh, as primitives.ms writes its own; a number that is none (an
--   infinite V, on the axis of FixtureCCylHalfSlice) as null.
-- - chamfers.params.jsonl: per object "params", its ParamBlock2 ([id, name, type, value], angles in radians), and
--   "object", as parametric_objects.ms writes its own.
-- - chamfers.eval.jsonl: per object under a TurboSmooth, in object space, the evaluated mesh ("eval"), the mesh the
--   TurboSmooth receives ("probed") and 3ds Max's polygons of that one ("poly"), as stack_smoothed_caps.ms writes them.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)
	local g = (dotNetClass "Autodesk.Max.GlobalInterface").Instance
	local folder = @"C:\maxdrop_fixtures\"

	fn num x =
	(
		local s = formattedPrint (x as float) format:".7g"
		if (findString s "n") != undefined or (findString s "#") != undefined do return "null"  -- inf, nan, 1.#INF
		if s == "-0" then "0" else s
	)
	fn p3 p = "[" + num p.x + "," + num p.y + "," + num p.z + "]"
	fn flag b = if b then "1" else "0"
	fn joined items = (local s = ""; for i = 1 to items.count do s += (if i > 1 then "," else "") + items[i]; s)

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

	fn listed a =
	(
		local ss = stringStream ""
		format "[" to:ss
		for i = 1 to a.count do (if i > 1 do format "," to:ss; format "%" a[i] to:ss)
		format "]" to:ss
		ss as string
	)
	fn lessOne v =
	(
		local a = #()
		if classOf v == Point3 then a = #(v.x as integer - 1, v.y as integer - 1, v.z as integer - 1)
		else for x in v do append a ((x as integer) - 1)
		listed a
	)
	fn meshJson m back =
	(
		local vs = #(), fs = #(), sg = #(), ids = #(), vis = #()
		for i = 1 to m.numverts do append vs (p3 ((getVert m i) * back))
		for f = 1 to m.numfaces do
		(
			append fs (lessOne (getFace m f))
			append sg (getFaceSmoothGroup m f)
			append ids (getFaceMatID m f)
			local e = 0
			for k = 1 to 3 where getEdgeVis m f k do e += #(1, 2, 4)[k]
			append vis e
		)
		"{\"verts\":" + listed vs + ",\"faces\":" + listed fs + ",\"sg\":" + listed sg + ",\"mat\":" + listed ids + \
			",\"edges\":" + listed vis + "}"
	)
	fn polyJson p back =
	(
		local vs = #(), fs = #(), sg = #(), ids = #(), tv = #(), tf = #()
		for i = 1 to polyop.getNumVerts p do append vs (p3 ((polyop.getVert p i) * back))
		for f = 1 to polyop.getNumFaces p do
		(
			append fs (lessOne (polyop.getFaceVerts p f))
			append sg (polyop.getFaceSmoothGroup p f)
			append ids (polyop.getFaceMatID p f)
		)
		local s = "{\"verts\":" + listed vs + ",\"faces\":" + listed fs + ",\"sg\":" + listed sg + ",\"mat\":" + listed ids
		if polyop.getMapSupport p 1 do
		(
			for i = 1 to polyop.getNumMapVerts p 1 do append tv (p3 (polyop.getMapVert p 1 i))
			for f = 1 to polyop.getNumFaces p do append tf (lessOne (polyop.getMapFace p 1 f))
			s += ",\"tverts\":" + listed tv + ",\"tfaces\":" + listed tf
		)
		s + "}"
	)

	local made = #()
	append made (ChamferBox name:"FixtureCBoxSegs" length:22 width:31 height:17 fillet:3 length_segments:3 width_segments:2 \
		height_segments:2 fillet_segments:2 smooth:true mapcoords:true realWorldMapSize:false)
	append made (ChamferBox name:"FixtureCBoxFive" length:14 width:9 height:18 fillet:2 length_segments:1 width_segments:2 \
		height_segments:1 fillet_segments:5 smooth:true mapcoords:true realWorldMapSize:false)
	append made (ChamferBox name:"FixtureCBoxDown" length:13 width:16 height:-11 fillet:1.5 length_segments:2 width_segments:1 \
		height_segments:3 fillet_segments:2 smooth:true mapcoords:true realWorldMapSize:false)
	append made (ChamferBox name:"FixtureCBoxDownReal" length:12 width:8 height:-7 fillet:1 length_segments:1 width_segments:2 \
		height_segments:1 fillet_segments:1 smooth:true mapcoords:true realWorldMapSize:true)
	append made (ChamferBox name:"FixtureCBoxLimit" length:15 width:6 height:9 fillet:50 length_segments:2 width_segments:1 \
		height_segments:2 fillet_segments:2 smooth:true mapcoords:true realWorldMapSize:false)
	append made (ChamferBox name:"FixtureCBoxPast" length:16 width:21 height:19 fillet:5 length_segments:1 width_segments:2 \
		height_segments:1 fillet_segments:3 smooth:true mapcoords:true realWorldMapSize:false)
	append made (ChamferBox name:"FixtureCBoxThin" length:10 width:7 height:0.008 fillet:0 length_segments:2 width_segments:1 \
		height_segments:1 fillet_segments:2 smooth:true mapcoords:true realWorldMapSize:false)
	append made (ChamferBox name:"FixtureCBoxTurbo" length:17 width:23 height:12 fillet:2 length_segments:2 width_segments:1 \
		height_segments:1 fillet_segments:2 smooth:true mapcoords:true realWorldMapSize:false)
	append made (ChamferCyl name:"FixtureCCylDown" radius:8 height:-13 fillet:1.5 height_segments:2 fillet_segments:2 sides:7 \
		cap_segments:2 smooth_on:true slice_on:false slice_from:0 slice_to:0 mapcoords:true realWorldMapSize:false)
	append made (ChamferCyl name:"FixtureCCylDownReal" radius:6 height:-9 fillet:1 height_segments:1 fillet_segments:2 sides:5 \
		cap_segments:1 smooth_on:true slice_on:false slice_from:0 slice_to:0 mapcoords:true realWorldMapSize:true)
	append made (ChamferCyl name:"FixtureCCylReal" radius:11 height:16 fillet:2.5 height_segments:2 fillet_segments:3 sides:9 \
		cap_segments:2 smooth_on:true slice_on:false slice_from:0 slice_to:0 mapcoords:true realWorldMapSize:true)
	append made (ChamferCyl name:"FixtureCCylOne" radius:9 height:15 fillet:2 height_segments:2 fillet_segments:1 sides:6 \
		cap_segments:2 smooth_on:true slice_on:false slice_from:0 slice_to:0 mapcoords:true realWorldMapSize:false)
	append made (ChamferCyl name:"FixtureCCylSliceDown" radius:9 height:-14 fillet:2 height_segments:2 fillet_segments:2 sides:8 \
		cap_segments:2 smooth_on:true slice_on:true slice_from:33 slice_to:211 mapcoords:true realWorldMapSize:false)
	append made (ChamferCyl name:"FixtureCCylSliceDownReal" radius:7 height:-10 fillet:1 height_segments:1 fillet_segments:1 sides:6 \
		cap_segments:2 smooth_on:true slice_on:true slice_from:300 slice_to:120 mapcoords:true realWorldMapSize:true)
	append made (ChamferCyl name:"FixtureCCylWhole" radius:10 height:12 fillet:1.5 height_segments:1 fillet_segments:2 sides:8 \
		cap_segments:1 smooth_on:true slice_on:true slice_from:40 slice_to:40 mapcoords:true realWorldMapSize:false)
	append made (ChamferCyl name:"FixtureCCylTurn" radius:7 height:11 fillet:1 height_segments:2 fillet_segments:2 sides:7 \
		cap_segments:1 smooth_on:true slice_on:true slice_from:360 slice_to:0 mapcoords:true realWorldMapSize:false)
	append made (ChamferCyl name:"FixtureCCylRound" radius:5 height:14 fillet:5 height_segments:2 fillet_segments:3 sides:8 \
		cap_segments:1 smooth_on:true slice_on:false slice_from:0 slice_to:0 mapcoords:true realWorldMapSize:false)
	append made (ChamferCyl name:"FixtureCCylHalf" radius:9 height:12 fillet:6 height_segments:1 fillet_segments:2 sides:7 \
		cap_segments:2 smooth_on:true slice_on:false slice_from:0 slice_to:0 mapcoords:true realWorldMapSize:false)
	append made (ChamferCyl name:"FixtureCCylHalfSlice" radius:8 height:10 fillet:5 height_segments:2 fillet_segments:2 sides:6 \
		cap_segments:1 smooth_on:true slice_on:true slice_from:20 slice_to:250 mapcoords:true realWorldMapSize:false)
	append made (ChamferCyl name:"FixtureCCylTurbo" radius:9 height:13 fillet:1.5 height_segments:1 fillet_segments:2 sides:7 \
		cap_segments:2 smooth_on:true slice_on:true slice_from:25 slice_to:230 mapcoords:true realWorldMapSize:false)
	append made (Cylinder name:"FixtureCylinderTurn" radius:8 height:15 heightsegs:2 capsegs:1 sides:7 smooth:true slice:true \
		sliceFrom:360 sliceTo:0 mapcoords:true realWorldMapSize:false)

	fn named made name = (for o in made where o.name == name do return o; throw ("chamfers: no " + name))
	(named made "FixtureCBoxPast").height = 4
	for row in #(#("FixtureCBoxLimit", 3), #("FixtureCBoxPast", 5), #("FixtureCCylRound", 5), #("FixtureCCylHalf", 6), \
			#("FixtureCCylHalfSlice", 5)) do
		if (named made row[1]).fillet != row[2] do throw ("chamfers: the fillet of " + row[1])
	local smoothed = for name in #("FixtureCBoxTurbo", "FixtureCCylTurbo") collect named made name
	for o in smoothed do addModifier o (TurboSmooth iterations:1)
	(named made "FixtureCylinderTurn").material = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	for i = 1 to made.count do made[i].pos = [40 * (mod (i - 1) 6), 40 * ((i - 1) / 6), 0]

	local evaluated = for o in smoothed collect
	(
		local back = inverse o.objectTransform
		local e = snapshotAsMesh o
		o.modifiers[1].enabled = false
		local below = snapshotAsMesh o
		local s = "{\"name\":\"" + o.name + "\",\"eval\":" + meshJson e back + ",\"probed\":" + meshJson below back
		local copied = Editable_mesh()
		copied.mesh = below
		convertToPoly copied
		s += ",\"poly\":" + polyJson copied back + "}"
		delete copied
		o.modifiers[1].enabled = true
		s
	)

	makeDir folder all:true
	for o in made do snapshotAsMesh o  -- every stack evaluated before the save (the context boxes)
	saveMaxFile (folder + "chamfers.max") quiet:true

	local out = createFile (folder + "chamfers.mesh.jsonl")
	for o in made do format "%\n" (dumpMesh o) to:out
	close out
	out = createFile (folder + "chamfers.params.jsonl")
	for o in made do
	(
		local a = g.Animatable.GetAnimByHandle (dotNetObject "System.UIntPtr" (getHandleByAnim o.baseObject))
		format "{\"name\":\"%\",\"class\":\"%\",\"params\":%,\"object\":{\"realWorldMapSize\":%}}\n" o.name \
			((classOf o.baseObject) as string) (newBlock (a.GetReference 0)) (flag o.baseObject.realWorldMapSize) to:out
	)
	close out
	out = createFile (folder + "chamfers.eval.jsonl")
	for s in evaluated do format "%\n" s to:out
	close out
	"chamfers: " + (objects.count as string) + " objects"
)
