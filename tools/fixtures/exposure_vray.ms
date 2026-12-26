-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- V-Ray's exposure control and four cameras, with V-Ray current (system unit millimeters), a background of 128 grey.
-- The control: active, mode 105 (the exposure of the camera picked in it, FixtureVEPicked); its own shutter speed 60,
-- f-number 5.6 and ISO 320 (mode 107), exposure value -1.5 (mode 106), white balance 1 0.8 0.6
-- with preset 0 and temperature 4000 K (the white balance is set last: the other two each set it too).
--   FixtureVEFree, a Free camera, the one the active viewport looks through.
--   FixtureVEPhysical, a Physical camera, untouched.
--   FixtureVEPicked, a VRayPhysicalCamera: exposure 1, f-number 4, shutter speed 100, ISO 400.
--   FixtureVEOff, a VRayPhysicalCamera with its exposure off (0).
-- All free. A box FixtureVEBox (500 x 500 x 500, mapping coordinates, Editable Poly) with the VRayMtl FixtureVEMtl,
-- diffuse (180, 180, 180), and a white Omni FixtureVEOmni of multiplier 1.
-- Then the saved file is loaded and rendered through FixtureVEFree in the modes 105, 106 and 107 and without the
-- control (V-Ray's color mapping set to linear, not clamped, for these renders only). exposure_vray.measured.jsonl, a
-- line per mode: "channels", the grey background with the control over without it, red, green and blue, and "factor",
-- the same of the mean of the three (docs/FORMAT.md, "Exposure control, measured").
-- Needs V-Ray (5.2, the one this was authored with). The unit settings found are restored afterwards.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	local folder = @"C:\maxdrop_fixtures\"
	local before = #(units.SystemType, units.SystemScale)
	fn restore before =
	(
		units.SystemType = before[1]
		units.SystemScale = before[2]
	)
	fn num x = formattedPrint (x as float) format:".6g"
	-- the mean of 8 x 8 pixels in a corner of the image, where only the background is
	fn corner cam =
	(
		local bm = bitmap 64 64 hdr:true
		render camera:cam to:bm vfb:false quiet:true progressbar:false
		local pixels = #()
		for y = 2 to 9 do join pixels (getPixels bm [2, y] 8 linear:true)
		close bm
		local sum = [0, 0, 0]
		for p in pixels do
		(
			local first = pixels[1]
			if amax #(abs (p.r - first.r), abs (p.g - first.g), abs (p.b - first.b)) > 0.001 * first.g do
				throw "exposure_vray: the corner of the image is not the background alone"
			sum += [p.r, p.g, p.b]
		)
		sum / pixels.count / 255.0
	)
	local result
	try
	(
		resetMaxFile #noPrompt
		units.SystemType = #millimeters
		units.SystemScale = 1.0
		renderers.current = V_Ray_5__update_2_1()
		backgroundColor = color 128 128 128
		local free = Freecamera name:"FixtureVEFree" pos:[0,-3000,250]
		rotate free (eulerAngles 90 0 0)
		local phys = Physical name:"FixtureVEPhysical" targeted:false pos:[2000,-3000,1200]
		rotate phys (eulerAngles 75 0 30)
		local picked = VRayPhysicalCamera name:"FixtureVEPicked" targeted:false pos:[-2500,-2500,1000]
		rotate picked (eulerAngles 80 0 -45)
		picked.exposure = 1
		picked.f_number = 4.0
		picked.shutter_speed = 100.0
		picked.ISO = 400.0
		local unexposed = VRayPhysicalCamera name:"FixtureVEOff" targeted:false pos:[3000,0,1000]
		rotate unexposed (eulerAngles 80 0 90)
		unexposed.exposure = 0
		local b = Box name:"FixtureVEBox" length:500 width:500 height:500 mapcoords:true
		b.material = VRayMtl name:"FixtureVEMtl" diffuse:(color 180 180 180)
		convertToPoly b
		Omnilight name:"FixtureVEOmni" pos:[1500,-1500,2000] rgb:white multiplier:1.0
		local control = VRay_Exposure_Control()
		SceneExposureControl.exposureControl = control
		control.active = true
		control.mode = 105
		control.camnode = picked
		control.shutter = 60.0
		control.f_number = 5.6
		control.ISO = 320.0
		control.ev = -1.5
		control.temperature = 4000.0
		control.wb_preset = 0
		control.white_balance = [1.0, 0.8, 0.6]
		viewport.activeViewport = 1
		viewport.setCamera free
		makeDir folder all:true
		saveMaxFile (folder + "exposure_vray.max") quiet:true
		result = "exposure_vray: " + (objects.count as string) + " objects; mode " + (control.mode as string) + \
			", preset " + (control.wb_preset as string) + ", white balance " + (control.white_balance as string) + \
			", temperature " + (control.temperature as string)

		loadMaxFile (folder + "exposure_vray.max") quiet:true useFileUnits:true
		local r = renderers.current
		r.colorMapping_type = 0
		r.colorMapping_gamma = 1.0
		r.colorMapping_clampOutput = false
		free = getNodeByName "FixtureVEFree"
		control = SceneExposureControl.exposureControl
		local modes = #(105, 106, 107)
		local exposed = for mode in modes collect
		(
			control.mode = mode
			corner free
		)
		SceneExposureControl.exposureControl = undefined
		local plain = corner free
		if abs (plain.y - 128.0 / 255.0) > 1e-5 do
			throw ("exposure_vray: the background without the control is " + (plain as string))
		local file = createFile (folder + "exposure_vray.measured.jsonl")
		for i = 1 to modes.count do
		(
			local v = exposed[i]
			format "{\"mode\":%,\"camera\":\"%\",\"factor\":%,\"channels\":[%,%,%]}\n" modes[i] free.name \
				(num ((v.x + v.y + v.z) / (plain.x + plain.y + plain.z))) (num (v.x / plain.x)) \
				(num (v.y / plain.y)) (num (v.z / plain.z)) to:file
		)
		close file
		resetMaxFile #noPrompt
	)
	catch
	(
		restore before
		throw()
	)
	restore before
	result
)
