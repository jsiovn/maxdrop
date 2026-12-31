-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- Objects that hold operands or have nothing to build, and named selection sets (docs/FORMAT.md, "Compound objects",
-- "VRayPlane and Point" and "Named selection sets"). MaxDrop reads all of them but the newer Boolean. The operands are
-- Editable Poly boxes, each with a material ID and a transform of its own, some with a scale or a pivot moved and turned.
-- - The older Boolean, which MAXScript names Boolean2: FixtureBoolUnion, FixtureBoolIntersect, FixtureBoolSubtract (A
--   less B), FixtureBoolReverse (B less A). FixtureBoolNested: A less B, A under a Smooth, B a union of two boxes itself.
-- - ProBoolean: FixtureProSubtract (A less B less C; A and B have a Standard material each) and FixtureProMixed (A joined
--   with B, then cut down to C).
-- - The newer Boolean, which MAXScript names Boolean3: FixtureBoolNew (A less B, joined with C).
--   MAXScript cannot make its object, the SDK's .NET wrapper can.
-- - VRayPlane: FixtureVRayPlane, turned, its pivot moved and turned: no mesh in 3ds Max (docs/FORMAT.md has the render).
--   FixtureVRayPlaneBare: its icon's text off.
-- - Point: one switch off its default in each, and a size of its own: FixturePointBare (no cross), FixturePointCenter,
--   FixturePointTripod, FixturePointBox, FixturePointScreen (constant size on screen), FixturePointTop (drawn on top).
-- - Named selection sets: FixtureSetOne (FixturePointTop, FixtureBox, FixturePointBare, in this order) and FixtureSetTwo
--   (FixtureVRayPlane, FixturePointTop). Three nodes deleted before the save keep handles and object indexes apart.
-- FixtureBox, a box with a Standard material, is there for the import smoke test, which expects a mesh and a material from
-- every fixture.
-- It also writes, beside the scene:
-- - compounds_helpers.mesh.jsonl: per compound object and VRayPlane its TriMesh, as primitives.ms writes its own.
-- - compounds_helpers.params.jsonl: per compound object its operands in order: "name", "operation" (null for the first;
--   what the object answers after the joining, a number, for FixtureBoolNew a word; for a ProBoolean, whose interface
--   answers for the last operand only, the number passed to it) and "transform", the operand's object space to the
--   compound's, 12 floats, taken from the nodes before they are joined; per Point and VRayPlane "params" ([id, name, type,
--   value]; type: the SDK's ParamType2); per selection set "set" and its "members".
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with V-Ray and nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)
	local g = (dotNetClass "Autodesk.Max.GlobalInterface").Instance
	local folder = @"C:\maxdrop_fixtures\"

	fn num x = (local s = formattedPrint (x as float) format:".6g"; if s == "-0" then "0" else s)
	fn p3 p = "[" + num p.x + "," + num p.y + "," + num p.z + "]"
	fn flag b = if b then "1" else "0"
	fn joined items = (local s = ""; for i = 1 to items.count do s += (if i > 1 then "," else "") + items[i]; s)

	fn dumpMesh o =
	(
		local ss = stringStream ""
		local m = if classOf o == VRayPlane then snapshotAsMesh o else o.mesh  -- V-Ray's plane has no .mesh
		local points = for i = 1 to m.numverts collect p3 (getVert m i)
		format "{\"name\":\"%\",\"class\":\"%\",\"verts\":[%],\"faces\":[" o.name ((classOf o) as string) \
			(joined points) to:ss
		local hasMap = m.numfaces > 0 and meshop.getMapSupport m 1
		for f = 1 to m.numfaces do
		(
			local v = getFace m f
			format "%{\"v\":[%,%,%],\"vis\":[%,%,%],\"mat\":%,\"sg\":%" (if f > 1 then "," else "") \
				((v.x as integer) - 1) ((v.y as integer) - 1) ((v.z as integer) - 1) (flag (getEdgeVis m f 1)) \
				(flag (getEdgeVis m f 2)) (flag (getEdgeVis m f 3)) (getFaceMatID m f) (getFaceSmoothGroup m f) to:ss
			if hasMap do
			(
				local t = meshop.getMapFace m 1 f
				format ",\"uv\":[%,%,%]" (p3 (meshop.getMapVert m 1 t.x)) (p3 (meshop.getMapVert m 1 t.y)) \
					(p3 (meshop.getMapVert m 1 t.z)) to:ss
			)
			format "}" to:ss
		)
		format "]}" to:ss
		ss as string
	)

	fn paramsLine o =
	(
		local a = g.Animatable.GetAnimByHandle (dotNetObject "System.UIntPtr" (getHandleByAnim o.baseObject))
		local block = a.GetReference 0
		local items = for i = 0 to block.NumParams - 1 collect
		(
			local id = block.IndextoID i
			local def = block.GetParamDef id
			local type = def.Type.value__
			local value = if (findItem #(0, 5, 6, 7) type) > 0 then block.GetFloat id 0 0 else block.GetInt id 0 0
			"[" + ((id as integer) as string) + ",\"" + def.IntName + "\"," + (type as string) + "," + num value + "]"
		)
		"{\"name\":\"" + o.name + "\",\"class\":\"" + ((classOf o.baseObject) as string) + "\",\"params\":[" + joined items + "]}"
	)

	-- an operand: a box of its own material ID, turned about its own point; moved: its pivot too, and a scale
	fn operand nm size p angles id moved:false =
	(
		local b = Box name:nm width:size.x length:size.y height:size.z mapcoords:true
		convertToPoly b
		polyop.setFaceMatID b #all id
		if moved do
		(
			b.objectOffsetPos = [2, -1, 1.5]
			b.objectOffsetRot = (eulerAngles 0 0 20) as quat
			b.scale = [1.25, 0.8, 1]
		)
		b.rotation = (eulerAngles angles.x angles.y angles.z) as quat
		b.pos = p
		b
	)
	-- the operands' names and transforms in the space of an object at tm, asked for before they are joined
	fn operandsOf nodes tm = for n in nodes collect #(n.name, n.objectTransform * (inverse tm))
	fn floats m = joined #(num m[1].x, num m[1].y, num m[1].z, num m[2].x, num m[2].y, num m[2].z, num m[3].x, num m[3].y, \
		num m[3].z, num m[4].x, num m[4].y, num m[4].z)
	fn operandsLine o operands operations =
	(
		local items = for i = 1 to operands.count collect
			"{\"name\":\"" + operands[i][1] + "\",\"operation\":" + (if i == 1 then "null" else operations[i - 1]) + \
				",\"transform\":[" + floats operands[i][2] + "]}"
		"{\"name\":\"" + o.name + "\",\"class\":\"" + ((classOf o.baseObject) as string) + "\",\"operands\":[" + joined items + "]}"
	)

	local meshes = #(), lines = #()
	-- op: 1 union, 2 intersection, 3 A less B, 4 B less A; the last arguments of setOperandB: move the node, leave the
	-- material IDs as they are
	fn joinOld a b op =
	(
		local operands = operandsOf #(a, b) a.objectTransform
		boolObj.createBooleanObject a
		boolObj.setOperandB a b 4 3
		boolObj.setBoolOp a op
		append meshes a
		append lines (operandsLine a operands #((boolObj.getBoolOp a) as string))
		a
	)
	-- op: 0 union, 1 intersection, 2 subtraction; the last arguments (addMethod, matMethod): move the node, make a
	-- Multi/Sub-Object of the operands' materials
	fn joinPro nodes ops =
	(
		local a = nodes[1]
		local operands = operandsOf nodes a.objectTransform
		for i = 2 to nodes.count do
		(
			if i == 2 then ProBoolean.createBooleanObject a nodes[2] ops[1] 2 1
			else
			(
				ProBoolean.setBoolOp a ops[i - 1]
				ProBoolean.setOperandB a nodes[i] 2 1
			)
		)
		append meshes a
		append lines (operandsLine a operands (for op in ops collect op as string))
		a
	)

	local gone = for i = 1 to 3 collect Box()
	local slab = Box name:"FixtureBox" length:10 width:10 height:2 mapcoords:true pos:[0, -60, 0]
	convertToPoly slab
	slab.material = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)
	delete gone

	local ops = #("Union", "Intersect", "Subtract", "Reverse")
	for i = 1 to 4 do
	(
		local x = i * 40 - 100
		local a = operand ("FixtureBool" + ops[i]) [20, 16, 8] [x, 0, 0] [0, 0, 15] 2
		local b = operand ("FixtureBool" + ops[i] + "B") [7, 6, 21] [x + 6, 2, -4] [10, 0, 30] 3 moved:(i != 2)
		joinOld a b i
	)
	local a = operand "FixtureBoolNested" [20, 16, 8] [-60, 40, 0] [0, 0, -10] 2 moved:true
	addModifier a (Smooth autosmooth:true threshold:30)
	local b = operand "FixtureBoolNestedB" [7, 6, 21] [-55, 42, -4] [0, 12, 0] 3
	local c = operand "FixtureBoolNestedC" [6, 5, 19] [-52, 44, -3] [0, 0, 40] 4
	joinOld b c 1
	joinOld a b 3

	a = operand "FixtureProSubtract" [20, 16, 8] [-10, 40, 0] [0, 0, 25] 2 moved:true
	b = operand "FixtureProSubtractB" [7, 6, 21] [-14, 41, -4] [10, 0, 30] 3
	c = operand "FixtureProSubtractC" [4, 5, 19] [-3, 39, -3] [0, 0, 40] 4 moved:true
	a.material = slab.material
	b.material = StandardMaterial name:"FixtureRed" diffuse:(color 200 40 40)
	joinPro #(a, b, c) #(2, 2)
	a.material.name = "FixtureProMulti"  -- the Multi/Sub-Object 3ds Max makes of the two
	a = operand "FixtureProMixed" [20, 16, 8] [30, 40, 0] [0, 0, 5] 2
	b = operand "FixtureProMixedB" [7, 6, 21] [33, 41, -4] [10, 0, 30] 3
	c = operand "FixtureProMixedC" [13, 11, 15] [34, 42, -3] [0, 0, 40] 4
	joinPro #(a, b, c) #(0, 1)

	local id = Boolean3.classID
	local ob = g.COREInterface.CreateInstance (dotNetClass "Autodesk.Max.SClass_ID").Geomobject \
		(g.Class_ID.Create (id[1] as integer) (id[2] as integer))
	local new = getNodeByName (g.COREInterface.CreateObjectNode ob).Name
	new.name = "FixtureBoolNew"
	new.rotation = (eulerAngles 0 0 10) as quat
	new.pos = [68, 38, 1]
	local nodes = #(operand "FixtureBoolNewA" [20, 16, 8] [70, 40, 0] [0, 0, 25] 2 moved:true, \
		operand "FixtureBoolNewB" [7, 6, 21] [66, 41, -4] [10, 0, 30] 3, \
		operand "FixtureBoolNewC" [4, 5, 19] [77, 39, -3] [0, 0, 40] 4 moved:true)
	local operands = operandsOf nodes new.objectTransform
	for n in nodes do new.BooleanObject2.appendOperand new n false
	new.BooleanObject2.setOperationType 2 #subtraction
	new.BooleanObject2.setOperationType 3 #union
	local words = for i = 2 to 3 collect (local type; new.BooleanObject2.getOperationType i &type; "\"" + (type as string) + "\"")
	append meshes new
	append lines (operandsLine new operands words)
	delete nodes

	local planes = #(VRayPlane name:"FixtureVRayPlane", VRayPlane name:"FixtureVRayPlaneBare" iconText_on:false pos:[-90, 90, 0])
	planes[1].objectOffsetPos = [6, -4, 9]
	planes[1].objectOffsetRot = (eulerAngles -20 30 10) as quat
	planes[1].rotation = (eulerAngles 20 -15 40) as quat
	planes[1].pos = [10, 80, 30]
	join meshes planes
	local points = #( \
		Point name:"FixturePointBare" size:4 cross:false pos:[-60, -30, 0], \
		Point name:"FixturePointCenter" size:5 centermarker:true pos:[-40, -30, 0], \
		Point name:"FixturePointTripod" size:6 axistripod:true pos:[-20, -30, 0], \
		Point name:"FixturePointBox" size:7.5 box:true pos:[0, -30, 0], \
		Point name:"FixturePointScreen" size:8 constantscreensize:true pos:[20, -30, 0], \
		Point name:"FixturePointTop" size:9 drawontop:true pos:[40, -30, 0])
	for o in planes + points do append lines (paramsLine o)
	selectionSets["FixtureSetOne"] = #(points[6], slab, points[1])
	selectionSets["FixtureSetTwo"] = #(planes[1], points[6])
	for i = 1 to selectionSets.count do
	(
		local names = for n in selectionSets[i] collect "\"" + n.name + "\""
		append lines ("{\"set\":\"" + selectionSets[i].name + "\",\"members\":[" + joined names + "]}")
	)

	makeDir folder all:true
	for o in (objects as array) do nodeGetBoundingBox o (matrix3 1)  -- every object evaluated before the save
	saveMaxFile (folder + "compounds_helpers.max") quiet:true

	local out = createFile (folder + "compounds_helpers.mesh.jsonl")
	for o in meshes where isValidNode o do format "%\n" (dumpMesh o) to:out
	close out
	out = createFile (folder + "compounds_helpers.params.jsonl")
	for l in lines do format "%\n" l to:out
	close out
	"compounds_helpers: " + (objects.count as string) + " objects"
)
