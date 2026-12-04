-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- FFD 3x3x3, FFD 4x4x4 and FFD(box) on Editable Poly boxes (20 x 20 x 20, 4 x 4 x 4 segments), a UVW Map above each
-- FFD unless noted. Control points are named by their lattice index (i, j, k) along x, y, z; moves are in object
-- space:
-- FixtureFFD3Points: FFD 3x3x3, the corner point (2, 2, 2) moved [2, 1, 4], the inner point (1, 1, 1) [0, 3, -2].
-- FixtureFFD3Lattice: FFD 3x3x3, its lattice turned 30 degrees about Z and moved [4, -3, 6], the point (2, 0, 2)
--   moved [0, 3, 4]: part of the box lies outside the lattice (deform only in volume, the default).
-- FixtureFFD3Turbo: as FixtureFFD3Points, a TurboSmooth (one iteration) above it instead of the UVW Map.
-- FixtureFFD4Points: FFD 4x4x4, the corner point (3, 3, 3) moved [2, 1, 4], the inner point (1, 2, 1) [0, 3, -2].
-- FixtureFFD4Lattice: FFD 4x4x4, its lattice turned and moved as above, the point (3, 0, 3) moved [0, 3, 4].
-- FixtureFFDBoxDefault: FFD(box) at its default point count (4 x 4 x 4) and parameters (tension and continuity 25;
--   every FFD(box) parameter is set explicitly: a session carries the last values set into new FFD(box) modifiers),
--   the points (3, 3, 3) and (1, 2, 1) moved as on FixtureFFD4Points.
-- FixtureFFDBoxCounts: FFD(box) with 3 x 5 x 2 points (setDimensions, the panel's Set Number of Points), the points
--   (2, 4, 1) moved [2, 1, 4] and (1, 2, 0) [0, 3, -2].
-- FixtureFFDBoxParams: as FixtureFFDBoxDefault with tension 10, continuity 40 and the conform options off their
--   defaults (inside and outside points off, offset 0.1).
-- FixtureFFDBoxSharedA and FixtureFFDBoxSharedB: one FFD(box) added to both selected boxes (a modifier context per
--   node), its lattice turned 20 degrees about Z and moved [2, 1, -3], the points (3, 0, 3) moved [1, 0, 3] and
--   (0, 3, 0) [0, -2, 0].
-- The control points are moved as in the modifier panel (no point controllers): selected through the SDK's
-- SelectSubComponent and moved by Modifier.Move (the .NET wrapper). One Standard material on every node.
-- It also writes C:\maxdrop_fixtures\stack_ffd.eval.jsonl, the reference the oracle lacks (it holds no vertex
-- positions of a modified mesh): per node, in object space, the evaluated mesh (snapshotAsMesh: vertices, triangles,
-- smoothing groups) under "eval", and under "probed" the same with the modifier above the FFD switched off (switched
-- on again before the save).
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a fresh 3ds Max
-- session with nothing to keep (it switches to the Modify panel), then sanitize and check the saved file before it
-- goes into tests/fixtures/.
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

	fn polyBox name pos =
	(
		local b = Box name:name length:20 width:20 height:20 lengthsegs:4 widthsegs:4 heightsegs:4 mapcoords:true
		convertToPoly b
		b.pos = pos
		b
	)

	-- the 0-based index the SDK gives lattice point (i, j, k): FFD 3x3x3 and 4x4x4 count z fastest, FFD(box) x fastest
	fn pointIndex ffd ijk =
	(
		local n
		if classOf ffd == FFDBox then
		(
			n = getDimensions ffd
			(ijk[1] + n.x * (ijk[2] + n.y * ijk[3])) as integer
		)
		else
		(
			n = if classOf ffd == FFD_3x3x3 then 3 else 4
			(ijk[3] + n * (ijk[2] + n * ijk[1])) as integer
		)
	)

	-- moves FFD control point (i, j, k) by v, as the panel does
	fn movePoint b ffd ijk v =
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
		m.SelectSubComponent (g.HitRecord.Create node (d.GetModContext slot) 0 (pointIndex ffd ijk) undefined) true false false
		local partm = g.Matrix3.Create()
		partm.IdentityMatrix()
		local axis = g.Matrix3.Create()
		axis.IdentityMatrix()
		m.Move 0 partm axis (g.Point3.Create v.x v.y v.z) false
		m.ClearSelection 1
		subobjectLevel = 0
		clearSelection()
	)

	-- every parameter set: a session carries the last values set into new FFD(box) modifiers
	fn boxFFD tension continuity =
	(
		local f = FFDBox()
		f.deformType = 0
		f.falloff = 0.0
		f.tension = tension
		f.continuity = continuity
		f.inPoints = true
		f.outPoints = true
		f.offset = 0.05
		f
	)

	local cases = #()  -- #(node, the modifier above the probed one)
	fn withTop cases o top = (addModifier o top; append cases #(o, top))

	local a = polyBox "FixtureFFD3Points" [0, 0, 0]
	local fa = FFD_3x3x3()
	addModifier a fa
	movePoint a fa [2, 2, 2] [2, 1, 4]
	movePoint a fa [1, 1, 1] [0, 3, -2]
	withTop cases a (Uvwmap maptype:0)

	local b = polyBox "FixtureFFD3Lattice" [40, 0, 0]
	local fb = FFD_3x3x3()
	addModifier b fb
	fb.Lattice_Transform.rotation = eulerangles 0 0 30
	fb.Lattice_Transform.position = [4, -3, 6]
	movePoint b fb [2, 0, 2] [0, 3, 4]
	withTop cases b (Uvwmap maptype:0)

	local c = polyBox "FixtureFFD3Turbo" [80, 0, 0]
	local fc = FFD_3x3x3()
	addModifier c fc
	movePoint c fc [2, 2, 2] [2, 1, 4]
	movePoint c fc [1, 1, 1] [0, 3, -2]
	withTop cases c (TurboSmooth iterations:1)

	local d = polyBox "FixtureFFD4Points" [0, 40, 0]
	local fd = FFD_4x4x4()
	addModifier d fd
	movePoint d fd [3, 3, 3] [2, 1, 4]
	movePoint d fd [1, 2, 1] [0, 3, -2]
	withTop cases d (Uvwmap maptype:0)

	local e = polyBox "FixtureFFD4Lattice" [40, 40, 0]
	local fe = FFD_4x4x4()
	addModifier e fe
	fe.Lattice_Transform.rotation = eulerangles 0 0 30
	fe.Lattice_Transform.position = [4, -3, 6]
	movePoint e fe [3, 0, 3] [0, 3, 4]
	withTop cases e (Uvwmap maptype:0)

	local h = polyBox "FixtureFFDBoxDefault" [0, 80, 0]
	local fh = boxFFD 25.0 25.0
	addModifier h fh
	movePoint h fh [3, 3, 3] [2, 1, 4]
	movePoint h fh [1, 2, 1] [0, 3, -2]
	withTop cases h (Uvwmap maptype:0)

	local k = polyBox "FixtureFFDBoxCounts" [40, 80, 0]
	local fk = boxFFD 25.0 25.0
	addModifier k fk
	setDimensions fk [3, 5, 2]
	movePoint k fk [2, 4, 1] [2, 1, 4]
	movePoint k fk [1, 2, 0] [0, 3, -2]
	withTop cases k (Uvwmap maptype:0)

	local p = polyBox "FixtureFFDBoxParams" [80, 80, 0]
	local fp = boxFFD 10.0 40.0
	fp.inPoints = false
	fp.outPoints = false
	fp.offset = 0.1
	addModifier p fp
	movePoint p fp [3, 3, 3] [2, 1, 4]
	movePoint p fp [1, 2, 1] [0, 3, -2]
	withTop cases p (Uvwmap maptype:0)

	-- one FFD(box) added to both selected boxes, as in the modifier panel: a modifier context per node (translated)
	local sa = polyBox "FixtureFFDBoxSharedA" [120, 0, 0]
	local sb = polyBox "FixtureFFDBoxSharedB" [150, 10, 5]
	local fs = boxFFD 25.0 25.0
	max modify mode
	select #(sa, sb)
	modPanel.addModToSelection fs ui:on
	clearSelection()
	fs.Lattice_Transform.rotation = eulerangles 0 0 20
	fs.Lattice_Transform.position = [2, 1, -3]
	movePoint sa fs [3, 0, 3] [1, 0, 3]
	movePoint sa fs [0, 3, 0] [0, -2, 0]
	for o in #(sa, sb) do withTop cases o (Uvwmap maptype:0)

	local mat = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	for o in objects do o.material = mat

	local lines = #()
	for cs in cases do
	(
		local o = cs[1]
		local whole = meshJson o
		cs[2].enabled = false
		local probed = meshJson o
		cs[2].enabled = true
		append lines ("{\"name\":\"" + o.name + "\",\"eval\":" + whole + ",\"probed\":" + probed + "}")
	)
	for o in objects do snapshotAsMesh o  -- every stack evaluated before the save (the context boxes)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_ffd.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_ffd.eval.jsonl"
	for s in lines do format "%\n" s to:f
	close f
	"stack_ffd: " + (objects.count as string) + " objects"
)
