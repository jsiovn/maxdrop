-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- The Material modifier (docs/FORMAT.md "The Material modifier"): it gives every face below it one material ID, or,
-- above a sub-object face selection, the selected faces alone. Each case is a box of 20 (object space x, y in -10, 10,
-- z in 0, 20) whose six sides carry 3ds Max's default face IDs 1..6, under one Multi/Sub-Object material whose 16 subs
-- are named FixtureMatID01..FixtureMatID16, so a built face's material names the ID it took. The panel materialID is
-- 1-based; MaxDrop stores it zero-based (getFaceMatID = MaxDrop's + 1). Cases, all authored with 3dsmaxbatch (no UI):
-- FixtureMatPoly: Editable Poly, Material ID 2 (every face 2).
-- FixtureMatMesh: Editable Mesh, Material ID 1.
-- FixtureMatPrim: a Box primitive (not collapsed), Material ID 2.
-- FixtureMatExtrude: a Rectangle shape under an Extrude (height 20), Material ID 2.
-- FixtureMatSel: Editable Poly left at face level with the +x and +y sides selected, Material ID 2 added after the
--   level and selection were set (so its context box fits the selection): those two faces take 2, the four others keep
--   their base IDs.
-- FixtureMatTwo: Editable Poly under two Material modifiers, ID 1 then ID 2: the top one wins (every face 2).
-- FixtureMatUVWAbove: Editable Poly, Material ID 2, then a UVW Map (planar): the UVW Map above the Material is applied.
-- FixtureMatUVWBelow: Editable Poly, a UVW Map, then Material ID 2.
-- FixtureMatOff: Editable Poly, Material ID 2 switched off: the base IDs stay.
-- FixtureMatBig: Editable Poly, Material ID 12 (a larger ID).
-- FixtureMatAnim: Editable Poly, Material ID on a Bezier float controller (animated): MaxDrop refuses it.
-- FixtureMatInstA / FixtureMatInstB: two nodes of one fully instanced object (one shared base and one shared Material
--   ID 2, one context): MaxDrop gives them one mesh (instances are not split).
-- FixtureMatTurbo / FixtureMatShell / FixtureMatSym: Editable Poly under a TurboSmooth / Shell / Symmetry, then a
--   Material ID 2 above the converted modifier (not applied: MaxDrop keeps these as Blender modifiers and reports it).
-- FixtureMatUnderTurbo: Editable Poly, Material ID 2, then a TurboSmooth above it: the Material is applied to the base
--   mesh and the TurboSmooth is kept as a Blender modifier (a converted modifier above an applied Material).
-- It writes C:\maxdrop_fixtures\stack_material.eval.jsonl, the reference the oracle's eval_mesh summarises: per node
-- the governing Material modifier's panel "materialID" (null when none/animated), and under "eval" the evaluated mesh
-- in object space (snapshotAsMesh: vertices, triangles, smoothing groups, material IDs).
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a fresh 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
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

	fn polyBox name pos = (local b = Box name:name length:20 width:20 height:20 lengthsegs:1 widthsegs:1 heightsegs:1 mapcoords:true; convertToPoly b; b.pos = pos; b)
	fn meshBox name pos = (local b = Box name:name length:20 width:20 height:20 lengthsegs:1 widthsegs:1 heightsegs:1 mapcoords:true; convertToMesh b; b.pos = pos; b)
	fn addMat o id = (local m = materialModifier(); addModifier o m; m.materialID = id; m)

	local cases = #()  -- #(node, the governing Material modifier's panel id or undefined)

	local a = polyBox "FixtureMatPoly" [0, 0, 0]
	addMat a 2
	append cases #(a, 2)

	local b = meshBox "FixtureMatMesh" [40, 0, 0]
	addMat b 1
	append cases #(b, 1)

	local pr = Box name:"FixtureMatPrim" length:20 width:20 height:20 lengthsegs:1 widthsegs:1 heightsegs:1 mapcoords:true pos:[80, 0, 0]
	addMat pr 2
	append cases #(pr, 2)

	local re = Rectangle name:"FixtureMatExtrude" length:20 width:20 pos:[120, 0, 0]
	addModifier re (Extrude amount:20 capStart:true capEnd:true)
	addMat re 2
	append cases #(re, 2)

	-- a face selection below: +x and +y sides, set headless, Material added after
	local se = polyBox "FixtureMatSel" [0, 40, 0]
	max modify mode
	select se
	modPanel.setCurrentObject se.baseObject
	subobjectLevel = 4
	local fs = #{}
	for f = 1 to polyop.getNumFaces se.baseObject where (
		local c = polyop.getFaceCenter se.baseObject f
		c.x > 5 or c.y > 5
	) do fs[f] = true
	polyop.setFaceSelection se fs
	if (fs.numberSet != 2) do throw ("stack_material: FixtureMatSel selected " + fs.numberSet as string + " faces")
	local mse = materialModifier()
	modPanel.addModToSelection mse ui:on
	mse.materialID = 2
	subobjectLevel = 0
	if (se.baseObject.GetEPolySelLevel() != #face) do throw "stack_material: FixtureMatSel is not at face level"
	append cases #(se, 2)

	local tw = polyBox "FixtureMatTwo" [40, 40, 0]
	addMat tw 1
	addMat tw 2
	append cases #(tw, 2)

	local ua = polyBox "FixtureMatUVWAbove" [80, 40, 0]
	addMat ua 2
	addModifier ua (Uvwmap maptype:0)
	append cases #(ua, 2)

	local ub = polyBox "FixtureMatUVWBelow" [120, 40, 0]
	addModifier ub (Uvwmap maptype:0)
	addMat ub 2
	append cases #(ub, 2)

	local offc = polyBox "FixtureMatOff" [160, 40, 0]
	local mof = addMat offc 2
	mof.enabled = false
	append cases #(offc, undefined)

	local bg = polyBox "FixtureMatBig" [0, 80, 0]
	addMat bg 12
	append cases #(bg, 12)

	local an = polyBox "FixtureMatAnim" [40, 80, 0]
	local man = addMat an 1
	animate on ( at time 0 man.materialID = 1; at time 20 man.materialID = 5 )
	if (not isController man.materialID.controller) do throw "stack_material: FixtureMatAnim is not animated"
	append cases #(an, undefined)

	-- instanced base and modifier, two nodes (one shared context)
	local ia = polyBox "FixtureMatInstA" [80, 80, 0]
	local ib = instance ia
	ib.name = "FixtureMatInstB"
	ib.pos = [120, 80, 0]
	addMat ia 2  -- instanced: added to both
	append cases #(ia, 2)
	append cases #(ib, 2)

	local ts = polyBox "FixtureMatTurbo" [0, 120, 0]
	addModifier ts (TurboSmooth iterations:1)
	addMat ts 2
	append cases #(ts, 2)

	local sh = polyBox "FixtureMatShell" [40, 120, 0]
	addModifier sh (Shell innerAmount:0 outerAmount:2)
	addMat sh 2
	append cases #(sh, 2)

	local sy = polyBox "FixtureMatSym" [80, 120, 0]
	addModifier sy (Symmetry())
	addMat sy 2
	append cases #(sy, 2)

	-- a converted modifier above an applied Material: Material ID 2, then a TurboSmooth
	local ut = polyBox "FixtureMatUnderTurbo" [120, 120, 0]
	addMat ut 2
	addModifier ut (TurboSmooth iterations:1)
	append cases #(ut, 2)

	clearSelection()  -- in the Modify panel still: the Create panel would end the sub-object levels

	local mat = MultiMaterial numsubs:16
	for i = 1 to 16 do
	(
		mat.names[i] = "FixtureMatID" + (formattedPrint i format:"02d")
		mat.materialList[i] = StandardMaterial name:mat.names[i] diffuse:(color (10 * i) 128 (255 - 10 * i))
	)
	for o in objects do o.material = mat

	for o in objects do snapshotAsMesh o  -- every stack evaluated before the save (the context boxes)

	local lines = #()
	for cs in cases do
	(
		local o = cs[1]
		local idstr = if cs[2] == undefined then "null" else (cs[2] as string)
		append lines ("{\"name\":\"" + o.name + "\",\"materialID\":" + idstr + ",\"eval\":" + meshJson o + "}")
	)

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\stack_material.max" quiet:true
	local f = createFile @"C:\maxdrop_fixtures\stack_material.eval.jsonl"
	for l in lines do format "%\n" l to:f
	close f
	"stack_material: " + (objects.count as string) + " objects"
)
