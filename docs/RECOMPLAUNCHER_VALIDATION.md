# RecompLauncher validation, 2026-12-05

This is a Windows x64 integration check, not a gameplay compatibility claim.
No player-controlled game was started, stopped or scripted during this work.

- Downloaded and read the complete current `ADD-SUPPORT.md`, `DEVELOPERS.md`,
  `SETUP-INPUTS.md`, schema, examples and Flatpak guidance from
  <https://github.com/elripalda/RecompLauncher/tree/main/docs>.
- Confirmed the target repository is public, not archived, and had no prior closed
  RecompLauncher support pull request. No existing manifest or binary release was
  present to preserve. The live catalog had no matching repo entry.
- Validated `recomplauncher.json` with Python `jsonschema` against the downloaded
  current upstream schema. No invented dump sizes or CRC32 values are present.
- Two new prebuilt tests verify that player preparation never invokes lifting,
  compilation or compiler downloads; images must match the native bundle; corrupt
  or absent native files fail without silently selecting source compilation. The
  source-build benchmarks below remain historical developer-path checks.
- Seventeen asset-free setup tests pass: raw/compressed NUP hashes, corrupt tables and
  traversal, embedded update plus all DLC, exact-build refusal, current receipts
  without the original copy, retained auxiliary inputs, lock release/concurrency,
  portable child paths/environment, and preserving player inputs placed in scratch.
  The Windows standards pass also checks preservation of comments/user settings,
  Big Picture override behavior, no toolchain fetch without accepted license, and
  relocatable private compiler/CRT paths reaching the game process.
  A simulated canceled lift followed by retry imports the game only once and does
  not publish a false completed-build receipt.
  Worker-budget and low-memory guard tests verify that 8 GiB available RAM selects
  three workers on a 12-thread CPU, low RAM selects one, and the stop targets only
  the exact owned build PID/tree.
- All 17 native Windows build/shader/input/mutex/DLC tests pass with Visual Studio
  Clang and Vulkan SDK 1.4.363.1 configured.
- Built the self-contained .NET 8 Windows entry point, including standalone
  WinForms setup/settings and controller navigation. This is local .NET publish,
  not publication to GitHub. Its packaged Python imports Capstone 5.0.9, Zstandard,
  LZ4, portablemsvc.controller and the pure Python MSI extractor without host packages.
- Compiled all native Vulkan runtime objects from the packaged source using its
  bundled Python, Ninja, Opus library and Vulkan SDK files, with preinstalled
  Visual Studio Clang. This caught and corrected omitted Opus headers in packaging.
- The initial CLI package returned setup instructions against empty data. In the
  Windows standards pass, no-argument standalone startup now opens the setup UI;
  `--cli` preserves windowless behavior, and `--init-settings` creates commented
  defaults without preparing or starting a game. No game was launched for this check.
- Packaged `--prepare --data=PATH` against a current disposable receipt returned
  `progress 1 Already built` / exit 0 without an original-copy prompt or game launch.
- The real supplied Battle Boosting Bonuses NSP passed the LibHac/CNMT/content
  hash and extraction path, producing catalog index 100 and its marker file.
- The real base/update NSP import produced main and SDK files whose decompressed
  images and JSON metadata match the existing verified v12.0.0 work tree byte for
  byte, using the packaged Python/NSO decoder.
- The full base/update merge completed successfully: 22,865 RomFS files totaling
  10,060,103,983 bytes, matching the existing verified merge. Params and the native
  heap table match byte for byte; temporary encrypted archive copies were removed.
- The portable archive passed CRC, manifest/path, required-header and private-data
  exclusion checks using `scripts/check-recomplauncher.py`.
- The inherited Linux GUI has one update-check path and its button; both return
  the RecompLauncher-managed message under `RECOMPLAUNCHER=1`. The new setup and
  native game have no self-updater. The optional private C++ toolchain download
  requires the player's Microsoft license acceptance; installed tools need no download.
- Compiled all 55 native runtime/SDK objects from the standards package with
  bundled LLVM, Python, Ninja, Vulkan files and Opus. PATH was isolated from
  installed developer tools; a private env.json fixture referenced this PC's
  existing C++/Windows SDK headers and libraries. No guest executable was produced
  by this runtime-only probe. No Microsoft SDK was downloaded or license accepted.
- Rebuilt the full private native executable (648 generated objects, 55 runtime/SDK
  objects) after the input, portable-path, menu and achievement changes.
- The setup-speed pass adds three synthetic lift tests: single/multiple worker
  output equivalence, cache reuse and corruption/input-change invalidation,
  interrupted final publication, and worklist register-state analysis against the
  original full-scan algorithm over randomized cyclic/disconnected control flow.
- A representative eight-TU private game lift, including synthesized cold-fragment
  entries from the slow region, took 72.62 seconds with the original single-core
  generator and 24.76 seconds with the new four-worker generator (2.93x). All C++
  files and the coverage report match exactly. This is a lift benchmark, not a
  measurement of a full fresh import/build or a promise that total setup is 2.93x faster.
- Three concurrent compiler probes on representative generated files completed
  in 152.75 seconds; per-process peak working sets were 1.430, 0.587 and 0.597 GiB,
  with at least 6.692 GiB available system RAM during the probe. These samples
  inform the worker budget but do not establish a maximum for every generated TU.
- A synthetic Windows named-pipe test compiles the real SDK and game bridge and
  passes: inactive without RL_SESSION, hello, scripted-input Casual notification,
  bounded main/heap reads, rule unlock, leaderboard start/submission, rich presence,
  save-loaded notification and shutdown. It has no game/save/account input and
  never connects to the real launcher or awards player achievements.

The private work tree keeps detailed build/import logs and the locally produced
portable archive. Original game images, assets, dumps, keys, generated C++ and
saves are excluded from source commits and release archives. The prebuilt player
archive includes the already-compiled native game executable and app-local CRT DLLs. Packaging includes `recomplauncher.json`
at the archive root next to the stable program.

Not tested: a fresh licensed Microsoft toolchain download, a clean machine's full
first-time game compilation, visual/physical controller operation of the setup UI, actual
RecompLauncher desktop/Big Picture Play, native gameplay after this integration,
physical controller/mouse input, real XCI import, Linux, macOS, AppImage, Proton,
Steam Deck, Flatpak and a real game achievement/Beaten/Mastered set. The inherited Linux GUI updater guard was
reviewed in source but that GUI was not built here.

See [the integration report](RECOMPLAUNCHER.md#standards-report) for remaining
standards improvements and developer account instructions.
