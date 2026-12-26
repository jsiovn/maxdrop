-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- The name and the three switches of the modifiers that keep them one container down in their chunk (docs/FORMAT.md,
-- "Modifier stacks"; VRayDisplacementMod's are in displacement_vray). Editable Poly boxes of 20, one Standard
-- material, the Scanline Renderer. Every Edit Poly moves the vertex (10, 10, 20) by [2, 3, 4]:
-- FixtureSwEPolyNamed: named FixtureSwName, every switch on.
-- FixtureSwEPolyOff, FixtureSwEPolyOffViews, FixtureSwEPolyOffRenders: one switch off each, the name as created.
-- FixtureSwCoronaNamed, Off, OffViews, OffRenders: the same with a CoronaDisplacementMod as created.
-- The edits go through Edit Poly's own MAXScript interface, so it needs the 3ds Max user interface (not
-- 3dsmaxbatch); it switches to the Modify panel. Corona 12 has to be installed.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)
	renderers.current = Default_Scanline_Renderer()
	local mtl = Standard name:"FixtureSwMtl"
	local x = 0

	fn moveCorner o m =
	(
		select o
		max modify mode
		modPanel.setCurrentObject m
		subobjectLevel = 1
		local back = inverse o.objectTransform
		local corner = #{}
		-- the interface gives world positions while the modifier is current in the Modify panel
		for i = 1 to m.GetNumVertices node:o where distance ((m.GetVertex i node:o) * back) [10, 10, 20] < 1e-3 do
			corner[i] = true
		if corner.numberSet != 1 do throw ("modifier_switches: " + o.name + " has no single vertex at the corner")
		m.Select #Vertex corner
		m.MoveSelection [2, 3, 4]
		m.Commit()
		m.Select #Vertex #{1..(m.GetNumVertices node:o)} select:false
		subobjectLevel = 0
	)

	for kind in #("EPoly", "Corona") do for which in #("Named", "Off", "OffViews", "OffRenders") do
	(
		local b = Box name:("FixtureSw" + kind + which) length:20 width:20 height:20 mapcoords:true pos:[x, 0, 0]
		x += 40
		convertToPoly b
		b.material = mtl
		local m = if kind == "EPoly" then Edit_Poly() else CoronaDisplacementMod()
		addModifier b m
		if kind == "EPoly" do moveCorner b m
		case which of
		(
			"Named": m.name = "FixtureSwName"
			"Off": m.enabled = false
			"OffViews": m.enabledInViews = false
			"OffRenders": m.enabledInRenders = false
		)
	)
	clearSelection()
	max create mode
	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\modifier_switches.max" quiet:true
	"modifier_switches: " + (objects.count as string) + " objects"
)
