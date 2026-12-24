# Release 1.3.0 (maxdrop-zuw.4.24) Implementation Plan

> **For agentic workers:** Use subagents when appropriate to implement this plan. Steps use checkbox (`- [ ]`)
> syntax for tracking.

**Goal:** ship milestone M8 (`maxdrop-zuw`) as MaxDrop 1.3.0: version bump, one CHANGELOG section true for 1.3.0
against the shipped 1.2.0, and SUPPORT.md true for 1.3.0.

**Architecture:** docs and the manifest only. No code change unless a check below fails because of a delivered
bead (then a small fix commit naming that bead, else this bead is blocked).

**Tech Stack:** Blender extension manifest, Markdown docs, build.ps1, Blender's extension repository.

---

## Findings before the change

- The gate `maxdrop-zuw.4.23` is closed with the answer yes; its one accepted miss is the cylinder CoronaLight, which
  CHANGELOG.md and SUPPORT.md already state. No bead of the part was cut. `<BASE>` = `4969ff1`.
- `## [Unreleased]` holds a line for every user-visible change of the add-on since `v1.2.0`, but the Light Strength
  tooltip (`maxdrop-zuw.4.32`). The owner slots of `maxdrop-zuw.2`, `.3` and `.4.1` change no import of a kind 1.2.0
  made, so they need none. Its comparisons with 1.2.0 were checked against `v1.2.0`'s SUPPORT.md and light issues.
- Said twice in it: that a VRaySky or the environment is only seen under the Scanline Renderer; that the GI override
  or a Skylight does not light the scene in the EEVEE of Blender 4.2 and 4.5.
- `docs/SUPPORT.md`, four places name 1.2.0 as the current version: the header; the end of the "From ..." sentences;
  the material parity sentence (the gate: 214 of 214 and 220 of 220 again); the timing line (the gate: 18.2 s and
  1.48 GB, 21.2 s and 1.42 GB).
- README.md, `site/index.html` and `site/vi.html` name no version (`{{version}}` tokens): nothing to change there.
  The 1.2.0 of FORMAT.md and BASELINE.md is history.
- Not in this bead: `tools/baseline.py` and first_open (the gate measured).

## Tasks

### Task 1: Release docs and the manifest

**Files:** `maxdrop/blender_manifest.toml`, `CHANGELOG.md`, `docs/SUPPORT.md`, this plan.

- [x] **Step 1:** `maxdrop/blender_manifest.toml`: `version = "1.3.0"`.
- [x] **Step 2:** `CHANGELOG.md`: `## [Unreleased]` -> `## [1.3.0] - 2026-12-24`, a new empty `## [Unreleased]` above
  it. The first bullet's Scanline sentence names a VRaySky too and the VRaySky bullet's goes; the EEVEE sentence of the
  overrides' bullet names a Skylight (next line) too and the Skylight bullet's goes; a line under Changed: "Import
  options: the tooltip of Light Strength says that it scales the World too, and that 1 gives Corona's brightness."
  (1.2.0 already scaled a dome's World: only the text changed). Nothing else is re-wrapped; every class, number and
  refusal named today stays named (`git diff --word-diff`).
- [x] **Step 3:** `docs/SUPPORT.md`, the four places:
  - the header: "This page describes version 1.3.0.";
  - after the 1.2.0 sentence: "From 1.3.0 a scene's environment becomes its World (the background color, a map in
    spherical mapping, a VRaySky or CoronaSky, V-Ray's overrides, Corona's own environment and overrides, a Skylight
    under the Scanline Renderer), a VRaySun has the strength and color of its height above the horizon, CoronaLight and
    CoronaSun arrive as lights and Corona's exposure as the scene's view exposure, each within the limits of its row
    below; a dome light's Bitmap turns the World by its U offset too, and a TurboSmooth or MeshSmooth on a primitive or
    an Extrude smooths 3ds Max's polygons.";
  - the parity sentence: "From 1.0.2 to 1.3.0, which read both ...";
  - the timing line: "about 18 s and 1.5 GB, and 21 s and 1.4 GB (..., 1.3.0 on an Intel i5-9400)".
- [x] **Step 4:** Commit `Release 1.3.0` (Bead: maxdrop-zuw.4.24).

