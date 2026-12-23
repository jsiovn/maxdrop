# Owner slots: the V-Ray renderer, the Skylight and the unlisted coordinates Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the reader resolves owner-held references it leaves empty today: a Checker's coordinates (block 0,
parameter 7) and the same unlisted coordinates of Bitmap, Gradient and Noise in 3ds Max 2020 files
(maxdrop-zuw.3), and the V-Ray renderer's image filter and a Skylight's sky color map in format-14000 files
(maxdrop-zuw.2).

**Architecture:** `ParamBlock2.from_chunk` takes an owner reference's slot from `0x0013`, else (no `0x0013`) from
`owner_slots.TABLE`. Findings (scratch survey over every fixture): a coordinates parameter (flags `0x8810300`,
type 18) is never listed in `0x0013`; its stored index is -1 in 82 of 85 Checkers (53 Bitmaps: 42, 7 Gradients: 5,
17 Noises: 15) and otherwise equals the owner's slot 0, which always holds the UVGen (Noise: the XYZGen). So it is a
reader gap, not a value 3ds Max makes on load. Fix: an owner reference a valid `0x0013` does not list falls back to
`owner_slots` under the same rule (-1, or a stale index when the owner holds one at the slot); a damaged `0x0013`
keeps the fallback off (it "only spoils the owner references"). Entries: Checker {7: 0}, Bitmap {14: 0}, Gradient
{19: 0}, Noise {12: 0} (from the stored indices); V-Ray renderer blocks 2 and 3 {185: 1} and Skylight block 0
{2: 2} (from the fixtures' `0x0013`). Dent's coordinates (procedurals, 1 block, stored -1) are left out: no stored
index witnesses the slot and the class has no rule or name.

**Tech Stack:** Python 3.11 syntax, plain `unittest`, no bpy in `maxdrop/reader/`.

---

### Task 1: Reproduce zuw.3 (bug) and fix it with its regression test (one commit)

**Files:**

- Modify: `maxdrop/reader/pblock.py` (from_chunk: `fixed` also with a valid `0x0013`; docstring)
- Modify: `maxdrop/reader/owner_slots.py` (four coordinates entries; docstring)
- Modify: `tests/unit/test_pblock.py` (new test class), `tests/unit/test_materials.py`
  (`test_owner_slots_match_the_fixtures`: the stored-index pids are checked against the stored indices, not
  `0x0013`)
- Modify: `docs/FORMAT.md` (the "missing from `0x0013`" sentence, the Open item of zuw.3)

- [x] **Step 1: Reproduction** (scratch probe over `maxdrop/reader`): corona_lights.max Checkers 478 and 632, block 0
  parameter 7 = `Reference(index=None)`; their owner's slot 0 = 476 / 630, class (0xC20, (0x100, 0)) UVGen.
- [x] **Step 2: Red test**: `CoordinatesOnFixtures` in test_pblock.py: corona_lights' two Checkers' parameter 7 is a
  reference to an object of (SC_UVGEN, STD_UVGEN), the owner's slot 0; and on every fixture, every Bitmap 14,
  Checker 7, Gradient 19 and Noise 12 resolves to the owner's slot 0 (UVGen / XYZGen). Run, see it fail.
- [x] **Step 3: Fix** in pblock.py and owner_slots.py; run the test, see it pass; run test_pblock, test_materials.
- [x] **Step 4: Corpus check** (local, results outside the repo, numbers only): scenes A/B/C under
  `C:\maxdrop_fixtures\oracle\m7gate\corpus\` read with the old and the new reader: how many owner references change,
  and that each changed one is a coordinates parameter now naming the owner's slot 0 of class UVGen / XYZGen.
- [x] **Step 5: Docs** (pblock / owner_slots docstrings, FORMAT.md), commit with `Bead: maxdrop-zuw.3`.

### Task 2: zuw.2 entries (code part)

**Files:**

- Modify: `maxdrop/reader/classids.py` (`SC_RENDERER = 0x0F00`, `VRAY_RENDERER`, name "V-Ray 5, update 2.1" as
  environment.max's class directory has it)
- Modify: `maxdrop/reader/owner_slots.py` (renderer {2: {185: 1}, 3: {185: 1}}, Skylight {0: {2: 2}})
- Modify: `tests/unit/test_materials.py` (`test_owner_slots_match_the_fixtures` also reads light and renderer
  owners' tables), `tests/unit/test_pblock.py` (a block of environment / environment_sky with the owner given a
  reference at the slot, blanked like format 14000, resolves to it: red without the entries)
- Modify: `docs/FORMAT.md` (the Skylight and renderer sentences)

- [x] **Step 1:** red test, entries, green, commit with `Bead: maxdrop-zuw.2`.
- [x] **Step 2:** the fixture of the bead's scope (a Skylight with a Bitmap sky color map in spherical environment
  mapping; V-Ray current with its default image filter) needs 3ds Max: blocked until 3ds Max ran. Re-entered with a
  GUI 3ds Max 2020: a new fixture `environment_owner` (`tools/fixtures/environment_owner.ms`; environment and
  environment_sky are kept as they are), sanitized, checked, oracle by `MaxDropOracle.dumpFile`; the fixture tables
  list it; `OwnerSlotsOfLightAndRenderer` reads its real references (targets and classes) instead of a planted one;
  the environment scripts' comments and FORMAT.md updated (commit `Add the environment_owner fixture ...`).

### Task 3: Clean up the diff

- [x] **Step 1:** Re-read `git diff 8f404d9..HEAD` in full.
- [x] **Step 2:** Remove narration comments, debug output, dead code and unrelated edits. (from_chunk's docstring named only a block without 0x0013: fixed)
- [x] **Step 3:** Tick these boxes and commit (`refactor: clean up maxdrop-zuw.2/zuw.3 diff`).

## Verification

- Red check: the new tests fail on the code without the fix (stash the source change, run, restore).
- `python -I -m unittest discover tests` -> OK; `python -I tools/lint.py` -> clean.
- `build.ps1 -Blender <5.2>` then `tests/smoke_register.py` and `tests/smoke_import.py` on Blender 5.2 (isolated
  profile) before the review; after the review fixes the full matrix 4.2.23 / 4.5.16 / 5.2 in parallel, one
  profile, scratch folder and log each.
- Re-run the Task 1 reproduction probe: parameter 7 of both Checkers names the UVGen.

## Results

- Task 1 red: 146 failures in test_pblock (the two corona_lights Checkers, 144 fixture maps, the table test); green
  after the fix (53 tests OK); test_materials OK after the coords pids join its stored-index list.
- Corpus (local, old vs new reader): A 170, B 221, C 36 owner references change, every one a coords parameter
  (Bitmap 14, Noise 12, one Checker 7) that was empty and now names the owner's slot 0, a UVGen / XYZGen; one NaN
  vector in B compares unequal to itself and is unchanged.
- Review (code-reviewer, 8f404d9..65dbe53): no Critical; Minor 1-6 fixed in b149980; Important 1 (no oracle value
  for a coords target) needs 3ds Max and an oracle layout change, recorded as a decision on zuw.3; Important 2 is
  zuw.2's fixture, below.
- After the fixes: plain tests Ran 2520, OK (skipped=12); lint clean; build exit 0; Blender 4.2.23, 4.5.16 and 5.2.0
  in parallel (own profile and logs each): smoke_register SMOKE PASSED, smoke_import IMPORT PASSED (263 COUNTS
  lines, equal on all three), tests/blender/run.py FIXTURES PASSED, every exit 0.
- zuw.3 closed. zuw.2 blocked on its 3ds Max fixture (Task 2 Step 2): no 3ds Max runs here.
- zuw.2 re-entry: red (base 8f404d9 + the new test_pblock.py and fixture): 6 failures, all environment_owner
  (OwnerSlotsOfLightAndRenderer 3, OwnerSlotsOnFixtures 3); plain tests Ran 2520, OK (skipped=12); lint clean; build
  exit 0; Blender 5.2: SMOKE PASSED, IMPORT PASSED (266 COUNTS lines), FIXTURES PASSED.
- zuw.2 review (code-reviewer, 8f404d9..e3a3993): no Critical, no Important; Minor 1-4 (comment wrap and why,
  environment_owner named in owner_slots / classids comments and FORMAT.md) fixed in `Address review of
  maxdrop-zuw.2's fixture`; Minor 5 (a lead for the Bitmap-coordinates open item) and 6 (the oracle does not dump a
  light's map or the renderer's filter: the test's class check ties them) left as they are.
- After the fixes: lint clean; plain tests Ran 2520, OK (skipped=12); build exit 0; Blender 4.2.23, 4.5.16 and 5.2.0
  in parallel (own profile and logs each): SMOKE PASSED, IMPORT PASSED (266 COUNTS lines, equal on all three),
  FIXTURES PASSED, every exit 0. zuw.2 closed.
