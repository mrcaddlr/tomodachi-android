# Tomodachi UI guidelines

These guidelines describe the Tomodachi Life-inspired visual language used by Tomodachi Android. Keep the app an original porting companion, not a recreation of the game.

## Design intent

The interface should feel like a small, cozy island workshop: bright daytime sky, cream-white cards, rounded bubbly corners, one bubblegum-pink primary action per screen, and short reassuring copy. Avoid dense developer-tool layouts, monospace-first presentation, sharp corners, and dark-only chrome.

Do not reproduce Nintendo logos, characters, Mii artwork, icons, fonts, sound, or screenshots. Use original illustrations and app identity.

## Design tokens

All main-screen colors live in `NativeUi.resolvePalette()`. Keep the splash and fallback colors in `MainActivity.java` synchronized.

| Token | Light | Dark | Role |
|---|---|---|---|
| `BG` | `#D6F0FF` | `#162040` | Sky backdrop |
| `SURFACE` | `#FFFFFF` | `#24325C` | Card background |
| `SURFACE_2` | `#EAF6FF` | `#324476` | Inputs and inset areas |
| `TEXT` | `#2B3A67` | `#F0F6FF` | Headings and body text |
| `MUTED` | `#6E7DA3` | `#A0B0D6` | Helper text |
| `BLUE` | `#3FA9F5` | `#6EBEFF` | Links and selected states |
| `PINK` | `#FF6FA3` | `#FF80B0` | Primary actions |
| `GREEN` | `#40BE8A` | `#78E2B0` | Success |
| `ORANGE` | `#FFB040` | `#FFC86E` | Warnings |
| `RED` | `#EB5062` | `#FF7A88` | Errors |

Shape and type tokens:

- Cards: 26 dp corners, 2 dp soft outline.
- Buttons: 22 dp pill corners.
- Inputs: 16 dp corners.
- Standard card inset: 16 dp, compact inset: 12 dp.
- Use `tomoFont(bold)` for labels. It selects rounded sans on Android 10+ and a safe sans fallback on older devices.
- Use the `text(value, size, color, bold)` helper so text sizes remain normalized.

Motion should be short and springy, generally 90 to 190 ms. Respect `reduceMotion`. Haptics must respect the `hapticsEnabled` preference.

## Components

Reuse the existing helpers instead of creating a parallel style system.

- `card()`: rounded opaque surface with the standard outline and spacing.
- `primary(label)`: the single pink primary action.
- `pill(label, false)`: secondary blue-tinted action.
- `destructive(label)`: destructive action with clear red treatment.
- `field(hint)`: rounded inset input.
- `check(label)` and `checkRow(...)`: accessible checkbox and supporting copy.
- `IslandIllustration`: original island artwork drawn in code. Keep the hero compact and do not use game assets.

Every action button should have a short explanation through `addAction(...)`. Keep labels concise and in sentence case. Use `IslandMenuSpinner` for choice menus.

## Layout rules

- The background is always `BG`; never paint the full screen with a card color.
- Place content inside `pageHost`, which contains a vertical scroll of cards.
- Keep at most one pink primary action visible per card.
- Preserve the single main Build screen. Advanced and Settings are reached from the top bar.
- Do not add a tab bar, floating dock, bottom navigation, Liquid Glass, blur dependencies, or unrelated visual chrome.
- Maintain readable contrast, accessible touch targets, and responsive layouts.

## Copy tone

Use warm, short, reassuring sentences. Prefer plain wording such as “your island”, “your game”, and “we'll check your files first”. Keep technical terminology in build logs or Advanced.

## Compile-safety

The minimum SDK is 27 (Android 8.1). Keep new code compatible with API 27.

- Guard newer platform APIs with `Build.VERSION.SDK_INT`.
- Use `tomoFont(bold)` rather than literal font-family calls in new labels.
- Do not add dependencies for visual effects or blur.
- Preserve existing strings used by UI contract tests.
- Run the Python UI contract tests and Android build workflow after UI changes.
