# Changelog

## Unreleased

- Add Windows RecompLauncher setup/start, named dump/update/DLC/key inputs, video
  settings, save backups and logs, with a portable release packaging script.
- The new release entry point keeps all player data in `recompdata` (or
  `RECOMPLAUNCHER_DATA` / `--data`). Existing development paths are unchanged;
  restore an existing save backup through RecompLauncher when moving to this entry
  point. No automatic copying of old saves or settings occurs.
