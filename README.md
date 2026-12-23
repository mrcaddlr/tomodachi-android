# Tomodachi Android

A dedicated Android porting app for **Tomodachi Life: Living the Dream** (Nintendo Switch).

This project builds on the Android front end from [mrcaddlr/nx2android-mobile](https://github.com/mrcaddlr/nx2android-mobile) and the porter from [shirai91/nx2android](https://github.com/shirai91/nx2android). It keeps the game's compatibility profile, app identity, device checks and build workflow focused on one title.

> This is a compatibility and porting project, not a Switch emulator. A successful APK build does not prove that the game will run correctly on a particular phone.

## Target

| Item | Value |
|---|---|
| Game | Tomodachi Life: Living the Dream |
| Title ID | `010051F0207B2000` |
| Tested game build in upstream profile | Update 1.0.4, `v262144` |
| Android game package | `org.nx2a.tomodachilifelivingthedream` |
| Target phone | Samsung Galaxy Z Fold6 |
| Target SoC / GPU | Snapdragon 8 Gen 3 / Adreno 750 |
| Target status | **Not yet device-verified** |

The upstream profile reports a successful 60 FPS test on a Lenovo Legion Y700 with Snapdragon 8 Elite / Adreno 830. That result is useful as a baseline, but it is not evidence that the Adreno 750 build is playable or reaches 60 FPS.

## Graphics compatibility

The Android front end contains a game-specific rule for title ID `010051F0207B2000` on Adreno 7xx devices. When the compatible Turnip driver is installed and the driver mode is **Auto**, the app can select it for this game to work around a reported Adreno compute-pipeline crash. Android's system Vulkan driver is not replaced.

Driver availability, correct driver selection and actual gameplay stability are separate checks. Do not treat installation of a driver as proof that the game works.

## What the app does

- Prepares an ARM64 Linux/proot workspace on Android.
- Downloads and verifies the pinned porter revision.
- Uses the upstream Tomodachi game and Android profiles.
- Rejects game dumps that do not identify as the target title.
- Builds the Android game APK and its separate data pack.
- Supports Android-side installation and data transfer through wireless debugging / Shizuku.
- Preserves generated output after the port completes.

The Android companion app has its own package ID, separate from the generated game package.

## Requirements

- ARM64 Android device with a compatible Vulkan implementation.
- Your own legally obtained Tomodachi Life game dump and matching update.
- Your own `prod.keys`.
- Enough free storage for the Linux workspace, tools, extracted game files and generated output.
- Internet access for first-run setup and tool downloads.

This repository and its releases do **not** include game dumps, firmware, keys, decrypted game content or Nintendo-owned assets. Never upload those files to GitHub or share them in an issue.

## Build and releases

Pushes to `main` run the regression checks and Android APK build. Successful builds publish an APK artifact and update the `latest` prerelease.

The workflow checks:
- Python and shell syntax in the bundled payload.
- Existing Python payload regression tests.
- Compatibility patches against the pinned porter revision and current upstream.
- Java tar extraction and library tests.
- The Android release APK build.

A successful CI run confirms that the app package can be built. It does not replace on-device testing of boot, island rendering, Mii creation, audio, save/load, frame pacing, thermal behaviour or long-session stability.

## Device test checklist

- [ ] Clean install and first-run workspace setup
- [ ] Porter sync and patch validation
- [ ] Correct title ID and game version detection
- [ ] APK build and generated data pack retained
- [ ] Install and first boot on Adreno 750
- [ ] Date / clock check and island load
- [ ] Camera, menus and Mii creation
- [ ] Mii faces, hair and depth rendering
- [ ] Audio playback without underruns
- [ ] Save, restart and load
- [ ] Frame-time consistency, shader stutter and dropped frames
- [ ] Sustained thermal and battery behaviour

## Project structure

- `app/` — Android companion application and bundled payload.
- `app/src/main/assets/nx2a/payload/` — porter integration, web UI, setup scripts and manifest.
- `tests/` — Python and JVM regression tests.
- `tools/` — reproducible build-tool and Android packaging helpers.
- `.github/workflows/build.yml` — validation and APK release workflow.

## Credits

- [A2redweb/nx2android-android-port](https://github.com/A2redweb/nx2android-android-port) — Android porting front end lineage.
- [shirai91/nx2android](https://github.com/shirai91/nx2android) — Switch-to-Android porter, game profile and native runtime.

The upstream repository documents its own license and third-party notices. This project retains attribution to the upstream authors; review each upstream component's license before redistribution.

Tomodachi Life is a trademark of Nintendo. This is an independent, non-commercial compatibility project and is not affiliated with or endorsed by Nintendo.
