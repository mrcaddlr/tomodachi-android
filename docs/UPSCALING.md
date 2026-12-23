# Renderer-level upscaling investigation

## Summary

The pinned nx2android renderer already contains a generic Vulkan presentation upscaler. It is not a Tomodachi-specific patch. The current implementation uses **Snapdragon Game Super Resolution (SGSR) 1.0**, an edge-direction spatial filter, in the shared Vulkan present pass.

The pinned renderer also contains two selective dynamic-resolution mechanisms, but neither is a proven universal solution for Tomodachi Life:

- `DM_RENDER_SCALE` changes the size of 3D views for games with explicit render-scale stubs. The pinned source documents stubs for Tears of the Kingdom and Breath of the Wild.
- `DM_DYN_SCALE` can steer a game's own dynamic-resolution controller by changing the GPU clock values it reads. This only helps games whose engine measures GPU time through NVN counter timestamps and uses those measurements to adjust resolution. The pinned source specifically documents Pokémon Scarlet and Violet as examples.

Those mechanisms are title/engine-dependent. The app does not currently expose either setting, and Tomodachi Life has not yet been verified to contain a compatible dynamic-resolution controller or render-scale stub. The shared SGSR pass still receives the game's already-rendered output and enlarges it during presentation. It cannot recover GPU time already spent rendering that output.

Therefore, exposing only the existing `sr` switch would improve image reconstruction when enlarging the frame, but would not create the expected FPS gains. Enabling `DM_DYN_SCALE` without first confirming the game's timestamp-driven controller could also have no effect or disturb frame pacing.

## What exists in the pinned renderer

In addition to SGSR presentation, `nxnative/dm/gfx/nvn/hle_nvn.c` implements `DM_DYN_SCALE` and `nxnative/dm/host/loader.c` reads `DM_RENDER_SCALE`. The former steers supported engines' own dynamic-resolution controllers; the latter writes a scale value into a shared state page consumed by games with render-scale stubs. The pinned source's comments identify Zelda BOTW/TOTK for the stubs and Pokémon Scarlet/Violet for timestamp-driven engine steering. These are not generic render-target scaling and do not establish compatibility with Tomodachi Life.

Source revision: `shirai91/nx2android @ 5efb9bcc460ff69931513d697f863950e47575d6`.

Relevant files:

- `nxnative/dm/android/gfx_vk_present.c` — shared Vulkan presentation path and SGSR pipeline.
- `nxnative/dm/android/shaders/sr.vert` and `sr.frag` — SGSR 1.0 shader stages.
- `nxnative/dm/android/front_android.c` — in-game overlay setting and per-game `settings.txt` persistence.
- `nxnative/dm/android/gfx_vk_tex.c` — NVN texture descriptors become Vulkan images.
- `nxnative/dm/android/gfx_vk_exec_*.inc` — render-pass, draw, viewport and scissor replay.
- `nxnative/dm/settings.tsv` — registry for runtime environment settings.

The current presentation pass:
- reads the game's completed output texture;
- uses SGSR 1.0 instead of the ordinary bilinear Vulkan blit when the Super resolution setting is enabled and the output is being enlarged;
- performs the filter in the presentation submission, without an intermediate full-frame image readback;
- draws the Android overlay in the same presentation scope after the game image;
- exposes a Sharpness control alongside the upscaler.

The existing control is `sr=` in the game's `settings.txt` and the in-game pause menu. `DM_VK_SR` is a debug override for testing. Sharpness is controlled separately by `sharpness=` / `DM_VK_SR_SHARP`.

This is a spatial upscaler, not a temporal reconstruction pipeline. It does not currently receive motion vectors, depth history or temporal accumulation data.

## Why this does not yet increase FPS

The SGSR pass operates after the game has rendered its output. The game's NVN texture descriptors still determine the dimensions of its render targets. In `gfx_vk_tex.c`, the renderer creates Vulkan images using the guest texture descriptor's width and height. The presentation shader then samples that completed image into the Android window.

Consequences:

1. The game's main scene is still rendered at the dimensions requested by the game.
2. The GPU still performs the original geometry, fragment shading, depth and intermediate render-target work.
3. The upscaler adds a presentation pass. It may improve the displayed image when enlarging it, but it is not a guaranteed performance optimization and can add GPU work.
4. A Graphics setting that only changes `sr=` would not lower internal resolution.

A genuine performance-oriented mode needs to reduce selected game render targets **before** their rendering work is submitted, then reconstruct the result to the display size.

## Main engineering challenge

This renderer replays NVN commands through Vulkan. It is not a simple Android video player with one final texture. Games can use multiple colour and depth targets, off-screen passes, compute workloads, shadow maps, post-processing, multisampling, copies, resolves, texture sampling and UI passes.

Blindly shrinking every texture or framebuffer would be unsafe. It could misalign depth and colour, break viewport/scissor coordinates, alter sampling assumptions, damage fixed-resolution effects, or blur the UI.

The guest texture descriptor dimensions, framebuffer attachments and replayed viewport/scissor state are coupled. Any render-scale implementation must preserve those relationships.

## Recommended implementation sequence

### 1. Keep the current SGSR path intact

Do not replace or rename the existing upscaler while investigating internal render scaling. Preserve the ordinary blit fallback for devices where the SGSR pipeline cannot be created. Keep sharpness independent from render scale.

