-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- A Physical Camera Exposure Control and two free Physical cameras, with V-Ray current (system unit millimeters).
-- The control: active, global exposure value 9.5, exposure compensation 0.5, process background off, the rest its
-- defaults (the cameras' own exposure is used where they have one: use_global_ev 0; physical scale 1500; white
-- balance illuminant 6500 K; no vignetting; highlights 0.25, midtones 1, shadows 0.2, saturation 1).
--   FixtureCtlManual, exposure settings of its own: exposure gain manual (exposure_gain_type 0), ISO 400, f-number 4,
--     shutter 0.01 seconds (shutter_unit_type 0), white balance 4000 K (white_balance_type 1). 3ds Max shows the
--     exposure value these give, 8.64386 = log2(N^2 / t * 100 / ISO).
--   FixtureCtlTarget, untouched: exposure gain target (1), exposure value 6; 3ds Max shows the ISO that gives with
--     f-number 8 and half a frame at 30 fps, 6000.
-- Both free: a targeted Physical camera stores a field of view 3ds Max computes again when it loads the file. The
-- active viewport looks through FixtureCtlManual. A box FixtureCtlBox (500 x 500 x 500, mapping coordinates, Editable
-- Poly) with the VRayMtl FixtureCtlMtl, diffuse (180, 180, 180). Needs V-Ray (5.2, the one this was authored with).
-- The unit settings found are restored afterwards.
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
		renderers.current = V_Ray_5__update_2_1()
		local control = Physical_Camera_Exposure_Control()
		SceneExposureControl.exposureControl = control
		control.active = true
		control.processBG = false
		control.global_ev = 9.5
		control.ev_compensation = 0.5
		local manual = Physical name:"FixtureCtlManual" targeted:false pos:[2000,-3000,1200]
		rotate manual (eulerAngles 75 0 30)
		manual.exposure_gain_type = 0
		manual.f_number = 4.0
		manual.shutter_unit_type = 0
		manual.shutter_length_seconds = 0.01
		manual.ISO = 400.0
		manual.white_balance_type = 1
		manual.white_balance_kelvin = 4000.0
		local untouched = Physical name:"FixtureCtlTarget" targeted:false pos:[-2500,-2500,1000]
		rotate untouched (eulerAngles 80 0 -45)
		local b = Box name:"FixtureCtlBox" length:500 width:500 height:500 mapcoords:true
		b.material = VRayMtl name:"FixtureCtlMtl" diffuse:(color 180 180 180)
		convertToPoly b
		viewport.activeViewport = 1
		viewport.setCamera manual
		makeDir @"C:\maxdrop_fixtures" all:true
		saveMaxFile @"C:\maxdrop_fixtures\exposure_control.max" quiet:true
		result = "exposure_control: " + (objects.count as string) + " objects; " + \
			((classOf SceneExposureControl.exposureControl) as string) + "; FixtureCtlManual exposure value " + \
			(manual.exposure_value as string) + "; FixtureCtlTarget ISO " + (untouched.ISO as string)
	)
	catch
	(
		restore before
		throw()
	)
	restore before
	result
)
