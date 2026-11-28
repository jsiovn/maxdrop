-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Four Editable Poly boxes, one layered material each, every material inside a VRayMtl of its own diffuse color
-- and glossiness. FixtureBlend: a Blend of two materials at a mix amount of 35 %. FixtureBlendMask: a Blend whose
-- mask is a Bitmap, Use Curve on with lower 0.2 and upper 0.85 (mix amount 45 %, interactive on Material 2).
-- FixtureVBlend: a VRayBlendMtl that is not additive, a base and two coats: the first weighted by a grey blend
-- color (100), the second by a Bitmap blend map at 60 % over a blend color of 50. FixtureTwoSidedFull: a
-- VRay2SidedMtl with its back material on and different from the front, a translucency color and a translucency
-- Bitmap at 70 %. The bitmaps name files that do not exist, by a bare file name: a drive path would make the file
-- fail the privacy check. Needs V-Ray (5.x, the one this was authored with).
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	fn fixtureVRay name r g b gloss = VRayMtl name:name diffuse:(color r g b) reflection_glossiness:gloss
	fn fixtureBitmap name file = Bitmaptexture name:name filename:file
	fn fixtureBox name x mat =
	(
		local o = Box name:name length:20 width:20 height:20 pos:[x,0,0] mapcoords:true
		o.material = mat
		convertToPoly o
		o
	)

	local plainBlend = Blend name:"FixtureBlend"
	plainBlend.map1 = fixtureVRay "FixtureBlendA" 220 30 30 0.61
	plainBlend.map2 = fixtureVRay "FixtureBlendB" 30 30 220 0.62
	plainBlend.mixAmount = 35
	fixtureBox "FixtureBlendBox" 0 plainBlend

	local maskedBlend = Blend name:"FixtureBlendMask"
	maskedBlend.map1 = fixtureVRay "FixtureMaskA" 220 220 30 0.63
	maskedBlend.map2 = fixtureVRay "FixtureMaskB" 30 220 220 0.64
	maskedBlend.mask = fixtureBitmap "FixtureMaskMap" "layered_blend_mask.png"
	maskedBlend.mixAmount = 45
	maskedBlend.useCurve = true
	maskedBlend.lower = 0.2
	maskedBlend.upper = 0.85
	maskedBlend.interactive = 1
	fixtureBox "FixtureBlendMaskBox" 40 maskedBlend

	local vrayBlend = VRayBlendMtl name:"FixtureVBlend"
	vrayBlend.baseMtl = fixtureVRay "FixtureVBlendBase" 120 120 120 0.65
	vrayBlend.coatMtl[1] = fixtureVRay "FixtureVCoatGrey" 220 120 30 0.66
	vrayBlend.Blend[1] = color 100 100 100
	vrayBlend.coatMtl[2] = fixtureVRay "FixtureVCoatMap" 30 120 220 0.67
	vrayBlend.Blend[2] = color 50 50 50
	vrayBlend.texmap_blend[2] = fixtureBitmap "FixtureVCoatBlendMap" "layered_coat_blend.png"
	vrayBlend.texmap_blend_multiplier[2] = 60
	vrayBlend.additiveMode = false
	fixtureBox "FixtureVBlendBox" 80 vrayBlend

	local twoSided = VRay2SidedMtl name:"FixtureTwoSidedFull"
	twoSided.frontMtl = fixtureVRay "FixtureFullFront" 200 60 120 0.68
	twoSided.backMtl = fixtureVRay "FixtureFullBack" 60 200 120 0.69
	twoSided.backMtlOn = true
	twoSided.translucency = color 90 110 130
	twoSided.texmap_translucency = fixtureBitmap "FixtureTranslucencyMap" "layered_translucency.png"
	twoSided.texmap_translucency_multiplier = 70
	fixtureBox "FixtureTwoSidedFullBox" 120 twoSided

	makeDir @"C:\maxdrop_fixtures" all:true
	saveMaxFile @"C:\maxdrop_fixtures\layered.max" quiet:true
	"layered: " + (objects.count as string) + " object(s)"
)