### Task 2: Clean up the diff

- [x] **Step 1:** Re-read `git diff 4969ff1..HEAD` in full.
- [x] **Step 2:** Remove narration, debug output and edits unrelated to this bead. Clean.
- [x] **Step 3:** Tick these boxes and commit. Nothing to remove -> tick and write "clean" next to Step 2.

## Verification

Run from the repository root. `S` = this session's scratchpad. `B52` = the installed 5.2, `B42` / `B45` = the portable
4.2.23 / 4.5.16 (paths: this machine's setup, never committed). Before the review: 1 to 3, and 4 and 5 on 5.2. After the
review's fixes: all of it, 4 and 5 on the three versions.

1. D1: `python -I -m unittest discover tests` -> `OK` (12 skips, as at the gate), or the same files split over several
   runs side by side with `test_perf.py` alone (every file covered, the sums 2823 tests and 12 skipped);
   `python -I tools/lint.py` -> `All checks passed!`.
2. The Publish workflow's CHANGELOG guard, in Git Bash; read `release_notes.md`, the release's public text:

   ```bash
   VERSION=1.3.0
   awk -v v="$VERSION" 'index($0, "## [" v "]") == 1 { on = 1; next } on && /^## \[/ { exit } on { print }' \
     CHANGELOG.md > "$S/release_notes.md"
   grep -qF "## [$VERSION]" CHANGELOG.md && grep -q '[^[:space:]]' "$S/release_notes.md" && echo GUARD OK
   ```

   Pass: `GUARD OK`; the only heading of the version is `## [1.3.0] - 2026-12-24`.
3. L1: `powershell -ExecutionPolicy Bypass -File build.ps1 -Blender <B52>` -> exit 0,
   `Built ...\dist\maxdrop-1.3.0.zip, ...`; `python -I tools/check_zip.py dist/maxdrop-1.3.0.zip` again -> exit 0;
   `dist/index.html` and `dist/vi.html` show 1.3.0 and the date of the section.
4. D2, D3 and the fixtures: `tests/smoke_register.py` -> `SMOKE PASSED`, `tests/smoke_import.py` (no arguments: every
   `tests/fixtures/*.max`) -> `IMPORT PASSED`, `tests/blender/run.py` -> `FIXTURES PASSED`, each with a profile of its
   own (`BLENDER_USER_RESOURCES`), `--background --factory-startup --python-exit-code 1`, exit 0, no `FAIL` line; the
   `COUNTS` lines identical on the three versions. Report the patch versions actually run.
5. D6, adapted (install the released 1.2.0, upgrade to this build):
   - `gh release download v1.2.0 --pattern "maxdrop-1.2.0.zip" --dir $S/rel` (the released zip, never rebuilt; its
     SHA-256 equal to the release asset's digest `c27cc2bb...`; no tag fetched or pushed); `<B52> --factory-startup
     --command extension server-generate --repo-dir $S/rel` -> `index.json` beside it.
   - `$S/v2` = a copy of `dist/index.json` and `dist/maxdrop-1.3.0.zip`.
   - Per version its own served folder (filled from `$S/rel`), free port and `http.server` started with the real
     interpreter, its id kept per version; a fresh profile; then the D6 `upgrade.py` of the skill with `OLD=1.2.0`,
     `NEW=1.3.0` (`--online-mode`, `update.REPO_URL` pointed at the local index, `check_updates()` then
     `update._upgrade(index)`), `ROOT` as a sixth argument after `--`, with two additions. Before the upgrade it
     imports `environment_vray_color` (1.2.0 keeps the scene's World: the red check) and `vray_dome` (a World: 1.2.0's
     World modules are then loaded). After it, `environment_vray_color` gives the World "Environment" with a light of
     its background color, the report has the line "World: the background color, in place of ...", `sys.modules[module
     + ".build.world"]` (loaded by 1.2.0) lies in the installed package's folder and has `make_split_world`, new in
     1.3.0, and `environment_dome`, which needs it, gives a World of a dome and the background color.
   - Pass: `UPGRADE PASSED` on each, no `FAIL`, no traceback.
6. Cleanup: the servers stopped by their kept ids (no `Listen` entry left), scratch folders removed.

Success: every check above passes on every version; anything else is a failure, reported as such.
