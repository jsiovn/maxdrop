-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- One environment source: the background color (90, 140, 60), under the default Scanline renderer (system unit
-- millimeters). Use Map is on while the environment map slot is empty. Ambient, tint and level at their defaults. A
-- floor FixtureEnvColorFloor (4000 x 4000, one segment) and a box FixtureEnvColorBox (400 x 400 x 400) standing on
-- its middle, both Editable Poly with mapping coordinates, share the Standard material FixtureEnvColorMtl, diffuse
-- (180, 180, 180). The unit settings found are restored afterwards.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	local before = #(units.SystemType, units.SystemScale)
	fn restore before =
	(
		units.SystemType = before[1]
		units.SystemScale = before[2]
	)
	local result
	try
	(
		resetMaxFile #noPrompt
		units.SystemType = #millimeters
		units.SystemScale = 1.0
		renderers.current = Default_Scanline_Renderer()
		backgroundColor = color 90 140 60
		environmentMap = undefined
		useEnvironmentMap = true
		local mtl = StandardMaterial name:"FixtureEnvColorMtl" diffuse:(color 180 180 180)
		local ground = Plane name:"FixtureEnvColorFloor" length:4000 width:4000 lengthsegs:1 widthsegs:1 mapcoords:true
		local b = Box name:"FixtureEnvColorBox" length:400 width:400 height:400 mapcoords:true
		for o in #(ground, b) do
		(
			o.material = mtl
			convertToPoly o
		)
		makeDir @"C:\maxdrop_fixtures" all:true
		saveMaxFile @"C:\maxdrop_fixtures\environment_color.max" quiet:true
		result = "environment_color: " + (objects.count as string) + " objects; " + \
			((classOf renderers.current) as string) + "; background " + (backgroundColor as string) + ", use map " + \
			(useEnvironmentMap as string) + ", map " + ((classOf environmentMap) as string)
	)
	catch
	(
		restore before
		throw()
	)
	restore before
	result
)
