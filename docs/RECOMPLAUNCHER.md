# RecompLauncher support

The portable **Windows x64** release uses the same `Inksplash3.exe` for setup and
Play, and includes an **already-built native program** plus app-local C++ runtime
DLLs. Players do not lift code, run Ninja/Clang, install Visual Studio, or download
a compiler. Setup imports the player's own v12.0.0 dump, decodes main/SDK memory
images and verifies their hashes against `native-build.json`, then installs the
native program into the private cache. Original NSO images, ROM assets, dumps,
keys and saves are not included in the archive. The native executable contains
the compiled game functions, as in the Splatoon 2 packaging approach.

Python is bundled for import coordination and image decoding; it is not a request
to install system Python. Importing/decrypting large packages still takes time,
but the multi-hour CPU lift/build is absent from normal player setup. There are
no administrator, registry, global PATH or self-update changes.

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
4. Run Set Up. No C++ compiler option is needed. Later Play starts the prepared
   native game directly. Current setup returns `progress 1 Already built`;
   runtime updates reuse the retained dump and decoded images.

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
it, falling back to `recompdata` beside this new entry point. Running it with no
arguments outside RecompLauncher opens the standalone copy picker/settings window.
Its shoulders move focus, D-pad navigates, bottom button selects and right button
goes back. Native Windows pickers remain available to keyboard/mouse users.
`--cli` selects command-line Play; `--prepare` is always windowless. Unprepared CLI
Play gives setup instructions and exits. Existing development paths remain the
default for native development binaries and `scripts/run-windows.py`.

For RecompLauncher's local-build check, choose the **extracted portable release
folder containing Inksplash3.exe and recomplauncher.json**, not the source checkout.
The source folder intentionally contains no executable. Save paths appear after
the first settings initialization/game save; missing-save notices before then
are expected. Choosing this folder remains a manual player action.

## Data and cancellation

Every player-created path is beneath the chosen data root:

| Manifest path | Writer / purpose |
| --- | --- |
| `game/` | Verified retained ExeFS/RomFS and separate DLC trees |
| `cache/build/` | Decoded main/SDK images, native program and its runtime DLLs |
| `cache/runtime/` | Native current directory; relative shader/debug cache files |
| `cache/toolchain/` | Developer source-build option only; unused for player packages |
| `userdata/save/` | Native save mount, using `TOTK_USERDATA` |
| `recomp_settings.ini` | Existing native settings loader and RecompLauncher |
| `controls.ini` | Remappable PC keys and SDL3 gamepad buttons |
| `logs/` | Last ten native run logs; setup output is also captured by RecompLauncher |
| `prepared.json` | Published only when all build outputs are present |

An OS file lock prevents simultaneous setup/play and releases when a process dies.
An interrupted import has no completion receipt. The next setup discards only its
known `importing` scratch directory; retained content is replaced after validation.
Successful imports have a separate `imported.json` receipt, so canceled preparation
does not decrypt/copy the game again. Native files and decoded images are verified
before a new `prepared.json` is published. Missing/corrupted bundles fail with an
extract-again message; they never silently fall back to a multi-hour source build.
Settings changes do not require another import or image decode. The source-build
resume and RAM controls below apply only to the explicit developer workflow.

There is no legacy path in the manifest and no automatic save migration. Existing
development saves stay where they are; restore an existing backup through the
launcher's Saves feature when moving to this new portable entry point.

The inherited Linux GUI's update check and button are disabled when
`RECOMPLAUNCHER=1`; the native runtime and new setup have no self-updater. Packaging
downloads bundled dependencies at maintainer build time. Player preparation does
not download a compiler. The portable package is
Windows-only. No Linux/macOS release, AppImage, Proton or Steam Deck compatibility
is claimed by this integration, so its manifest names only the Windows program.
The retained Linux development workflow is not a portable release.

## Packaging

```powershell
python scripts/package-windows.py --out D:\release-work --version v0.3.0-preview `
  --dotnet D:\tools\dotnet\dotnet.exe `
  --native-exe D:\work\build-vk\inksplash3.exe `
  --native-images D:\work\img `
  --crt-dir "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Redist\MSVC\14.51.36231\x64\Microsoft.VC145.CRT" `
  --vulkan-sdk C:\VulkanSDK\1.4.363.1
