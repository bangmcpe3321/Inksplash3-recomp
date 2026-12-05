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
- Nine asset-free setup tests pass: raw/compressed NUP hashes, corrupt tables and
  traversal, embedded update plus all DLC, exact-build refusal, current receipts
  without the original copy, retained auxiliary inputs, lock release/concurrency,
  portable child paths/environment, and preserving player inputs placed in scratch.
- All 16 native Windows build/shader/input/mutex/DLC tests pass with Visual Studio
  Clang and Vulkan SDK 1.4.363.1 configured.
- Built and published the self-contained .NET 8 Windows entry point. Its packaged
  Python imports Capstone 5.0.9, Zstandard and LZ4 without host Python packages.
- Compiled all native Vulkan runtime objects from the packaged source using its
  bundled Python, Ninja, Opus library and Vulkan SDK files, with preinstalled
  Visual Studio Clang. This caught and corrected omitted Opus headers in packaging.
- Ran the packaged entry point **with no new arguments** against an empty data
  folder: it exited 1 with setup instructions, without starting gameplay. `--help`
  exited 0. Existing native development startup code was not changed.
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
  native game have no self-updater or first-start dependency download.

The private work tree keeps detailed build/import logs and the locally produced
portable archive. Game content, keys, generated code and saves are excluded from
the source commits and release archive. Packaging includes `recomplauncher.json`
at the archive root next to the stable program.

Not tested: a clean machine's full first-time game compilation, actual
RecompLauncher desktop/Big Picture Play, native gameplay after this integration,
physical controller/mouse input, real XCI import, Linux, macOS, AppImage, Proton,
Steam Deck, Flatpak and achievements. The inherited Linux GUI updater guard was
reviewed in source but that GUI was not built here.

See [the integration report](RECOMPLAUNCHER.md#standards-report) for remaining
standards improvements and developer account instructions.
