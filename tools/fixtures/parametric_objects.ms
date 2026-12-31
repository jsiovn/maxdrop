-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Objects 3ds Max builds from parameters, which MaxDrop does not read yet (docs/FORMAT.md, "Shapes" and "Primitives"),
-- left as they are (not collapsed). Every parameter that is about its class is off its default in one of them:
-- FixtureTextLine: "AB" and an escape, \U+00C4 (one character), Arial, size 31, kerning 1.5, left, 3 interpolation steps,
--   Real-World Map Size.
-- FixtureTextLines: "Ab", "c d", an empty line and "E" (CR LF between them), Times New Roman, italic and underlined, size
--   20, kerning -0.5, leading 3, right, adaptive.
-- FixtureTextJustify: "ab c", an LF alone (3ds Max keeps one line), "de", then after a CR LF "f gh", Courier New, size
--   10, leading -1, justified, not optimized.
-- FixtureTextExtrude: "AO" and "I" (CR LF between them), Arial, italic only, size 12, centered, 1 step, under an Extrude
--   of 5 with mapping coordinates.
-- FixtureCBox: length 20, width 30, height 40, fillet 3; one segment a side and 3 fillet segments, smoothed.
-- FixtureCBoxReal: 11 x 17 x 13, fillet 2; 2 x 3 x 4 segments (length, width, height), 2 fillet segments, Real-World Map
--   Size.
-- FixtureCBoxFlat: 10 x 12 x -8, fillet 1; 1 fillet segment, not smoothed, Generate Mapping Coords off.
-- FixtureCBoxSharp: 10 x 12 x 8, fillet 0; 2 fillet segments.
-- FixtureCCyl: radius 11, height 21, fillet 2; 1 height, 3 fillet and 1 cap segments, 12 sides, smoothed.
-- FixtureCCylSlice: radius 9, height 14, fillet 1.5; 2 height, 2 fillet and 3 cap segments, 10 sides, Slice From 33 To
--   211, Real-World Map Size.
-- FixtureCCylFlat: radius 6, height -10, fillet 1; 1 fillet segment, 7 sides, not smoothed, Generate Mapping Coords off.
-- FixtureCCylSharp: radius 6, height 10, fillet 0; 2 fillet and 2 cap segments, 8 sides.
-- FixtureHelix: radius 11 and 7, height 23, 2.5 turns, bias 0.3, counter-clockwise. FixtureHelixBack: radius 5 and 8,
--   height 12, 1.25 turns, bias -0.4, clockwise. FixtureHelixFlat: radius 10 and 4, height 0, 3 turns, bias 0.
-- FixtureStar: radius 21 and 13, 7 points, distortion 15, fillet radius 1.5 and 2.5. FixtureStarPlain: radius 12 and 5, 5
--   points. FixtureStarFillets: radius 9 and 14, 4 points, distortion -20, fillet radius 2 and 1.
-- FixtureDonut: radius 31 and 17. FixtureDonutSwap: radius 6 and 9, 4 steps.
-- FixtureBox, a box with a Standard material, is there for the import smoke test, which expects a mesh and a material from
-- every fixture.
-- It also writes, beside the scene:
-- - parametric_objects.mesh.jsonl: per ChamferBox and ChamferCyl its TriMesh, as primitives.ms writes its own: the oracle
--   has counts only.
-- - parametric_objects.params.jsonl: per object "params", the block of its parameters ([id or index, name, type, value];
--   type: the SDK's ParamType2, for an old ParamBlock its ParamType; angles in radians, as stored), "interpolation", a
--   shape's second block, and "object", what is in neither. An old block names nothing: the names are MAXScript's, and the
--   script stops where the block's value is not the property's.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)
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

	-- an old ParamBlock: names, MAXScript's properties in the order of its indexes, each checked against its value
	fn oldBlock o block names =
	(
		if block.NumParams != names.count do throw ("parametric_objects: parameters of " + o.name)
		local items = for i = 0 to block.NumParams - 1 collect
		(
			local type = (block.GetParameterType i).value__
			local value = if type == 0 then block.GetFloat i 0 else block.GetInt i 0
			local shown = getProperty o names[i + 1]
			if classOf shown == BooleanClass do shown = if shown then 1 else 0
			if names[i + 1] == "direction" or names[i + 1] == "points" do shown = shown as integer
			if num shown != num value do throw ("parametric_objects: " + o.name + "." + names[i + 1])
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
	fn paramsLine o names =
	(
		local a = g.Animatable.GetAnimByHandle (dotNetObject "System.UIntPtr" (getHandleByAnim o.baseObject))
		local s = "{\"name\":\"" + o.name + "\",\"class\":\"" + ((classOf o.baseObject) as string) + "\",\"params\":"
		if superClassOf o.baseObject == shape then
		(
			s += oldBlock o.baseObject (a.GetReference 1) names
			if isProperty o.baseObject #steps do
				s += ",\"interpolation\":" + oldBlock o.baseObject (a.GetReference 2) #("steps", "optimize", "adaptive")
		)
		else s += newBlock (a.GetReference 0)
		s += ",\"object\":{\"realWorldMapSize\":" + flag o.baseObject.realWorldMapSize
		if classOf o.baseObject == text do
			s += ",\"text\":" + quoted o.baseObject.text + ",\"font\":" + quoted o.baseObject.font + ",\"italic\":" + \
				flag o.baseObject.italic + ",\"underline\":" + flag o.baseObject.underline + ",\"alignment\":" + \
				(o.baseObject.alignment as string)
		s + "}}"
	)

	local a = text name:"FixtureTextLine" text:"AB\\U+00C4" font:"Arial" size:31 kerning:1.5 leading:0 alignment:1 steps:3 \
		realWorldMapSize:true pos:[0, 0, 0]
	local b = text name:"FixtureTextLines" text:"Ab\r\nc d\r\n\r\nE" font:"Times New Roman" size:20 kerning:-0.5 leading:3 \
		alignment:3 italic:true underline:true adaptive:true pos:[100, 0, 0]
	local c = text name:"FixtureTextJustify" text:"ab c\nde\r\nf gh" font:"Courier New" size:10 kerning:0 leading:-1 \
		alignment:4 optimize:false pos:[130, 0, 0]
	local d = text name:"FixtureTextExtrude" text:"AO\r\nI" font:"Arial" size:12 kerning:0 leading:0 alignment:2 steps:1 italic:true \
		pos:[230, 0, 0]
	addModifier d (Extrude amount:5 mapcoords:true)
	local texts = #(a, b, c, d)

	local boxes = #( \
		ChamferBox name:"FixtureCBox" length:20 width:30 height:40 fillet:3 length_segments:1 width_segments:1 \
			height_segments:1 fillet_segments:3 smooth:true mapcoords:true realWorldMapSize:false pos:[0, 60, 0], \
		ChamferBox name:"FixtureCBoxReal" length:11 width:17 height:13 fillet:2 length_segments:2 width_segments:3 \
			height_segments:4 fillet_segments:2 smooth:true mapcoords:true realWorldMapSize:true pos:[40, 60, 0], \
		ChamferBox name:"FixtureCBoxFlat" length:10 width:12 height:-8 fillet:1 length_segments:1 width_segments:1 \
			height_segments:1 fillet_segments:1 smooth:false mapcoords:false realWorldMapSize:false pos:[70, 60, 0], \
		ChamferBox name:"FixtureCBoxSharp" length:10 width:12 height:8 fillet:0 length_segments:1 width_segments:1 \
			height_segments:1 fillet_segments:2 smooth:true mapcoords:true realWorldMapSize:false pos:[100, 60, 0], \
		ChamferCyl name:"FixtureCCyl" radius:11 height:21 fillet:2 height_segments:1 fillet_segments:3 sides:12 \
			cap_segments:1 smooth_on:true slice_on:false slice_from:0 slice_to:0 mapcoords:true realWorldMapSize:false \
			pos:[0, 110, 0], \
		ChamferCyl name:"FixtureCCylSlice" radius:9 height:14 fillet:1.5 height_segments:2 fillet_segments:2 sides:10 \
			cap_segments:3 smooth_on:true slice_on:true slice_from:33 slice_to:211 mapcoords:true realWorldMapSize:true \
			pos:[40, 110, 0], \
		ChamferCyl name:"FixtureCCylFlat" radius:6 height:-10 fillet:1 height_segments:1 fillet_segments:1 sides:7 \
			cap_segments:1 smooth_on:false slice_on:false slice_from:0 slice_to:0 mapcoords:false realWorldMapSize:false \
			pos:[70, 110, 0], \
		ChamferCyl name:"FixtureCCylSharp" radius:6 height:10 fillet:0 height_segments:1 fillet_segments:2 sides:8 \
			cap_segments:2 smooth_on:true slice_on:false slice_from:0 slice_to:0 mapcoords:true realWorldMapSize:false \
			pos:[100, 110, 0])

	local helices = #( \
		helix name:"FixtureHelix" radius1:11 radius2:7 height:23 turns:2.5 bias:0.3 direction:1 pos:[0, 160, 0], \
		helix name:"FixtureHelixBack" radius1:5 radius2:8 height:12 turns:1.25 bias:-0.4 direction:0 pos:[40, 160, 0], \
		helix name:"FixtureHelixFlat" radius1:10 radius2:4 height:0 turns:3 bias:0 direction:1 pos:[80, 160, 0])
	local stars = #( \
		star name:"FixtureStar" radius1:21 radius2:13 points:7 distort:15 fillet1:1.5 fillet2:2.5 pos:[0, 210, 0], \
		star name:"FixtureStarPlain" radius1:12 radius2:5 points:5 distort:0 fillet1:0 fillet2:0 pos:[50, 210, 0], \
		star name:"FixtureStarFillets" radius1:9 radius2:14 points:4 distort:-20 fillet1:2 fillet2:1 pos:[90, 210, 0])
	local donuts = #( \
		donut name:"FixtureDonut" radius1:31 radius2:17 pos:[0, 270, 0], \
		donut name:"FixtureDonutSwap" radius1:6 radius2:9 steps:4 pos:[60, 270, 0])

	local slab = Box name:"FixtureBox" length:10 width:10 height:2 mapcoords:true pos:[0, -60, 0]
	convertToPoly slab
	slab.material = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)

	makeDir folder all:true
	for o in (objects as array) do nodeGetBoundingBox o (matrix3 1)  -- every object evaluated before the save
	saveMaxFile (folder + "parametric_objects.max") quiet:true

	local out = createFile (folder + "parametric_objects.mesh.jsonl")
	for o in boxes do format "%\n" (dumpMesh o) to:out
	close out
	out = createFile (folder + "parametric_objects.params.jsonl")
	for row in #(#(texts, #("size", "kerning", "leading")), #(boxes, #()), \
			#(helices, #("radius1", "radius2", "height", "turns", "bias", "direction")), \
			#(stars, #("radius1", "radius2", "points", "distort", "fillet1", "fillet2")), \
			#(donuts, #("radius1", "radius2"))) do
		for o in row[1] do format "%\n" (paramsLine o row[2]) to:out
	close out
	"parametric_objects: " + (objects.count as string) + " objects"
)
