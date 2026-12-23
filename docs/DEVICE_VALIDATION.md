# Device validation checklist

This checklist is for real-device testing after a signed alpha APK has passed CI. CI can validate the Android package, Python payload, update transactions, and app navigation. It cannot prove that the game boots or renders correctly without a real device and a user-supplied game installation.

## 1. Record the test environment

Record these values for every device run:

| Field | Value |
|---|---|
| Tomodachi Android version / Actions run | |
| Phone model | |
| Android version / API level | |
| SoC | |
| GPU / renderer string | |
| Vulkan driver and version | |
| Game version / update | |
| Available RAM and free storage | |

Do not include account identifiers, private file paths, `prod.keys`, or game dump files in a bug report.

## 2. Port and installation smoke test

- [ ] Complete the one-time environment setup.
- [ ] Select the existing game folder and confirm its files are detected.
- [ ] Run **Check files and build** with the Balanced preset.
- [ ] Confirm the build reaches completion and the APK is non-empty.
- [ ] Confirm the finished APK and data pack remain present after cleanup.
- [ ] Install the APK through Android's package installer.
- [ ] Transfer the matching data pack with the Shizuku action.
- [ ] Launch the game and confirm it reaches the title screen.

## 3. Gameplay smoke test

- [ ] Enter the game and confirm the island scene renders.
- [ ] Check Mii models, faces, hair, clothing, textures, and animation.
- [ ] Check shadows, transparency, depth effects, and UI.
- [ ] Check music and sound effects.
- [ ] Check touch controls and any supported controller input.
- [ ] Save, close the game, relaunch, and verify the save is retained.
- [ ] Background the app and resume the game.
- [ ] Run a sustained session and watch for crashes, visual corruption, thermal throttling, or memory pressure.

A successful APK build is not a successful gameplay test. Mark each item only after it has been checked on the device.

## 4. Update-only workflow test

For a data pack that already contains a valid update baseline:

- [ ] Open **Advanced → Update an existing game**.
- [ ] Select the existing data-pack folder.
- [ ] Select the matching game update NSP.
- [ ] Start **Update game data** and follow the job log on the Build screen.
- [ ] Confirm the updated data pack remains at the selected location.
- [ ] Transfer the updated pack with Shizuku and launch the game.

The update-only path must use the existing data pack, the update NSP, and the configured keys. It must not ask for the original base-game dump again. Older packs without a baseline need one fresh full port before they can use this path, provided baseline capture is supported for that game/layout.

## 5. Renderer diagnostics for internal-resolution research

The current diagnostic prepares both a one-submission Vulkan pass map and NVN GPU timestamp caller logging.

1. Open **Advanced → Graphics**.
2. Select the generated data-pack folder and choose **Prepare graphics diagnostics**.
3. Transfer that updated pack to the installed game.
4. Launch the game and play a representative scene for a short session.
5. Collect `/sdcard/Android/data/org.nx2a.tomodachilifelivingthedream/files/log.txt`.
6. Disable diagnostics in the app and transfer the updated pack again.

The log helps identify scene render targets and whether the game reads NVN timestamps. It does not itself enable internal resolution scaling or improve FPS. Do not send `prod.keys` or the game dump with the log.

## 6. Compatibility matrix

Only add a row after testing on physical hardware.

| Device / SoC | GPU | Android API | Driver | Port / launch | Gameplay | Update flow |
|---|---|---|---|---|---|---|
| | | | | | | |

## Release acceptance

A device is considered validated only when the APK installs, the game launches, gameplay remains stable, save data persists, and the update flow succeeds where a baseline-backed data pack is available. Graphics scaling claims additionally require repeatable GPU frame-time and image-quality measurements as described in [UPSCALING.md](UPSCALING.md).