```

Use a .NET 8 SDK. The script publishes a self-contained host, bundles pinned
Python dependencies, SDL3, the native executable and its CRT DLLs, copies the manifest to the archive root beside
`Inksplash3.exe`, and writes `Inksplash3-VERSION-Windows-x64.zip` plus its SHA256.
Keep experimental builds as GitHub pre-releases; creating a local archive does not
publish a release. `recompdata` must never be packed.

Validate before publishing, with `jsonschema` installed in the maintainer's Python:

```powershell
python scripts/check-recomplauncher.py --schema D:\reference\recomplauncher.schema.json `
  --archive D:\release-work\Inksplash3-v0.3.0-preview-Windows-x64.zip
python -m unittest discover -s scripts/launcher -p test_setup.py -v
```

## Developer source builds

Source compilation is still available explicitly. Package with `--source-build`
and supply `--opus-lib`, `--vulkan-sdk`, and `--llvm` instead of the native inputs.
That developer package's manifest passes `--source-build` and exposes the optional
portable Microsoft SDK/license option. Ordinary player packages expose neither.
A source checkout can also use the documented `scripts/gen-windows.py` and
`scripts/build-windows.ps1` directly.

Source lifting uses up to four RAM-bounded processes, atomic hashed checkpoints,
and a worklist register-state analysis. Retry reuses verified code files; changed
container paths/add-ons retain objects when both NSOs are byte-identical. Compiler
workers reserve 3 GiB and allow about 1.5 GiB per worker; a 2 GiB free-RAM guard
stops only the owned build tree and retains completed objects. This slower path
can still take hours and is not the normal player setup.

## Standards report

Added: named inputs, portable setup/start, standalone copy/settings windows,
controller navigation, SDL3 input and remapping, focus handling, confirmed quit,
Big Picture fullscreen defaults, host button labels in the runtime menu,
commented settings that preserve edits, native portable.txt support, an optional
developer source-build option, and a repeatable prebuilt packaging script. The README badge
was removed at the project owner's request and remains absent.

Validation records and explicit remaining test limits are listed in
`RECOMPLAUNCHER_VALIDATION.md`. RecompLauncher player settings do not invalidate
generated code. Fullscreen `auto` follows `RECOMPLAUNCHER_MODE=bigpicture`;
explicit window/fullscreen choices win. `RECOMPLAUNCHER_PAD` changes only runtime
menu labels; game tutorial artwork is unchanged. Direct development binaries can
opt into portable data with portable.txt beside the executable. No saves migrate
automatically.

To skip the opening tutorial, close the game and open the standalone
`Inksplash3.exe` window, then choose **Skip Tutorial** after creating your
character. For a launcher-managed custom data directory, run
`Inksplash3.exe --skip-tutorial --data="PATH"` with that directory. The action
backs up the save and does not launch gameplay. See `WINDOWS.md` for restore
instructions and supported-version limits.

## Achievement bridge

The vendored [Recomp Achievements SDK](https://github.com/elripalda/RecompAchievements)
connects only when `RL_SESSION` is supplied. Frames poll launcher-delivered rules,
leaderboards and presence; opening a save schedules a save-loaded notification.
Scripted test inputs select Casual mode. There is no account or remote server in
the game bridge. The SDK and its third-party license notices are retained.

The SDK uses 32-bit addresses while Switch pointers are 64-bit. This bridge exposes
two explicit banks for a **project-specific** memory-rule set:

| SDK address | Guest region |
| --- | --- |
| `0x00000000..0x0fffffff` | Main module offset |
| `0x10000000..0xffffffff` | Guest heap offset, subtract `0x10000000` |

Reads must fit entirely in the actual mapped region; invalid reads return zero
bytes. These are not truncated Switch pointers or a claim of an existing public
achievement set. No game-specific achievement, Beaten/Mastered or score rules
have been authored/validated. The offline fixture uses synthetic memory and a
private local pipe; it never awards anything to a player account.

Remaining standards improvements:

- **Linux and macOS packages (deferred by the owner):** build portable libraries and test native
  setup/play before adding those programs to this manifest. Flatpak setup cannot
  depend on host programs; Steam Deck and Proton remain untested.
- **Physical controller and gameplay checks:** verify the new SDL3 backend,
  hotplug, gyro, remapping, window focus, standalone pickers and confirmed quit on
  hardware. Only offline tests/build checks are claimed here.
- **Game achievement set:** identify stable game state and author/test real
  achievements, Beaten/Mastered and leaderboard rules using the bridge above.
- **Tagged public binaries (small after testing):** attach the portable archive to
  a GitHub pre-release. No public release has been published by this change.

Uncertainty: real XCI import and a clean machine's full import/gameplay still
need validation. Fresh licensed SDK downloads and full source compilation remain
separate developer checks; they are no longer player prerequisites.

Claim the project with a free developer account at <https://recomplauncher.com/dev>.
GitHub sign-in finds your repositories; after approval the page shows the Verified
developer badge and provides page/art editing, statistics, player reports/logs and
faster release discovery.
