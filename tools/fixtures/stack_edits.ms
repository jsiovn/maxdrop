-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Edit Spline, Edit Mesh and Edit Poly, each edited as the modifier panel edits it:
-- FixtureESplPlain: a Rectangle (20 x 30) under an Edit Spline, untouched.
-- FixtureESplKnot: the same, its second knot moved [3, 4, 0].
-- FixtureESplAdded: the same, its spline outlined by 3 (a spline added), then the Rectangle widened to 40.
-- FixtureESplKnotWide: the second knot moved [3, 4, 0], then the Rectangle widened to 40.
-- FixtureESplExtrude: the second knot moved [3, 4, 0]; an Extrude of 10 above.
-- FixtureEMeshPlain: an Editable Mesh box (20, 2 x 2 x 2 segments) under an Edit Mesh, untouched.
-- FixtureEMeshVerts: vertices 1 and 26 moved [2, 3, 4].
-- FixtureEMeshDelete: face 5 deleted.
-- FixtureEMeshCreate: face 1 cloned to an element (a shift-drag) and moved [0, 0, -5]: three vertices and a face.
-- FixtureEMeshMatSG: faces 5 and 6 given material ID 7 and smoothing group 3 (the button toggles it on).
-- FixtureEMeshUVW: vertices 1 and 26 moved [2, 3, 4]; a UVW Map above.
-- FixtureEPolyPlain: an Editable Poly box (20, 2 x 2 x 2 segments) under an Edit Poly, untouched.
-- FixtureEPolyVerts: vertices 1 and 26 moved [2, 3, 4] (one transform operation).
-- FixtureEPolyExtrude: polygon 2 extruded by 5 (one extrude operation).
-- FixtureEPolyTurbo: vertices 1 and 26 moved [2, 3, 4]; a TurboSmooth (one iteration) above.
-- The sub-object edits go through the panel's own code: Edit Spline's knots and Edit Mesh's vertices are selected
-- through the SDK's SelectSubComponent and moved by Modifier.Move (the .NET wrapper), Edit Mesh's face clone through
-- CloneSelSubComponents (its "Clone Part of Mesh" dialog answered Clone To Element by a dialog monitor); the Outline,
-- Set ID and smoothing group controls of the panel are set through their windows, found by caption; Edit Poly
-- through its own MAXScript interface. So it needs the 3ds Max user interface (not 3dsmaxbatch), with nothing
-- to keep in the scene; it switches to the Modify panel.
-- One Standard material on every node.
-- It also writes C:\maxdrop_fixtures\stack_edits.eval.jsonl, the reference the oracle lacks (its shape is the base
-- shape without the modifiers, and it holds no vertex positions of a modified mesh): per node, in object space,
-- the evaluated mesh (snapshotAsMesh: vertices, triangles, smoothing groups, material IDs) or, for a node that
-- stays a shape, the knots of its evaluated splines (a copy collapsed to an Editable Spline: knot type, position,
-- in and out vector); under "probed" the same with the modifier above the edit modifier switched off (on again
-- before the save).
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

	fn current o m lvl =
	(
		select o
		max modify mode
		modPanel.setCurrentObject m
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
	-- the panel's control in the rollout of the label: a CustButton by caption, or the edit field of the spinner on
	-- the label's row
	fn rolloutOf label =
	(
		local hw = windows.getChildrenHWND #max
		local lab = undefined
		for h in hw where lab == undefined and h[5] == label do lab = h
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
		UIAccessor.SetWindowText e (value as string)
		windows.sendMessage e 0x0102 13 0  -- Enter
	)
	fn pressNear label caption =
	(
		local r = rolloutOf label
		local b = undefined
		for h in r[1] where b == undefined and h[2] == r[2][2] and h[4] == "CustButton" and h[5] == caption do b = h[1]
		windows.sendMessage b 0x0201 1 0x50005  -- a CustButton acts on the button messages
		windows.sendMessage b 0x0202 0 0x50005
	)

	-- Edit Spline: knot k (0-based) of spline 0 moved by v; a knot is Bezier vertex 3 k + 1 (in vector, knot, out)
	fn knotMove o m k v =
	(
		current o m 1
		local s = sdk o m
		s[2].ClearSelection 1
		s[2].SelectSubComponent (g.HitRecord.Create s[1] s[3] 0 (3 * k + 1) \
			(g.ShapeHitData.Create (g.BezierShape.Create()) 0 (3 * k + 1))) true false false
		moveSel s[2] v
		s[2].ClearSelection 1
		subobjectLevel = 0
	)
	-- Edit Spline: spline 0 outlined by d (the spinner beside the Outline button)
	fn outline o m d =
	(
		current o m 3
		local s = sdk o m
		s[2].ClearSelection 3
		s[2].SelectSubComponent (g.HitRecord.Create s[1] s[3] 0 0 (g.ShapeHitData.Create (g.BezierShape.Create()) 0 0)) \
			true false false
		local hw = windows.getChildrenHWND #max
		local i = 0
		for j = 1 to hw.count where i == 0 and hw[j][5] == "Outline" and hw[j][4] == "CustButton" do i = j
		local e = undefined
		for j = i + 1 to hw.count where e == undefined and hw[j][4] == "Edit" do e = hw[j][1]  -- its spinner's field
		if i == 0 or e == undefined do throw "stack_edits: the Outline spinner is not on the panel"
		UIAccessor.SetWindowText e (d as string)
		windows.sendMessage e 0x0102 13 0
		s[2].ClearSelection 3
		subobjectLevel = 0
	)
	fn meshVerts o m vs v =
	(
		current o m 1
		setVertSelection o m (vs as bitArray)
		moveSel (sdk o m)[2] v
		setVertSelection o m #{}
		subobjectLevel = 0
	)
	fn cloneAnswer =
	(
		local h = DialogMonitorOPS.GetWindowHandle()
		if UIAccessor.GetWindowText h == "Clone Part of Mesh" do
		(
			for c in UIAccessor.GetChildWindows h where UIAccessor.GetWindowText c == "Clone To Element" do
				UIAccessor.PressButton c
			UIAccessor.PressButtonByName h "OK"
		)
		true
	)
	fn meshClone o m f v =
	(
		current o m 3
		setFaceSelection o m #{f}
		DialogMonitorOPS.unRegisterNotification id:#maxdropClone
		DialogMonitorOPS.RegisterNotification cloneAnswer id:#maxdropClone
		DialogMonitorOPS.Enabled = true
		local mm = (sdk o m)[2]
		try
		(
			theHold.Begin()
			mm.CloneSelSubComponents 0
			moveSel mm v
			mm.AcceptCloneSelSubComponents 0
			theHold.Accept "Clone"
		)
		catch
		(
			-- the dialog monitor would otherwise answer every later dialog of this session
			if theHold.Holding() do theHold.Cancel()
			DialogMonitorOPS.Enabled = false
			DialogMonitorOPS.unRegisterNotification id:#maxdropClone
			throw()
		)
		DialogMonitorOPS.Enabled = false
		DialogMonitorOPS.unRegisterNotification id:#maxdropClone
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

	fn rect name pos = (local r = Rectangle name:name length:20 width:30 pos:pos; local m = Edit_Spline(); addModifier r m; #(r, m))
	fn meshBox name pos =
	(
		local b = Box name:name length:20 width:20 height:20 lengthsegs:2 widthsegs:2 heightsegs:2 mapcoords:true pos:pos
		convertToMesh b
		local m = Edit_Mesh()
		addModifier b m
		#(b, m)
	)
	fn polyBox name pos =
	(
		local b = Box name:name length:20 width:20 height:20 lengthsegs:2 widthsegs:2 heightsegs:2 mapcoords:true pos:pos
		convertToPoly b
		local m = Edit_Poly()
		addModifier b m
		#(b, m)
	)

	local cases = #()  -- #(node, the modifier above the edit modifier or undefined)
	local a = rect "FixtureESplPlain" [0, 0, 0]
	local b = rect "FixtureESplKnot" [50, 0, 0]
	knotMove b[1] b[2] 1 [3, 4, 0]
	local c = rect "FixtureESplAdded" [100, 0, 0]
	outline c[1] c[2] 3
	c[1].width = 40
	local d = rect "FixtureESplKnotWide" [150, 0, 0]
	knotMove d[1] d[2] 1 [3, 4, 0]
	d[1].width = 40
	local e = rect "FixtureESplExtrude" [200, 0, 0]
	knotMove e[1] e[2] 1 [3, 4, 0]
	local ex = Extrude amount:10
	addModifier e[1] ex
	join cases #(#(a[1]), #(b[1]), #(c[1]), #(d[1]), #(e[1], ex))

	local ma = meshBox "FixtureEMeshPlain" [0, 60, 0]
	local mb = meshBox "FixtureEMeshVerts" [40, 60, 0]
	meshVerts mb[1] mb[2] #(1, 26) [2, 3, 4]
	local mc = meshBox "FixtureEMeshDelete" [80, 60, 0]
	current mc[1] mc[2] 3
	setFaceSelection mc[1] mc[2] #{5}
	meshOps.delete mc[2]
	subobjectLevel = 0
	local md = meshBox "FixtureEMeshCreate" [120, 60, 0]
	meshClone md[1] md[2] 1 [0, 0, -5]
	local me = meshBox "FixtureEMeshMatSG" [160, 60, 0]
	current me[1] me[2] 3
	setFaceSelection me[1] me[2] #{5, 6}
	setSpinner "Set ID:" 7
	pressNear "Set ID:" "3"
	setFaceSelection me[1] me[2] #{}
	subobjectLevel = 0
	local mf = meshBox "FixtureEMeshUVW" [200, 60, 0]
	meshVerts mf[1] mf[2] #(1, 26) [2, 3, 4]
	local uv = Uvwmap maptype:0
	addModifier mf[1] uv
	join cases #(#(ma[1]), #(mb[1]), #(mc[1]), #(md[1]), #(me[1]), #(mf[1], uv))

	local pa = polyBox "FixtureEPolyPlain" [0, 120, 0]
	local pb = polyBox "FixtureEPolyVerts" [40, 120, 0]
	polyVerts pb[1] pb[2] #(1, 26) [2, 3, 4]
	local pc = polyBox "FixtureEPolyExtrude" [80, 120, 0]
	current pc[1] pc[2] 4
	pc[2].Select #Face #{2}
	pc[2].SetOperation #ExtrudeFace
	pc[2].extrudeFaceHeight = 5
	pc[2].Commit()
	pc[2].Select #Face #{1..(pc[2].GetNumFaces())} select:false
	subobjectLevel = 0
	local pd = polyBox "FixtureEPolyTurbo" [120, 120, 0]
	polyVerts pd[1] pd[2] #(1, 26) [2, 3, 4]
	local ts = TurboSmooth iterations:1
	addModifier pd[1] ts
	join cases #(#(pa[1]), #(pb[1]), #(pc[1]), #(pd[1], ts))
	clearSelection()
	max create mode

	local mat = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	for o in objects do o.material = mat

	local lines = #()
	for k in cases do
	(
		local o = k[1]
		local s = "{\"name\":\"" + o.name + "\",\"eval\":" + evalJson o
		if k.count > 1 do
		(
			k[2].enabled = false
			s += ",\"probed\":" + evalJson o
			k[2].enabled = true
		)
		append lines (s + "}")
	)
	for o in objects do snapshotAsMesh o  -- every stack evaluated before the save (the context boxes)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_edits.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_edits.eval.jsonl"
	for s in lines do format "%\n" s to:f
	close f
	"stack_edits: " + (objects.count as string) + " objects"
)
