-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Smooth, Edit Mesh and Edit Poly on bases other than the ones stack_deform and stack_edits use, no modifier above:
-- FixtureBaseSmoothMesh: an Editable Mesh grid of 6 x 6 quads (spacing 10, each quad two triangles split from its
--   first to its third corner, the split edge hidden), raised as a roof along x = y (z = 0.2575 |x - y| in grid
--   steps: the quads on the ridge fold at 40 degrees, from border to border) and at two bumps (grid points (5, 1)
--   and (4, 2) raised 2.3, (1, 5) and (2, 4) raised 5): quads folded under and over 30 degrees; under Smooth, auto
--   smooth at 30 degrees.
-- FixtureBaseSmoothMeshIndirect: the same grid, Smooth with prevent indirect smoothing.
-- FixtureBaseSmoothBox: a Box (20, 2 x 2 x 2 segments) under Smooth, auto smooth at 30 degrees.
-- FixtureBaseSmoothCyl: a Cylinder (radius 10, height 20, 6 sides, 2 height segments) under the same Smooth.
-- FixtureBaseEMeshPolyVerts, ...Delete, ...MatID: an Editable Poly box (20, 2 x 2 x 2 segments) under an Edit Mesh:
--   vertices 1 and 26 moved [2, 3, 4]; face 5 deleted; face 5 given material ID 7.
-- FixtureBaseEMeshBoxVerts, ...Delete, ...MatID: the same edits on a Box (20, 2 x 2 x 2 segments).
-- FixtureBaseEMeshExtrudeVerts, ...Delete, ...MatID: the same edits (vertices 1 and 8) above an Extrude of 10 on a
--   Rectangle of 20 x 30.
-- FixtureBaseEPolyMesh: an Editable Mesh box (20, 2 x 2 x 2 segments) under an Edit Poly: vertices 1 and 26 moved
--   [2, 3, 4] (one transform operation).
-- FixtureBaseEPolyBox: the same on a Box.
-- FixtureBaseEPolyDead: the same on an Editable Poly box whose vertex 19 is dead with its four faces and edges,
--   left uncollapsed (as some corpus files keep them): its faces flagged and deleted through the SDK's
--   MNMesh.DeleteFlaggedFaces (the .NET wrapper), which marks them dead without CollapseDeadStructs.
-- The sub-object edits go through the panel's own code, as in stack_edits.ms: Edit Mesh's vertices selected
-- through setVertSelection and moved by Modifier.Move (the .NET wrapper), its face delete through meshOps, its
-- material ID through the panel's Set ID spinner (found by caption), Edit Poly through its own MAXScript interface.
-- So it needs the 3ds Max user interface (not 3dsmaxbatch), with nothing to keep in the scene; it switches to the
-- Modify panel.
-- One Standard material on every node.
-- It also writes C:\maxdrop_fixtures\stack_bases.eval.jsonl, the reference the oracle lacks: per node, in object
-- space, the evaluated mesh (snapshotAsMesh: vertices, triangles, smoothing groups, material IDs); under "probed"
-- the same with the modifier under test switched off (on again before the save): the mesh that modifier receives;
-- on the Edit Poly nodes under "poly" the modifier's own mesh through its interface (vertices and polygons, as it
-- counts them: a dead vertex included).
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
	-- an Edit Poly's own mesh (object space): its vertices and polygons, zero-based
	fn polyJson o m =
	(
		local ss = stringStream ""
		format "{\"verts\":[" to:ss
		for i = 1 to m.GetNumVertices node:o do (if i > 1 do format "," to:ss; format "%" (p3 (m.GetVertex i node:o)) to:ss)
		format "],\"faces\":[" to:ss
		for f = 1 to m.GetNumFaces node:o do
		(
			if f > 1 do format "," to:ss
			format "[" to:ss
			for k = 1 to m.GetFaceDegree f node:o do
				(if k > 1 do format "," to:ss; format "%" ((m.GetFaceVertex f k node:o) - 1) to:ss)
			format "]" to:ss
		)
		format "]}" to:ss
		ss as string
	)

	fn current o m lvl =
	(
		select o
		max modify mode
		modPanel.setCurrentObject m
		subobjectLevel = lvl
	)
	-- the modifier as the SDK sees it (b.modifiers and the derived object: the top first)
	fn sdkModifier o m =
	(
		local node = g.COREInterface.GetINodeByHandle o.inode.handle
		node.ObjectRef.GetModifier ((findItem o.modifiers m) - 1)
	)
	fn moveSel mm v =
	(
		local partm = g.Matrix3.Create()
		partm.IdentityMatrix()
		local axis = g.Matrix3.Create()
		axis.IdentityMatrix()
		mm.Move 0 partm axis (g.Point3.Create v.x v.y v.z) false
	)
	-- the edit field of the panel's spinner on the row of the label
	fn setSpinner label value =
	(
		local hw = windows.getChildrenHWND #max
		local lab = undefined
		for h in hw where lab == undefined and h[5] == label do lab = h
		if lab == undefined do throw ("stack_bases: no label " + label + " on the panel")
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
		if e == undefined do throw ("stack_bases: no spinner beside " + label)
		UIAccessor.SetWindowText e (value as string)
		windows.sendMessage e 0x0102 13 0  -- Enter
	)

	fn meshVerts o m vs v =
	(
		current o m 1
		setVertSelection o m (vs as bitArray)
		moveSel (sdkModifier o m) v
		setVertSelection o m #{}
		subobjectLevel = 0
	)
	fn meshDelete o m f =
	(
		current o m 3
		setFaceSelection o m #{f}
		meshOps.delete m
		subobjectLevel = 0
	)
	fn meshMatID o m f id =
	(
		current o m 3
		setFaceSelection o m #{f}
		setSpinner "Set ID:" id
		setFaceSelection o m #{}
		subobjectLevel = 0
	)
	fn polyVerts o m vs v =
	(
		current o m 1
		m.Select #Vertex (vs as bitArray)
		m.MoveSelection v
		m.Commit()
		m.Select #Vertex #{1..(m.GetNumVertices())} select:false
		subobjectLevel = 0
	)

	fn foldedGrid name pos =
	(
		local n = 6
		local vs = #()
		for j = 0 to n do for i = 0 to n do
		(
			local z = 0.2575 * (abs (i - j)) * 10.0
			if (i == 5 and j == 1) or (i == 4 and j == 2) do z += 2.3
			if (i == 1 and j == 5) or (i == 2 and j == 4) do z += 5.0
			append vs [i * 10.0, j * 10.0, z]
		)
		local fs = #()
		for j = 0 to n - 1 do for i = 0 to n - 1 do
		(
			local a = j * (n + 1) + i + 1
			append fs [a, a + 1, a + n + 2]
			append fs [a, a + n + 2, a + n + 1]
		)
		local o = mesh name:name vertices:vs faces:fs
		for f = 1 to fs.count do
		(
			setEdgeVis o f (if mod f 2 == 1 then 3 else 1) false  -- the quad's split edge
			setFaceSmoothGroup o f 1
		)
		update o
		o.pos = pos
		o
	)
	fn box20 name pos = Box name:name length:20 width:20 height:20 lengthsegs:2 widthsegs:2 heightsegs:2 mapcoords:true pos:pos
	-- vertex k (1-based) of an Editable Poly made dead with its faces and edges, nothing collapsed
	fn killVert o k =
	(
		local mm = (g.COREInterface.GetINodeByHandle o.inode.handle).ObjectRef.Mesh
		local user = 0x10000  -- MN_USER: a flag of the caller's own
		for f in polyop.getFacesUsingVert o #{k} do (mm.F (f - 1)).SetFlag user true
		mm.DeleteFlaggedFaces user 0
		for i = 0 to mm.Numv - 1 do (mm.V i).ClearFlag user
		for i = 0 to mm.Nume - 1 do (mm.E i).ClearFlag user
		for i = 0 to mm.Numf - 1 do (mm.F i).ClearFlag user
		if not (mm.V (k - 1)).GetFlag 2 do throw "stack_bases: the vertex is not dead"  -- MN_DEAD
		notifyDependents o.baseObject partID:#all
	)

	local cases = #()  -- #(node, the modifier under test, its Edit Poly or undefined)
	local s1 = foldedGrid "FixtureBaseSmoothMesh" [0, 0, 0]
	local s2 = foldedGrid "FixtureBaseSmoothMeshIndirect" [80, 0, 0]
	local s3 = box20 "FixtureBaseSmoothBox" [160, 0, 0]
	local s4 = Cylinder name:"FixtureBaseSmoothCyl" radius:10 height:20 sides:6 heightsegs:2 capsegs:1 mapcoords:true \
		pos:[200, 0, 0]
	for o in #(s1, s2, s3, s4) do
	(
		local m = Smooth autosmooth:true threshold:30 preventIndirect:(o == s2)
		addModifier o m
		append cases #(o, m, undefined)
	)

	local y = 100
	for k in #("Poly", "Box", "Extrude") do
	(
		local x = 0
		for e in #("Verts", "Delete", "MatID") do
		(
			local name = "FixtureBaseEMesh" + k + e
			local o = undefined
			if k == "Extrude" then
			(
				o = Rectangle name:name length:20 width:30 pos:[x, y, 0]
				addModifier o (Extrude amount:10)
			)
			else
			(
				o = box20 name [x, y, 0]
				if k == "Poly" do convertToPoly o
			)
			local m = Edit_Mesh()
			addModifier o m
			if e == "Verts" do meshVerts o m #(1, (if k == "Extrude" then 8 else 26)) [2, 3, 4]
			if e == "Delete" do meshDelete o m 5
			if e == "MatID" do meshMatID o m 5 7
			append cases #(o, m, undefined)
			x += 40
		)
		y += 40
	)

	local q1 = box20 "FixtureBaseEPolyMesh" [0, 240, 0]
	convertToMesh q1
	local q2 = box20 "FixtureBaseEPolyBox" [40, 240, 0]
	local q3 = box20 "FixtureBaseEPolyDead" [80, 240, 0]
	convertToPoly q3
	killVert q3 19
	for o in #(q1, q2, q3) do
	(
		local m = Edit_Poly()
		addModifier o m
		polyVerts o m #(1, 26) [2, 3, 4]
		append cases #(o, m, m)
	)
	clearSelection()
	max create mode

	local mat = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	for o in objects do o.material = mat

	local lines = #()
	for k in cases do
	(
		local o = k[1]
		local s = "{\"name\":\"" + o.name + "\",\"eval\":" + meshJson o
		if k[3] != undefined do s += ",\"poly\":" + polyJson o k[3]
		k[2].enabled = false
		s += ",\"probed\":" + meshJson o
		k[2].enabled = true
		append lines (s + "}")
	)
	for o in objects do snapshotAsMesh o  -- every stack evaluated before the save (the context boxes)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_bases.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_bases.eval.jsonl"
	for s in lines do format "%\n" s to:f
	close f
	"stack_bases: " + (objects.count as string) + " objects"
)
