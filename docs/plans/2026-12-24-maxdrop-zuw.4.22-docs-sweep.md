# M8 docs sweep Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** docs/SUPPORT.md, README.md, the two site pages, docs/FORMAT.md's "Open" and CHANGELOG.md give one true
account of what the branch `epic/maxdrop-zuw.4` imports at 41b42b7.

**Architecture:** Docs only, one false sentence of a docstring, and phrases pinned in tests/test_site.py. No rule, no
test logic, no fixture. Text is edited in place: no neighbor is re-wrapped or moved. The version line and the "From
1.3.0" sentence of SUPPORT.md are the release bead's (maxdrop-zuw.4.24).

**Tech Stack:** Markdown, HTML (two pages kept in step by `tests/test_site.py`), a Python docstring.

---

## What was found (bead contract against the files at 41b42b7)

- Every feature bead (maxdrop-zuw.4.8 to .4.21) is closed "Completed", none cut. The open ones (.4.25 to .4.30)
  measure or check what is imported: their rows stay "not measured" with the fallback, not "Not yet".
- SUPPORT.md: each bead wrote its row. Missing: a row for the exposure control; "What comes next" item 2 announces
  what has shipped; the trust paragraph says lights are checked against V-Ray only; the dome row does not name a
  Bitmap's offset, tiling and angle (`DOME_PLACEMENT`, a line in the report).
- README.md, site: "Corona lights, the sky and Skylight" stand under "not yet"; the World is the dome light's only; the
  view exposure a VRayPhysicalCamera's only; Light Strength is said to scale lights only (it scales the World too,
  `pipeline._make_world`) and to match V-Ray only (Corona is matched at 1).
- FORMAT.md "Open": the items the contract names as closed are gone already (grep below). Missing: what the notes of
  maxdrop-zuw.4.5, .4.9, .4.12 to .4.16, .4.18 to .4.20 leave open. The VRayLight item contradicts the chapter (the
  dome's parameters and a scaled sphere are measured there).
- `convert/lights/__init__.py`: "the rays it leaves go to the environment's background" is false since
  maxdrop-zuw.4.9 (its map, a sky) and .4.10 (an override that serves them).

## Tasks

### Task 1: docs/SUPPORT.md

- [x] Audit: every "measured" of this part's rows has its number under a FORMAT.md heading that cites a bead (the
      table goes into the closeout note); a row that says more is corrected.
- [x] Trust paragraph: lights checked against V-Ray 5.2 and Corona 12.
- [x] Dome row: a Bitmap's offset, tiling and angle.
- [x] New row "Exposure control" below Corona's exposure: Not yet, no line in the report, what the import then lacks;
      the Cameras row points to it.
- [x] "What comes next" item 2: the exposure control and the lines the part left.
- [x] Commit.

### Task 2: README.md

- [x] Intro quote, Lights bullet, a World bullet, Cameras bullet, "Not yet" paragraph, the Light Strength option.
- [x] Commit.

### Task 3: site/index.html, site/vi.html, tests/test_site.py

- [x] Pins first: the new phrases in the needle lists of both pages, the outdated ones in the "gone" lists; run
      `python -I -m unittest discover tests -p test_site.py`: FAILED on the two tests.
- [x] Both pages alike: the status paragraph, "Lights and cameras", a new "Environment" item, "Some lights" ->
      "Some light and camera settings", Light Strength. Blender's labels stay English on vi.html.
- [x] The same command: OK. Commit.

### Task 4: docs/FORMAT.md "Open", the docstring

- [x] `grep` of `bg.source`, `0x9005`, Photographic, Reinhard, Filmic below "## Open": only `bg.source` 3 is left.
- [x] VRayLight item corrected; an item for the daylight (VRaySun, VRaySky) and Blender's Sky Texture; the additions to
      the environment's and Corona's items. A section that ends in "Not measured" is pointed to, not copied.
- [x] The docstring's sentence.
- [x] Commit.

### Task 5: CHANGELOG.md

- [x] Merge the background color and the environment map, and the two CoronaLight lines; no new fact, the others stay.
- [x] Commit.

### Task 6: Clean up the diff

- [x] **Step 1:** Re-read `git diff 41b42b7..HEAD` in full.
- [x] **Step 2:** Remove edits unrelated to this bead, claims no source backs, doubled statements.
- [x] **Step 3:** Tick and commit.

## Verification

From the repository root, `S` the session's scratch folder, `B52`, `B42`, `B45` the three Blenders.

- `python -I -m unittest discover tests` -> OK; `python -I tools/lint.py` -> All checks passed!
- `build.ps1 -Blender <B52>` -> exit 0, `dist/` holds the zip, index.json, index.html and vi.html.
- `git diff --name-only 41b42b7..HEAD` -> the contract's files, tests/test_site.py and this plan.
- The docstring changed, so the Blender runs of `build-and-test`: `tests/smoke_register.py` SMOKE PASSED,
  `tests/smoke_import.py` IMPORT PASSED, `tests/blender/run.py` FIXTURES PASSED; 5.2 before the code review, 4.2.23,
  4.5.16 and 5.2 side by side after its fixes, each with its own profile and log.
- `git diff 41b42b7..HEAD -- maxdrop` shows docstring lines only.

**Success criteria:** all of the above, and no statement of the six documents contradicts another or the code.
