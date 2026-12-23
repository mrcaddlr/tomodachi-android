# Tomodachi Android

**A dedicated Android porting companion for Tomodachi Life: Living the Dream on Nintendo Switch.**

Tomodachi Android wraps the nx2android porter in a focused Android workflow: prepare the build environment, inspect the selected game, synchronize a pinned porter revision, build the Android package and data pack, then help install and transfer the generated files.

> **Project status: alpha.** The companion APK is built by GitHub Actions. The project includes a pinned Tomodachi profile and a single-title porting pipeline. A successful CI build or port does not establish playable performance on a particular phone.

This repository contains the Android companion and compatibility integration. It does not contain the commercial game, firmware, decryption keys or extracted Nintendo content.

## Project profile

| | |
|---|---|
| Game | Tomodachi Life: Living the Dream |
| Nintendo title ID | `010051F0207B2000` |
| Supported profile update | 1.0.4 (`v262144`) |
| Generated game package | `org.nx2a.tomodachilifelivingthedream` |
| Companion app package | `org.nx2a.tomodachiport` |
| Device support | ARM64 Android devices with compatible Vulkan drivers |
| Companion architecture | ARM64 (`arm64-v8a`) |
| Minimum Android version | Android 8.1 (API 27) |
| Development branch | `main` |

## Compatibility status

The porter is pinned to:

```
shirai91/nx2android
5efb9bcc460ff69931513d697f863950e47575d6
```

That revision contains the Tomodachi profile for title ID `010051F0207B2000`, update 1.0.4 / `v262144`, and the generated game package listed above. The profile includes game-specific graphics settings required by the Mii renderer.

The upstream profile reports a 60 FPS test on a Lenovo Legion Y700 (TB322FC) with Snapdragon 8 Elite, Adreno 830 and Android 16. This is an upstream result on that hardware, not a compatibility guarantee for other devices. The project aims for broad ARM64 Vulkan compatibility and does not assume one specific phone or GPU.

The app accepts only the Tomodachi Life title ID `010051F0207B2000` with the supported 1.0.4 (`v262144`) profile. Other Switch games and unsupported updates are rejected before a build can start. It also records a signature of the selected file paths and metadata, requiring a fresh inspection if the selection changes before the build proceeds.

See [Compatibility and device testing](docs/COMPATIBILITY.md) for the test matrix and required checks.

## The app layout

The interface has one main **Build** screen. It contains the game-folder picker, the few choices most people need, build progress, readable logs, and saved outputs. **Advanced** contains graphics and driver tools, environment setup, and optional build switches. **Settings** contains appearance, saved defaults, and Shizuku service controls. There is no tab bar, device-management section, floating dock, or Liquid Glass dependency.

The visual direction is a Tomodachi Life-inspired island theme: a bright sky-blue backdrop, rounded cream-white cards with soft navy outlines, bubblegum-pink primary buttons, a sunny island illustration, and friendly rounded type. Nothing in the app uses Nintendo logos, characters, or artwork. The full design system and the rules for extending it are in [the Tomodachi UI guidelines](docs/TOMODACHI_UI_GUIDELINES.md). The main path is deliberately short: choose the game folder, leave **Balanced · recommended** selected, then press **Check files and build**. The app remembers the selected build-speed preference for the next port. High-memory devices also get a Turbo option with more parallel porter tasks. First-run setup automatically opens Build when the required environment checks pass.

## What the app does

- Prepares an ARM64 proot workspace and its required build tools.
- Synchronizes the exact porter revision pinned in the payload manifest.
- Reuses unchanged internal staging links, caches successful porter patch validation for the exact payload/revision pair, and retains incremental extraction and translator caches.
- Adapts parallel porter task counts to the device's CPU and memory budget.
- Inspects the selected game and rejects anything other than the supported Tomodachi Life title ID and update profile.
- Detects the actual Android GPU renderer and automatically installs and selects a checksum-verified Turnip driver on supported Adreno 6xx/7xx GPUs; other GPUs keep Android's vendor Vulkan driver. Adreno 8xx Turnip remains opt-in because current builds are beta and are not a safe default for Switch rendering.
- Applies and validates the project's Tomodachi compatibility patches.
- Builds the Android game APK and its separate data pack.
- Includes Android installation and data-transfer helpers using wireless debugging / Shizuku.
- Keeps generated port output available after the build completes.
- Applies later game updates to a baseline-backed data pack using the update NSP, without needing the original base-game dump again.
- Runs regression tests for payload policy, compatibility patches, archive extraction and core data-management code.

The companion app is a porting frontend and compatibility layer. It is not a Nintendo Switch emulator.

## Requirements

You need:

