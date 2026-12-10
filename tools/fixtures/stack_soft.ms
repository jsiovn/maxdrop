-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- A soft selection passed up the stack: stack_select's vertex FFD cases, each twice, both left in vertex level with
-- the same selection: ...Soft with soft selection on (falloff 15, pinch 0, bubble 0, distance in space, not along
-- edges: the falloff reaches unselected vertices 10 away), ...Hard the twin with soft selection off. Every base is a
-- box of 20 with 2 x 2 x 2 segments (object space: x and y in -10, 0, 10, z in 0, 10, 20):
-- FixtureSoftPolyVertFFD{Soft,Hard}: an Editable Poly in vertex level, the vertices (10, 0, 10), (0, 10, 10),
--   (10, 10, 20) and (0, 0, 20) selected, under an FFD 2x2x2 whose points 7, 6 and 1 are moved [2, 0, 5],
--   [0, -2, 3], [-1, 1, 2] (stack_select's).
-- FixtureSoftMeshVertFFD{Soft,Hard}: the same on an Editable Mesh.
-- FixtureSoftEMeshVertFFD{Soft,Hard}: an Edit Mesh (nothing edited) on an Editable Mesh, in vertex level.
-- FixtureSoftEPolyVertFFD{Soft,Hard}: an Edit Poly (nothing edited) on an Editable Poly, in vertex level.
-- The soft selection is set on the object that keeps the selection (the base, the Edit Mesh or the Edit Poly) before
-- its vertices are selected, as the modify panel sets it: Editable Poly and Edit Poly by their properties (useSoftSel,
-- falloff, pinch, bubble, ssUseEdgeDist), Editable Mesh and Edit Mesh by meshop.setUIParam. The FFD is added with
-- modPanel.addModToSelection and its points moved as in stack_select.ms, so it needs the 3ds Max user interface (not
-- 3dsmaxbatch).
-- One Standard material on every node.
-- It also writes C:\maxdrop_fixtures\stack_soft.eval.jsonl, as stack_select's: per node, in object space, the
-- evaluated mesh under "eval", the same with the FFD switched off (on again before the save) under "probed".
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

	fn box20 name pos = Box name:name length:20 width:20 height:20 lengthsegs:2 widthsegs:2 heightsegs:2 mapcoords:true pos:pos
	fn isPoly o = classOf o.baseObject == Editable_Poly
	-- the base's vertices at the given object-space points (1-based)
	fn vertsAt o pts =
	(
		local out = #{}
		local n = if isPoly o then polyop.getNumVerts o.baseObject else getNumVerts o.baseObject.mesh
		for i = 1 to n do
		(
			local p = if isPoly o then polyop.getVert o.baseObject i else getVert o.baseObject.mesh i
			for q in pts where distance p q < 1e-3 do out[i] = true
		)
		out
	)
	-- the soft selection of holder (the base object, an Edit Mesh or an Edit Poly) on o: on with falloff 15, or off
	fn setSoft o holder soft =
	(
		if classOf holder == Editable_Poly or classOf holder == Edit_Poly then
		(
			holder.useSoftSel = soft
			holder.ssUseEdgeDist = false
			holder.falloff = 15.0
			holder.pinch = 0.0
			holder.bubble = 0.0
		)
		else for kv in #(#(#softSel, soft), #(#sSUseEDist, false), #(#falloff, 15.0), #(#pinch, 0.0), #(#bubble, 0.0)) do
			if holder == o.baseObject then meshop.setUIParam o kv[1] kv[2] else meshop.setUIParam o holder kv[1] kv[2]
	)
	-- the soft selection of holder read back: #(on, falloff)
	fn getSoft o holder =
	(
		if classOf holder == Editable_Poly or classOf holder == Edit_Poly then #(holder.useSoftSel, holder.falloff)
		else if holder == o.baseObject then #(meshop.getUIParam o #softSel == 1, meshop.getUIParam o #falloff)
		else #(meshop.getUIParam o holder #softSel == 1, meshop.getUIParam o holder #falloff)
	)
	-- o selected, the panel on holder at vertex level, the soft selection set, then the vertices vs selected
	fn setSelection o holder soft vs =
	(
		select o
		max modify mode
		modPanel.setCurrentObject holder
		subobjectLevel = 1
		windows.processPostedMessages()
		setSoft o holder soft
		case of
		(
			(holder == o.baseObject and isPoly o): polyop.setVertSelection o vs
			(holder == o.baseObject): setVertSelection o vs
			(classOf holder == Edit_Mesh): setVertSelection o holder vs
			default: holder.Select #Vertex vs
		)
		local got = getSoft o holder
		if got[1] != soft or (soft and abs (got[2] - 15.0) > 1e-4) do
			throw ("stack_soft: " + o.name + " has soft selection " + got as string)
	)
	fn movePoint b ffd k v =
	(
		select b
		max modify mode
		modPanel.setCurrentObject ffd
		subobjectLevel = 1
		local node = g.COREInterface.GetINodeByHandle b.inode.handle
		local d = node.ObjectRef
		local slot = (findItem b.modifiers ffd) - 1  -- b.modifiers and the derived object: the top first
		local m = d.GetModifier slot
		m.ClearSelection 1
		m.SelectSubComponent (g.HitRecord.Create node (d.GetModContext slot) 0 k undefined) true false false
		local partm = g.Matrix3.Create()
		partm.IdentityMatrix()
		local axis = g.Matrix3.Create()
		axis.IdentityMatrix()
		m.Move 0 partm axis (g.Point3.Create v.x v.y v.z) false
		m.ClearSelection 1
		subobjectLevel = 0
	)

	local ffdVerts = #([10, 0, 10], [0, 10, 10], [10, 10, 20], [0, 0, 20])
	-- name, base (#poly / #mesh), holder (#base / #emesh / #epoly)
	local specs = #(
		#("FixtureSoftPolyVertFFD", #poly, #base),
		#("FixtureSoftMeshVertFFD", #mesh, #base),
		#("FixtureSoftEMeshVertFFD", #mesh, #emesh),
		#("FixtureSoftEPolyVertFFD", #poly, #epoly))
	local cases = #()  -- #(node, its FFD, the holder)
	local y = 0
	for s in specs do
	(
		local x = 0
		for twin in #("Soft", "Hard") do
		(
			local o = box20 (s[1] + twin) [x, y, 0]
			if s[2] == #poly then convertToPoly o else convertToMesh o
			local holder = o.baseObject
			if s[3] == #emesh do (holder = Edit_Mesh(); addModifier o holder)
			if s[3] == #epoly do (holder = Edit_Poly(); addModifier o holder)
			setSelection o holder (twin == "Soft") (vertsAt o ffdVerts)
			local m = FFD_2x2x2()
			modPanel.addModToSelection m ui:on
			movePoint o m 7 [2, 0, 5]
			movePoint o m 6 [0, -2, 3]
			movePoint o m 1 [-1, 1, 2]
			append cases #(o, m, holder)
			x += 40
		)
		y += 40
	)
	clearSelection()  -- in the Modify panel still: the Create panel would end the sub-object levels

	local mat = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	for o in objects do o.material = mat

	-- an Editable Poly's and an Edit Poly's level read back (Editable Mesh and Edit Mesh: in the saved file)
	for k in cases do
	(
		local h = k[3]
		if (classOf h == Editable_Poly or classOf h == Edit_Poly) and h.GetEPolySelLevel() != #vertex do
			throw ("stack_soft: " + k[1].name + " is at " + (h.GetEPolySelLevel()) as string)
	)

	local lines = #()
	for k in cases do
	(
		local o = k[1]
		local s = "{\"name\":\"" + o.name + "\",\"eval\":" + meshJson o
		k[2].enabled = false
		s += ",\"probed\":" + meshJson o
		k[2].enabled = true
		append lines (s + "}")
	)
	for o in objects do snapshotAsMesh o  -- every stack evaluated before the save (the context boxes)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_soft.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_soft.eval.jsonl"
	for s in lines do format "%\n" s to:f
	close f
	"stack_soft: " + (objects.count as string) + " objects"
)
