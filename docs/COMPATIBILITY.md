# Tomodachi Life compatibility

## Pinned upstream profile

The pinned porter contains the game profile at `nxnative/dm/games/010051F0207B2000/`. It identifies title ID `010051F0207B2000`, game build `v262144` (update 1.0.4), Android package `org.nx2a.tomodachilifelivingthedream`, landscape orientation and the steady-clock setting. The graphics profile enables the render condition required for Mii face and hair rendering.

The upstream profile records a playable test on a Lenovo Legion Y700 (TB322FC), Snapdragon 8 Elite, Adreno 830, Android 16. It reports 60 FPS during the tested island and Mii-creation sequence. That is a result on that device, not proof of compatibility on other GPUs.

## Hardware coverage

The project targets ARM64 Android devices with a compatible Vulkan implementation. GPU-driver selection and compatibility must be based on detected hardware and verified driver metadata, not on one handset or a hardcoded preferred library.

The inherited Android frontend currently contains a title-specific Adreno 7xx workaround for a reported compute-pipeline crash. Treat it as a compatibility rule to validate, not as a universal recommendation. It does not replace Android's system Vulkan driver, and it does not establish that the game boots, renders correctly or sustains 60 FPS.

The Lenovo Legion Y700 result above is the only performance result currently documented by the pinned upstream profile. Other devices remain unverified until tested.

## Required device test sequence

1. Confirm the dump and update identify as title ID `010051F0207B2000` and build `v262144`.
2. Verify porter synchronization and patch validation.
3. Build the APK and retain the generated data pack.
4. Install and check first boot, clock/date handling and island load.
5. Check camera movement, menus and Mii creation.
6. Confirm Mii faces, hair and depth rendering are visible.
7. Check audio, save/restart/load and repeated launches.
8. Record average FPS, frame-time percentiles, dropped frames, shader stutter, RAM use and thermal behaviour during a sustained session.

Compatibility status belongs to a tested device + Android version + GPU driver + game build combination. An APK compiling successfully is only a build milestone.