1. An ARM64 Android device with a compatible Vulkan implementation.
2. Your own legally obtained Tomodachi Life: Living the Dream base-game dump.
3. The matching game update required by the pinned profile: version 1.0.4.
4. Your own `prod.keys`.
5. Enough free storage for the Android workspace, tools, temporary extracted files, APK and generated data pack.
6. Internet access for first-run setup and downloading the pinned porter and required tools.

Do not upload game dumps, `prod.keys`, firmware, extracted game files or generated proprietary game data to this repository, GitHub Issues or public release pages.

## Install and use

### 1. Download the companion app

Open [GitHub Releases](https://github.com/mrcaddlr/tomodachi-android/releases) and install the latest alpha APK. If a release is unavailable, open [GitHub Actions](https://github.com/mrcaddlr/tomodachi-android/actions), select the newest successful `tomodachi-android` run, and download its `tomodachi-android-apk` artifact. The companion APK is the porting app, not the Nintendo game.

The workflow publishes a versioned alpha and refreshes the stable `latest` download link. If GitHub denies release publication, the successful Actions artifact remains available.

### 2. Prepare your game files

Keep your source dump and update unchanged during inspection and porting. Have your own `prod.keys` ready. The app checks the title identity and supported update before allowing the build to continue.

### 3. Run the port

1. Install and open Tomodachi Android.
2. Let the one-time setup finish. It prepares the tools automatically.
3. On the Build screen, tap **Choose game folder** and select your game files.
4. Leave the normal options as they are unless you need something specific.
5. Tap **Check files and build**. The app checks the game before starting.
6. Watch progress and the readable build log on the same screen.
7. When it finishes, install the game and move its matching data pack using the on-screen buttons.

### 4. Install the game and transfer its data

Install the generated game APK, then place the contents of its data pack in:

```
/sdcard/Android/data/org.nx2a.tomodachilifelivingthedream/files/
```

The companion app includes wireless-debugging / Shizuku-assisted transfer support. Android restricts ordinary apps from writing to another app's `Android/data` directory, so the available transfer route depends on Android version and granted permissions.

For manual transfer instructions and troubleshooting, see [Copying game data](docs/COPY_DATA.md). For physical-device gameplay and compatibility testing, see the [device validation checklist](docs/DEVICE_VALIDATION.md).

### Update an existing game

After a full port creates an update baseline, later updates do not need the original base-game dump:

1. Open **Advanced → Update an existing game**.
2. Choose the existing Tomodachi data-pack folder.
3. Choose the matching game update NSP.
4. Start **Update game data**. Tomodachi Android uses the configured `prod.keys` and updates the existing pack transactionally.
5. Return to Build and use **Move game files into the game** to transfer the updated pack.

A data pack created by an older version without a baseline needs one fresh full port first, where the game layout supports baseline capture. The update process preserves the existing pack if an update is interrupted and restores the previous copy on the next attempt. It merges official update files into RomFS, preserving non-colliding user-added files while replacing files supplied by the official update.

## Graphics and upscaling

**AMD FidelityFX Super Resolution 1 (FSR 1)** now replaces the legacy SGSR fragment shader in the patched Vulkan presentation path. The EASU pass performs edge-adaptive spatial reconstruction directly from the completed game frame. It is enabled by default for new ports and can be switched off in Advanced → Graphics. If the FSR pipeline cannot be created, the renderer keeps its native Vulkan blit fallback.

The optional RCAS contrast-adaptive sharpening pass is the next graphics task. The app saves the selected RCAS sharpness preference, but that preference is not active until RCAS is integrated. AMD's original MIT-licensed FSR 1 headers are bundled with the payload and copied into the pinned renderer during patching.

FSR 1 is spatial reconstruction. It does not lower the game's internal render resolution by itself, and it is not a temporal upscaler. A separate renderer-level resolution change would be needed for performance gains from rendering fewer pixels. The pinned renderer's existing `DM_RENDER_SCALE` and `DM_DYN_SCALE` paths are title/engine-specific and have not been established for Tomodachi Life.

The FSR 1 EASU pass preserves the source crop, orientation and letterboxed destination rectangle. The Android overlay remains in the existing presentation scope. No FPS improvement is claimed from presentation upscaling alone.

See [the upscaling architecture investigation](docs/UPSCALING.md) for the implementation plan and current limitations.

## Development order

The remaining development work is intentionally ordered as follows:

1. **FSR 1 renderer integration:** finish the optional RCAS pass and connect the saved sharpness preference to it. EASU is already integrated with the native blit fallback.
2. **Internal-resolution scaling:** investigate a separate safe renderer-level path for compatible scene targets. Keep native resolution as the fallback.
3. **Graphics configuration:** finish FSR sharpness controls and automatic application to new data packs after the renderer is integrated.
4. **Porting-pipeline efficiency:** keep improving incremental extraction, patch validation caching, staging reuse and memory-aware parallel work.
5. **Advanced graphics:** add further rendering and frame-pacing improvements only where the shared renderer can support them safely.
6. **Game data management:** handle this after the graphics and porting work above. It is the final development milestone.

## Build and continuous integration

Pushes to `main` and pull requests targeting `main` run the Android validation and APK build workflow. UI-related changes also run the emulator screenshot workflow and publish a `ui-screenshots` artifact.

The workflow currently:
- runs the Python regression suite;
- validates bundled Python and shell syntax;
- downloads the exact porter revision pinned by the payload manifest;
- checks the Tomodachi title ID, update and package identity in that revision;
- validates the compatibility patches against the pinned source;
- runs JVM archive-extraction and core data-management regression tests;
- prepares the Android build environment and builds the release APK against Android SDK Platform 36;
- assigns a monotonically increasing Android version code from the Actions run number;
- verifies APK package identity, zip alignment, signature validity and signing-certificate continuity against the current latest release;
- uploads the APK artifact, publishes a versioned alpha and refreshes the `latest` download alias for qualifying non-PR builds. If GitHub denies release access, the workflow artifact remains available.

The release keystore is stored in a private draft release. Builds fail closed if the stable key cannot be read, rather than publishing an APK signed with a one-off key that could not update existing installations.

Separate scheduled jobs refresh the trimmed Android NDK and prebuilt .NET tools. They are allowed to fail independently from the APK job. Check [GitHub Actions](https://github.com/mrcaddlr/tomodachi-android/actions) for the current run and its individual job results. A queued or in-progress run is not a successful build.

### Local build prerequisites

- JDK 17
- Gradle 9.3.1
- Android SDK Platform 36
- The proot and rootfs assets generated by the helper scripts

GitHub Actions is the reference build path because it prepares the native proot and Ubuntu root filesystem assets as part of the workflow. A plain Gradle build without those generated assets is not equivalent to the complete CI build.

## Device test checklist

- [ ] Clean install and first-run environment setup
- [ ] Porter synchronization and pinned patch validation
- [ ] Correct title ID and update detection
- [ ] APK and data-pack generation
- [ ] Generated outputs remain available after port completion
- [ ] Install and first boot on representative Adreno and non-Adreno Vulkan devices
- [ ] Clock/date handling and island loading
- [ ] Camera movement, menus and Mii creation
- [ ] Mii face, hair and depth rendering
- [ ] Audio continuity
- [ ] Save, restart and load
- [ ] Frame-time consistency, shader stutter and dropped frames
- [ ] Sustained thermal and battery behaviour
- [ ] FSR 1 compared with native presentation across supported GPU families; any future render-scale mode measured separately

## Repository layout

| Path | Purpose |
|---|---|
| `app/` | Android companion app |
| `app/src/main/assets/nx2a/` | Launcher and bundled porting payload |
| `app/src/main/assets/nx2a/payload/baseline/` | Data-pack baseline and update tooling |
| `app/src/main/assets/nx2a/payload/webgui/` | Porting interface and single-title policy |
| `tests/` | Python and JVM regression tests |
| `tools/` | Reproducible build-tool and Android packaging helpers |
| `docs/COMPATIBILITY.md` | Device compatibility and test requirements |
| `docs/COPY_DATA.md` | Manual data-pack transfer instructions |
| `docs/UPSCALING.md` | Renderer upscaling investigation |
| `docs/PORTER_PERFORMANCE.md` | Porter bottlenecks, caches and parallel build strategy |
| `.github/workflows/build.yml` | Validation, APK build and alpha publishing |

## Credits and licensing

- [shirai91/nx2android](https://github.com/shirai91/nx2android) provides the porter, native runtime and Tomodachi game profile.
- [AMD FidelityFX FSR 1](https://github.com/GPUOpen-Effects/FidelityFX-FSR) provides the EASU/RCAS algorithm headers under the included MIT license.
- [mrcaddlr/nx2android-mobile](https://github.com/mrcaddlr/nx2android-mobile) provides the Android companion-app foundation. This dedicated project does not modify that repository.
- [A2redweb/nx2android-android-port](https://github.com/A2redweb/nx2android-android-port) is part of the Android frontend lineage.

Review the license and third-party notices for each upstream component before redistributing source or binaries. Retain all required notices and attribution.

Tomodachi Life, Nintendo Switch and related marks are trademarks of Nintendo. This is an independent compatibility project and is not affiliated with, sponsored by or endorsed by Nintendo.
