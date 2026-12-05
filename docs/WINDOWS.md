# Native Windows build

This is an experimental native x64 Windows path. It reuses the existing Windows runtime and
renderer shims, with Clang targeting the MSVC ABI. The Linux build/container is unchanged. Use a
dumped **matching** Splatoon 3 ExeFS and merged RomFS. Original dumps, images,
assets, keys and saves are not included in player packages. The portable player
package includes the prebuilt native executable and imports the player's copy;
the compiler prerequisites below apply to developers building from source.

## Windows controls and tutorial

The portable release includes a standalone setup/settings window and SDL3 gamepad
input. Edit `recompdata/controls.ini` or use RecompLauncher to remap PC keys and
gamepad buttons; invalid names retain the defaults. Physical input and gyro still
need gameplay checks on this backend. Background controller input defaults off.
Big Picture defaults to fullscreen unless an explicit window setting overrides it.
Player-specific Xbox/PlayStation labels apply to the runtime's own menu; the
game's tutorial artwork retains its original Switch buttons. F10 or L3+R3 opens
the runtime menu, including a Quit Game row that requires confirmation.

The public entry point always uses a portable data directory. For a direct native
development executable, `portable.txt` beside it selects `recompdata`; an explicit
`RECOMPLAUNCHER_DATA` or `INKSPLASH_DATA` takes priority. This opt-in does not move
existing saves automatically. See [the portable package guide](RECOMPLAUNCHER.md).

PC controls are enabled by default (`TOTK_PC_INPUT=0` selects the older mapping).
Click inside the game to capture the mouse; Escape releases it. Alt-tab, moving or
closing the window also releases capture. WASD moves, mouse motion aims, left click
fires, right click or Shift enters swim form, Space jumps, F throws a bomb, Y resets
the camera, and Enter/E confirms. J/L and I/K also move the camera. Gamepad input
remains available when the mouse is idle. `TOTK_MOUSE_SENS` adjusts mouse sensitivity
(default 2). Native mouse behavior still needs live gameplay verification.

The standalone window has a **Skip Tutorial** button. Create your character once,
quit the game, then use the button. It backs up `userdata/save/save.dat` under
`recompdata/backups/tutorial-skip-*` and changes only the first-boot completion
boolean in the existing save. It preserves the save's encryption format and all
other decoded bytes. Completed saves are left unchanged. No save is uploaded.
The command-line equivalent is `Inksplash3.exe --skip-tutorial` (add `--data=PATH`
when using a custom data folder). This action does not start the game. Restore
the backed-up `save.dat` while the game is closed to undo it.

Skip supports the exact v12.0.0 image used by this release and requires an existing
save. It bypasses the opening tutorial/first-boot sequence, not later story or DLC
tutorials. The inherited `TOTK_SKIP_OPENING` option is unrelated.

## Rendering corrections

Use **Prepare Shaders** in the standalone launcher while gameplay is closed to
build asset shaders and recorded pipeline combinations ahead of use. Preparation
does not boot gameplay or edit saves. See [performance diagnostics](PERFORMANCE.md)
for cache reuse, cancellation, verification and coverage limits.

The samples-passed query path publishes real results before subsequent commands
consume their guest-memory reports. Deferring publication caused the world paint
map to remain empty; the conservative submit/wait boundary restores nonzero paint
data. This adds submission overhead; full firing and wall-swimming validation
remain separate checks. Requested fences are waited by default, and first-use
shader/pipeline compilation completes before one-shot draws or compute dispatches.

Compatible cube textures now supply cube-array views instead of black fallback
textures, restoring environment lighting. The user confirmed the corrected shadows.

## Prerequisites

- 64-bit Windows, Visual Studio C++ tools with Clang and the Windows SDK, Python 3, CMake, Ninja,
  and Git on `PATH`.
- A CPU supporting x86-64-v3 (including AVX2); the generated runtime is compiled for that target.
- Vulkan SDK for a windowed build (the null/headless build does not need it).
- At least 16 GiB RAM is recommended. Generated guest code is large; keep build parallelism low on
  memory-constrained systems.
- An external work directory on a drive with tens of GiB free. Never place extracted game data,
  generated C++, keys, saves, or build output in this repository.

## Prepare external inputs

In PowerShell, set paths to a fresh work directory and the user's extracted, version-matched game
files. The ExeFS directory must contain `main` and `sdk` NSOs; the RomFS must already be merged
with its base/update layers.

```powershell
$repo = (Get-Location).Path  # run from the repository root
$work = 'D:\Games\Inksplash3-work'
$exefs = 'D:\GameDumps\Splatoon3-v11.2\exefs'
$romfs = 'D:\GameDumps\Splatoon3-v11.2\romfs'
New-Item -ItemType Directory -Force -Path "$work\toolchain\python", "$work\deps" | Out-Null
python -m pip install --target "$work\toolchain\python" 'capstone==5.0.9' lz4
git clone --depth 1 --branch v1.5.2 https://github.com/xiph/opus.git "$work\deps\opus-src"
```

## Lift and build

Run the lift once for this work directory. It refuses to overwrite existing lift outputs; use a
new work directory for another dump/version. The build wrapper compiles Opus into that external
work tree and serializes builds that share it.

```powershell
python scripts\gen-windows.py --exefs $exefs --work $work `
  --python-packages "$work\toolchain\python"

# Headless/null backend first:
& .\scripts\build-windows.ps1 -WorkDir $work -Headless -Jobs 2 -GenJobs 1

