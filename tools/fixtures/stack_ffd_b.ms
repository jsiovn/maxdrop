-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- The FFD cases beside stack_ffd: Editable Poly boxes (20 x 20 x 20, 4 x 4 x 4 segments) or a plane under an FFD, a
-- UVW Map above each FFD. Control points are named by their lattice index (i, j, k); moves are in object space:
-- FixtureFFD2All: FFD 2x2x2, deform all vertices, its lattice turned 30 degrees about Z and moved [4, -3, 6], the
--   points (1, 0, 1) moved [0, 3, 4] and (1, 1, 1) [2, 0, 5]: part of the box lies outside the lattice.
-- FixtureFFDBoxFalloff: FFD(box) (4 x 4 x 4 points, tension and continuity 25), deform all vertices with a falloff
--   of 0.5, its lattice turned and moved as above, the points (3, 3, 3) moved [2, 1, 4] and (1, 2, 1) [0, 3, -2].
-- FixtureFFDFlat: an Editable Poly plane (20 x 20, 4 x 4 segments: a box of no extent in Z) under an FFD 2x2x2, the
--   points (1, 1, 1) moved [2, 0, 5] and (0, 0, 0) [-3, -2, 0].
-- FixtureFFDCyl: FFD(cyl) (its default 6 x 4 x 4 points: sides, radial, height; tension and continuity 25), the
--   points (2, 3, 2) moved [2, 1, 4] and (0, 1, 1) [0, 3, -2].
-- FixtureFFDNoBox: a copy of FixtureFFD2All's FFD added as the last change before the save, its context box set back
--   to not computed (+1e30 .. -1e30, as a file saved before 3ds Max first evaluated a stack keeps it; an FFD computes
--   its box when it is added) and the node not evaluated before the save.
-- The control points are moved as in the modifier panel (no point controllers): selected through the SDK's
-- SelectSubComponent and moved by Modifier.Move (the .NET wrapper). A session carries the last values set into new
-- FFD(box) and FFD(cyl) modifiers, so every parameter of theirs is set explicitly. One Standard material on every
-- node.
-- After the save it writes C:\maxdrop_fixtures\stack_ffd_b.eval.jsonl, the reference the oracle lacks: per node, in
-- object space, the evaluated mesh (snapshotAsMesh: vertices, triangles, smoothing groups) under "eval", and under
-- "probed" the same with the UVW Map above the FFD switched off (switched on again afterwards). So FixtureFFDNoBox's
-- lines are what 3ds Max gives the saved file.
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

	-- the 0-based index the SDK gives lattice point (i, j, k): FFD 2x2x2 counts z fastest, FFD(box) and FFD(cyl) x
	-- (FFD(cyl): around the axis) fastest
	fn pointIndex ffd ijk =
	(
		if classOf ffd == FFDBox or classOf ffd == FFDCyl then
		(
			local n = getDimensions ffd
			(ijk[1] + n.x * (ijk[2] + n.y * ijk[3])) as integer
		)
		else (ijk[3] + 2 * (ijk[2] + 2 * ijk[1])) as integer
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

	local cases = #()  -- #(node, the modifier above the probed one)

	local a = polyBox "FixtureFFD2All" [0, 0, 0]
	local fa = FFD_2x2x2()
	fa.deformType = 1
	addModifier a fa
	fa.Lattice_Transform.rotation = eulerangles 0 0 30
	fa.Lattice_Transform.position = [4, -3, 6]
	movePoint a fa [1, 0, 1] [0, 3, 4]
	movePoint a fa [1, 1, 1] [2, 0, 5]

	local b = polyBox "FixtureFFDBoxFalloff" [40, 0, 0]
	local fb = FFDBox()
	fb.deformType = 1
	fb.falloff = 0.5
	fb.tension = 25.0
	fb.continuity = 25.0
	fb.inPoints = true
	fb.outPoints = true
	fb.offset = 0.05
	addModifier b fb
	fb.Lattice_Transform.rotation = eulerangles 0 0 30
	fb.Lattice_Transform.position = [4, -3, 6]
	movePoint b fb [3, 3, 3] [2, 1, 4]
	movePoint b fb [1, 2, 1] [0, 3, -2]

	local c = Plane name:"FixtureFFDFlat" length:20 width:20 lengthsegs:4 widthsegs:4 mapcoords:true
	convertToPoly c
	c.pos = [80, 0, 0]
	local fc = FFD_2x2x2()
	fc.deformType = 0  -- a precaution: a session may carry FixtureFFD2All's value over
	addModifier c fc
	movePoint c fc [1, 1, 1] [2, 0, 5]
	movePoint c fc [0, 0, 0] [-3, -2, 0]

	local d = polyBox "FixtureFFDCyl" [120, 0, 0]
	local fd = FFDCyl()
	fd.deformType = 0
	fd.falloff = 0.0
	fd.tension = 25.0
	fd.continuity = 25.0
	fd.inPoints = true
	fd.outPoints = true
	fd.offset = 0.05
	addModifier d fd
	movePoint d fd [2, 3, 2] [2, 1, 4]
	movePoint d fd [0, 1, 1] [0, 3, -2]

	for o in #(a, b, c, d) do (local top = Uvwmap maptype:0; addModifier o top; append cases #(o, top))
	for o in #(a, b, c, d) do snapshotAsMesh o  -- these stacks evaluated before the save (their context boxes)

	local mat = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	for o in objects do o.material = mat

	-- last, with the viewports not redrawn until the save: an FFD computes its context box when it is added, so the
	-- box is set back to not computed (Box3.Init, the SDK's empty box), the state a file saved before its stacks were
	-- first evaluated keeps
	disableSceneRedraw()
	local e = polyBox "FixtureFFDNoBox" [160, 0, 0]
	e.material = mat
	local fe = copy fa
	addModifier e fe
	local te = Uvwmap maptype:0
	addModifier e te
	append cases #(e, te)
	local de = (g.COREInterface.GetINodeByHandle e.inode.handle).ObjectRef
	(de.GetModContext ((findItem e.modifiers fe) - 1)).Box.Init()

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_ffd_b.max" quiet:true
	enableSceneRedraw()

	local f = createFile @"C:\maxdrop_fixtures\stack_ffd_b.eval.jsonl"
	for cs in cases do
	(
		local o = cs[1]
		local whole = meshJson o
		cs[2].enabled = false
		local probed = meshJson o
		cs[2].enabled = true
		format "{\"name\":\"%\",\"eval\":%,\"probed\":%}\n" o.name whole probed to:f
	)
	close f
	"stack_ffd_b: " + (objects.count as string) + " objects"
)
