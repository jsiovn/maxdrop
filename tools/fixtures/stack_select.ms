-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- A sub-object selection passed up the stack: each case twice, ...Sub left in the sub-object level with the
-- selection, ...Obj the twin with the same selection stored, left at object level. Every base is a box of 20 with
-- 2 x 2 x 2 segments (object space: x and y in -10, 0, 10, z in 0, 10, 20), soft selection off:
-- FixtureSelPolyVertFFD{Sub,Obj}: an Editable Poly in vertex level, the vertices (10, 0, 10), (0, 10, 10),
--   (10, 10, 20) and (0, 0, 20) selected (not coplanar; their box holds the unselected (10, 10, 10), (0, 10, 20),
--   (10, 0, 20)), under an FFD 2x2x2 whose points 7, 6 and 1 are moved [2, 0, 5], [0, -2, 3], [-1, 1, 2].
-- FixtureSelMeshVertFFD{Sub,Obj}: the same on an Editable Mesh.
-- FixtureSelPolyFaceSmooth{Sub,Obj}: an Editable Poly, every face in smoothing group 20 (a group auto smooth does not
--   hand out here), in polygon level with the top's 4 polygons and the +x side's 4 selected, under a Smooth (auto
--   smooth at 30 degrees).
-- FixtureSelMeshFaceSmooth{Sub,Obj}: the same on an Editable Mesh in face level (the same faces' triangles).
-- FixtureSelPolyFaceUVW{Sub,Obj}: an Editable Poly in polygon level, the top's +x +y polygon selected, under a UVW
--   Map (planar, U tile 2, V tile 3).
-- FixtureSelMeshFaceUVW{Sub,Obj}: the same on an Editable Mesh in face level (that polygon's two triangles).
-- FixtureSelEMeshVertFFD{Sub,Obj}: an Edit Mesh (nothing edited) on an Editable Mesh, in vertex level with the
--   FFD cases' vertices selected, under the same FFD 2x2x2.
-- FixtureSelEPolyVertFFD{Sub,Obj}: the same with an Edit Poly on an Editable Poly.
-- FixtureSelEMeshFaceUVW{Sub,Obj}: an Edit Mesh on an Editable Mesh in face level, the UVW cases' triangles
--   selected, under the same UVW Map.
-- FixtureSelEPolyFaceUVW{Sub,Obj}: an Edit Poly on an Editable Poly in polygon level, the UVW cases' polygon
--   selected, under the same UVW Map.
-- The levels and selections are set as the modify panel sets them, before the modifier under test is added with
-- modPanel.addModToSelection (as a user adds one), and left so: the script stays in the Modify panel, as leaving
-- it for the Create panel takes an Editable Poly back to object level. The FFD points are moved as in
-- stack_deform.ms (SelectSubComponent and Modifier.Move of the .NET wrapper). So it needs the 3ds Max user
-- interface (not 3dsmaxbatch).
-- One Standard material on every node.
-- It also writes C:\maxdrop_fixtures\stack_select.eval.jsonl, the reference the oracle lacks: per node, in object
-- space, the evaluated mesh (snapshotAsMesh: vertices, triangles, smoothing groups, material IDs) under "eval",
-- the same with the modifier under test switched off (on again before the save) under "probed": the mesh it
-- receives; on the UVW Map nodes, beside each, map channel 1 (map vertices and map faces) under "maps" and
-- "probed_maps".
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
	-- map channel 1 of the evaluated mesh: map vertices and map faces, zero-based
	fn mapsJson o =
	(
		local ss = stringStream ""
		local m = snapshotAsMesh o
		format "{\"verts\":[" to:ss
		for i = 1 to meshop.getNumMapVerts m 1 do
			(if i > 1 do format "," to:ss; format "%" (p3 (meshop.getMapVert m 1 i)) to:ss)
		format "],\"faces\":[" to:ss
		for f = 1 to m.numfaces do
		(
			if f > 1 do format "," to:ss
			local v = meshop.getMapFace m 1 f
			format "[%,%,%]" ((v.x as integer) - 1) ((v.y as integer) - 1) ((v.z as integer) - 1) to:ss
		)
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
	-- the base's faces (polygons of a poly, triangles of a mesh) whose normal is n and whose centre passes test
	fn facesWhere o n test =
	(
		local out = #{}
		local b = o.baseObject
		local k = if isPoly o then polyop.getNumFaces b else getNumFaces b.mesh
		for f = 1 to k do
		(
			local fn_ = if isPoly o then polyop.getFaceNormal b f else getFaceNormal b.mesh f
			local c = if isPoly o then polyop.getFaceCenter b f else meshop.getFaceCenter b.mesh f
			if dot fn_ n > 0.999 and test c do out[f] = true
		)
		out
	)
	fn topQuarter c = c.x > 0 and c.y > 0
	fn anyFace c = true

	-- o selected, the panel on holder (the base object, an Edit Mesh or an Edit Poly) at level lvl
	fn setSelection o holder lvl vs fs =
	(
		select o
		max modify mode
		modPanel.setCurrentObject holder
		subobjectLevel = lvl
		local poly = isPoly o
		case of
		(
			(holder == o.baseObject and poly): (if lvl == 1 then polyop.setVertSelection o vs else polyop.setFaceSelection o fs)
			(holder == o.baseObject): (if lvl == 1 then setVertSelection o vs else setFaceSelection o fs)
			(classOf holder == Edit_Mesh): (if lvl == 1 then setVertSelection o holder vs else setFaceSelection o holder fs)
			default: (if lvl == 1 then holder.Select #Vertex vs else holder.Select #Face fs)
		)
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
	-- name, base (#poly / #mesh), holder (#base / #emesh / #epoly), level, modifier under test (#ffd / #smooth / #uvw)
	local specs = #(
		#("FixtureSelPolyVertFFD", #poly, #base, 1, #ffd),
		#("FixtureSelMeshVertFFD", #mesh, #base, 1, #ffd),
		#("FixtureSelPolyFaceSmooth", #poly, #base, 4, #smooth),
		#("FixtureSelMeshFaceSmooth", #mesh, #base, 3, #smooth),
		#("FixtureSelPolyFaceUVW", #poly, #base, 4, #uvw),
		#("FixtureSelMeshFaceUVW", #mesh, #base, 3, #uvw),
		#("FixtureSelEMeshVertFFD", #mesh, #emesh, 1, #ffd),
		#("FixtureSelEPolyVertFFD", #poly, #epoly, 1, #ffd),
		#("FixtureSelEMeshFaceUVW", #mesh, #emesh, 3, #uvw),
		#("FixtureSelEPolyFaceUVW", #poly, #epoly, 4, #uvw))
	local cases = #()  -- #(node, the modifier under test, its kind, the holder, the level left)
	local y = 0
	for s in specs do
	(
		local x = 0
		for twin in #("Sub", "Obj") do
		(
			local o = box20 (s[1] + twin) [x, y, 0]
			if s[2] == #poly then convertToPoly o else convertToMesh o
			if s[5] == #smooth do
			(
				local grp = 524288  -- group 20
				if s[2] == #poly then polyop.setFaceSmoothGroup o.baseObject #all grp
				else for f = 1 to getNumFaces o.baseObject.mesh do setFaceSmoothGroup o.baseObject.mesh f grp
				update o
			)
			local holder = o.baseObject
			if s[3] == #emesh do (holder = Edit_Mesh(); addModifier o holder)
			if s[3] == #epoly do (holder = Edit_Poly(); addModifier o holder)
			local vs = vertsAt o ffdVerts
			local fs = if s[5] == #smooth then
				(facesWhere o [0, 0, 1] anyFace) + (facesWhere o [1, 0, 0] anyFace)
				else facesWhere o [0, 0, 1] topQuarter
			setSelection o holder s[4] vs fs
			local left = if twin == "Sub" then s[4] else 0
			subobjectLevel = left
			local m = case s[5] of
			(
				#ffd: FFD_2x2x2()
				#smooth: Smooth autosmooth:true threshold:30 preventIndirect:false
				#uvw: Uvwmap maptype:0
			)
			modPanel.addModToSelection m ui:on
			if s[5] == #uvw do (m.utile = 2; m.vtile = 3)
			if s[5] == #ffd do
			(
				movePoint o m 7 [2, 0, 5]
				movePoint o m 6 [0, -2, 3]
				movePoint o m 1 [-1, 1, 2]
			)
			append cases #(o, m, s[5], holder, left)
			x += 40
		)
		y += 40
	)
	clearSelection()  -- in the Modify panel still: the Create panel would end the sub-object levels

	local mat = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	for o in objects do o.material = mat

	-- an Editable Poly's and an Edit Poly's level read back (the two classes that answer it, in their own numbering:
	-- 4 is #face); an Editable Mesh and an Edit Mesh have no such getter: their levels are checked in the saved file
	-- (docs/FORMAT.md, "A sub-object selection below")
	for k in cases do
	(
		local want = #(#object, #vertex, #edge, #border, #face)[k[5] + 1]
		local h = k[4]
		local got = case of
		(
			(classOf h == Editable_Poly): h.GetEPolySelLevel()
			(classOf h == Edit_Poly): h.GetEPolySelLevel()
			default: want
		)
		if got != want do throw ("stack_select: " + k[1].name + " is at " + got as string)
	)

	local lines = #()
	for k in cases do
	(
		local o = k[1]
		local s = "{\"name\":\"" + o.name + "\",\"eval\":" + meshJson o
		if k[3] == #uvw do s += ",\"maps\":" + mapsJson o
		k[2].enabled = false
		s += ",\"probed\":" + meshJson o
		if k[3] == #uvw do s += ",\"probed_maps\":" + mapsJson o
		k[2].enabled = true
		append lines (s + "}")
	)
	for o in objects do snapshotAsMesh o  -- every stack evaluated before the save (the context boxes)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_select.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_select.eval.jsonl"
	for s in lines do format "%\n" s to:f
	close f
	"stack_select: " + (objects.count as string) + " objects"
)
