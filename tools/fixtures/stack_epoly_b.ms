-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Edit Poly transforms begun and finished without a move: 3ds Max commits a record 53 whose per-node data (0x0238) is
-- empty. The move tool's calls are made on the modifier (the .NET wrapper's TransformStart, TransformFinish), no
-- MoveSelection between them. Every base is a box of 20 with 2 x 2 x 2 segments and mapping coordinates (object space:
-- x and y in -10, 0, 10, z in 0, 10, 20) under an Edit Poly, one node per case, "touched" meaning such a transform,
-- committed unless said otherwise:
-- FixtureEPBNothing: the vertex (-10, -10, 0) touched, nothing else.
-- FixtureEPBThenMove: the same, then that vertex moved [2, 3, 4].
-- FixtureEPBBetween: the three polygons around the corner (-10, -10, 0) deleted, the polygon of centre (5, 5, 20)
--   touched twice, then deleted, the vertex (10, 10, 20) touched, then moved [2, 3, 4].
-- FixtureEPBRecords: before each operation a polygon touched and not committed, so that the operation's own record
--   takes the empty per-node data: the three polygons around the corner deleted, material ID 7 and smoothing group 3
--   (the value 4) set on the bottom polygon of centre (5, -5, 0), the bottom polygon of centre (5, 5, 0) flipped.
-- FixtureEPBTriMesh: FixtureEPBThenMove on an Editable Mesh.
-- One Standard material on every node.
-- It also writes C:\maxdrop_fixtures\stack_epoly_b.eval.jsonl with stack_epoly's keys (tools/fixtures/stack_epoly.ms):
-- "eval" and "maps" the evaluated mesh and its map channels, "probed" and "probed_maps" the same with the Edit Poly
-- switched off, "poly" the modifier's own mesh. The saved file is loaded again and its evaluated meshes compared with
-- "eval": the script stops when one differs.
-- Runs in 3dsmaxbatch as well as in the 3ds Max user interface; it switches to the Modify panel.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep (a fresh one), then sanitize and check the saved file before it goes into
-- tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)
	local g = (dotNetClass "Autodesk.Max.GlobalInterface").Instance

	fn num x = (local s = formattedPrint (x as float) format:".7g"; if s == "-0" then "0" else s)
	fn p3 p = "[" + num p.x + "," + num p.y + "," + num p.z + "]"
	fn ints a =
	(
		local s = ""
		for k = 1 to a.count do (if k > 1 do s += ","; s += (a[k] as integer) as string)
		"[" + s + "]"
	)
	fn meshJson o =
	(
		local ss = stringStream ""
		local m = snapshotAsMesh o
		local back = inverse o.objectTransform
		format "{\"verts\":[" to:ss
		for i = 1 to m.numverts do (if i > 1 do format "," to:ss; format "%" (p3 ((getVert m i) * back)) to:ss)
		format "],\"faces\":[" to:ss
		for f = 1 to m.numfaces do
		(
			if f > 1 do format "," to:ss
			local v = getFace m f
			format "[%,%,%]" ((v.x as integer) - 1) ((v.y as integer) - 1) ((v.z as integer) - 1) to:ss
		)
		format "],\"sg\":[" to:ss
		for f = 1 to m.numfaces do (if f > 1 do format "," to:ss; format "%" (getFaceSmoothGroup m f) to:ss)
		format "],\"mat\":[" to:ss
		for f = 1 to m.numfaces do (if f > 1 do format "," to:ss; format "%" (getFaceMatID m f) to:ss)
		format "],\"hidden\":%" (ints (for f in meshop.getHiddenFaces m collect f - 1)) to:ss
		format ",\"vhidden\":%}" (ints (for v in meshop.getHiddenVerts m collect v - 1)) to:ss
		ss as string
	)
	-- every map channel the evaluated mesh supports: map vertices and map faces, zero-based
	fn mapsJson o =
	(
		local ss = stringStream ""
		local m = snapshotAsMesh o
		format "{" to:ss
		local first = true
		for c = 0 to (meshop.getNumMaps m) - 1 where meshop.getMapSupport m c do
		(
			if not first do format "," to:ss
			first = false
			format "\"%\":{\"verts\":[" c to:ss
			for i = 1 to meshop.getNumMapVerts m c do
				(if i > 1 do format "," to:ss; format "%" (p3 (meshop.getMapVert m c i)) to:ss)
			format "],\"faces\":[" to:ss
			for f = 1 to m.numfaces do
			(
				if f > 1 do format "," to:ss
				local v = meshop.getMapFace m c f
				format "[%,%,%]" ((v.x as integer) - 1) ((v.y as integer) - 1) ((v.z as integer) - 1) to:ss
			)
			format "]}" to:ss
		)
		format "}" to:ss
		ss as string
	)
	-- the Edit Poly's own mesh (object space: called outside the Modify panel), zero-based: vertices, polygons, their
	-- material IDs (one-based, as the panel shows them) and smoothing groups, the hidden polygons and vertices (the
	-- flag MN_HIDDEN)
	fn polyJson o m =
	(
		local ss = stringStream ""
		local nf = m.GetNumFaces node:o
		format "{\"verts\":[" to:ss
		for i = 1 to m.GetNumVertices node:o do
			(if i > 1 do format "," to:ss; format "%" (p3 (m.GetVertex i node:o)) to:ss)
		format "],\"faces\":[" to:ss
		for f = 1 to nf do
		(
			if f > 1 do format "," to:ss
			format "[" to:ss
			for k = 1 to m.GetFaceDegree f node:o do
				(if k > 1 do format "," to:ss; format "%" ((m.GetFaceVertex f k node:o) - 1) to:ss)
			format "]" to:ss
		)
		format "],\"sg\":[" to:ss
		for f = 1 to nf do (if f > 1 do format "," to:ss; format "%" (m.GetFaceSmoothingGroups f node:o) to:ss)
		format "],\"mat\":[" to:ss
		for f = 1 to nf do (if f > 1 do format "," to:ss; format "%" (m.GetFaceMaterial f node:o) to:ss)
		local hf = #{}
		m.GetFacesByFlag &hf 16 node:o
		local hv = #{}
		m.GetVerticesByFlag &hv 16 node:o
		format "],\"hidden\":%,\"vhidden\":%}" (ints (for f in hf collect f - 1)) (ints (for v in hv collect v - 1)) to:ss
		ss as string
	)

	fn current o m lvl =
	(
		select o
		max modify mode
		modPanel.setCurrentObject m
		subobjectLevel = lvl
	)
	-- while the modifier is current in the Modify panel the interface gives world positions (object space outside it:
	-- polyJson runs in the Create panel); the points are in object space
	-- the vertices of the modifier's mesh at the points (1-based)
	fn vertsAt o m pts =
	(
		local out = #{}
		local back = inverse o.objectTransform
		for i = 1 to m.GetNumVertices node:o do
			for q in pts where distance ((m.GetVertex i node:o) * back) q < 1e-3 do out[i] = true
		if out.numberSet != pts.count do
			throw ("stack_epoly_b: " + o.name + " has no single vertex at each of " + pts as string)
		out
	)
	-- the polygons of the modifier's mesh whose centre is one of the points
	fn facesAt o m pts =
	(
		local out = #{}
		local back = inverse o.objectTransform
		for f = 1 to m.GetNumFaces node:o do
			for q in pts where distance ((m.GetFaceCenter f node:o) * back) q < 1e-3 do out[f] = true
		if out.numberSet != pts.count do
			throw ("stack_epoly_b: " + o.name + " has no single polygon centred at each of " + pts as string)
		out
	)
	fn clearSel o m =
	(
		m.Select #Vertex #{1..(m.GetNumVertices node:o)} select:false
		m.Select #Face #{1..(m.GetNumFaces node:o)} select:false
		subobjectLevel = 0
	)
	-- the points' vertices (level 1) or polygons (level 4) selected
	fn pick o m lvl pts =
	(
		current o m lvl
		if lvl == 1 then m.Select #Vertex (vertsAt o m pts) else m.Select #Face (facesAt o m pts)
	)
	-- a transform begun and finished, nothing moved
	fn touch m =
	(
		local a = g.Animatable.GetAnimByHandle (dotNetObject "System.UIntPtr" (getHandleByAnim m))
		a.TransformStart 0
		a.TransformFinish 0
	)
	fn touched o m lvl pts = (pick o m lvl pts; touch m; m.Commit(); clearSel o m)
	fn moved o m pts v = (pick o m 1 pts; m.MoveSelection v; m.Commit(); clearSel o m)
	fn epBox name x mesh:false =
	(
		local b = Box name:name length:20 width:20 height:20 lengthsegs:2 widthsegs:2 heightsegs:2 \
			mapcoords:true pos:[x, 0, 0]
		if mesh then convertToMesh b else convertToPoly b
		local m = Edit_Poly()
		addModifier b m
		#(b, m)
	)

	local cases = #()  -- #(node, the Edit Poly)
	local low = #([-10, -10, 0])
	local high = #([10, 10, 20])
	local corner = #([-5, -5, 0], [-5, -10, 5], [-10, -5, 5])

	local a = epBox "FixtureEPBNothing" 0
	touched a[1] a[2] 1 low
	append cases a

	a = epBox "FixtureEPBThenMove" 40
	touched a[1] a[2] 1 low
	moved a[1] a[2] low [2, 3, 4]
	append cases a

	a = epBox "FixtureEPBBetween" 80
	pick a[1] a[2] 4 corner
	a[2].ButtonOp #DeleteFace
	clearSel a[1] a[2]
	touched a[1] a[2] 4 #([5, 5, 20])
	touched a[1] a[2] 4 #([5, 5, 20])
	pick a[1] a[2] 4 #([5, 5, 20])
	a[2].ButtonOp #DeleteFace
	clearSel a[1] a[2]
	touched a[1] a[2] 1 high
	moved a[1] a[2] high [2, 3, 4]
	append cases a

	a = epBox "FixtureEPBRecords" 120
	pick a[1] a[2] 4 corner
	touch a[2]
	a[2].ButtonOp #DeleteFace
	clearSel a[1] a[2]
	pick a[1] a[2] 4 #([5, -5, 0])
	touch a[2]
	a[2].SetOperation #SetMaterial
	a[2].materialIDToSet = 6
	a[2].Commit()
	touch a[2]
	a[2].SetOperation #SetSmooth
	a[2].smoothingGroupsToSet = 4
	a[2].Commit()
	clearSel a[1] a[2]
	pick a[1] a[2] 4 #([5, 5, 0])
	touch a[2]
	a[2].ButtonOp #FlipFace
	clearSel a[1] a[2]
	append cases a

	a = epBox "FixtureEPBTriMesh" 160 mesh:true
	touched a[1] a[2] 1 low
	moved a[1] a[2] low [2, 3, 4]
	append cases a

	clearSelection()
	max create mode

	local mat = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	for k in cases do k[1].material = mat

	local lines = #()
	local evals = #()
	for k in cases do
	(
		local o = k[1]
		append evals #(o.name, meshJson o)
		local s = "{\"name\":\"" + o.name + "\",\"eval\":" + meshJson o + ",\"maps\":" + mapsJson o
		s += ",\"poly\":" + polyJson o k[2]
		k[2].enabled = false
		s += ",\"probed\":" + meshJson o + ",\"probed_maps\":" + mapsJson o
		k[2].enabled = true
		append lines (s + "}")
	)
	for k in cases do snapshotAsMesh k[1]  -- every stack evaluated before the save (the context boxes)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_epoly_b.max" quiet:true
	loadMaxFile @"C:\maxdrop_fixtures\stack_epoly_b.max" useFileUnits:true quiet:true
	for e in evals do
		if meshJson (getNodeByName e[1] exact:true) != e[2] do throw ("stack_epoly_b: " + e[1] + " differs once loaded")
	local f = createFile @"C:\maxdrop_fixtures\stack_epoly_b.eval.jsonl"
	for s in lines do format "%\n" s to:f
	close f
	"stack_epoly_b: " + (cases.count as string) + " objects"
)