### 2. Add renderer instrumentation before changing dimensions

For representative frames, record:
- guest texture dimensions, formats, usage and attachment roles;
- framebuffer colour/depth attachment combinations;
- viewport and scissor dimensions;
- render-pass sequence and draw/dispatch counts;
- the image used as the final presentation source;
- per-pass GPU timings where timestamp queries are supported.

Use the data to identify the primary scene targets and distinguish them from shadow maps, depth-only passes, UI and fixed-size post-processing resources.

### 3. Prototype a conservative render scale

Start with a small number of explicit scale factors and an opt-in debug path. Only scale targets whose role and coordinate handling are understood. Keep depth and colour dimensions aligned where they form one scene framebuffer. Transform viewport and scissor state consistently. Preserve native-resolution UI and fixed-size resources where possible.

If a game uses assumptions that cannot be preserved, disable the mode for that game rather than silently producing broken output.

### 4. Reconstruct to the display

Use the existing shared presentation path as the final reconstruction point. Keep the display output size, aspect handling, rotation, touch-picture rectangle and overlay layout independent of the internal scene resolution.

The initial implementation should remain spatial and avoid claiming temporal FSR 2/3 behaviour unless the renderer can supply the required motion/depth data and history lifecycle.

### 5. Make the setting global at the app layer

The requested UX is a renderer-wide preference accessible from the Android app's Advanced → Graphics settings, not a Tomodachi profile option. The companion app should persist a global graphics preference and pass it to the shared runtime when launching any supported port.

Changing the preference must not require rebuilding or re-porting a game. Per-game overrides can be considered later, but should not silently override the global default.

### 6. Prove the benefit

Compare native rendering, current SGSR-only presentation, and reduced-render-resolution plus reconstruction on the same device, scene, driver and game build.

Record:
- average FPS and frame-time p50 / p90 / p99;
- GPU frame time, not only displayed FPS;
- CPU frame time to identify CPU-bound scenes;
- GPU temperature and sustained clocks;
- memory use and render-target allocation;
- image quality for geometry edges, text, Mii faces, hair, transparency, depth effects and motion.

A performance claim is valid only when GPU-bound scenes show a repeatable frame-time improvement without unacceptable rendering regressions. CPU-bound scenes may show little or no gain.

## Acceptance criteria

- One global Graphics setting applies to all supported ports using the shared renderer.
- The preference survives app restarts and does not require a re-port.
- Native resolution remains the default and a reliable fallback.
- The renderer scales only compatible scene targets, not every texture indiscriminately.
- UI, depth, Mii faces/hair, transparency, camera movement and post-processing remain correct.
- Unsupported devices or games fall back safely with a clear diagnostic.
- Benchmarks demonstrate repeatable GPU frame-time improvement across representative supported Vulkan GPU families before the feature is advertised as an FPS optimization.

## Capturing a renderer pass map

The Advanced → Graphics page can prepare two diagnostics together. Choose the generated Tomodachi data-pack folder and select **Prepare graphics diagnostics**. The app validates `nx2a-data.json` and updates only its `env.txt`; existing environment settings are preserved. Copy the updated data pack to the installed game's files folder before launching.

The renderer reads `DM_VK_TRACE_PASS=-2` and lists the passes in one submission, including colour/depth attachment dimensions and pass structure. It also reads `DM_NVN_TS_CALLER=0x0` and logs the unique caller chains that request NVN GPU timestamps. Those call sites help establish whether the game has an engine-side dynamic-resolution controller that could use the pinned renderer's `DM_DYN_SCALE` mechanism. The diagnostics are bounded to unique caller chains and are intended for investigation, not normal gameplay. They do not change resolution or FPS. The game's `log.txt` is written under:

```
/sdcard/Android/data/org.nx2a.tomodachilifelivingthedream/files/log.txt
```

After collecting the log, use **Disable capture** in the Advanced → Graphics page and copy the updated data pack again. This removes only the two lines managed by Tomodachi Android and preserves any pre-existing `DM_VK_TRACE_PASS`, `DM_NVN_TS_CALLER`, and other settings. The renderer capture does not alter the game image or claim an FPS improvement.

## Current status

**SGSR configuration is integrated; internal-resolution scaling remains unimplemented for Tomodachi Life.** The Advanced → Graphics page now saves SGSR and sharpness defaults in the data pack's `settings.txt`, applies those defaults automatically to new ports, and can update an existing selected pack. The in-game pause menu remains available for later changes.

The pinned Tomodachi Android profile currently sets only `DM_STEADY_REALTIME=1`; it does not declare `DM_RENDER_SCALE` or `DM_DYN_SCALE`. The renderer's existing fixed-scale mechanism depends on title-specific render-scale stubs, while its adaptive mechanism depends on an engine-side controller that reads NVN GPU timestamps. Neither mechanism is established for this title. Exposing a scale slider now would imply a control that may do nothing or interfere with frame pacing.

The remaining graphics milestone is a genuine renderer-level target-scaling path: identify compatible scene colour/depth targets, keep viewport and scissor state aligned, and preserve native-resolution UI and fixed-size passes. Do not advertise performance gains until that path has been verified on representative Vulkan devices.
