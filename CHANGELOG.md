# Changelog

## Unreleased

- Add Prepare Shaders and a no-gameplay native preparation mode, adapting the
  Splatoon 2 asset scanning/cache workflow to S3's Zstandard containers and
  renderer. Keep shader compatibility separate from input/audio changes, retain
  compiler constants and compute stage metadata, checkpoint completed driver
  work, and report partial coverage without marking failed preparation complete.
- Validate cached SPIR-V instruction boundaries and execution models, retaining
  invalid entries separately when rebuilding them.
- Translate TLD4.PTP's four signed XY gather offsets, including array and
  depth-compare forms, instead of rejecting these shaders during preparation.
- Add fixed-cbuf surface loads/stores and integer image atomic ADD, NVN image
  table bindings, typed storage-image views and compute format variants. Add
  multisample TLDS/TXQ and AL2P/indexed IPA translation. Validate translated
  operations with offscreen Vulkan image readback tests.

- Add a standalone Skip Tutorial button and `--skip-tutorial` save action for
  v12.0.0. Verify the player's image and save checksum, preserve cipher format
  and all progress except the opening completion flag, back up the original,
  and replace atomically. Refuse edits while the game is running.

- Run Windows player builds at normal process priority; keep idle priority as
  an explicit diagnostic option. Respect the OS VRAM budget before placing
  optional resources in device-local memory, and record renderer timings in
  player logs for warm-scene performance diagnosis.
- Correct auxiliary audio capacity, planar channel layout, buffer resets and
  bounded return writes to match the v12 SDK. Preserve dry audio when guest DSP
  returns saturated/corrupt blocks rather than clipping the entire output.
- Make dynamic resolution Off suppress type-0 intra-frame timing feedback.
  This is a compatibility policy for the backend's CPU-based GPU clock, not
  a game executable patch. Precise samples-passed queries remain unchanged.

- Player packages now include the matching native program and app-local CRT DLLs.
  Setup imports the player's dump and verifies decoded main/SDK images without
  code lifting, Ninja, Clang or a C++ toolchain download. Source compilation remains
  an explicit developer option, with no silent fallback.

- Speed up first-time lifting with RAM-bounded worker processes and worklist
  register-state analysis, keeping generated output equivalent. Retain verified
  per-file checkpoints and completed imports after cancellation. Show real lift
  and compiler counts/estimates, and separate generation compatibility from
  changes to unrelated build tools.

- Add standalone Windows setup/settings, controller navigation, SDL3 gamepad
  input, key/button remapping, focus handling and a confirmed in-game quit action.
- Follow RecompLauncher Big Picture fullscreen preferences, show host controller
  labels in the runtime menu, preserve commented settings, and honor portable.txt.
- Bundle LLVM and offer a private Microsoft C++ toolchain download after explicit
  license acceptance, without administrator or global environment changes.
- Connect the Recomp Achievements SDK to bounded guest-memory banks and frame/save
  hooks. Actual game achievement sets and Beaten/Mastered rules remain unvalidated.

- Add Windows RecompLauncher setup/start, named dump/update/DLC/key inputs, video
  settings, save backups and logs, with a portable release packaging script.
- The new release entry point keeps all player data in `recompdata` (or
  `RECOMPLAUNCHER_DATA` / `--data`). Existing development paths are unchanged;
  restore an existing save backup through RecompLauncher when moving to this entry
  point. No automatic copying of old saves or settings occurs.
