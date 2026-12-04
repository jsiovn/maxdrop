-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Edit Poly operations that change no topology, and delete: every base an Editable Poly box of 20 with 2 x 2 x 2
-- segments and mapping coordinates (object space: x and y in -10, 0, 10, z in 0, 10, 20) under an Edit Poly, one
-- node per case. Vertices and polygons are picked by position on the modifier's mesh as it stands:
-- FixtureEPTwoMoves: (-10, -10, 0) and (0, -10, 0) moved [2, 3, 4], committed; then (0, -10, 0) (now at (2, -7, 4))
--   and (10, -10, 0) moved [1, -1, 2], committed.
-- FixtureEPEdgeMove: at edge level, the edge from (-10, -10, 20) to (0, -10, 20) moved [0, 0, 3].
-- FixtureEPFaceMove: at polygon level, the top polygon of centre (5, 5, 20) moved [1, 2, 3].
-- FixtureEPRotate: at polygon level, the four top polygons turned 20 degrees about the axis [1, 2, 0] through the
--   world origin (the interface's default centre; the boxes stand side by side along x).
-- FixtureEPScale: at polygon level, the four top polygons scaled [1.5, 0.5, 2] about the world origin.
-- FixtureEPEmptyExtrude: an extrude of polygons (height 5) committed with no polygon selected.
-- FixtureEPEmptyMat: material ID 7 set with no polygon selected.
-- FixtureEPMatID: the bottom polygons of centre (-5, -5, 0) and (5, -5, 0) given material ID 7 (the panel's number;
--   materialIDToSet, 6, is zero-based).
-- FixtureEPSmooth: the same two polygons given smoothing group 3 (the value 4).
-- FixtureEPClearSmooth: the same two polygons' smoothing group 2 cleared (the value 2: the bottom's group).
-- FixtureEPFlip: the bottom polygon of centre (-5, -5, 0) flipped.
-- FixtureEPHide: the same two bottom polygons hidden.
-- FixtureEPHideVert: the vertex (10, 10, 20) hidden.
-- FixtureEPDelete: the three polygons around the corner (-10, -10, 0) deleted (Delete Isolated Vertices on: the
--   corner goes).
-- FixtureEPDeleteMove: the same delete, then (10, 10, 20) moved [2, 3, 4].
-- FixtureEPDeleteKeep: the same delete with Delete Isolated Vertices off, then (10, 10, 20) moved [2, 3, 4].
-- FixtureEPMatMove: the two bottom polygons given material ID 7, then (10, 10, 20) moved [2, 3, 4].
-- The edits go through Edit Poly's own MAXScript interface (Select, MoveSelection, RotateSelection, ScaleSelection,
-- SetOperation with its parameters, ButtonOp, Commit), each committed. So it needs the 3ds Max user interface (not
-- 3dsmaxbatch); it switches to the Modify panel.
-- One Standard material on every node.
-- It also writes C:\maxdrop_fixtures\stack_epoly.eval.jsonl, the reference the oracle lacks: per node, in object
-- space, the evaluated mesh (snapshotAsMesh: vertices, triangles, smoothing groups, material IDs, the hidden faces
-- and vertices) under "eval", every map channel it supports (map vertices and map faces) under "maps", the same with
-- the Edit Poly switched off (on again before the save) under "probed" and "probed_maps": the mesh it receives, and
-- under "poly" the modifier's own mesh through its interface: vertices, polygons, each polygon's material ID and
-- smoothing groups, the hidden polygons and vertices.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep (a fresh one), then sanitize and check the saved file before it goes into
-- tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)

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
			throw ("stack_epoly: " + o.name + " has no single vertex at each of " + pts as string)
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
			throw ("stack_epoly: " + o.name + " has no single polygon centred at each of " + pts as string)
		out
	)
	-- the edge of the modifier's mesh between the two points
	fn edgeAt o m a b =
	(
		local out = #{}
		local back = inverse o.objectTransform
		for e = 1 to m.GetNumEdges node:o do
		(
			local p = (m.GetVertex (m.GetEdgeVertex e 1 node:o) node:o) * back
			local q = (m.GetVertex (m.GetEdgeVertex e 2 node:o) node:o) * back
			if (distance p a < 1e-3 and distance q b < 1e-3) or (distance p b < 1e-3 and distance q a < 1e-3) do
				out[e] = true
		)
		if out.numberSet != 1 do
			throw ("stack_epoly: " + o.name + " has no single edge " + a as string + " " + b as string)
		out
	)
	fn clearSel o m =
	(
		m.Select #Vertex #{1..(m.GetNumVertices node:o)} select:false
		m.Select #Edge #{1..(m.GetNumEdges node:o)} select:false
		m.Select #Face #{1..(m.GetNumFaces node:o)} select:false
		subobjectLevel = 0
	)
	fn moveVerts o m pts v =
	(
		current o m 1
		m.Select #Vertex (vertsAt o m pts)
		m.MoveSelection v
		m.Commit()
		clearSel o m
	)
	-- the polygons centred at pts selected (the interface reads the mesh once the modifier is current)
	fn setOp o m pts op =
	(
		current o m 4
		if pts.count > 0 do m.Select #Face (facesAt o m pts)
		m.SetOperation op
	)
	fn epBox name pos =
	(
		local b = Box name:name length:20 width:20 height:20 lengthsegs:2 widthsegs:2 heightsegs:2 mapcoords:true pos:pos
		convertToPoly b
		local m = Edit_Poly()
		addModifier b m
		#(b, m)
	)

	local cases = #()  -- #(node, the Edit Poly)
	local x = 0
	fn nextBox name &x = (local r = epBox name [x, 0, 0]; x += 40; r)
	local bottomPair = #([-5, -5, 0], [5, -5, 0])
	local topFour = #([-5, -5, 20], [5, -5, 20], [-5, 5, 20], [5, 5, 20])

	local a = nextBox "FixtureEPTwoMoves" &x
	moveVerts a[1] a[2] #([-10, -10, 0], [0, -10, 0]) [2, 3, 4]
	moveVerts a[1] a[2] #([2, -7, 4], [10, -10, 0]) [1, -1, 2]
	append cases a

	a = nextBox "FixtureEPEdgeMove" &x
	current a[1] a[2] 2
	a[2].Select #Edge (edgeAt a[1] a[2] [-10, -10, 20] [0, -10, 20])
	a[2].MoveSelection [0, 0, 3]
	a[2].Commit()
	clearSel a[1] a[2]
	append cases a

	a = nextBox "FixtureEPFaceMove" &x
	current a[1] a[2] 4
	a[2].Select #Face (facesAt a[1] a[2] #([5, 5, 20]))
	a[2].MoveSelection [1, 2, 3]
	a[2].Commit()
	clearSel a[1] a[2]
	append cases a

	a = nextBox "FixtureEPRotate" &x
	current a[1] a[2] 4
	a[2].Select #Face (facesAt a[1] a[2] topFour)
	a[2].RotateSelection (quat 20 (normalize [1, 2, 0]))
	a[2].Commit()
	clearSel a[1] a[2]
	append cases a

	a = nextBox "FixtureEPScale" &x
	current a[1] a[2] 4
	a[2].Select #Face (facesAt a[1] a[2] topFour)
	a[2].ScaleSelection [1.5, 0.5, 2]
	a[2].Commit()
	clearSel a[1] a[2]
	append cases a

	a = nextBox "FixtureEPEmptyExtrude" &x
	setOp a[1] a[2] #() #ExtrudeFace
	a[2].extrudeFaceHeight = 5
	a[2].Commit()
	clearSel a[1] a[2]
	append cases a

	a = nextBox "FixtureEPEmptyMat" &x
	setOp a[1] a[2] #() #SetMaterial
	a[2].materialIDToSet = 6
	a[2].Commit()
	clearSel a[1] a[2]
	append cases a

	a = nextBox "FixtureEPMatID" &x
	setOp a[1] a[2] bottomPair #SetMaterial
	a[2].materialIDToSet = 6
	a[2].Commit()
	clearSel a[1] a[2]
	append cases a

	a = nextBox "FixtureEPSmooth" &x
	setOp a[1] a[2] bottomPair #SetSmooth
	a[2].smoothingGroupsToSet = 4
	a[2].Commit()
	clearSel a[1] a[2]
	append cases a

	a = nextBox "FixtureEPClearSmooth" &x
	setOp a[1] a[2] bottomPair #SetSmooth
	a[2].smoothingGroupsToClear = 2
	a[2].Commit()
	clearSel a[1] a[2]
	append cases a

	a = nextBox "FixtureEPFlip" &x
	current a[1] a[2] 4
	a[2].Select #Face (facesAt a[1] a[2] #([-5, -5, 0]))
	a[2].ButtonOp #FlipFace
	clearSel a[1] a[2]
	append cases a

	a = nextBox "FixtureEPHide" &x
	current a[1] a[2] 4
	a[2].Select #Face (facesAt a[1] a[2] bottomPair)
	a[2].ButtonOp #HideFace
	clearSel a[1] a[2]
	append cases a

	a = nextBox "FixtureEPHideVert" &x
	current a[1] a[2] 1
	a[2].Select #Vertex (vertsAt a[1] a[2] #([10, 10, 20]))
	a[2].ButtonOp #HideVertex
	clearSel a[1] a[2]
	append cases a

	fn deleteCorner o m keep =
	(
		current o m 4
		m.deleteIsolatedVerts = not keep
		m.Select #Face (facesAt o m #([-5, -5, 0], [-5, -10, 5], [-10, -5, 5]))
		m.ButtonOp #DeleteFace
		clearSel o m
	)
	a = nextBox "FixtureEPDelete" &x
	deleteCorner a[1] a[2] false
	append cases a

	a = nextBox "FixtureEPDeleteMove" &x
	deleteCorner a[1] a[2] false
	moveVerts a[1] a[2] #([10, 10, 20]) [2, 3, 4]
	append cases a

	a = nextBox "FixtureEPDeleteKeep" &x
	deleteCorner a[1] a[2] true
	moveVerts a[1] a[2] #([10, 10, 20]) [2, 3, 4]
	append cases a

	a = nextBox "FixtureEPMatMove" &x
	setOp a[1] a[2] bottomPair #SetMaterial
	a[2].materialIDToSet = 6
	a[2].Commit()
	clearSel a[1] a[2]
	moveVerts a[1] a[2] #([10, 10, 20]) [2, 3, 4]
	append cases a

	clearSelection()
	max create mode

	local mat = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	for o in objects do o.material = mat

	local lines = #()
	for k in cases do
	(
		local o = k[1]
		local s = "{\"name\":\"" + o.name + "\",\"eval\":" + meshJson o + ",\"maps\":" + mapsJson o
		s += ",\"poly\":" + polyJson o k[2]
		k[2].enabled = false
		s += ",\"probed\":" + meshJson o + ",\"probed_maps\":" + mapsJson o
		k[2].enabled = true
		append lines (s + "}")
	)
	for o in objects do snapshotAsMesh o  -- every stack evaluated before the save (the context boxes)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_epoly.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_epoly.eval.jsonl"
	for s in lines do format "%\n" s to:f
	close f
	"stack_epoly: " + (objects.count as string) + " objects"
)
