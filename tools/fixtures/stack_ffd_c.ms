-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- The FFD(box) and FFD(cyl) cases beside stack_ffd and stack_ffd_b: Editable Poly boxes under an FFD, a UVW Map above
-- each FFD. Control points are named by their lattice index (i, j, k) (FFD(cyl): around, across, along its axis);
-- moves are in object space:
-- FixtureFFDBoxCorners: a box of 20 (6 x 6 x 6 segments) under FFD(box) (4 x 4 x 4 points, tension 15, continuity
--   35), its lattice scaled 1.3, turned 20 degrees about Z and moved [1, -1, 0.5], so that vertices lie inside the
--   cells at the lattice's corners and edges; the corner points (3, 3, 3) moved [2, 1, 4], (0, 0, 0) [-1, 2, -3],
--   (3, 0, 3) [1, -2, 2] and the edge point (0, 3, 1) [2, 0, -1].
-- FixtureFFDBoxAll: a box of 30 x 20 x 10 (4 x 4 x 4 segments) under FFD(box) (3 x 4 x 5 points), deform all
--   vertices without a falloff (0), its lattice turned 30 degrees about Z and moved [4, -3, 2]: part of the box lies
--   outside it; the points (2, 3, 4) moved [2, 1, 3] and (1, 1, 2) [0, 3, -2].
-- FixtureFFDCylAll: a box of 20 (4 x 4 x 4 segments) under FFD(cyl) (8 x 3 x 5 points, tension 10, continuity 40),
--   deform all vertices with a falloff of 0.5, its lattice turned 30 degrees about Z and moved [4, -3, 6]; the points
--   (2, 2, 4) moved [2, 1, 4], (5, 1, 2) [0, 3, -2] and (0, 0, 0) [1, 1, 0].
-- FixtureFFDCylWide: a box of 30 x 20 x 10 (4 x 4 x 4 segments) under FFD(cyl) (its default 6 x 4 x 4 points),
--   deform only in volume, its lattice turned 45 degrees about Z: the box's corners lie outside the cylinder; the
--   points (1, 3, 3) moved [2, 1, 3] and (4, 2, 1) [0, -3, 2].
-- The control points are moved as in the modifier panel (no point controllers): selected through the SDK's
-- SelectSubComponent and moved by Modifier.Move (the .NET wrapper). A session carries the last values set into new
-- FFD(box) and FFD(cyl) modifiers, so every parameter of theirs is set explicitly. One Standard material on every
-- node.
-- It also writes C:\maxdrop_fixtures\stack_ffd_c.eval.jsonl, the reference the oracle lacks (it holds no vertex
-- positions of a modified mesh): per node, in object space, the evaluated mesh (snapshotAsMesh: vertices, triangles,
-- smoothing groups) under "eval", and under "probed" the same with the UVW Map above the FFD switched off (switched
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

	fn polyBox name pos l w h segs =
	(
		local b = Box name:name length:l width:w height:h lengthsegs:segs widthsegs:segs heightsegs:segs mapcoords:true
		convertToPoly b
		b.pos = pos
		b
	)

	-- the 0-based index the SDK gives lattice point (i, j, k): FFD(box) and FFD(cyl) count x (around) fastest
	fn pointIndex ffd ijk =
	(
		local n = getDimensions ffd
		(ijk[1] + n.x * (ijk[2] + n.y * ijk[3])) as integer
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

	-- every parameter set: a session carries the last values set into new FFD(box) and FFD(cyl) modifiers
	fn setAll f deformType falloff tension continuity =
	(
		f.deformType = deformType
		f.falloff = falloff
		f.tension = tension
		f.continuity = continuity
		f.inPoints = true
		f.outPoints = true
		f.offset = 0.05
		f
	)

	local cases = #()  -- #(node, the modifier above the probed one)

	local a = polyBox "FixtureFFDBoxCorners" [0, 0, 0] 20 20 20 6
	local fa = setAll (FFDBox()) 0 0.0 15.0 35.0
	addModifier a fa
	setDimensions fa [4, 4, 4]
	fa.Lattice_Transform.scale = [1.3, 1.3, 1.3]
	fa.Lattice_Transform.rotation = eulerangles 0 0 20
	fa.Lattice_Transform.position = [1, -1, 0.5]
	movePoint a fa [3, 3, 3] [2, 1, 4]
	movePoint a fa [0, 0, 0] [-1, 2, -3]
	movePoint a fa [3, 0, 3] [1, -2, 2]
	movePoint a fa [0, 3, 1] [2, 0, -1]

	local b = polyBox "FixtureFFDBoxAll" [50, 0, 0] 20 30 10 4
	local fb = setAll (FFDBox()) 1 0.0 25.0 25.0
	addModifier b fb
	setDimensions fb [3, 4, 5]
	fb.Lattice_Transform.rotation = eulerangles 0 0 30
	fb.Lattice_Transform.position = [4, -3, 2]
	movePoint b fb [2, 3, 4] [2, 1, 3]
	movePoint b fb [1, 1, 2] [0, 3, -2]

	local c = polyBox "FixtureFFDCylAll" [100, 0, 0] 20 20 20 4
	local fc = setAll (FFDCyl()) 1 0.5 10.0 40.0
	addModifier c fc
	setDimensions fc [8, 3, 5]
	fc.Lattice_Transform.rotation = eulerangles 0 0 30
	fc.Lattice_Transform.position = [4, -3, 6]
	movePoint c fc [2, 2, 4] [2, 1, 4]
	movePoint c fc [5, 1, 2] [0, 3, -2]
	movePoint c fc [0, 0, 0] [1, 1, 0]

	local d = polyBox "FixtureFFDCylWide" [150, 0, 0] 20 30 10 4
	local fd = setAll (FFDCyl()) 0 0.0 25.0 25.0
	addModifier d fd
	setDimensions fd [6, 4, 4]
	fd.Lattice_Transform.rotation = eulerangles 0 0 45
	movePoint d fd [1, 3, 3] [2, 1, 3]
	movePoint d fd [4, 2, 1] [0, -3, 2]

	for o in #(a, b, c, d) do (local top = Uvwmap maptype:0; addModifier o top; append cases #(o, top))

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
	saveMaxFile @"C:\maxdrop_fixtures\stack_ffd_c.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_ffd_c.eval.jsonl"
	for s in lines do format "%\n" s to:f
	close f
	"stack_ffd_c: " + (objects.count as string) + " objects"
)
