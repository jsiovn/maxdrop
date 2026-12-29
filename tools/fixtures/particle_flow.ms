-- SPDX-FileCopyrightText: 2026 jsiovn
--
-- SPDX-License-Identifier: GPL-3.0-or-later

-- A Particle Flow (docs/FORMAT.md, "Particle Flow"), the standard flow the source's panel offers: FixtureSource, turned
-- and moved, with its Render operator (FixtureRender) and one event (FixtureEvent) of six operators: FixtureBirth (24
-- particles from frame 0 to 30, half of them in a viewport, the source's default), FixturePositionIcon, FixtureSpeed,
-- FixtureRotation, FixtureShape (a pyramid) and FixtureDisplay. 3ds Max adds three nodes: its engine (FixtureEngine), a
-- particle group for the source's own list and one for the event, which holds the particles' mesh. It names the groups
-- itself, again at every load: FixtureSource->FixtureSource and FixtureSource->FixtureEvent. The two scripts a source
-- comes with (not used, 3ds Max's own text) are emptied. FixtureView is the node 3ds Max makes the first time its editor,
-- Particle View, opens: the script opens it.
-- FixtureFloor, a box with a Standard material, is there for the import smoke test, which expects a mesh and a material
-- from every fixture. MaxDrop does not evaluate a flow: its nodes are counted in the report, not placed.
-- It also writes, beside the scene, particle_flow.params.jsonl, what 3ds Max answers about the flow:
-- - per action list (the source and the event): "actions", its operators' names in order, and for the source "events",
--   the names of the events it starts;
-- - per frame 0, 15 and 30: "particles", the particles alive, and "meshes", per node with a mesh its name and the
--   vertices and faces of snapshotAsMesh.
-- Authored for MaxDrop's tests (see CONTRIBUTING.md, "Test files"): it resets the scene, so run it in a 3ds Max
-- session with nothing to keep, then sanitize and check the saved file before it goes into tests/fixtures/.
(
	resetMaxFile #noPrompt
	IDisplayGamma.colorCorrectionMode = #none  -- the fixtures are saved with the gamma off (CONTRIBUTING.md)
	local folder = @"C:\maxdrop_fixtures\"

	fn joined items = (local s = ""; for i = 1 to items.count do s += (if i > 1 then "," else "") + items[i]; s)
	fn quoted items = "[" + joined (for n in items collect "\"" + n.name + "\"") + "]"

	local slab = Box name:"FixtureFloor" length:60 width:60 height:2 mapcoords:true pos:[0, 0, -2]
	convertToPoly slab
	slab.material = StandardMaterial name:"FixtureGrey" diffuse:(color 128 128 128)

	local source = PF_Source name:"FixtureSource" Emitter_Length:12 Emitter_Width:16 Logo_Size:10 \
		Every_Step_Update_Script:"" Final_Step_Update_Script:""
	source.rotation = (eulerAngles 20 0 30) as quat
	source.pos = [5, -8, 40]
	particleFlow.beginEdit()
	source.appendAction (RenderParticles name:"FixtureRender")
	local ev = Event name:"FixtureEvent"
	local operators = #( \
		Birth name:"FixtureBirth" Emit_Start:0 Emit_Stop:(30 * ticksPerFrame) Amount:24, \
		Position_Icon name:"FixturePositionIcon", \
		Speed name:"FixtureSpeed" Speed:100, \
		Rotation name:"FixtureRotation", \
		ShapeStandard name:"FixtureShape" Size:4, \
		DisplayParticles name:"FixtureDisplay")
	for o in operators do ev.appendAction o
	source.appendInitialActionList ev
	particleFlow.endEdit()
	ev.setPViewLocation 100 150
	local view = particleFlow.openParticleView()
	view.name = "FixtureView"

	for o in (objects as array) do
	(
		if classOf o == PFEngine do o.name = "FixtureEngine"
		if classOf o == ParticleGroup do
			o.name = source.name + "->" + (if matchPattern o.name pattern:"*Event*" then ev.name else source.name)
	)

	sliderTime = 0f
	makeDir folder all:true
	for o in (objects as array) do nodeGetBoundingBox o (matrix3 1)  -- every object evaluated before the save
	saveMaxFile (folder + "particle_flow.max") quiet:true

	local out = createFile (folder + "particle_flow.params.jsonl")
	format "{\"name\":\"%\",\"actions\":%,\"events\":%}\n" source.name \
		(quoted (for i = 1 to source.numActions() collect source.getAction i)) \
		(quoted (for i = 1 to source.getNumInitialActionLists() collect source.getInitialActionList i)) to:out
	format "{\"name\":\"%\",\"actions\":%}\n" ev.name (quoted (for i = 1 to ev.numActions() collect ev.getAction i)) to:out
	for t in #(0, 15, 30) do
	(
		sliderTime = t
		local meshes = for o in (objects as array) where o != slab and superClassOf o == GeometryClass collect
		(
			local m = snapshotAsMesh o
			"[\"" + o.name + "\"," + (m.numverts as string) + "," + (m.numfaces as string) + "]"
		)
		format "{\"frame\":%,\"particles\":%,\"meshes\":[%]}\n" t (source.numParticles()) (joined meshes) to:out
	)
	close out
	"particle_flow: " + (objects.count as string) + " objects"
)
