-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- TurboSmooth and MeshSmooth above an Editable Mesh: 3ds Max smooths the polygons it makes of the triangles, joined
-- across the edges hidden on both sides. The grids are 3 x 3 quads (spacing 10, vertex 1 at [-15, -15], uneven heights),
-- each quad two triangles split from its first to its third corner; "quads" below: those splits hidden. Map channel 1 is
-- one map vertex per grid point. One iteration where nothing else is said.
-- FixtureSmVisible: every edge visible (the control: the triangles are the polygons).
-- FixtureSmQuads, FixtureSmQuadsTwo: quads, one and two iterations. FixtureSmNurms, FixtureSmNurmsTwo: the same
--   under a MeshSmooth (NURMS).
-- FixtureSmMixed: three of the nine splits visible (quads and triangles).
-- FixtureSmNgon: three quads around vertex 6 joined into an L of eight corners.
-- FixtureSmInner: the four quads around vertex 6 joined: the vertex lies inside a polygon.
-- FixtureSmIDs: quads, every triangle a material ID of its own.
-- FixtureSmGroups: quads, the triangles' smoothing groups 1 and 2 by turns, the last row's 4 and 8; separate by
--   smoothing groups.
-- FixtureSmSeam: quads, the middle quad's second triangle with map vertices of its own (a seam on the hidden edge), the
--   last quad's with one of its own (a seam at one end).
-- FixtureSmOneSided: the middle quad's split hidden on one triangle only.
-- FixtureSmThree: three triangles on one edge, hidden on all of them.
-- FixtureSmTriangle: one triangle with every edge hidden, on its neighbours too.
-- FixtureSmTriangleOnly: one triangle with every edge hidden, its neighbours' sides visible.
-- FixtureSmRing: the eight quads around the middle one joined: a polygon around a hole.
-- FixtureSmBox: a box of 2 x 2 x 2 segments as Editable Mesh, two iterations. FixtureSmCylinder: a cylinder of 8 sides
--   as Editable Mesh (each cap one polygon).
-- FixtureSmNone: quads and an inner vertex under 0 iterations, 1 render iteration.
-- FixtureSmSmooth: a Smooth (auto smooth, 10 degrees) below, separate by smoothing groups.
-- FixtureSmEditMesh: an Edit Mesh below: vertex 6 moved [1, 2, 3], the first quad's first triangle deleted.
-- FixtureSmEditMeshPoly: an Editable Poly grid of quads, an Edit Mesh (vertex 6 moved [1, 2, 3]) below the TurboSmooth.
-- FixtureSmEditPoly: an Edit Poly below: vertex 6 moved [1, 2, 3].
-- FixtureSmShell: a Shell (outer amount 2) below. FixtureSmShellOnly: the Shell alone, above an inner vertex.
-- FixtureSmSymmetry: a Symmetry along X below, its plane on the visible edges at x = 5. FixtureSmSymmetryCut: its plane
--   at x = 0, through three hidden edges. FixtureSmSymmetryOnly: the Symmetry at x = 0 alone.
-- FixtureSmTwice: a TurboSmooth below another.
-- The Edit Mesh and Edit Poly edits go through the panel's own code, as in stack_bases.ms: so it needs the 3ds Max user
-- interface (not 3dsmaxbatch); it switches to the Modify panel.
-- One Standard material on every node.
-- It also writes C:\maxdrop_fixtures\stack_smoothed.eval.jsonl, the reference the oracle lacks: per node, in object
-- space, the evaluated mesh (snapshotAsMesh: vertices, triangles, smoothing groups, material IDs, each face's edge
-- visibility as a mask (1, 2, 4: edges 1, 2, 3)) under "eval"; the same with the top modifier switched off (on again
-- before the save) under "probed": the mesh it receives; under "poly" the polygons 3ds Max makes of that mesh (Convert to
-- Editable Poly of its snapshot: vertices, polygons, groups, IDs, map channel 1's vertices and faces).
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep (a fresh one), then sanitize and check the saved file before it goes into
-- tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)
	local g = (dotNetClass "Autodesk.Max.GlobalInterface").Instance

	fn num x = (local s = formattedPrint (x as float) format:".7g"; if s == "-0" then "0" else s)
	fn p3 p = "[" + num p.x + "," + num p.y + "," + num p.z + "]"
	fn listed a =
	(
		local ss = stringStream ""
		format "[" to:ss
		for i = 1 to a.count do (if i > 1 do format "," to:ss; format "%" a[i] to:ss)
		format "]" to:ss
		ss as string
	)
	-- one-based indices (a Point3 or an array) as a zero-based list
	fn lessOne v =
	(
		local a = #()
		if classOf v == Point3 then a = #(v.x as integer - 1, v.y as integer - 1, v.z as integer - 1)
		else for x in v do append a ((x as integer) - 1)
		listed a
	)
	fn meshJson m back =
	(
		local vs = #(), fs = #(), sg = #(), ids = #(), vis = #()
		for i = 1 to m.numverts do append vs (p3 ((getVert m i) * back))
		for f = 1 to m.numfaces do
		(
			append fs (lessOne (getFace m f))
			append sg (getFaceSmoothGroup m f)
			append ids (getFaceMatID m f)
			local e = 0
			for k = 1 to 3 where getEdgeVis m f k do e += #(1, 2, 4)[k]
			append vis e
		)
		"{\"verts\":" + listed vs + ",\"faces\":" + listed fs + ",\"sg\":" + listed sg + ",\"mat\":" + listed ids + \
			",\"edges\":" + listed vis + "}"
	)
	fn polyJson p back =
	(
		local vs = #(), fs = #(), sg = #(), ids = #(), tv = #(), tf = #()
		for i = 1 to polyop.getNumVerts p do append vs (p3 ((polyop.getVert p i) * back))
		for f = 1 to polyop.getNumFaces p do
		(
			append fs (lessOne (polyop.getFaceVerts p f))
			append sg (polyop.getFaceSmoothGroup p f)
			append ids (polyop.getFaceMatID p f)
		)
		local s = "{\"verts\":" + listed vs + ",\"faces\":" + listed fs + ",\"sg\":" + listed sg + ",\"mat\":" + listed ids
		if polyop.getMapSupport p 1 do
		(
			for i = 1 to polyop.getNumMapVerts p 1 do append tv (p3 (polyop.getMapVert p 1 i))
			for f = 1 to polyop.getNumFaces p do append tf (lessOne (polyop.getMapFace p 1 f))
			s += ",\"tverts\":" + listed tv + ",\"tfaces\":" + listed tf
		)
		s + "}"
	)

	fn current o m lvl =
	(
		select o
		max modify mode
		modPanel.setCurrentObject m
		subobjectLevel = lvl
	)
	-- the modifier as the SDK sees it (o.modifiers and the derived object: the top first)
	fn sdkModifier o m =
	(
		local node = g.COREInterface.GetINodeByHandle o.inode.handle
		node.ObjectRef.GetModifier ((findItem o.modifiers m) - 1)
	)
	fn meshMove o m vs v =
	(
		current o m 1
		setVertSelection o m (vs as bitArray)
		local partm = g.Matrix3.Create()
		partm.IdentityMatrix()
		local axis = g.Matrix3.Create()
		axis.IdentityMatrix()
		(sdkModifier o m).Move 0 partm axis (g.Point3.Create v.x v.y v.z) false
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
	fn polyMove o m vs v =
	(
		current o m 1
		m.Select #Vertex (vs as bitArray)
		m.MoveSelection v
		m.Commit()
		m.Select #Vertex #{1..(m.GetNumVertices())} select:false
		subobjectLevel = 0
	)

	local heights = #(0, 2, 4, 1, 3, 5, 1.5, 0.5, 4, 1, 2.5, 3.5, 2, 0, 3, 1)
	local n = 3
	local points = for k = 0 to 15 collect [10.0 * (mod k 4) - 15, 10.0 * (k / 4) - 15, heights[k + 1]]
	local tris = #()
	for j = 0 to n - 1 do for i = 0 to n - 1 do
	(
		local a = j * (n + 1) + i + 1
		append tris [a, a + 1, a + n + 2]
		append tris [a, a + n + 2, a + n + 1]
	)
	-- the edge a-b hidden on every triangle that has it, or on the only-th of them
	fn hideEdge o a b only:0 =
	(
		local seen = 0
		for f = 1 to o.numfaces do
		(
			local v = getFace o f
			local t = #(v.x as integer, v.y as integer, v.z as integer)
			for k = 1 to 3 do
			(
				local p = t[k], q = t[if k == 3 then 1 else k + 1]
				if (p == a and q == b) or (p == b and q == a) do
				(
					seen += 1
					if only == 0 or only == seen do setEdgeVis o f k false
				)
			)
		)
		update o
	)
	-- a mesh with every edge visible, group 1, ID 1; map channel 1: uv the map vertices, uf the map faces
	fn plain name vs fs uv uf =
	(
		local o = mesh name:name vertices:vs faces:fs
		for f = 1 to fs.count do
		(
			for k = 1 to 3 do setEdgeVis o f k true
			setFaceSmoothGroup o f 1
			setFaceMatID o f 1
		)
		meshop.setMapSupport o 1 true
		meshop.setNumMapVerts o 1 uv.count
		for i = 1 to uv.count do meshop.setMapVert o 1 i uv[i]
		meshop.setNumMapFaces o 1 fs.count
		for f = 1 to fs.count do meshop.setMapFace o 1 f uf[f]
		update o
		o
	)
	local uvs = for k = 0 to 15 collect [(mod k 4) / 3.0 + heights[k + 1] / 50, (k / 4) / 3.0 - heights[k + 1] / 40, 0]
	fn splits o skip:#() =
		(local q = 0; for j = 0 to 2 do for i = 1 to 3 do (q += 1; if findItem skip q == 0 do hideEdge o (j * 4 + i) (j * 4 + i + 5)))
	fn tiled name hidden:true skip:#() uv:uvs uf:tris =
		(local o = plain name points tris uv uf; if hidden do splits o skip:skip; o)

	fn turbo n:1 = TurboSmooth iterations:n
	local o, m

	o = tiled "FixtureSmVisible" hidden:false; addModifier o (turbo())
	o = tiled "FixtureSmQuads"; addModifier o (turbo())
	o = tiled "FixtureSmQuadsTwo"; addModifier o (turbo n:2)
	o = tiled "FixtureSmNurms"; addModifier o (MeshSmooth subdivMethod:2 iterations:1)
	o = tiled "FixtureSmNurmsTwo"; addModifier o (MeshSmooth subdivMethod:2 iterations:2)
	o = tiled "FixtureSmMixed" skip:#(2, 5, 9); addModifier o (turbo())
	o = tiled "FixtureSmNgon"; hideEdge o 2 6; hideEdge o 5 6; addModifier o (turbo())
	fn inner o = for e in #(#(2, 6), #(5, 6), #(6, 7), #(6, 10)) do hideEdge o e[1] e[2]
	o = tiled "FixtureSmInner"; inner o; addModifier o (turbo())
	o = tiled "FixtureSmIDs"; for f = 1 to 18 do setFaceMatID o f f; update o; addModifier o (turbo())
	o = tiled "FixtureSmGroups"
	for f = 1 to 18 do setFaceSmoothGroup o f (if f > 12 then (if mod f 2 == 1 then 4 else 8) else (if mod f 2 == 1 then 1 else 2))
	update o
	addModifier o (TurboSmooth iterations:1 sepBySmGroups:true)
	local uv2 = deepCopy uvs, uf2 = deepCopy tris
	join uv2 #([0.2, 0.9, 0], [0.8, 0.8, 0], [0.5, 0.1, 0], [0.9, 0.2, 0])
	uf2[10] = [17, 18, 19]  -- the middle quad's second triangle
	uf2[18] = [11, 20, 15]  -- the last quad's
	o = tiled "FixtureSmSeam" uv:uv2 uf:uf2; addModifier o (turbo())
	o = tiled "FixtureSmOneSided" hidden:false; hideEdge o 6 11 only:1; addModifier o (turbo())
	local fin = #([0, -10, 0], [0, 10, 0], [10, 0, 1], [-10, 0, 1], [0, 2, 10])
	o = plain "FixtureSmThree" fin #([1, 2, 4], [2, 1, 3], [1, 2, 5]) (for p in fin collect [p.x / 20, p.y / 20, 0]) \
		#([1, 2, 4], [2, 1, 3], [1, 2, 5])
	hideEdge o 1 2
	addModifier o (turbo())
	o = tiled "FixtureSmTriangle" hidden:false
	for e in #(#(6, 7), #(7, 11), #(6, 11)) do hideEdge o e[1] e[2]
	addModifier o (turbo())
	o = tiled "FixtureSmTriangleOnly" hidden:false; for k = 1 to 3 do setEdgeVis o 9 k false; update o; addModifier o (turbo())
	o = tiled "FixtureSmRing"
	for e in #(#(2, 6), #(3, 7), #(5, 6), #(7, 8), #(9, 10), #(11, 12), #(10, 14), #(11, 15)) do hideEdge o e[1] e[2]
	addModifier o (turbo())
	o = Box name:"FixtureSmBox" length:20 width:20 height:20 lengthsegs:2 widthsegs:2 heightsegs:2 mapcoords:true
	convertToMesh o
	addModifier o (turbo n:2)
	o = Cylinder name:"FixtureSmCylinder" radius:10 height:20 sides:8 heightsegs:2 capsegs:1 mapcoords:true
	convertToMesh o
	addModifier o (turbo())
	o = tiled "FixtureSmNone"; inner o; addModifier o (TurboSmooth iterations:0 useRenderIterations:true renderIterations:1)

	o = tiled "FixtureSmSmooth"
	addModifier o (Smooth autosmooth:true threshold:10)
	addModifier o (TurboSmooth iterations:1 sepBySmGroups:true)
	o = tiled "FixtureSmEditMesh"
	m = Edit_Mesh(); addModifier o m; meshMove o m #(6) [1, 2, 3]; meshDelete o m 1
	addModifier o (turbo())
	o = tiled "FixtureSmEditMeshPoly"; convertToPoly o
	m = Edit_Mesh(); addModifier o m; meshMove o m #(6) [1, 2, 3]
	addModifier o (turbo())
	o = tiled "FixtureSmEditPoly"
	m = Edit_Poly(); addModifier o m; polyMove o m #(6) [1, 2, 3]
	addModifier o (turbo())
	o = tiled "FixtureSmShell"; addModifier o (Shell innerAmount:0 outerAmount:2); addModifier o (turbo())
	o = tiled "FixtureSmShellOnly"; inner o; addModifier o (Shell innerAmount:0 outerAmount:2)
	for c in #(#("FixtureSmSymmetry", 5, true), #("FixtureSmSymmetryCut", 0, true), #("FixtureSmSymmetryOnly", 0, false)) do
	(
		o = tiled c[1]
		m = Symmetry axis:0 flip:true slice:1 weld:1 threshold:0.1
		addModifier o m
		m.mirror.position = [c[2], 0, 0]
		if c[3] do addModifier o (turbo())
	)
	o = tiled "FixtureSmTwice"; addModifier o (turbo()); addModifier o (turbo())
	clearSelection()
	max create mode

	local mat = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	local lines = #(), k = 0
	local nodes = for x in objects collect x
	for x in nodes do
	(
		x.material = mat
		x.pos = [60 * (mod k 6), 60 * (k / 6), 0]
		k += 1
	)
	for x in nodes do
	(
		local back = inverse x.objectTransform
		local e = snapshotAsMesh x
		local top = x.modifiers[1]
		top.enabled = false
		local below = snapshotAsMesh x
		local s = "{\"name\":\"" + x.name + "\",\"eval\":" + meshJson e back + ",\"probed\":" + meshJson below back
		local copied = Editable_mesh()
		copied.mesh = below
		convertToPoly copied
		s += ",\"poly\":" + polyJson copied back + "}"
		delete copied
		top.enabled = true
		append lines s
	)
	for x in objects do snapshotAsMesh x  -- every stack evaluated before the save (the context boxes)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_smoothed.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_smoothed.eval.jsonl"
	for s in lines do format "%\n" s to:f
	close f
	"stack_smoothed: " + (objects.count as string) + " objects"
)
