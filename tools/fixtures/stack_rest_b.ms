-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- The Skin and Morpher cases beside stack_rest: Editable Poly boxes (20 x 20 x 20, 2 x 2 x 2 segments, mapping
-- coordinates on), each with a UVW Map above the modifier under test.
-- Skins, each bound to its own bone (from the box's base up its Z axis):
-- FixtureRestBSkinPivot: the node's pivot moved by [3, -2, 5] and turned (Euler 20, 10, 30 degrees) before the
--   binding, so that the node has an object offset with a translation and a rotation; left where it was bound (bone
--   FixtureRestBBone).
-- FixtureRestBSkinPivotPosed: the same, its bone (FixtureRestBBonePosed) turned (Euler 10, 0, 20) and moved by
--   [4, -3, 6] after the binding.
-- FixtureRestBSkinPivotMoved: the same, node and bone (FixtureRestBBoneMoved) turned together by 30 degrees about Z
--   around the node's pivot and moved by [5, 7, -2] after the binding: at rest.
-- FixtureRestBSkinBonePivot: a node without an offset; its bone's (FixtureRestBBonePivot) pivot moved by [2, 3, -4]
--   and turned (Euler 15, -25, 40) before the binding; left where it was bound.
-- FixtureRestBSkinBonePivotPosed: the same, its bone (FixtureRestBBonePivotPosed) turned (Euler 10, 0, 20) and moved
--   by [4, -3, 6] after the binding.
-- Morphers, channels 1 to 4 built from targets (the box with, in object space, its top vertices raised by 10, its
-- +X side moved by [10, 0, 0], its +Y side by [0, 10, 0], its bottom lowered by 10: each channel moves other
-- vertices or along another axis), the targets deleted afterwards; each value set on its controller (WM3_MC_SetValue
-- clamps); the Morpher's global limits (Use Limits, Minimum, Maximum) and every channel's own (Use Limits, Minimum,
-- Maximum: -10 / 30, Use Limits off where a channel does not name them) set on every one (a session carries the last
-- values into new Morphers):
-- FixtureRestBMorphGlobal: global limits on, -20 / 60; channel 1 at 150 %; 2 at -40 %; 3 at 50 %, switched off
--   (Channel Active); 4 at 50 % with its own limits on.
-- FixtureRestBMorphFree: global limits off (0 / 100); channel 1 at 150 %; 2 at 50 % and 3 at -40 %, their own limits
--   on; 4 at 50 %, switched off.
-- FixtureRestBMorphClamped: global limits on, 0 / 100 (the default); channel 1 at -40 %; 2 at 50 %, switched off.
-- One Standard material on every node.
-- It also writes C:\maxdrop_fixtures\stack_rest_b.eval.jsonl as stack_rest.ms writes its sidecar: per node, in
-- object space, the evaluated mesh (snapshotAsMesh) under "eval"; under "probed" the same with the UVW Map above the
-- modifier under test switched off (its output); under "below" with the modifier under test switched off too (the
-- mesh it receives); all switched on again before the save. A bone has no modifier: its three are the same.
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

	-- the pivot moved and turned, the object left where it is (an object offset)
	fn offsetPivot o d e =
	(
		o.pivot = o.pivot + d
		local r = (eulerAngles e[1] e[2] e[3]) as quat
		in coordsys local o.rotation *= r
		o.objectOffsetRot *= r
		o.objectOffsetPos *= r
	)
	fn turnAndMove o = (in coordsys local o.rotation *= (eulerAngles 10 0 20) as quat; o.pos = o.pos + [4, -3, 6])

	fn skinned name boneName pos nodeOffset boneOffset =
	(
		local b = polyBox name pos
		if nodeOffset do offsetPivot b [3, -2, 5] #(20, 10, 30)
		local bone = BoneSys.createBone pos (pos + [0, 0, 20]) [0, 1, 0]
		bone.name = boneName
		if boneOffset do offsetPivot bone [2, 3, -4] #(15, -25, 40)
		local sk = Skin()
		addModifier b sk
		current b sk
		skinOps.addBone sk bone 1
		snapshotAsMesh b  -- bound with the bone and the node where they are
		#(b, sk, bone)
	)

	fn side v k = case k of (1: v.z > 15; 2: v.x > 5; 3: v.y > 5; default: v.z < 5)
	-- channel k's target: the box with the vertices of side k moved (object space)
	fn target pos k =
	(
		local t = polyBox "FixtureRestBTarget" (pos + [0, 0, 40])
		local moves = #([0, 0, 10], [10, 0, 0], [0, 10, 0], [0, 0, -10])
		local picked = for i = 1 to (polyop.getNumVerts t) where (side ((polyop.getVert t i) - t.pos) k) collect i
		polyop.moveVert t picked moves[k]
		t
	)
	-- glob: #(Use Limits, Minimum, Maximum); chans: per channel #(value, active, its own Use Limits)
	fn morphed name pos glob chans =
	(
		local b = polyBox name pos
		local mo = Morpher()
		addModifier b mo
		current b mo
		mo.Use_Limits = (if glob[1] then 1 else 0)
		mo.Spinner_Minimum = glob[2]
		mo.Spinner_Maximum = glob[3]
		for k = 1 to chans.count do
		(
			local t = target pos k
			WM3_MC_BuildFromNode mo k t
			delete t
			WM3_MC_SetUseLimits mo k chans[k][3]
			WM3_MC_SetLimitMIN mo k -10.0
			WM3_MC_SetLimitMAX mo k 30.0
			WM3_MC_SetActive mo k chans[k][2]
			mo[k].controller.value = chans[k][1]
		)
		#(b, mo)
	)

	local cases = #()  -- #(node, the modifier under test or undefined, the modifiers above it)
	fn above o mods = (for m in mods do addModifier o m; mods)

	local s = skinned "FixtureRestBSkinPivot" "FixtureRestBBone" [0, 0, 0] true false
	append cases #(s[1], s[2], above s[1] #(Uvwmap maptype:0))

	local sp = skinned "FixtureRestBSkinPivotPosed" "FixtureRestBBonePosed" [40, 0, 0] true false
	turnAndMove sp[3]
	append cases #(sp[1], sp[2], above sp[1] #(Uvwmap maptype:0))

	local sm = skinned "FixtureRestBSkinPivotMoved" "FixtureRestBBoneMoved" [80, 0, 0] true false
	about sm[1].pivot rotate #(sm[1], sm[3]) (eulerAngles 0 0 30)
	move #(sm[1], sm[3]) [5, 7, -2]
	append cases #(sm[1], sm[2], above sm[1] #(Uvwmap maptype:0))

	local sb = skinned "FixtureRestBSkinBonePivot" "FixtureRestBBonePivot" [120, 0, 0] false true
	append cases #(sb[1], sb[2], above sb[1] #(Uvwmap maptype:0))

	local sbp = skinned "FixtureRestBSkinBonePivotPosed" "FixtureRestBBonePivotPosed" [160, 0, 0] false true
	turnAndMove sbp[3]
	append cases #(sbp[1], sbp[2], above sbp[1] #(Uvwmap maptype:0))

	local morphs = #(
		#("FixtureRestBMorphGlobal", #(true, -20.0, 60.0),
			#(#(150.0, true, false), #(-40.0, true, false), #(50.0, false, false), #(50.0, true, true))),
		#("FixtureRestBMorphFree", #(false, 0.0, 100.0),
			#(#(150.0, true, false), #(50.0, true, true), #(-40.0, true, true), #(50.0, false, false))),
		#("FixtureRestBMorphClamped", #(true, 0.0, 100.0), #(#(-40.0, true, false), #(50.0, false, false))))
	for i = 1 to morphs.count do
	(
		local c = morphs[i]
		local mo = morphed c[1] [40 * (i - 1), 80, 0] c[2] c[3]
		append cases #(mo[1], mo[2], above mo[1] #(Uvwmap maptype:0))
	)

	for b in #(s[3], sp[3], sm[3], sb[3], sbp[3]) do append cases #(b, undefined, #())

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
	saveMaxFile @"C:\maxdrop_fixtures\stack_rest_b.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_rest_b.eval.jsonl"
	for l in lines do format "%\n" l to:f
	close f
	"stack_rest_b: " + (objects.count as string) + " objects"
)
