# RecompLauncher support

The portable **Windows x64** release uses the same `Inksplash3.exe` for setup and
Play. The release contains the runtime/recompiler source, Python, Ninja, Opus,
Vulkan headers/libraries and the .NET host. Game code, images, assets, keys and
saves are not shipped. The first setup builds game-specific code locally, which
can take hours. Visual Studio C++ Build Tools with Clang and the Windows SDK must
already be installed. Setup does not install software, download tools, request
administrator access or update itself.

## Player setup

1. Extract the complete Windows zip, or install it through RecompLauncher.
2. Pick your own Splatoon 3 dump. `.nup` is preferred: no keys are needed, and its
   bundled update and DLC are imported together. A merged folder with `exefs/`
   and `romfs/` is also accepted. The final main **and SDK** build IDs must match
   v12.0.0, not merely its file name or advertised version.
3. For an encrypted base NSP/XCI, also pick the full v12.0.0 update NSP and your
   own `prod.keys` and `title.keys`. Optional Battle Boosting Bonuses, Inkopolis
   and Side Order NSPs have separate rows. Keys are passed by path, used only for
   this import, and neither logged nor kept in the build.
4. Run Set Up. Later Play starts the prepared game directly. Current setup returns
   `progress 1 Already built`; runtime updates reuse the retained dump and lift.

The measured v12.0.0 NSO build IDs are:

| Module | Build ID |
| --- | --- |
| main | `6cbb16698653e1af3c3a7602164819bb3750866b000000000000000000000000` |
| sdk | `6a0a2600867712cd6f6c4dec53ae0d9ce80db08a000000000000000000000000` |

Only complete packages are supported; NSZ/XCZ, delta updates and other revisions
are not accepted. The game check lists verified title IDs, and the setup performs
the exact NSO build check after decryption. No `dumps` CRC/size values were added:
no matching Redump/No-Intro values have been established. XCI import follows the
secure HFS0 partition, but a real XCI has not been tested.

Direct use of the new entry point supports the same options:

```powershell
.\Inksplash3.exe --prepare --game="D:\My dumps\Splatoon3.nup"
.\Inksplash3.exe
```

`--data=PATH` selects one portable root; `RECOMPLAUNCHER_DATA` otherwise selects
it, falling back to `recompdata` beside this new entry point. Without a completed
setup, running it with no arguments gives setup instructions and exits. Existing
native development binaries and `scripts/run-windows.py` keep their behavior.

## Data and cancellation

Every player-created path is beneath the chosen data root:

| Manifest path | Writer / purpose |
| --- | --- |
| `game/` | Verified retained ExeFS/RomFS and separate DLC trees |
| `cache/build/` | Generator, Ninja, compiler outputs and private executable |
| `cache/runtime/` | Native current directory; relative shader/debug cache files |
| `userdata/save/` | Native save mount, using `TOTK_USERDATA` |
| `recomp_settings.ini` | Existing native settings loader and RecompLauncher |
| `logs/` | Last ten native run logs; setup output is also captured by RecompLauncher |
| `prepared.json` | Published only when all build outputs are present |

An OS file lock prevents simultaneous setup/play and releases when a process dies.
An interrupted import has no completion receipt. The next setup discards only its
known `importing` scratch directory; retained content is replaced after validation.
Interrupted generation is regenerated before compilation. No directory lock can
strand setup after RecompLauncher cancels its process tree. Settings changes do
not invalidate the generated code or require another import.

There is no legacy path in the manifest and no automatic save migration. Existing
development saves stay where they are; restore an existing backup through the
launcher's Saves feature when moving to this new portable entry point.

The inherited Linux GUI's update check and button are disabled when
`RECOMPLAUNCHER=1`; the native runtime and new setup have no self-updater. Packaging
downloads dependencies at maintainer build time only. The new portable package is
Windows-only. No Linux/macOS release, AppImage, Proton or Steam Deck compatibility
is claimed by this integration, so its manifest names only the Windows program.
The retained Linux development workflow is not a portable release.

## Packaging

```powershell
python scripts/package-windows.py --out D:\release-work --version v0.1.0-preview `
  --dotnet D:\tools\dotnet\dotnet.exe `
  --opus-lib D:\work\deps\opus-install\lib\opus.lib `
  --vulkan-sdk C:\VulkanSDK\1.4.363.1
```

Use a .NET 8 SDK. The script publishes a self-contained host, bundles pinned
Python dependencies and tools, copies the manifest to the archive root beside
`Inksplash3.exe`, and writes `Inksplash3-VERSION-Windows-x64.zip` plus its SHA256.
Keep experimental builds as GitHub pre-releases; creating a local archive does not
publish a release. `recompdata` must never be packed.

Validate before publishing, with `jsonschema` installed in the maintainer's Python:

```powershell
python scripts/check-recomplauncher.py --schema D:\reference\recomplauncher.schema.json `
  --archive D:\release-work\Inksplash3-v0.1.0-preview-Windows-x64.zip
python -m unittest discover -s scripts/launcher -p test_setup.py -v
```

## Standards report

Added: named game/update/DLC/key inputs, portable setup/start, INI settings,
save/log/cache paths, actions, a repeatable portable packaging script and the
theme-aware README badge. Source, manifest, packaging and badge use separate
commits, as requested by the upstream guide.

Validation records and explicit remaining test limits are listed in
`RECOMPLAUNCHER_VALIDATION.md`. No first-use download or self-update occurs during
setup/play. The catalog was checked by repository name; no matching listing was
found, so the badge links to the RecompLauncher home page.

Remaining standards improvements:

- **Portable native compiler (large):** setup still needs preinstalled Visual
  Studio C++ tools; bundling a properly licensed compiler/linker environment would
  remove that first-install requirement.
- **Linux and macOS packages (large):** build portable libraries and test native
  setup/play before adding those programs to this manifest. Flatpak setup cannot
  depend on host programs; Steam Deck and Proton remain untested.
- **Standalone copy picker (medium):** the release entry point accepts paths;
  standalone players currently use command-line setup rather than a controller UI.
- **Controller completion (large):** full gameplay, controller-driven setup/quit,
  remapping, background input handling and SDL3 need a dedicated input pass.
- **Big Picture integration (medium):** fullscreen defaults and player-specific
  button glyphs do not yet use `RECOMPLAUNCHER_MODE` / `RECOMPLAUNCHER_PAD`.
- **More readable settings (small):** the existing INI format is retained and the
  supported video settings are exposed; document all remaining runtime options
  and provide commented standalone defaults without replacing user settings.
- **`portable.txt` (small):** the new entry point is already portable, but native
  development binaries do not implement this marker.
- **Recomp Achievements (large):** integrate achievements, Beaten/Mastered status
  and leaderboards after gameplay behavior is stable:
  <https://github.com/elripalda/RecompAchievements>.
- **Tagged public binaries (small after testing):** attach the portable archive to
  a GitHub pre-release. No public release has been published by this change.

Uncertainty: real XCI import and fresh compilation on a clean player's machine
need further validation. Requirements are stated rather than treated as tested.

Claim the project with a free developer account at <https://recomplauncher.com/dev>.
GitHub sign-in finds your repositories; after approval the page shows the Verified
developer badge and provides page/art editing, statistics, player reports/logs and
faster release discovery.
