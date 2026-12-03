-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Edit Spline, Edit Mesh and Edit Poly, each one modifier added to two selected nodes (a modifier context per
-- node), the two contexts different in translation and rotation, the nodes then edited as the modifier panel edits
-- them. Node A of each pair stands unrotated; node B is of another size, turned 30 degrees about Z and moved in x, y
-- and z before the modifier is added.
-- FixtureCtxESplA / B: Rectangles of 20 x 30 and 16 x 40 under one Edit Spline; with both nodes selected, A's
--   second knot and B's third knot selected and moved together by [2, 3, 4] (one move: a second move on a shared
--   Edit Spline, with one node selected, makes 3ds Max 2020 throw).
-- FixtureCtxEMeshA / B: Editable Mesh boxes (20 x 20 x 20 and 16 x 24 x 12, 2 x 2 x 2 segments) under one Edit Mesh;
--   each node selected alone: A's vertices 1 and 26 moved by [2, 3, 4], then B's vertices 3 and 26; A's face 5
--   deleted.
-- FixtureCtxEPolyA / B: Editable Poly boxes as above under one Edit Poly; A's vertices 1 and 26, then B's 3 and 26
--   moved by [2, 3, 4] (one transform operation each).
-- FixtureCtxESplUVWA / B, FixtureCtxEMeshUVWA / B, FixtureCtxEPolyUVWA / B: the same pairs and moves (no face
--   deleted), a UVW Map of each node's own above the shared modifier.
-- The moves are given in world space (the panel's default reference system): on node B they are turned by its
-- rotation in object space.
-- The sub-object edits go through the panel's own code: Edit Spline's knots and Edit Mesh's vertices are selected
-- through the SDK's SelectSubComponent and setVertSelection and moved by Modifier.Move (the .NET wrapper; Edit
-- Spline's between TransformStart and TransformFinish, inside a hold, as a drag in the viewport); Edit Mesh's face
-- delete through meshOps, Edit Poly through its own MAXScript interface, on the node selected. So it needs the 3ds
-- Max user interface (not 3dsmaxbatch), with nothing to keep in the scene; it switches to the Modify panel. Each
-- Edit Mesh and Edit Poly edit of one node is checked to leave the other node of its pair as it was (the Edit
-- Spline move covers both nodes).
-- One Standard material on every node.
-- It also writes C:\maxdrop_fixtures\stack_contexts.eval.jsonl, the reference the oracle lacks: per node, in object
-- space, the evaluated mesh (snapshotAsMesh: vertices, triangles, smoothing groups, material IDs) or, for a node
-- that stays a shape, the knots of its evaluated splines (a copy collapsed to an Editable Spline: knot type,
-- position, in and out vector); under "probed" the same with the UVW Map above the edit modifier switched off (on
-- again before the save).
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep (a fresh one), then sanitize and check the saved file before it goes into
-- tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)
	local g = (dotNetClass "Autodesk.Max.GlobalInterface").Instance

	fn num x = (local s = formattedPrint (x as float) format:".7g"; if s == "-0" then "0" else s)
	fn p3 p = "[" + num p.x + "," + num p.y + "," + num p.z + "]"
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
		format "]}" to:ss
		ss as string
	)
	fn splineJson o =
	(
		local ss = stringStream ""
		local c = copy o
		convertToSplineShape c
		local back = inverse o.objectTransform
		format "{\"splines\":[" to:ss
		for s = 1 to numSplines c do
		(
			if s > 1 do format "," to:ss
			format "{\"closed\":%,\"knots\":[" (isClosed c s) to:ss
			for k = 1 to numKnots c s do
			(
				if k > 1 do format "," to:ss
				format "{\"type\":\"%\",\"pos\":%,\"in\":%,\"out\":%}" (getKnotType c s k) \
					(p3 ((getKnotPoint c s k) * back)) (p3 ((getInVec c s k) * back)) (p3 ((getOutVec c s k) * back)) to:ss
			)
			format "]}" to:ss
		)
		format "]}" to:ss
		delete c
		ss as string
	)
	fn evalJson o = if superclassOf o == shape then splineJson o else meshJson o

	-- the shared modifier current in the panel for node o alone (without node: the panel picks the modifier's first
	-- node)
	fn current o m lvl =
	(
		select o
		max modify mode
		modPanel.setCurrentObject m node:o
		subobjectLevel = lvl
	)
	-- the modifier as the SDK sees it, with its node and context (b.modifiers and the derived object: the top first)
	fn sdk o m =
	(
		local node = g.COREInterface.GetINodeByHandle o.inode.handle
		local d = node.ObjectRef
		local slot = (findItem o.modifiers m) - 1
		#(node, d.GetModifier slot, d.GetModContext slot)
	)
	fn moveSel mm v =
	(
		local partm = g.Matrix3.Create()
		partm.IdentityMatrix()
		local axis = g.Matrix3.Create()
		axis.IdentityMatrix()
		mm.Move 0 partm axis (g.Point3.Create v.x v.y v.z) false
	)
	-- the same between TransformStart and TransformFinish, inside a hold, as a drag in the viewport (the route the
	-- shared Edit Spline was proven on)
	fn dragSel mm v =
	(
		local partm = g.Matrix3.Create()
		partm.IdentityMatrix()
		local axis = g.Matrix3.Create()
		axis.IdentityMatrix()
		theHold.Begin()
		try
		(
			mm.TransformStart 0
			mm.TransformHoldingStart 0
			mm.Move 0 partm axis (g.Point3.Create v.x v.y v.z) false
			mm.TransformHoldingFinish 0
			mm.TransformFinish 0
		)
		catch
		(
			theHold.Cancel()
			throw()
		)
		theHold.Accept "Move"
	)
	-- an edit of one node must leave the other node of its pair as it was
	fn keeps other before what = if evalJson other != before do throw ("stack_contexts: " + what + " changed " + other.name)

	-- Edit Spline: both nodes selected, knot k (0-based) of spline 0 on each node selected, one move
	fn knotsMove a b m ka kb v =
	(
		select #(a, b)
		max modify mode  -- the top of both stacks is current; setCurrentObject would keep one node only
		if selection.count != 2 or modPanel.getCurrentObject() != m do
			throw "stack_contexts: the shared Edit Spline is not current for both nodes"
		subobjectLevel = 1
		completeRedraw()
		local mm = (sdk a m)[2]
		mm.ClearSelection 1  -- both nodes' contexts
		for k in #(#(a, ka), #(b, kb)) do
		(
			local s = sdk k[1] m
			mm = s[2]
			s[2].SelectSubComponent (g.HitRecord.Create s[1] s[3] 0 (3 * k[2] + 1) \
				(g.ShapeHitData.Create (g.BezierShape.Create()) 0 (3 * k[2] + 1))) true false false
		)
		dragSel mm v
		mm.ClearSelection 1
		subobjectLevel = 0
	)
	fn meshVerts o other m vs v =
	(
		local before = evalJson other
		current o m 1
		setVertSelection o m (vs as bitArray)
		moveSel (sdk o m)[2] v
		setVertSelection o m #{}
		subobjectLevel = 0
		keeps other before "a vertex move"
	)
	fn meshDelete o other m f =
	(
		local before = evalJson other
		current o m 3
		setFaceSelection o m #{f}
		meshOps.delete m
		subobjectLevel = 0
		keeps other before "a face delete"
	)
	fn polyVerts o other m vs v =
	(
		local before = evalJson other
		current o m 1
		m.Select #Vertex (vs as bitArray) node:o
		m.MoveSelection v
		m.Commit()
		m.Select #Vertex #{1..(m.GetNumVertices node:o)} select:false node:o
		subobjectLevel = 0
		keeps other before "a vertex move"
	)

	-- node B: of another size, turned 30 degrees about Z, moved; then one modifier added to both selected nodes
	fn turned b pt = (rotate b (angleaxis 30 [0, 0, 1]); b.pos = pt; b)
	fn shared a b m = (max modify mode; select #(a, b); modPanel.addModToSelection m ui:on; clearSelection(); m)
	fn rectPair name pt =
	(
		local a = Rectangle name:(name + "A") length:20 width:30 pos:pt
		local b = turned (Rectangle name:(name + "B") length:16 width:40) (pt + [40, 10, 5])
		#(a, b, shared a b (Edit_Spline()))
	)
	fn boxPair name pt poly =
	(
		local a = Box name:(name + "A") length:20 width:20 height:20 lengthsegs:2 widthsegs:2 heightsegs:2 mapcoords:true pos:pt
		local b = turned (Box name:(name + "B") length:16 width:24 height:12 lengthsegs:2 widthsegs:2 heightsegs:2 \
			mapcoords:true) (pt + [40, 10, 5])
		if poly then (convertToPoly a; convertToPoly b) else (convertToMesh a; convertToMesh b)
		#(a, b, shared a b (if poly then Edit_Poly() else Edit_Mesh()))
	)

	local cases = #()  -- #(node, the modifier above the edit modifier or undefined)
	for uvw in #(false, true) do
	(
		local tag = if uvw then "UVW" else ""
		local s = rectPair ("FixtureCtxESpl" + tag) [0, if uvw then 180 else 0, 0]
		knotsMove s[1] s[2] s[3] 1 2 [2, 3, 4]
		local e = boxPair ("FixtureCtxEMesh" + tag) [0, if uvw then 240 else 60, 0] false
		meshVerts e[1] e[2] e[3] #(1, 26) [2, 3, 4]
		meshVerts e[2] e[1] e[3] #(3, 26) [2, 3, 4]
		if not uvw do meshDelete e[1] e[2] e[3] 5
		local p = boxPair ("FixtureCtxEPoly" + tag) [0, if uvw then 300 else 120, 0] true
		polyVerts p[1] p[2] p[3] #(1, 26) [2, 3, 4]
		polyVerts p[2] p[1] p[3] #(3, 26) [2, 3, 4]
		for k in #(s, e, p) do for o in #(k[1], k[2]) do
		(
			local top = undefined
			if uvw do (top = Uvwmap maptype:0; addModifier o top)
			append cases #(o, top)
		)
	)
	clearSelection()
	max create mode

	local mat = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	for o in objects do o.material = mat

	local lines = #()
	for k in cases do
	(
		local o = k[1]
		local s = "{\"name\":\"" + o.name + "\",\"eval\":" + evalJson o
		if k[2] != undefined do
		(
			k[2].enabled = false
			s += ",\"probed\":" + evalJson o
			k[2].enabled = true
		)
		append lines (s + "}")
	)
	for o in objects do snapshotAsMesh o  -- every stack evaluated before the save (the context boxes)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_contexts.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_contexts.eval.jsonl"
	for s in lines do format "%\n" s to:f
	close f
	"stack_contexts: " + (objects.count as string) + " objects"
)
