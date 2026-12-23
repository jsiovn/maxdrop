-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Primitives and extrusions under a TurboSmooth of one iteration: 3ds Max smooths the polygons it makes of their
-- triangles, joined across the edges it hides on both sides (a cap's fan, a cut plane), as on an Editable Mesh
-- (stack_smoothed). Every primitive with Generate Mapping Coords on, every Extrude with mapping coordinates on.
-- FixtureCapBox (2 x 2 x 2 segments), FixtureCapPlane, FixtureCapPyramid, FixtureCapSphere (8 segments),
--   FixtureCapGeoSphere (2 segments), FixtureCapTorus: no fan hidden (the controls).
-- FixtureCapSphereSlice, FixtureCapSphereHemi: a Sphere with Slice on, one cut in half.
-- FixtureCapCylinder: 8 sides, 2 height segments, 1 cap segment. FixtureCapCylinderTwo, FixtureCapCylinderThree: 2 and
--   3 cap segments. FixtureCapCylinderDown: a negative height.
-- FixtureCapCylinderSlice (1 cap segment), FixtureCapCylinderSliceTwo (2 cap segments, 2 height segments): Slice on.
-- FixtureCapCone (1 cap segment), FixtureCapConeTwo (2), FixtureCapConeTip (radius 2 of 0), FixtureCapConeSlice.
-- FixtureCapTube (1 cap segment), FixtureCapTubeSlice (1 cap and 1 height segment), FixtureCapTubeSliceTwo (2 and 2).
-- FixtureCapTorusSlice: Slice on.
-- FixtureCapCylinderSliceDown, FixtureCapConeSliceDown, FixtureCapTubeSliceDown: Slice on under a negative height.
-- FixtureCapCylinderReal: Real-World Map Size on. FixtureCapCylinderFlat: radius 0 (every fan's points on the axis).
-- FixtureCapSphereSliceHemi: a Sphere cut and sliced. FixtureCapGeoHemi: a GeoSphere hemisphere.
-- FixtureCapExtMorph: an L-shaped closed Line extruded with morph caps. FixtureCapExtHole: a Rectangle with a round
--   hole in one shape, morph caps. FixtureCapExtGrid: the L with grid caps. FixtureCapExtGridHole: the holed shape with
--   grid caps. FixtureCapExtCircle: a Circle with grid caps, Cap End off. FixtureCapExtDown: the L extruded -8 in 3
--   segments, morph caps; FixtureCapExtGridDown: -6 in 2 segments, grid caps. FixtureCapExtIslands,
--   FixtureCapExtGridIslands: two closed splines side by side (two solids), morph and grid caps.
-- It runs in 3dsmaxbatch (no panel needed). One Standard material on every node.
-- It also writes C:\maxdrop_fixtures\stack_smoothed_caps.eval.jsonl, as stack_smoothed.ms does: per node, in object
-- space, the evaluated mesh under "eval", the mesh the TurboSmooth receives (switched off) under "probed", each face's
-- edge visibility as a mask (1, 2, 4: edges 1, 2, 3), and under "poly" the polygons 3ds Max makes of that mesh (Convert
-- to Editable Poly of its snapshot, with map channel 1).
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)

	fn num x = (local s = formattedPrint (x as float) format:".7g"; if s == "-0" then "0" else s)
	fn p3 p = "[" + num p.x + "," + num p.y + "," + num p.z + "]"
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

	fn turbo o = addModifier o (TurboSmooth iterations:1)
	local o

	turbo (Box name:"FixtureCapBox" length:20 width:20 height:20 lengthsegs:2 widthsegs:2 heightsegs:2 mapcoords:true)
	turbo (Plane name:"FixtureCapPlane" length:20 width:30 lengthsegs:2 widthsegs:3 mapcoords:true)
	turbo (Pyramid name:"FixtureCapPyramid" width:20 depth:16 height:15 widthsegs:2 depthsegs:1 heightsegs:2 mapcoords:true)
	turbo (Sphere name:"FixtureCapSphere" radius:10 segs:8 mapcoords:true)
	turbo (Sphere name:"FixtureCapSphereSlice" radius:10 segs:8 slice:true sliceFrom:30 sliceTo:250 mapcoords:true)
	turbo (Sphere name:"FixtureCapSphereHemi" radius:10 segs:8 hemisphere:0.5 mapcoords:true)
	turbo (GeoSphere name:"FixtureCapGeoSphere" radius:10 segs:2 baseType:2 mapcoords:true)
	turbo (Cylinder name:"FixtureCapCylinder" radius:10 height:20 sides:8 heightsegs:2 capsegs:1 mapcoords:true)
	turbo (Cylinder name:"FixtureCapCylinderTwo" radius:10 height:20 sides:8 heightsegs:1 capsegs:2 mapcoords:true)
	turbo (Cylinder name:"FixtureCapCylinderThree" radius:10 height:12 sides:6 heightsegs:1 capsegs:3 mapcoords:true)
	turbo (Cylinder name:"FixtureCapCylinderDown" radius:8 height:-10 sides:7 heightsegs:1 capsegs:1 mapcoords:true)
	turbo (Cylinder name:"FixtureCapCylinderSlice" radius:10 height:20 sides:8 heightsegs:1 capsegs:1 slice:true \
		sliceFrom:20 sliceTo:250 mapcoords:true)
	turbo (Cylinder name:"FixtureCapCylinderSliceTwo" radius:10 height:20 sides:7 heightsegs:2 capsegs:2 slice:true \
		sliceFrom:300 sliceTo:45 mapcoords:true)
	turbo (Cone name:"FixtureCapCone" radius1:10 radius2:4 height:15 sides:8 heightsegs:2 capsegs:1 mapcoords:true)
	turbo (Cone name:"FixtureCapConeTwo" radius1:10 radius2:4 height:15 sides:8 heightsegs:1 capsegs:2 mapcoords:true)
	turbo (Cone name:"FixtureCapConeTip" radius1:8 radius2:0 height:15 sides:7 heightsegs:2 capsegs:1 mapcoords:true)
	turbo (Cone name:"FixtureCapConeSlice" radius1:8 radius2:3 height:12 sides:8 heightsegs:1 capsegs:1 slice:true \
		sliceFrom:40 sliceTo:160 mapcoords:true)
	turbo (Tube name:"FixtureCapTube" radius1:10 radius2:6 height:12 sides:8 heightsegs:1 capsegs:1 mapcoords:true)
	turbo (Tube name:"FixtureCapTubeSlice" radius1:10 radius2:6 height:12 sides:7 heightsegs:1 capsegs:1 slice:true \
		sliceFrom:20 sliceTo:250 mapcoords:true)
	turbo (Tube name:"FixtureCapTubeSliceTwo" radius1:10 radius2:6 height:12 sides:7 heightsegs:2 capsegs:2 slice:true \
		sliceFrom:20 sliceTo:250 mapcoords:true)
	turbo (Torus name:"FixtureCapTorus" radius1:10 radius2:3 segs:10 sides:6 mapcoords:true)
	turbo (Torus name:"FixtureCapTorusSlice" radius1:10 radius2:3 segs:9 sides:6 slice:true sliceFrom:20 sliceTo:250 \
		mapcoords:true)
	turbo (Cylinder name:"FixtureCapCylinderSliceDown" radius:8 height:-10 sides:6 heightsegs:1 capsegs:1 slice:true \
		sliceFrom:300 sliceTo:45 mapcoords:true)
	turbo (Cone name:"FixtureCapConeSliceDown" radius1:8 radius2:3 height:-12 sides:6 heightsegs:2 capsegs:1 slice:true \
		sliceFrom:40 sliceTo:200 mapcoords:true)
	turbo (Tube name:"FixtureCapTubeSliceDown" radius1:10 radius2:6 height:-12 sides:6 heightsegs:1 capsegs:1 slice:true \
		sliceFrom:20 sliceTo:250 mapcoords:true)
	turbo (Cylinder name:"FixtureCapCylinderReal" radius:10 height:20 sides:8 heightsegs:1 capsegs:1 mapcoords:true \
		realWorldMapSize:true)
	turbo (Cylinder name:"FixtureCapCylinderFlat" radius:0 height:10 sides:6 heightsegs:1 capsegs:1 mapcoords:true)
	turbo (Sphere name:"FixtureCapSphereSliceHemi" radius:10 segs:12 hemisphere:0.4 chop:0 slice:true sliceFrom:200 \
		sliceTo:30 mapcoords:true)
	turbo (GeoSphere name:"FixtureCapGeoHemi" radius:8 segs:2 baseType:2 hemisphere:true mapcoords:true)

	fn ell name =
	(
		local s = line name:name
		addNewSpline s
		for p in #([0,0,0], [30,0,0], [30,10,0], [12,10,0], [12,24,0], [0,24,0]) do addKnot s 1 #corner #line p
		close s 1
		updateShape s
		s
	)
	fn holed name =
	(
		local s = line name:name
		addNewSpline s
		for p in #([-12,-9,0], [12,-9,0], [12,9,0], [-12,9,0]) do addKnot s 1 #corner #line p
		close s 1
		addNewSpline s
		for k = 0 to 7 do addKnot s 2 #corner #line [5 * cos (45.0 * k) + 2, 5 * sin (45.0 * k) + 1, 0]
		close s 2
		updateShape s
		s
	)
	addModifier (ell "FixtureCapExtMorph") (Extrude amount:8 segs:1 capType:0 mapcoords:true)
	addModifier (holed "FixtureCapExtHole") (Extrude amount:6 segs:1 capType:0 mapcoords:true)
	addModifier (ell "FixtureCapExtGrid") (Extrude amount:8 segs:1 capType:1 mapcoords:true)
	addModifier (holed "FixtureCapExtGridHole") (Extrude amount:6 segs:1 capType:1 mapcoords:true)
	addModifier (Circle name:"FixtureCapExtCircle" radius:8 steps:3) \
		(Extrude amount:5 segs:1 capType:1 capEnd:false mapcoords:true)
	addModifier (ell "FixtureCapExtDown") (Extrude amount:-8 segs:3 capType:0 mapcoords:true)
	addModifier (ell "FixtureCapExtGridDown") (Extrude amount:-6 segs:2 capType:1 mapcoords:true)
	fn islands name =
	(
		local s = line name:name
		addNewSpline s
		for p in #([0,0,0], [10,0,0], [5,8,0]) do addKnot s 1 #corner #line p
		close s 1
		addNewSpline s
		for p in #([14,0,0], [26,0,0], [26,8,0], [20,12,0], [14,8,0]) do addKnot s 2 #corner #line p
		close s 2
		updateShape s
		s
	)
	addModifier (islands "FixtureCapExtIslands") (Extrude amount:5 segs:1 capType:0 mapcoords:true)
	addModifier (islands "FixtureCapExtGridIslands") (Extrude amount:5 segs:1 capType:1 mapcoords:true)
	for x in objects where classOf x.baseObject == line or classOf x.baseObject == Circle do turbo x

	local mat = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	local lines = #(), k = 0
	local nodes = for x in objects collect x
	for x in nodes do
	(
		x.material = mat
		x.pos = [60 * (mod k 6), 60 * (k / 6), 0]
		k += 1
	)
	for x in nodes do
	(
		local back = inverse x.objectTransform
		local e = snapshotAsMesh x
		local top = x.modifiers[1]
		top.enabled = false
		local below = snapshotAsMesh x
		local s = "{\"name\":\"" + x.name + "\",\"eval\":" + meshJson e back + ",\"probed\":" + meshJson below back
		local copied = Editable_mesh()
		copied.mesh = below
		convertToPoly copied
		s += ",\"poly\":" + polyJson copied back + "}"
		delete copied
		top.enabled = true
		append lines s
	)
	for x in objects do snapshotAsMesh x  -- every stack evaluated before the save (the context boxes)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_smoothed_caps.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_smoothed_caps.eval.jsonl"
	for s in lines do format "%\n" s to:f
	close f
	"stack_smoothed_caps: " + (objects.count as string) + " objects"
)
