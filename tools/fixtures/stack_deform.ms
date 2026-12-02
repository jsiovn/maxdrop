-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Smooth and FFD 2x2x2 on Editable Poly boxes (20 x 20 x 20, 4 x 4 x 4 segments), each case twice: once with a
-- UVW Map above it (FixtureXxxUVW), once with a TurboSmooth above it (FixtureXxxTurbo, one iteration):
-- FixtureSmoothAuto: Smooth, auto smooth at 30 degrees.
-- FixtureSmoothBits: Smooth, auto smooth off, explicit groups 1 and 3 (bits 5).
-- FixtureSmoothIndirect: Smooth, auto smooth at 30 degrees, prevent indirect smoothing.
-- FixtureFFDPoints: FFD 2x2x2, two control points moved.
-- FixtureFFDLattice: FFD 2x2x2, its lattice turned 30 degrees about Z and moved [4, -3, 6], one control point moved:
-- part of the box lies outside the lattice (deform only in volume, the default).
-- FixtureFFDSharedA and FixtureFFDSharedB: one FFD 2x2x2 added to both selected boxes (a modifier context per node),
-- its lattice turned 20 degrees about Z and moved [2, 1, -3], two control points moved; a UVW Map above each.
-- The Smooth boxes have a raised top: on the top's vertices z += 0.62 max(x, 0) + 0.55 max(y, 0) (object space).
-- Every quad stays planar; around the top's centre the four facets meet at 31.8 degrees (x = 0, y < 0), 28.5
-- (x = 0, y > 0), 28.8 and 25.0 (y = 0): an edge over the threshold inside a ring of edges under it, so prevent
-- indirect smoothing changes the result. The TurboSmooth above a Smooth separates by smoothing groups, so the
-- Smooth's groups change its vertices.
-- The control points are moved as in the modifier panel (no point controllers, as hand-edited scenes keep them):
-- the points are selected through the SDK's SelectSubComponent and moved by Modifier.Move (the .NET wrapper).
-- One Standard material on every node.
-- It also writes C:\maxdrop_fixtures\stack_deform.eval.jsonl, the reference the oracle lacks (it holds no vertex
-- positions of a modified mesh): per node, in object space, the evaluated mesh (snapshotAsMesh) as vertices,
-- triangles and their smoothing groups, and under "probed" the same with the modifier above the Smooth or FFD
-- switched off (switched on again before the save).
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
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
		format "]}" to:ss
		ss as string
	)

	fn polyBox name pos raised =
	(
		local b = Box name:name length:20 width:20 height:20 lengthsegs:4 widthsegs:4 heightsegs:4 mapcoords:true
		convertToPoly b
		if raised do
			for i = 1 to polyop.getNumVerts b do
			(
				local p = polyop.getVert b i node:b
				if p.z > 19.99 do
				(
					p.z += 0.62 * (amax 0.0 p.x) + 0.55 * (amax 0.0 p.y)
					polyop.setVert b i p node:b
				)
			)
		b.pos = pos
		b
	)

	-- moves FFD control point k (0-based: index = 4 x + 2 y + z of the lattice corner) by v, as the panel does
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
		clearSelection()
	)

	local cases = #()  -- #(node, the modifier above the probed one)
	local tops = #(#("UVW", 0), #("Turbo", 60))
	for t in tops do
	(
		local y = t[2]
		local a = polyBox ("FixtureSmoothAuto" + t[1]) [0, y, 0] true
		addModifier a (Smooth autosmooth:true threshold:30 preventIndirect:false)
		local b = polyBox ("FixtureSmoothBits" + t[1]) [40, y, 0] true
		addModifier b (Smooth autosmooth:false smoothingBits:5)
		local c = polyBox ("FixtureSmoothIndirect" + t[1]) [80, y, 0] true
		addModifier c (Smooth autosmooth:true threshold:30 preventIndirect:true)

		local d = polyBox ("FixtureFFDPoints" + t[1]) [120, y, 0] false
		local fd = FFD_2x2x2()
		addModifier d fd
		movePoint d fd 7 [2, 0, 5]
		movePoint d fd 0 [-3, -2, 0]

		local e = polyBox ("FixtureFFDLattice" + t[1]) [160, y, 0] false
		local fe = FFD_2x2x2()
		addModifier e fe
		fe.Lattice_Transform.rotation = eulerangles 0 0 30  -- the rotation before the position
		fe.Lattice_Transform.position = [4, -3, 6]
		movePoint e fe 5 [0, 3, 4]

		for o in #(a, b, c, d, e) do
		(
			local top = if t[1] == "UVW" then (Uvwmap maptype:0) else \
				(if o == d or o == e then (TurboSmooth iterations:1) else (TurboSmooth iterations:1 sepBySmGroups:true))
			addModifier o top
			append cases #(o, top)
		)
	)

	-- one FFD added to both selected boxes, as in the modifier panel: a modifier context per node (translated)
	local sa = polyBox "FixtureFFDSharedA" [200, 0, 0] false
	local sb = polyBox "FixtureFFDSharedB" [230, 10, 5] false
	local fs = FFD_2x2x2()
	max modify mode
	select #(sa, sb)
	modPanel.addModToSelection fs ui:on
	clearSelection()
	fs.Lattice_Transform.rotation = eulerangles 0 0 20
	fs.Lattice_Transform.position = [2, 1, -3]
	movePoint sa fs 3 [1, 0, 3]
	movePoint sa fs 6 [0, -2, 0]
	for o in #(sa, sb) do
	(
		local top = Uvwmap maptype:0
		addModifier o top
		append cases #(o, top)
	)

	local mat = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	for o in objects do o.material = mat

	local lines = #()
	for c in cases do
	(
		local o = c[1]
		local whole = meshJson o
		c[2].enabled = false
		local probed = meshJson o
		c[2].enabled = true
		append lines ("{\"name\":\"" + o.name + "\",\"mesh\":" + whole + ",\"probed\":" + probed + "}")
	)
	for o in objects do snapshotAsMesh o  -- every stack evaluated before the save (the context boxes)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_deform.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_deform.eval.jsonl"
	for s in lines do format "%\n" s to:f
	close f
	"stack_deform: " + (objects.count as string) + " objects"
)
