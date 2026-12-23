# Porter performance plan

This document separates the expensive parts of a first port from work that can be reused on later ports. It is an engineering plan, not a benchmark report.

## Where time goes

A cold run can spend time in these stages:

1. **Porter setup:** download and extract the pinned upstream source, then apply the app's compatibility patches.
2. **Toolchain setup:** prepare the Android NDK and phone-ready .NET translator tools.
3. **Game extraction:** read the base game and update containers and extract the required partitions.
4. **Game rewriting:** inspect and rewrite executable code and runtime metadata.
5. **Shader translation:** split shader data, translate shader programs and compile the renderer's Vulkan shaders.
6. **Native host build:** compile or link the Android-side runtime and its native libraries.
7. **Packaging:** assemble the APK and generated data pack.

The first two stages are mostly one-time costs. Extraction, rewriting and translation dominate repeated ports when their caches cannot be reused. The native build should remain incremental.

## Already in place

- The pinned porter revision is reused instead of downloaded for every port.
- Cold porter synchronization extracts the codeload archive with the rootfs native `tar` implementation when available to avoid Python-side per-member extraction overhead, falling back to Python `tarfile` if needed. This is not yet benchmarked.
- Successful patch validation is memoized against the exact payload version and pinned porter SHA. A new payload or upstream revision invalidates the marker and forces patch validation again.
- Unchanged Android-side staging links are reused between inspection and build.
- The upstream porter keeps its extraction and translator caches.
- The Android patch set parallelizes suitable rewrite/link tasks and deduplicates identical RomFS content with hard links or clone operations where supported.
- The build-speed picker offers balanced (3 tasks), faster (4 tasks), low-memory (2 tasks), and a 6-task Turbo option only when the device's CPU and total RAM budget allow it.

## Best next optimizations

### 1. Keep cache keys content-aware

Use the source archive hash, update version, toolchain version, porter revision and relevant build flags as cache keys. Reuse an artifact only when every input that affects it matches. This avoids stale output while skipping unchanged work.

### 2. Cache native object files per build configuration

Preserve object files and generated headers across ports. Invalidate only objects whose source, compiler, flags, NDK revision or generated dependencies changed. Avoid rebuilding the entire native runtime because one game-specific file changed.

### 3. Make extraction incremental

Record the identity of each source container and the exact extracted partitions. Reuse unchanged base-game partitions when only the update changes. Keep the existing update-only data-pack path separate from the full base-game port.

### 4. Schedule parallel work by memory as well as CPU

The number of workers should be bounded by both available cores and memory headroom. Extraction and shader translation can compete for memory and storage bandwidth, so simply setting the worker count to the maximum CPU count can make the whole port slower or trigger memory pressure.

### 5. Avoid repeated metadata and directory walks

Cache stable inspection results against a file signature, then re-check only the metadata needed to detect changes before building. Continue reusing staging links rather than copying large source containers.

### 6. Measure stages before tuning further

When performance work resumes, record wall time, peak resident memory, bytes read/written and cache hit/miss counts for each stage. Compare cold and warm runs separately. Do not claim a speedup from a higher worker count without comparing the total port time and memory use.

## Current speed controls

| Choice | Parallel tasks | Intended use |
|---|---:|---|
| Low memory | 2 | Smaller devices or limited free RAM |
| Balanced | 3 | Recommended default |
| Faster | 4 | Devices with enough CPU and memory |
| Turbo | 6 | Only shown when the device has sufficient CPU and total RAM |

The app does not force Turbo on every phone. A larger worker count is not automatically faster when the device is memory- or storage-bound.