# Optional native Vulkan window build (set VULKAN_SDK if it is not already set):
$env:VULKAN_SDK = 'C:\VulkanSDK\1.4.363.1'
& .\scripts\build-windows.ps1 -WorkDir $work -Jobs 2 -GenJobs 1
```

The null build validates startup without rendering. The Vulkan build uses the native Win32 Vulkan
surface shim; it does not link the SDL3 library. Existing unimplemented lifted instructions and HLE
calls can still trap at runtime.

## Run

The runner requires the merged Splatoon 3 marker `Pack/Params.pack.zs`, stores saves and logs only
under the external work directory, and bounds a run to 120 seconds by default.

```powershell
python scripts\run-windows.py --work $work --romfs $romfs --headless --seconds 120
python scripts\run-windows.py --work $work --romfs $romfs --seconds 120
```

Use `--seconds 0` for an interactive window session. The process exit code and log are reported;
the wrapper does not infer success from merely launching the executable.

## v12.0.0 update

The local v12.0.0 patch (title `0100C2500FC20800`, version `2818048`) was extracted and merged
with its matching base into a separate external work tree. The merged RomFS contains 22,865 files
(10,060,103,983 bytes). Both main and SDK were regenerated from that update, without reusing
v11.2.0 generated objects:

| Module | Functions | Instructions | Generated TUs | Unhandled instructions |
| --- | ---: | ---: | ---: | ---: |
| main | 272,586 | 43,413,637 | 617 | 817 |
| SDK | 32,690 | 1,616,719 | 27 | 3,728 |

The native Vulkan executable built successfully from 648 generated objects and 33 runtime objects;
its file header was checked as PE32+ AMD64. All 13 build/runner/shader/HID-calibration tests pass.
At the user's request, the v12.0.0 build was launched interactively and reached PlayerMake. A later
86.3-second run with a Pro Controller loaded factory IMU calibration and returned batches of 16 live
six-axis samples; the user reported gyro response was better. Residual drift has not been confirmed
eliminated. This does not establish complete v12.0.0
compatibility; the earlier v11.2.0 runtime results below do not establish v12.0.0 compatibility.

## Local DLC installs

The Windows runtime enumerates imported Splatoon 3 DLC from `TOTK_DLC`, defaulting
to `dlc` beside the configured RomFS directory. Each entry has its own
`<index>/romfs` tree. A completed `installed.tsv` catalog starts with
`Inksplash3-DLC-1`, followed by rows containing the decimal index, hexadecimal
title ID and decimal version. Publish that catalog only after verifying the
package CNMT, application ID, content SHA256 and extracted RomFS integrity.
The DLC stays separate from the base/update RomFS and player saves.

`CountAddOnContent` and `ListAddOnContent` now report completed installations;
`QueryMountAddOnContentCacheSize` and `MountAddOnContent` resolve those same
entries. Missing or incomplete entries are omitted, and DLC mounts reject writes.
The tests exercise pagination, invalid catalog rows, missing content, mount
replacement, real file reads and attempts to modify a read-only mount.

The local v12.0.0 work tree has imported Battle Boosting Bonuses (index 100,
version 0), Inkopolis (101, version 393216) and Side Order (102, version 131072).
All three archives passed content hashes and RomFS integrity checks. Runtime
enumeration and asset reads were tested against the installed files. This does
not yet establish that Inkopolis or Side Order gameplay works in the port.

The native Vulkan build and all 16 Windows build, shader, input, mutex and DLC
tests pass. DLC enumeration, mounts and asset reads also pass against the three
locally imported trees. No DLC files, keys or saves are included in this repository.

## v11.2.0 verification scope

The Windows build-graph suite passes all 13 tests. Native null and Vulkan executables both build
with Visual Studio Clang. For v11.2.0, the RomFS merge must open the base NCA with
`baseNca.OpenFileSystemWithPatch(updateNca, ...)`; the previous reversed call omitted files and
selected a fallback heap table that failed the game's 34 MiB minimum check. The corrected merged
RomFS contains 22,837 files (10,056,599,109 bytes) and the expected Switch/NVN heap table.

Using matching v11.2.0 ExeFS and this corrected RomFS, the null backend ran for 60 seconds, reached
PlayerMake and recorded 1,882 presents. The Vulkan windowed build also reached PlayerMake and
recorded over 2,100 presents during a 60-second run, settling near 60 FPS after initial shader
compilation. The Maxwell GLSL translator now supports the LEA.HI register form seen in the earlier
fragment-shader failures. A new 60-second run had no unknown-instruction shader failures; its steady
frame samples reported 0 skipped draws, though 430 draws were skipped during warmup before their
programs were ready. The run stayed near 60 FPS. The Vulkan backend now records real precise
samples-passed queries for `ResetCounter`/`ReportCounter` instead of fabricating visible samples;
the first 45-second validation completed 39,041 reports with both zero and nonzero counts, no
Vulkan validation errors, and about 0.1 us average for the guest-heap result check. PlayerMake
captures at frames 1800, 2100, and 2400 show readable text and no purple floor pool under the
avatar. A 16-frame sequence at frames 1861-1876 kept both the HUD and stationary world regions at
the same pixel position; the pre-fix reference sequence showed the reported scene movement. The
Windows HID layer handles the game's per-sensor gyroscope zero-drift mode getter/setter; a Pro
Controller smoke run exercised both calls and received live motion samples. The user confirmed that
the avatar was no longer stuck in ink, but reported darker shadows. Gyro aiming was still reported
nonfunctional; the subsequent correction retains 17 motion samples and returns actual sample
numbers, newest first, instead of one sample per poll. Shadow darkness and wall-paint appearance also
remain unresolved. The bounded validation runs were deliberately stopped by timeout;
neither logged the previous heap abort. Logs, lifted code, and game assets remain in the external
work directory.

This verifies startup into PlayerMake on Windows, not complete gameplay compatibility. The lift
still reports unhandled instructions and HLE imports, and the repository's documented Linux
measurements target v11.3.0 rather than this v11.2.0 test.
