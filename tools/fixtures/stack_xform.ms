-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- XForm on Editable Poly boxes (20 x 20 x 20, 2 x 2 x 2 segments, mapping coordinates on), nothing above it unless
-- noted. The gizmo and its center are edited as in the modifier panel (sub-object level Gizmo or Center, the SDK's
-- Modifier.Move, Rotate and Scale of the .NET wrapper, in the modifier's own space; a turn and a scale about the
-- gizmo's origin, the panel's pivot), but on FixtureXFormDirect:
-- FixtureXFormMove: the gizmo moved [3, -2, 5].
-- FixtureXFormTurn: the gizmo turned by eulerangles 20 0 30.
-- FixtureXFormScale: the gizmo scaled [1.5, 0.75, 1.25].
-- FixtureXFormCenterOnly: the center moved [4, 3, -5] (the panel moves the gizmo with it: no vertex moves).
-- FixtureXFormCenter: the center moved [4, 3, -5], then the gizmo turned by eulerangles 0 0 30 and scaled
--   [1.5, 0.75, 1.25] about it.
-- FixtureXFormAll: the center moved [4, 3, -5], the gizmo moved [3, -2, 5], turned by eulerangles 20 0 30 and
--   scaled [1.5, 0.75, 1.25].
-- FixtureXFormDirect: the controllers set from MAXScript: center [4, 3, -5], gizmo rotation eulerangles 0 0 30 and
--   position [1, 2, 3] (the center not offset by the gizmo: the box moves with it).
-- FixtureXFormSharedA and FixtureXFormSharedB: one XForm added to both selected boxes (a modifier context per node);
--   B is 16 x 24 x 12, turned 30 degrees about Z and moved before the modifier is added, so the two contexts differ
--   in translation and rotation; the center moved [2, 1, 0], the gizmo moved [2, 1, -3], turned by eulerangles
--   15 25 0 and scaled [1.2, 0.9, 1.1].
-- FixtureXFormUVW: as FixtureXFormAll, a UVW Map above.
-- FixtureXFormTurbo: as FixtureXFormAll, a TurboSmooth (one iteration) above.
-- FixtureXFormReset: a box turned by eulerangles 10 20 30 and scaled [1.5, 1, 0.5], then Reset XForm (the node's
--   rotation and scale moved into an XForm's gizmo).
-- One Standard material on every node.
-- It also writes C:\maxdrop_fixtures\stack_xform.eval.jsonl, the reference the oracle lacks (it holds no vertex
-- positions of a modified mesh): per node, in object space, the evaluated mesh (snapshotAsMesh: vertices, triangles,
-- smoothing groups, material IDs) under "eval", and under "probed" the same with the modifier above the XForm
-- switched off (switched on again before the save; the same mesh as "eval" where nothing sits above).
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
		format "],\"mat\":[" to:ss
		for f = 1 to m.numfaces do (if f > 1 do format "," to:ss; format "%" (getFaceMatID m f) to:ss)
		format "]}" to:ss
		ss as string
	)

	fn polyBox name pos l:20 w:20 h:20 =
	(
		local b = Box name:name length:l width:w height:h lengthsegs:2 widthsegs:2 heightsegs:2 mapcoords:true
		convertToPoly b
		b.pos = pos
		b
	)
	fn withXForm o = (local x = XForm(); addModifier o x; x)

	fn ident = (local m = g.Matrix3.Create(); m.IdentityMatrix(); m)
	-- the panel's pivot for a turn or a scale of the gizmo: its origin
	fn gizmoPivot x = (local p = x.gizmo.position; local m = ident(); m.Translate (g.Point3.Create p.x p.y p.z); m)
	-- the XForm as the SDK sees it, current in the panel for node o at sub-object level lvl (1 Gizmo, 2 Center)
	fn sdkMod o x lvl =
	(
		select o
		max modify mode
		modPanel.setCurrentObject x node:o
		subobjectLevel = lvl
		local d = (g.COREInterface.GetINodeByHandle o.inode.handle).ObjectRef
		d.GetModifier ((findItem o.modifiers x) - 1)  -- o.modifiers and the derived object: the top first
	)
	fn done = (subobjectLevel = 0; clearSelection())
	fn moveCenter o x v = (local m = sdkMod o x 2; m.Move 0 (ident()) (ident()) (g.Point3.Create v.x v.y v.z) false; done())
	fn moveGizmo o x v = (local m = sdkMod o x 1; m.Move 0 (ident()) (ident()) (g.Point3.Create v.x v.y v.z) false; done())
	fn turnGizmo o x e =
	(
		local q = e as quat
		local m = sdkMod o x 1
		m.Rotate 0 (ident()) (gizmoPivot x) (g.Quat.Create q.x q.y q.z q.w) false
		done()
	)
	fn scaleGizmo o x v = (local m = sdkMod o x 1; m.Scale 0 (ident()) (gizmoPivot x) (g.Point3.Create v.x v.y v.z) false; done())
	fn allEdits o x =
	(
		moveCenter o x [4, 3, -5]
		moveGizmo o x [3, -2, 5]
		turnGizmo o x (eulerangles 20 0 30)
		scaleGizmo o x [1.5, 0.75, 1.25]
	)

	local cases = #()  -- #(node, the modifier above the XForm or undefined)

	local a = polyBox "FixtureXFormMove" [0, 0, 0]
	moveGizmo a (withXForm a) [3, -2, 5]
	append cases #(a, undefined)

	local b = polyBox "FixtureXFormTurn" [40, 0, 0]
	turnGizmo b (withXForm b) (eulerangles 20 0 30)
	append cases #(b, undefined)

	local c = polyBox "FixtureXFormScale" [80, 0, 0]
	scaleGizmo c (withXForm c) [1.5, 0.75, 1.25]
	append cases #(c, undefined)

	local d = polyBox "FixtureXFormCenterOnly" [0, 40, 0]
	moveCenter d (withXForm d) [4, 3, -5]
	append cases #(d, undefined)

	local e = polyBox "FixtureXFormCenter" [40, 40, 0]
	local xe = withXForm e
	moveCenter e xe [4, 3, -5]
	turnGizmo e xe (eulerangles 0 0 30)
	scaleGizmo e xe [1.5, 0.75, 1.25]
	append cases #(e, undefined)

	local h = polyBox "FixtureXFormAll" [80, 40, 0]
	allEdits h (withXForm h)
	append cases #(h, undefined)

	local k = polyBox "FixtureXFormDirect" [0, 80, 0]
	local xk = withXForm k
	xk.center = [4, 3, -5]
	xk.gizmo.rotation = eulerangles 0 0 30
	xk.gizmo.position = [1, 2, 3]
	append cases #(k, undefined)

	-- one XForm added to both selected boxes, as in the modifier panel: a modifier context per node
	local sa = polyBox "FixtureXFormSharedA" [120, 0, 0]
	local sb = polyBox "FixtureXFormSharedB" [0, 0, 0] l:24 w:16 h:12
	sb.rotation = eulerangles 0 0 30  -- the rotation before the position (after it, it turns the position too)
	sb.pos = [150, 10, 5]
	local xs = XForm()
	max modify mode
	select #(sa, sb)
	modPanel.addModToSelection xs ui:on
	clearSelection()
	moveCenter sa xs [2, 1, 0]
	moveGizmo sa xs [2, 1, -3]
	turnGizmo sa xs (eulerangles 15 25 0)
	scaleGizmo sa xs [1.2, 0.9, 1.1]
	for o in #(sa, sb) do append cases #(o, undefined)

	local p = polyBox "FixtureXFormUVW" [40, 80, 0]
	allEdits p (withXForm p)
	local up = Uvwmap maptype:0
	addModifier p up
	append cases #(p, up)

	local t = polyBox "FixtureXFormTurbo" [80, 80, 0]
	allEdits t (withXForm t)
	local tt = TurboSmooth iterations:1
	addModifier t tt
	append cases #(t, tt)

	local r = polyBox "FixtureXFormReset" [0, 0, 0]
	r.rotation = eulerangles 10 20 30
	r.scale = [1.5, 1, 0.5]
	r.pos = [120, 40, 0]
	ResetXForm r
	append cases #(r, undefined)

	local mat = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	for o in objects do o.material = mat

	local lines = #()
	for cs in cases do
	(
		local o = cs[1]
		local whole = meshJson o
		local probed = whole
		if cs[2] != undefined do
		(
			cs[2].enabled = false
			probed = meshJson o
			cs[2].enabled = true
		)
		append lines ("{\"name\":\"" + o.name + "\",\"eval\":" + whole + ",\"probed\":" + probed + "}")
	)
	for o in objects do snapshotAsMesh o  -- every stack evaluated before the save (the context boxes)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_xform.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_xform.eval.jsonl"
	for s in lines do format "%\n" s to:f
	close f
	"stack_xform: " + (objects.count as string) + " objects"
)
