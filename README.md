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
| Primary device target | Samsung Galaxy Z Fold6 |
| Target hardware | Snapdragon 8 Gen 3 / Adreno 750 |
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

The upstream profile reports a 60 FPS test on a Lenovo Legion Y700 (TB322FC) with Snapdragon 8 Elite, Adreno 830 and Android 16. This is an upstream result on different hardware, not a benchmark for the Galaxy Z Fold6.

| Device | GPU | Status |
|---|---|---|
| Lenovo Legion Y700 TB322FC | Adreno 830 | Upstream profile reports playable; not independently tested by this project |
| Samsung Galaxy Z Fold6 | Adreno 750 | Primary target; on-device verification pending |

The app validates the selected title ID, supported profile and expected update before porting. It also fingerprints the selected source files so a changed dump must be inspected again before the build proceeds.

See [Compatibility and device testing](docs/COMPATIBILITY.md) for the test matrix and required checks.

## What the app does

- Prepares an ARM64 proot workspace and its required build tools.
- Synchronizes the exact porter revision pinned in the payload manifest.
- Inspects the selected game and rejects unsupported title IDs or update profiles.
- Applies and validates the project's Tomodachi compatibility patches.
- Builds the Android game APK and its separate data pack.
- Provides a Library for the generated game APK and data pack.
- Includes Android installation and data-transfer helpers using wireless debugging / Shizuku.
- Keeps generated port output available after the build completes.
- Runs regression tests for payload policy, patching, archive extraction and Library operations.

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

Open [GitHub Releases](https://github.com/mrcaddlr/tomodachi-android/releases) and choose the newest **Tomodachi Android alpha** release. The companion APK is the porting app, not the Nintendo game.

GitHub Actions also uploads a `tomodachi-android-apk` artifact for qualifying builds. Use an artifact only after its workflow run has completed successfully.

### 2. Prepare your game files

Keep your source dump and update unchanged during inspection and porting. Have your own `prod.keys` ready. The app checks the title identity and supported update before allowing the build to continue.

### 3. Run the port

1. Install and open Tomodachi Android.
2. Complete first-run environment setup.
3. Select the folder containing the supported game files and provide the required key file.
4. Run game inspection and confirm the detected title and update.
5. Start the port and monitor the build log.
6. When it completes, keep both generated outputs: the game APK and its matching data pack.

### 4. Install the game and transfer its data

Install the generated game APK, then place the contents of its data pack in:

```
/sdcard/Android/data/org.nx2a.tomodachilifelivingthedream/files/
```

The companion app includes wireless-debugging / Shizuku-assisted transfer support. Android restricts ordinary apps from writing to another app's `Android/data` directory, so the available transfer route depends on Android version and granted permissions.

For manual transfer instructions and troubleshooting, see [Copying game data](docs/COPY_DATA.md).

## Updating an existing port

The project includes baseline and update-pack tooling intended to apply a compatible update to an existing generated data pack without requiring the original base dump to remain on the phone. This direction is designed for storage-limited devices.

The update pipeline must validate the update, preserve the last known-good data pack if anything fails, and retain user data. Do not assume every update-import step is exposed in the app UI or ready for general use until the corresponding release notes confirm it.

## Graphics and upscaling

The pinned renderer already includes **SGSR 1.0**, a shared Vulkan presentation upscaler. It improves reconstruction when the game's completed frame is enlarged to the display, but it does not lower the game's internal render resolution and therefore does not deliver the GPU workload reduction being investigated.

The next graphics milestone is a universal renderer-level render-scale path, controlled from the Android Library and applied without rebuilding or re-porting a game. It must preserve depth, UI, post-processing and other fixed-resolution resources. No FPS improvement is claimed until it is benchmarked on the Galaxy Z Fold6.

See [the upscaling architecture investigation](docs/UPSCALING.md) for the existing implementation, limitations and proposed engineering sequence.

## Build and continuous integration

Pushes to `main` and pull requests targeting `main` run the Android validation and APK build workflow.

The workflow currently:
- runs the Python regression suite;
- validates bundled Python and shell syntax;
- downloads the exact porter revision pinned by the payload manifest;
- checks the Tomodachi title ID, update and package identity in that revision;
- validates the compatibility patches against the pinned source;
- runs JVM archive-extraction and Library regression tests;
- prepares the Android build environment and builds the release APK against stable Android SDK Platform 36;
- publishes a versioned alpha release for qualifying non-PR builds.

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
- [ ] Install and first boot on Galaxy Z Fold6 / Adreno 750
- [ ] Clock/date handling and island loading
- [ ] Camera movement, menus and Mii creation
- [ ] Mii face, hair and depth rendering
- [ ] Audio continuity
- [ ] Save, restart and load
- [ ] Frame-time consistency, shader stutter and dropped frames
- [ ] Sustained thermal and battery behaviour
- [ ] Any future render-scale mode compared with native-resolution and SGSR-only baselines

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
| `.github/workflows/build.yml` | Validation, APK build and alpha publishing |

## Credits and licensing

- [shirai91/nx2android](https://github.com/shirai91/nx2android) provides the porter, native runtime and Tomodachi game profile.
- [mrcaddlr/nx2android-mobile](https://github.com/mrcaddlr/nx2android-mobile) provides the Android companion-app foundation. This dedicated project does not modify that repository.
- [A2redweb/nx2android-android-port](https://github.com/A2redweb/nx2android-android-port) is part of the Android frontend lineage.

Review the license and third-party notices for each upstream component before redistributing source or binaries. Retain all required notices and attribution.

Tomodachi Life, Nintendo Switch and related marks are trademarks of Nintendo. This is an independent compatibility project and is not affiliated with, sponsored by or endorsed by Nintendo.
