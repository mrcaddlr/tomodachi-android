# Tomodachi Android

**A dedicated Android porting app for Tomodachi Life: Living the Dream on Nintendo Switch.**

Tomodachi Android brings a focused, single-game workflow to Android. It uses the nx2android porter and its existing Tomodachi compatibility profile, wrapped in a dedicated companion app with title checks, Android-side setup, graphics-driver handling and a reproducible build pipeline.

This repository contains the app and compatibility integration. It does **not** contain the commercial game, firmware, decryption keys or extracted Nintendo content.

> **Status:** early development. The project can be built by GitHub Actions, but a successful APK build is not proof of successful gameplay. The Galaxy Z Fold6 / Adreno 750 remains the primary device target and is not marked playable until it has been tested on-device.

## At a glance

| | |
|---|---|
| Game | Tomodachi Life: Living the Dream |
| Nintendo title ID | `010051F0207B2000` |
| Profiled game update | 1.0.4 (`v262144`) |
| Game's Android package | `org.nx2a.tomodachilifelivingthedream` |
| Companion app package | `org.nx2a.tomodachiport` |
| Primary device target | Samsung Galaxy Z Fold6 |
| Target hardware | Snapdragon 8 Gen 3 / Adreno 750 |
| Android build architecture | ARM64 (`arm64-v8a`) |
| Main development branch | `main` |

## Compatibility, without the guesswork

The pinned upstream porter revision is:

`shirai91/nx2android @ 5efb9bcc460ff69931513d697f863950e47575d6`

That revision includes a Tomodachi profile for title ID `010051F0207B2000`, update 1.0.4 / `v262144`, and the Android package shown above. The profile includes its game-specific graphics settings, including the render condition needed for the Mii renderer's depth and colour passes.

The upstream profile documents a playable test on a Lenovo Legion Y700 (TB322FC) with Snapdragon 8 Elite, Adreno 830 and Android 16. It reports 60 FPS in the tested sequence. **That is an upstream result on different hardware. It is not a performance claim for the Fold6.**

The Android app checks the inspected title ID, supported profile and expected game build before allowing a port. It also fingerprints the selected files at inspection time and asks for a fresh inspection if they change before the build starts.

See [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md) for the device test matrix and the exact checks required before changing the Fold6 status.

## Graphics and the Fold6 target

The inherited Android front end includes automatic Vulkan-driver selection for game profiles that request a compatible driver. On the Fold6, the reported Adreno compute-pipeline issue makes driver compatibility an important test area.

A compatible Turnip driver may be selected when the required driver is installed and Auto mode is used. This is a workaround to investigate, not a guaranteed fix. It does not replace Android's system Vulkan driver, and selecting a driver does not prove the game boots or renders correctly.

The following must be measured on the actual target device:

- Game boot and island loading
- Camera movement, menus and Mii creation
- Mii face, hair and depth rendering
- Audio continuity
- Save, restart and load
- Average frame rate, frame-time percentiles and dropped frames
- Shader-compilation stutter
- RAM use, temperature and sustained performance

No Adreno 750 FPS target is promised until those tests have been run and recorded.

## What the companion app provides

- A dedicated Android application identity and Tomodachi-focused setup text.
- A bundled ARM64 proot environment and local porter service.
- Synchronization of a pinned porter revision rather than silently following upstream `main`.
- A title-specific inspection gate before porting.
- Game-specific app name and package selection, fixed to the upstream Tomodachi profile.
- Vulkan-driver inspection and app-local driver staging.
- Android installation and data-transfer helpers using supported Android debugging permissions.
- Build logs and diagnostics to help identify setup or porter failures.

The app is derived from the Android front end in [mrcaddlr/nx2android-mobile](https://github.com/mrcaddlr/nx2android-mobile). The original repository is not modified by this project.

## Requirements

You need:

1. An ARM64 Android device. The Fold6 is the primary development target.
2. Your own legally obtained copy of Tomodachi Life: Living the Dream.
3. The matching game update required by the pinned profile, version 1.0.4.
4. Your own `prod.keys` file.
5. Enough free storage for the Android workspace, porter tools, temporary extracted files, APK and generated game data pack.
6. Internet access for first-run setup and downloading the pinned porter and required build tools.

**Do not upload game dumps, `prod.keys`, firmware, extracted game files or generated proprietary game data to this repository, GitHub Issues, or public release pages.** The app does not bundle them.

## Build the Android app

The supported CI path is GitHub Actions.

1. Open the repository's **Actions** tab.
2. Select **tomodachi-android**.
3. Run it with **Run workflow**, or push a change to `main`.
4. Wait for the validation and APK build jobs to finish.
5. Download the `tomodachi-android-apk` artifact from the successful run, or use the corresponding alpha release when one has been published.

The workflow checks the Python payload, shell syntax, Tomodachi profile identity and version in the pinned porter, compatibility patches, JVM regression tests, and Android release APK packaging.

A failed build should be debugged from the first failing Actions step and its full log. Do not treat an uploaded artifact from an earlier run as the output of a newer failed run.

### Local build prerequisites

- JDK 17
- Gradle 9.3.1
- Android SDK Platform 37 and Android build-tools installed
- ARM64-compatible build tools for generating the bundled proot and root filesystem assets

The CI workflow is the reference build because it also prepares the native proot and Ubuntu rootfs assets. A plain local Gradle invocation without those generated assets is not equivalent to the complete CI build.

## Device testing

Use the checklist in [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md). Record the device model, Android version, GPU driver version, game build and test outcome together. Keep build success, first boot and sustained gameplay as separate milestones.

Current device status:

| Device | GPU | Status |
|---|---|---|
| Lenovo Legion Y700 TB322FC | Adreno 830 | Upstream profile reports playable; not a test performed by this project |
| Samsung Galaxy Z Fold6 | Adreno 750 | Primary target; device verification pending |

## Repository map

| Path | Purpose |
|---|---|
| `app/` | Android companion app, manifest, UI and bundled assets |
| `app/src/main/assets/nx2a/payload/` | Porter integration, local API, setup scripts and payload manifest |
| `app/src/main/assets/nx2a/payload/webgui/tomodachi_policy.py` | Single-title and game-build validation |
| `tests/` | Python and JVM regression tests |
| `tools/` | Proot, rootfs, manifest and native-tool build helpers |
| `docs/COMPATIBILITY.md` | Device compatibility and test requirements |
| `docs/COPY_DATA.md` | Manual data-pack transfer notes |
| `.github/workflows/build.yml` | Validation, Android APK build and alpha release |

## Upstream and attribution

- [shirai91/nx2android](https://github.com/shirai91/nx2android) provides the porter, native runtime and Tomodachi game profile.
- [mrcaddlr/nx2android-mobile](https://github.com/mrcaddlr/nx2android-mobile) provides the Android companion-app foundation.
- [A2redweb/nx2android-android-port](https://github.com/A2redweb/nx2android-android-port) is part of the Android front-end lineage.

Review the license and third-party notices for each upstream component before redistributing binaries or modified source. This repository should retain the required notices and attribution as the upstream components evolve.

Tomodachi Life and Nintendo are trademarks and intellectual property of Nintendo. This is an independent compatibility project and is not affiliated with, sponsored by or endorsed by Nintendo.
