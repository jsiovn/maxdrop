-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Modifiers that change nothing at rest, on Editable Poly boxes (20 x 20 x 20, 2 x 2 x 2 segments, mapping
-- coordinates on), each with a UVW Map above the modifier under test:
-- FixtureRestAttr: an Attribute Holder, empty.
-- FixtureRestAttrCA: an Attribute Holder holding a custom attribute (FixtureRestCA, one float parameter, a fixed
--   attribID).
-- FixtureRestSkin: a Skin bound to one bone (FixtureRestBone, from the box's base up its Z axis) left where it was
--   bound; a TurboSmooth (one iteration) above the UVW Map.
-- FixtureRestSkinPosed: the same with its own bone (FixtureRestBonePosed), moved by [4, -3, 6] after the binding:
--   every vertex follows it (one bone, weight 1).
-- FixtureRestMorph: a Morpher whose channel 1 was built from a target (the box with its top vertices raised by 10,
--   named FixtureRestTarget, deleted afterwards: the channel keeps its points), at 0 %.
-- FixtureRestMorphHalf: the same at 50 %.
-- FixtureRestPhysique: a Physique not attached to anything (3ds Max 2020 has no MAXScript route to attach one; the
--   modifier panel's pick is the only one): its class and references, nothing at rest.
-- One Standard material on every node.
-- It also writes C:\maxdrop_fixtures\stack_rest.eval.jsonl, the reference the oracle lacks (it holds no vertex
-- positions of a modified mesh): per node, in object space, the evaluated mesh (snapshotAsMesh: vertices, triangles,
-- smoothing groups, material IDs) under "eval"; under "probed" the same with the modifiers above the one under test
-- switched off (its output); under "below" the same with the modifier under test switched off too (the mesh it
-- receives); all switched on again before the save. A bone has no modifier: its three are the same.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a fresh 3ds Max
-- session with nothing to keep (it switches to the Modify panel), then sanitize and check the saved file before it
-- goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)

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

	fn polyBox name pos =
	(
		local b = Box name:name length:20 width:20 height:20 lengthsegs:2 widthsegs:2 heightsegs:2 mapcoords:true
		convertToPoly b
		b.pos = pos
		b
	)
	fn current o m = (max modify mode; select o; modPanel.setCurrentObject m node:o)

	fn skinned name boneName pos =
	(
		local b = polyBox name pos
		local bone = BoneSys.createBone pos (pos + [0, 0, 20]) [0, 1, 0]
		bone.name = boneName
		local sk = Skin()
		addModifier b sk
		current b sk
		skinOps.addBone sk bone 1
		snapshotAsMesh b  -- bound with the bone where it is
		#(b, sk, bone)
	)
	fn morphed name pos value =
	(
		local b = polyBox name pos
		local t = polyBox "FixtureRestTarget" (pos + [0, 0, 40])
		local top = for i = 1 to (polyop.getNumVerts t) where (polyop.getVert t i).z > (t.pos.z + 15) collect i
		polyop.moveVert t top [0, 0, 10]
		local mo = Morpher()
		addModifier b mo
		current b mo
		WM3_MC_BuildFromNode mo 1 t
		WM3_MC_SetValue mo 1 value
		delete t
		#(b, mo)
	)

	local cases = #()  -- #(node, the modifier under test or undefined, the modifiers above it)
	fn above o mods = (for m in mods do addModifier o m; mods)

	local a = polyBox "FixtureRestAttr" [0, 0, 0]
	local ea = EmptyModifier()
	addModifier a ea
	append cases #(a, ea, above a #(Uvwmap maptype:0))

	local c = polyBox "FixtureRestAttrCA" [40, 0, 0]
	local ec = EmptyModifier()
	addModifier c ec
	local def = attributes FixtureRestCA attribID:#(0x5a3c1e01, 0x2b7d4f02)
	(
		parameters main rollout:params (amount type:#float default:0.5 ui:sp)
		rollout params "Fixture" (spinner sp "Amount")
	)
	custAttributes.add ec def
	append cases #(c, ec, above c #(Uvwmap maptype:0))

	local s = skinned "FixtureRestSkin" "FixtureRestBone" [0, 40, 0]
	append cases #(s[1], s[2], above s[1] #(Uvwmap maptype:0, TurboSmooth iterations:1))

	local sp = skinned "FixtureRestSkinPosed" "FixtureRestBonePosed" [40, 40, 0]
	sp[3].pos = sp[3].pos + [4, -3, 6]
	append cases #(sp[1], sp[2], above sp[1] #(Uvwmap maptype:0))

	local mz = morphed "FixtureRestMorph" [0, 80, 0] 0.0
	append cases #(mz[1], mz[2], above mz[1] #(Uvwmap maptype:0))

	local mh = morphed "FixtureRestMorphHalf" [40, 80, 0] 50.0
	append cases #(mh[1], mh[2], above mh[1] #(Uvwmap maptype:0))

	local p = polyBox "FixtureRestPhysique" [80, 0, 0]
	local ph = Physique()
	addModifier p ph
	append cases #(p, ph, above p #(Uvwmap maptype:0))

	for b in #(s[3], sp[3]) do append cases #(b, undefined, #())

	max create mode
	clearSelection()
	local mat = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	for o in objects do o.material = mat

	local lines = #()
	for cs in cases do
	(
		local o = cs[1]
		local whole = meshJson o
		for m in cs[3] do m.enabled = false
		local probed = meshJson o
		local below = probed
		if cs[2] != undefined do (cs[2].enabled = false; below = meshJson o; cs[2].enabled = true)
		for m in cs[3] do m.enabled = true
		append lines ("{\"name\":\"" + o.name + "\",\"eval\":" + whole + ",\"probed\":" + probed + ",\"below\":" + below + "}")
	)
	for o in objects do snapshotAsMesh o  -- every stack evaluated before the save (the context boxes)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_rest.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_rest.eval.jsonl"
	for l in lines do format "%\n" l to:f
	close f
	"stack_rest: " + (objects.count as string) + " objects"
)
