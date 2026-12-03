-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Edit Mesh records no other fixture holds: every base an Editable Mesh box of 20 with 2 x 2 x 2 segments and mapping
-- coordinates (object space: x and y in -10, 0, 10, z in 0, 10, 20) under an Edit Mesh, one node per case. Vertices
-- and faces are picked by position on the mesh as it stands (the panel's numbers change after a delete):
-- FixtureEMVertDelete: the vertex (0, 0, 20) deleted, with the faces around it.
-- FixtureEMVertDeleteMove: the vertex (-10, -10, 0) deleted, then (10, 10, 20) moved [2, 3, 4].
-- FixtureEMWeld: the vertices (-10, -10, 0) and (0, -10, 0) welded (Weld Selected, threshold 15).
-- FixtureEMCollapse: the same two vertices collapsed.
-- FixtureEMFlip: the normal of the top face whose centre is nearest (8, 4, 20) flipped.
-- FixtureEMEdges: of the top face whose centre is nearest (8, 4, 20), one visible edge made invisible and its hidden
--   diagonal made visible.
-- FixtureEMFaceHide: the top's +x +y faces hidden.
-- FixtureEMVertHide: the vertex (10, 10, 20) hidden.
-- FixtureEMWeight: the vertex (-10, -10, 0) given the vertex weight 2.
-- FixtureEMDetach: the top's +x +y faces detached to an element.
-- FixtureEMExtrude: the top's +x +y faces extruded by 5.
-- FixtureEMChamfer: the vertex (-10, -10, 0) chamfered by 2.
-- FixtureEMBreak: the vertex (0, 0, 20) broken.
-- FixtureEMTess: the top face whose centre is nearest (8, 4, 20) tessellated (by edge).
-- FixtureEMCloneUV: the top face holding (10, 10, 20) with its centre in +x +y cloned to an element and moved
--   [0, 0, 5] (a shift-drag): its map vertices and map faces.
-- FixtureEMMixedA: (-10, -10, 0) deleted; (10, 10, 20) moved [2, 3, 4]; the top face holding it cloned and moved
--   [0, 0, 5]; the made face and the -y side's upper +x faces given ID 7 and smoothing group 3; the bottom's -x +y
--   faces deleted.
-- FixtureEMMixedB: the same changes in another order: the clone, the ID and the group, the face delete, the move, the
--   vertex delete last.
-- FixtureEMStacked: an Edit Mesh (the top face holding (10, 10, 20) cloned and moved [0, 0, 5], (-10, -10, 0)
--   deleted) under a second Edit Mesh (the made face's vertex (10, 10, 25) moved [1, 1, 1], the made face given ID 5,
--   the +y side's upper +x faces deleted).
-- FixtureEMMadeEdits: edits of made elements in one Edit Mesh: the top face holding (10, 10, 20) cloned and moved
--   [0, 0, 5]; its made vertex (10, 10, 25) moved [1, 1, 1]; the made face given ID 4 and smoothing group 5; the top
--   face holding (-10, -10, 20) cloned and moved [0, 0, 5], then that made face deleted.
-- The edits go through the panel's own code: vertex moves through the SDK's Modifier.Move (the .NET wrapper), the
-- clone through CloneSelSubComponents (its "Clone Part of Mesh" dialog answered Clone To Element), Delete, Hide,
-- Collapse, Break, Tessellate, Flip and the edge visibility through meshOps, the Weld, Detach, Extrude, Chamfer, Set
-- ID, smoothing group and Weight controls through their windows, found by caption (the Detach dialog answered Detach
-- To Element). So it needs the 3ds Max user interface (not 3dsmaxbatch); it switches to the Modify panel. A dialog
-- no case expects is answered Cancel (or No) and stops the script.
-- One Standard material on every node.
-- It also writes C:\maxdrop_fixtures\stack_emesh.eval.jsonl, the reference the oracle lacks: per node, in object
-- space, the evaluated mesh (snapshotAsMesh: vertices, triangles, smoothing groups, material IDs, each face's edge
-- visibility as a mask (1, 2, 4: edges 1, 2, 3), the hidden faces and vertices; on FixtureEMWeight the vertex
-- weights) under "eval", every map channel it supports (map vertices and map faces) under "maps", and the same with
-- the top Edit Mesh switched off (on again before the save) under "probed" and "probed_maps": the mesh it receives.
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
		format "],\"edges\":[" to:ss
		for f = 1 to m.numfaces do
		(
			if f > 1 do format "," to:ss
			local e = 0
			for k = 1 to 3 where getEdgeVis m f k do e += #(1, 2, 4)[k]
			format "%" e to:ss
		)
		format "],\"hidden\":%" (ints (for f in meshop.getHiddenFaces m collect f - 1)) to:ss
		format ",\"vhidden\":%" (ints (for v in meshop.getHiddenVerts m collect v - 1)) to:ss
		-- the node's own mesh keeps the vertex data a snapshot drops; MAXScript's channel 2 is the SDK's VDATA_WEIGHT
		local w = o.mesh
		if meshop.getVDataChannelSupport w 2 do
		(
			format ",\"weights\":[" to:ss
			for i = 1 to w.numverts do (if i > 1 do format "," to:ss; format "%" (num (meshop.getVDataValue w 2 i)) to:ss)
			format "]" to:ss
		)
		format "}" to:ss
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

	fn current o m lvl =
	(
		select o
		max modify mode
		modPanel.setCurrentObject m
		subobjectLevel = lvl
	)
	-- the modifier as the SDK sees it, with its node and context (o.modifiers and the derived object: the top first)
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
	-- the vertices of the mesh as it stands at the points (1-based)
	fn vertsAt o pts =
	(
		local out = #{}
		local m = snapshotAsMesh o
		local back = inverse o.objectTransform
		for i = 1 to m.numverts do for q in pts where distance ((getVert m i) * back) q < 1e-3 do out[i] = true
		if out.numberSet != pts.count do
			throw ("stack_emesh: " + o.name + " has no single vertex at each of " + pts as string)
		out
	)
	-- the faces of the mesh as it stands whose normal is n (any normal: undefined) and whose centre passes test
	fn facesWhere o n test =
	(
		local out = #{}
		local m = snapshotAsMesh o
		local back = inverse o.objectTransform
		for f = 1 to m.numfaces where (n == undefined or dot (getFaceNormal m f) n > 0.999) and \
			test ((meshop.getFaceCenter m f) * back) do out[f] = true
		if out.isEmpty do throw ("stack_emesh: no face of " + o.name + " found")
		out
	)
	-- of the faces whose normal is n, the one nearest p
	fn faceNear o n p =
	(
		local m = snapshotAsMesh o
		local back = inverse o.objectTransform
		local best = 0
		local d = 1e9
		for f = 1 to m.numfaces where dot (getFaceNormal m f) n > 0.999 do
		(
			local e = distance ((meshop.getFaceCenter m f) * back) p
			if e < d do (d = e; best = f)
		)
		#{best}
	)
	-- the face facing up (a vertex of it may have moved) holding the vertex at p whose centre lies in +x +y
	fn topFaceWith o p =
	(
		local m = snapshotAsMesh o
		local back = inverse o.objectTransform
		local out = #{}
		for f = 1 to m.numfaces where (getFaceNormal m f).z > 0.5 do
		(
			local c = (meshop.getFaceCenter m f) * back
			local v = getFace m f
			local holds = false
			for k = 1 to 3 where distance ((getVert m v[k]) * back) p < 1e-3 do holds = true
			if holds and c.x > 0 and c.y > 0 and out.isEmpty do out[f] = true
		)
		if out.isEmpty do throw ("stack_emesh: no top face of " + o.name + " holds " + p as string)
		out
	)
	fn topQuarter c = c.x > 0 and c.y > 0 and c.z > 19.9
	fn upperSide c = c.x > 0 and c.z > 10
	fn bottomQuarter c = c.x < 0 and c.y > 0

	-- the panel's control in the rollout of the label: a CustButton by caption, or the edit field of the spinner on
	-- the label's row
	fn rolloutOf label =
	(
		local hw = windows.getChildrenHWND #max
		local lab = undefined
		for h in hw where lab == undefined and h[5] == label and (h[4] == "Static" or h[4] == "CustButton") do lab = h
		if lab == undefined do throw ("stack_emesh: no " + label + " on the panel")
		#(hw, lab)
	)
	fn setSpinner label value =
	(
		local r = rolloutOf label
		local hw = r[1]
		local lab = r[2]
		local lp = windows.getWindowPos lab[1]
		local ce = undefined
		for h in hw where ce == undefined and h[2] == lab[2] and h[4] == "CustEdit" do
		(
			local p = windows.getWindowPos h[1]
			if abs (p.y + p.h / 2 - lp.y - lp.h / 2) < 6 and p.x > lp.x do ce = h[1]
		)
		local dummy = undefined
		for h in hw where dummy == undefined and h[2] == ce do dummy = h[1]
		local e = undefined
		for h in hw where e == undefined and h[2] == dummy and h[4] == "Edit" do e = h[1]
		if e == undefined do throw ("stack_emesh: no spinner beside " + label)
		UIAccessor.SetWindowText e (value as string)
		windows.sendMessage e 0x0102 13 0  -- Enter
	)
	fn press b =
	(
		windows.sendMessage b 0x0201 1 0x50005  -- a CustButton acts on the button messages
		windows.sendMessage b 0x0202 0 0x50005
	)
	fn pressNear label caption =
	(
		local r = rolloutOf label
		local b = undefined
		for h in r[1] where b == undefined and h[2] == r[2][2] and h[4] == "CustButton" and h[5] == caption do b = h[1]
		if b == undefined do throw ("stack_emesh: no " + caption + " beside " + label)
		press b
	)
	fn pressButton caption = press (rolloutOf caption)[2][1]

	-- dialogs: Clone To Element and Detach To Element are the answers the cases expect; any other dialog is
	-- cancelled and recorded, and the script stops after the edit
	global stackEmeshDialogs
	stackEmeshDialogs = #()
	fn answer =
	(
		local h = DialogMonitorOPS.GetWindowHandle()
		local t = UIAccessor.GetWindowText h
		local kids = UIAccessor.GetChildWindows h
		-- each dialog keeps the last state of its check box: it is clicked only when not checked (BM_GETCHECK)
		case t of
		(
			"Clone Part of Mesh":
			(
				for c in kids where UIAccessor.GetWindowText c == "Clone To Element" and windows.sendMessage c 0x00F0 0 0 == 0 do
					UIAccessor.PressButton c
				UIAccessor.PressButtonByName h "OK"
			)
			"Detach":
			(
				for c in kids where UIAccessor.GetWindowText c == "Detach To Element" and windows.sendMessage c 0x00F0 0 0 == 0 do
					windows.sendMessage c 0x00F5 0 0
				UIAccessor.PressButtonByName h "OK"
			)
			default: if t != undefined and t != "" do  -- 3ds Max opens untitled windows of its own meanwhile
			(
				append stackEmeshDialogs t
				if not UIAccessor.PressButtonByName h "Cancel" do UIAccessor.PressButtonByName h "No"
			)
		)
		true
	)
	fn watched f =
	(
		DialogMonitorOPS.unRegisterNotification id:#maxdropEMesh
		DialogMonitorOPS.RegisterNotification answer id:#maxdropEMesh
		DialogMonitorOPS.Enabled = true
		try (f()) catch
		(
			-- the dialog monitor would otherwise answer every later dialog of this session
			if theHold.Holding() do theHold.Cancel()
			DialogMonitorOPS.Enabled = false
			DialogMonitorOPS.unRegisterNotification id:#maxdropEMesh
			throw()
		)
		DialogMonitorOPS.Enabled = false
		DialogMonitorOPS.unRegisterNotification id:#maxdropEMesh
		if stackEmeshDialogs.count > 0 do throw ("stack_emesh: dialog " + stackEmeshDialogs[1])
	)

	-- the edits; each leaves the modifier at object level
	global stackEmeshArgs
	fn moveVerts o m pts v =
	(
		current o m 1
		setVertSelection o m (vertsAt o pts)
		moveSel (sdk o m)[2] v
		setVertSelection o m #{}
		subobjectLevel = 0
	)
	fn deleteVerts o m pts =
	(
		current o m 1
		setVertSelection o m (vertsAt o pts)
		stackEmeshArgs = m
		watched (fn f = meshOps.delete stackEmeshArgs)
		subobjectLevel = 0
	)
	fn deleteFaces o m fs =
	(
		current o m 3
		setFaceSelection o m fs
		stackEmeshArgs = m
		watched (fn f = meshOps.delete stackEmeshArgs)
		subobjectLevel = 0
	)
	-- the clone runs inside the dialog watch: the function passed names the .NET wrapper itself, as it does not see
	-- this script's locals
	fn cloneFaces o m fs v =
	(
		current o m 3
		setFaceSelection o m fs
		stackEmeshArgs = #((sdk o m)[2], v)
		watched (fn f =
		(
			local mm = stackEmeshArgs[1]
			theHold.Begin()
			mm.CloneSelSubComponents 0
			local partm = (dotNetClass "Autodesk.Max.GlobalInterface").Instance.Matrix3.Create()
			partm.IdentityMatrix()
			local axis = (dotNetClass "Autodesk.Max.GlobalInterface").Instance.Matrix3.Create()
			axis.IdentityMatrix()
			local v = stackEmeshArgs[2]
			mm.Move 0 partm axis ((dotNetClass "Autodesk.Max.GlobalInterface").Instance.Point3.Create v.x v.y v.z) false
			mm.AcceptCloneSelSubComponents 0
			theHold.Accept "Clone"
		))
		setFaceSelection o m #{}
		subobjectLevel = 0
	)
	fn setIDGroup o m fs id grp =
	(
		current o m 3
		setFaceSelection o m fs
		if id != undefined do setSpinner "Set ID:" id
		if grp != undefined do pressNear "Set ID:" (grp as string)
		setFaceSelection o m #{}
		subobjectLevel = 0
	)
	fn emBox name pos =
	(
		local b = Box name:name length:20 width:20 height:20 lengthsegs:2 widthsegs:2 heightsegs:2 mapcoords:true pos:pos
		convertToMesh b
		local m = Edit_Mesh()
		addModifier b m
		#(b, m)
	)

	local cases = #()  -- #(node, the top Edit Mesh)
	local x = 0
	fn nextBox name &x = (local r = emBox name [x, 0, 0]; x += 40; r)

	local a = nextBox "FixtureEMVertDelete" &x
	deleteVerts a[1] a[2] #([0, 0, 20])
	append cases a

	a = nextBox "FixtureEMVertDeleteMove" &x
	deleteVerts a[1] a[2] #([-10, -10, 0])
	moveVerts a[1] a[2] #([10, 10, 20]) [2, 3, 4]
	append cases a

	a = nextBox "FixtureEMWeld" &x
	current a[1] a[2] 1
	setVertSelection a[1] a[2] (vertsAt a[1] #([-10, -10, 0], [0, -10, 0]))
	setSpinner "Selected" 15
	watched (fn f = pressButton "Selected")
	setVertSelection a[1] a[2] #{}
	subobjectLevel = 0
	append cases a

	a = nextBox "FixtureEMCollapse" &x
	current a[1] a[2] 1
	setVertSelection a[1] a[2] (vertsAt a[1] #([-10, -10, 0], [0, -10, 0]))
	meshOps.collapse a[2]
	setVertSelection a[1] a[2] #{}
	subobjectLevel = 0
	append cases a

	a = nextBox "FixtureEMFlip" &x
	current a[1] a[2] 3
	setFaceSelection a[1] a[2] (faceNear a[1] [0, 0, 1] [8, 4, 20])
	meshOps.flipNormal a[2]
	setFaceSelection a[1] a[2] #{}
	subobjectLevel = 0
	append cases a

	a = nextBox "FixtureEMEdges" &x
	(
		local m = snapshotAsMesh a[1]
		local f = (faceNear a[1] [0, 0, 1] [8, 4, 20] as array)[1]
		local vis = for k = 1 to 3 where getEdgeVis m f k collect k
		local inv = for k = 1 to 3 where not getEdgeVis m f k collect k
		if vis.count == 0 or inv.count == 0 do throw "stack_emesh: FixtureEMEdges has no visible and hidden edge"
		current a[1] a[2] 2
		setEdgeSelection a[1] a[2] #{3 * (f - 1) + vis[1]}
		meshOps.invisibleEdge a[2]
		setEdgeSelection a[1] a[2] #{3 * (f - 1) + inv[1]}
		meshOps.visibleEdge a[2]
		setEdgeSelection a[1] a[2] #{}
		subobjectLevel = 0
	)
	append cases a

	a = nextBox "FixtureEMFaceHide" &x
	current a[1] a[2] 3
	setFaceSelection a[1] a[2] (facesWhere a[1] [0, 0, 1] topQuarter)
	meshOps.hide a[2]
	subobjectLevel = 0
	append cases a

	a = nextBox "FixtureEMVertHide" &x
	current a[1] a[2] 1
	setVertSelection a[1] a[2] (vertsAt a[1] #([10, 10, 20]))
	meshOps.hide a[2]
	subobjectLevel = 0
	append cases a

	a = nextBox "FixtureEMWeight" &x
	current a[1] a[2] 1
	setVertSelection a[1] a[2] (vertsAt a[1] #([-10, -10, 0]))
	setSpinner "Weight:" 2
	setVertSelection a[1] a[2] #{}
	subobjectLevel = 0
	append cases a

	a = nextBox "FixtureEMDetach" &x
	current a[1] a[2] 3
	setFaceSelection a[1] a[2] (facesWhere a[1] [0, 0, 1] topQuarter)
	watched (fn f = pressButton "Detach")
	setFaceSelection a[1] a[2] #{}
	subobjectLevel = 0
	if objects.count != cases.count + 1 do throw "stack_emesh: Detach made an object"
	append cases a

	a = nextBox "FixtureEMExtrude" &x
	current a[1] a[2] 3
	setFaceSelection a[1] a[2] (facesWhere a[1] [0, 0, 1] topQuarter)
	setSpinner "Extrude" 5
	setFaceSelection a[1] a[2] #{}
	subobjectLevel = 0
	append cases a

	a = nextBox "FixtureEMChamfer" &x
	current a[1] a[2] 1
	setVertSelection a[1] a[2] (vertsAt a[1] #([-10, -10, 0]))
	setSpinner "Chamfer" 2
	subobjectLevel = 0  -- the selection is left: clearing it after the Chamfer makes 3ds Max 2020 crash
	append cases a

	a = nextBox "FixtureEMBreak" &x
	current a[1] a[2] 1
	setVertSelection a[1] a[2] (vertsAt a[1] #([0, 0, 20]))
	meshOps.break a[2]
	setVertSelection a[1] a[2] #{}
	subobjectLevel = 0
	append cases a

	a = nextBox "FixtureEMTess" &x
	current a[1] a[2] 3
	setFaceSelection a[1] a[2] (faceNear a[1] [0, 0, 1] [8, 4, 20])
	meshOps.tessellate a[2]
	setFaceSelection a[1] a[2] #{}
	subobjectLevel = 0
	append cases a

	a = nextBox "FixtureEMCloneUV" &x
	cloneFaces a[1] a[2] (topFaceWith a[1] [10, 10, 20]) [0, 0, 5]
	append cases a

	-- the mixed twins: the made face is the top face lifted to z 25
	fn madeFace c = c.z > 24.9
	a = nextBox "FixtureEMMixedA" &x
	deleteVerts a[1] a[2] #([-10, -10, 0])
	moveVerts a[1] a[2] #([10, 10, 20]) [2, 3, 4]
	cloneFaces a[1] a[2] (topFaceWith a[1] [12, 13, 24]) [0, 0, 5]
	setIDGroup a[1] a[2] ((facesWhere a[1] undefined madeFace) + (facesWhere a[1] [0, -1, 0] upperSide)) 7 3
	deleteFaces a[1] a[2] (facesWhere a[1] [0, 0, -1] bottomQuarter)
	append cases a

	a = nextBox "FixtureEMMixedB" &x
	cloneFaces a[1] a[2] (topFaceWith a[1] [10, 10, 20]) [0, 0, 5]
	setIDGroup a[1] a[2] ((facesWhere a[1] undefined madeFace) + (facesWhere a[1] [0, -1, 0] upperSide)) 7 3
	deleteFaces a[1] a[2] (facesWhere a[1] [0, 0, -1] bottomQuarter)
	moveVerts a[1] a[2] #([10, 10, 20]) [2, 3, 4]
	deleteVerts a[1] a[2] #([-10, -10, 0])
	append cases a

	a = nextBox "FixtureEMStacked" &x
	cloneFaces a[1] a[2] (topFaceWith a[1] [10, 10, 20]) [0, 0, 5]
	deleteVerts a[1] a[2] #([-10, -10, 0])
	local up = Edit_Mesh()
	addModifier a[1] up
	moveVerts a[1] up #([10, 10, 25]) [1, 1, 1]
	setIDGroup a[1] up (facesWhere a[1] undefined madeFace) 5 undefined
	deleteFaces a[1] up (facesWhere a[1] [0, 1, 0] upperSide)
	append cases #(a[1], up)

	a = nextBox "FixtureEMMadeEdits" &x
	cloneFaces a[1] a[2] (topFaceWith a[1] [10, 10, 20]) [0, 0, 5]
	moveVerts a[1] a[2] #([10, 10, 25]) [1, 1, 1]
	setIDGroup a[1] a[2] (facesWhere a[1] undefined madeFace) 4 5
	cloneFaces a[1] a[2] (faceNear a[1] [0, 0, 1] [-8, -4, 20]) [0, 0, 5]
	deleteFaces a[1] a[2] (facesWhere a[1] [0, 0, 1] (fn lifted c = c.z > 24.9 and c.x < 0))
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
		k[2].enabled = false
		s += ",\"probed\":" + meshJson o + ",\"probed_maps\":" + mapsJson o
		k[2].enabled = true
		append lines (s + "}")
	)
	for o in objects do snapshotAsMesh o  -- every stack evaluated before the save (the context boxes)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_emesh.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_emesh.eval.jsonl"
	for s in lines do format "%\n" s to:f
	close f
	"stack_emesh: " + (objects.count as string) + " objects"
)
