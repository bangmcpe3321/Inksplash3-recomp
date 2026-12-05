# Windows performance and audio diagnostics

The December 5 Splatsville capture showed warm frames near 58–61 ms, with about
51 ms in renderer execution and no shader compilation pending. Device memory
usage also exceeded the OS budget. This is separate from first-use shader
compilation; rebuilding shaders is not a demonstrated fix for that capture.

Current local changes run the Windows player at normal priority and account for
the OS budget, external GPU memory use and a 256 MiB reserve when choosing memory
for optional resources. Resources requiring device-local memory retain that
requirement. An explicit `LARECOMP_VRAM_CAP_MB` overrides the budget policy.
These changes require a new warm-scene measurement; they do not establish a
particular FPS gain or a stable 60 FPS result.

Player logs include renderer timing details (`LARECOMP_VK_PROF=1`) under
`recompdata/logs/game-*.log`. Compare a stationary Splatsville view after shader
compiles settle, including renderer execution time, GPU waits and VRAM usage.
The game is not launched automatically by build or offline validation.

## Preparing shaders before play

The standalone launcher provides **Prepare Shaders**. Close gameplay, finish
setting up your copy, and choose this action. The command-line equivalent is
`Inksplash3.exe --prepare-shaders`; add `--data="PATH"` for a custom data folder.
Preparation runs the native translator and Vulkan driver without loading game
images, mounting saves or starting guest code. It uses up to four workers by
default, reduced by available RAM, and pauses below 4 GiB of available RAM.

The workflow follows Splatoon 2's asset scanning and cache reuse approach, with
Splatoon 3's Zstandard assets and its own Maxwell-to-GLSL-to-SPIR-V translator.
It reads bounded BNSH and BAHS records, nested SARC archives, base assets and
installed DLC. Code, compiler constants and compute workgroup metadata remain
paired. Geometry and tessellation stages are counted as unsupported rather than
misclassified. All generated shader code and caches stay in the private data
folder; player packages contain the tools, not extracted game shader bytes.
The local source comparison is against this checkout's sibling SP2 project;
binary SPIR-V and driver caches are generated with the S3 renderer rather than
copied between games.

The runtime prepares asset program libraries plus previously recorded programs,
compute tasks and full render-state pipelines. Shader modules are discarded
after asset library warm-up. Successfully compiled SPIR-V is cached, and the
driver cache and its warm record are saved periodically. Cancelled work resumes
from those files. A matching inventory avoids rescanning assets on retry.

Successful completion writes `cache/runtime/cache/shader-preparation.json`.
Its identity tracks shader code, asset-import identity and the graphics driver,
separately from controller/audio changes. A later Prepare Shaders click checks
the small completion record and required cache files. Normal Play does not scan
assets or start the bulk asset compiler. It still replays the small recorded
history and records new runtime combinations. Explicit
`--prepare-shaders --verify-shaders` rescans assets and rechecks builds.

Preparation failures leave valid cache entries intact and do not publish a
successful completion record. `shader-inventory.json`,
`shader-preparation-report.json` and `logs/shader-prepare-*.log` identify partial
coverage. Cache loads check SPIR-V structure and execution model; these checks
are not a full semantic substitute for `spirv-val`.

The default pass defers asset programs with a code section above 64 KiB. Three
such programs in the full S3 asset set consumed several minutes each in the
compiler, while the largest stage recorded in the affected gameplay was below
33 KiB. Deferred programs retain normal on-demand compilation and are counted
in the preparation log; they are not replaced by dummy shaders or skipped draws.
The native developer option `INKSPLASH_SHADER_MAX_CODE_KB=0` removes this bound for
an explicitly exhaustive pass. Full asset discovery does not mean full compiled
coverage, and unsupported geometry/tessellation records remain separate.

Asset warm-up uses default attribute and attachment variants. Runtime-only
programs, integer variants and unseen pipeline states can still compile on first
use. It reduces compilation stalls; it does not guarantee a stable frame rate.

The December 6 private base-game and DLC scan found 28,394 unique supported
stages and 25,899 asset program entries, with no asset parsing errors. The
bounded pass prepared 25,649 entries, deferred 220 oversized programs, and
reported 30 translation failures (26 compute, four fragment programs). A cached
retry took eight seconds; this is a retry measurement, not first-run preparation
time. Valid cached entries were retained, and no complete-preparation receipt
was issued for that initial partial result.

The subsequent translator fix adds SULD.D.B, SUST.B, integer SUATOM.B ADD,
multisample TLDS/TXQ and AL2P with indexed IPA. Surface handles must resolve to
a fixed cbuf word; ambiguous/control-flow-dependent handles remain rejected.
Compute component stores select float/signed/unsigned variants from the bound
image's format. Storage views preserve existing texels and track GPU ownership
and aliases. The Vulkan test reads back raw image loads, typed component stores,
signed atomic ADD and its returned old value, and a multisampled texel fetch.
The complete private pass then checked 28,808 tasks with zero failures in
53 seconds with Vulkan validation enabled. The 220 oversized asset programs
remain deferred. Source comparison preserved all 28,283 previously translatable
stages within the code-size bound, and exactly 30 additional stages translated.
Offline checks do not establish gameplay FPS.

Dynamic resolution Off (`TOTK_DYNRES=0`) now suppresses type-0 intra-frame timing
feedback. The backend currently substitutes CPU translation time for GPU timing,
which previously drove the game's scaler even with the switch off. This is a
fixed-resolution compatibility policy, not a patch to the game's controller.
Other counter clocks and precise samples-passed queries remain active. Half-size
effect targets are still legitimate and do not alone prove scene DRS is active.

The audio capture showed normal decoded voice levels and zero starvation, but
submix peaks around 65,536 after auxiliary effects were added. The HLE now follows
the v12 SDK's auxiliary capacity calculation, planar frame layout, reset behavior
and limited writes. A grossly invalid guest return block retains dry audio and
logs `invalid aux return`; that fallback does not emulate the failed DSP effect.
Channel/wrap/reset/overflow/recovery tests run without an audio device. Listening
after the train transition is still needed to validate actual scene audio.
