# Tomodachi UI guidelines

These guidelines describe the Tomodachi Life-inspired look of Tomodachi Android and how to reproduce it in the Java/Android code. They are written so that an assistant, such as ChatGPT, can extend the UI or repair a compile error without changing the design.

Tomodachi Android is a porting companion, not the game. Keep the visual language original: soft, bright, rounded, and cheerful, but do not reproduce Nintendo logos, characters, Mii artwork, icons, fonts, sound, or screenshots. Do not copy protected game assets or present the companion app as an official Nintendo product.

## Design intent

The app should feel like a small, cozy island workshop. Think bright daytime sky, cream-white cards, bubbly rounded corners, one bubblegum-pink action per screen, and plain, warm sentences. Avoid anything that looks like a developer tool: no dense grids, no monospace-first layouts, no dark-only chrome, and no sharp corners.

## Design tokens

All colors live in `NativeUi.resolvePalette()` (main screens) and in `MainActivity.java` (splash and fallback screens). Keep both in sync when you change a value.

| Token | Light | Dark | Role |
|---|---|---|---|
| `BG` | `rgb(214, 240, 255)` `#D6F0FF` | `rgb(22, 32, 64)` `#162040` | Sky backdrop |
| `SURFACE` | `rgb(255, 255, 255)` | `rgb(36, 50, 92)` | Card background |
| `SURFACE_2` | `rgb(234, 246, 255)` | `rgb(50, 68, 118)` | Input fields, inset areas |
| `TEXT` | `rgb(43, 58, 103)` `#2B3A67` | `rgb(240, 246, 255)` | Headings, body text (navy ink) |
| `MUTED` | `rgb(110, 125, 163)` `#6E7DA3` | `rgb(160, 176, 214)` | Helper text, subtitles |
| `BLUE` | `rgb(63, 169, 245)` `#3FA9F5` | `rgb(110, 190, 255)` | Links, selected states, checkboxes |
| `PINK` | `rgb(255, 111, 163)` `#FF6FA3` | `rgb(255, 128, 176)` | Primary buttons, splash badge |
| `GREEN` | `rgb(64, 190, 138)` `#40BE8A` | `rgb(120, 226, 176)` | Success, finished states |
| `ORANGE` | `rgb(255, 176, 64)` `#FFB040` | `rgb(255, 200, 110)` | Warnings, slow or cautious states |
| `RED` | `rgb(235, 80, 98)` `#EB5062` | `rgb(255, 122, 136)` | Errors, destructive actions |

Shape tokens (in dp):

- Card corner radius: 26
- Card outline: 2 dp, light mode `0x332B3A67`, dark mode `0x6686A6FF`
- Pill button corner radius: 22 (all buttons, primary and secondary)
- Input field corner radius: 16
- Splash badge corner radius: 30
- Standard inset: 16 dp (12 dp in compact mode)

Type tokens:

- Use `tomoFont(bold)` for every label. It returns `sans-serif-rounded` on Android 10 and later and plain sans on older devices. Do not call `Typeface.create` with a literal family name in new code.
- Sizes go through `text(value, size, color, bold)`, which normalizes sizes to 11, 12, 13, 15, 16, 17, 20, 22, 28, or 34 sp.
- Title 22 bold, section heading 19 bold, card label 17 bold, body 14 regular, helper 13 regular.

Motion: short, springy transitions only (90 to 190 ms). Respect `reduceMotion`. Haptics use `KEYBOARD_TAP` and only when `hapticsEnabled` is true.

## Components

Use these existing helpers. Do not create a parallel style system.

### Card

```java
LinearLayout card = card();                 // rounded white card, 26 dp, soft outline
card.addView(text("Section title", 19, TEXT, true));
card.addView(text("Helper copy in a warm tone.", 14, MUTED, false));
pageHost.addView(card);
```

Cards stack vertically with a 16 dp bottom margin, which `card()` already applies. Use `addTop(parent, child, dpMargin)` for spacing inside a card.

### Primary and secondary buttons

```java
Button go = primary("Check files and build");   // pink pill, white bold label
Button ghost = pill("Choose game folder", false); // tinted blue pill
Button stop = destructive("Cancel build");      // red-tinted pill
addAction(card, go, "One line that explains what happens.", 14);
```

Rules: one primary (pink) action per screen. Every button gets an explanation line through `addAction`. Keep labels to two or three words, in sentence case.

### Input fields

```java
EditText name = field("Hint text");   // rounded inset field, no outline
```

### Choice menus

Use `IslandMenuSpinner` with `setMenuTitle(...)` instead of the platform spinner popup.

### Checkboxes

```java
CheckBox c = check("Label");
addTop(card, checkRow(c, "Short explanation under the option."), 8);
```

### Island illustration

`IslandIllustration` is a custom `View` drawn on a 360 by 150 logical grid. Its palette is: sky gradient `0xFFBFEBFF` to `0xFFFFF6D6`, sun `0xFFFFD45C`, clouds `0xFFFFFFFF`, sea `0xFF6EC8FF`, foam `0xFFDDF3FF`, island `0xFF8BE38F` and `0xFF5CC47E`, cottage wall `0xFFFFFFFF`, roof `0xFFFF8FB8`, door `0xFF6A7DC9`, windows `0xFFBDEBFF`, palm trunk `0xFFB8875C`, palm leaves `0xFF41C98A`. Keep the hero at about 132 dp tall.

### Splash

The splash shows a 88 dp pink rounded badge with "TL", a 24 sp title, and an 11 sp uppercase caption. It fades in with a 420 ms scale and alpha animation, then fades out after 650 ms.

## Copy tone

Warm, short, and reassuring. Use "your island", "your game", and "we'll check your files first". Avoid jargon in headings. Technical terms belong in the build log or in Advanced. Keep existing strings that tests depend on (see below).

## Layout rules

- Background is always `BG`. Never paint a full-screen card-colored background.
- Content lives inside `pageHost`, which holds cards in a vertical scroll.
- Keep at most one pink button visible per card.
- Never use a tab bar, a floating dock, or a bottom navigation bar. The app has one Build screen with Advanced and Settings reached from the top bar.
- Never add a Liquid Glass or blur dependency.

## Compile-safety

Minimum SDK is 27 (Android 8.1). Target and compile SDK are in `app/build.gradle`. Write code that compiles on API 27 and runs on newer versions.

Common pitfalls and their fixes:

1. **Newer APIs.** Anything from API 29 and up (for example `sans-serif-rounded`, `setLetterSpacing` on older targets, `Build.VERSION.SDK_INT >= 26` checks for `setSystemUiVisibility`) must be guarded with `Build.VERSION.SDK_INT` checks. `tomoFont()` already does this.
2. **Lambdas capture only effectively final locals.** If a local changes after it is captured, copy it into a new `final` variable first.
3. **Views must be created on the UI thread.** Use `main.post(...)` or `activity.runOnUiThread(...)` to touch views from `io` background tasks.
4. **`setBackground` with `GradientDrawable`.** Use `round(color, radiusDp, strokeColor, strokeDp)`. Pass `0` for no stroke, and do not pass a negative stroke width.
5. **Missing imports.** `Typeface`, `GradientDrawable`, `Build`, and `Color` are already imported. Add any new `android.*` import at the top of the file, not inline.
6. **Hard-coded hex without alpha.** Colors such as `0xFFRRGGBB` need the alpha byte. Use `tint(color, alpha)` for translucent variants.
7. **Duplicate field names after renames.** `CORAL` was renamed to `PINK`. Search the whole file for the old name before finishing.
8. **Don't add the word "dock" anywhere in NativeUi.java.** The contract test forbids it, and it appears in comments too.
9. **Keep `RED`, `GREEN`, and `ORANGE` as `int` fields.** Do not turn them into `Color` objects.
10. **Escape Java strings.** Use `\"` for quotes, and `\\` for backslashes. Typographic apostrophes (`’`) are safe inside string literals.

Quick fix procedure if the build fails:

1. Read the first error only. Java cascades errors, so later ones are usually noise.
2. Check the file and line. If it names a missing symbol, search for an existing helper with a similar name (`text`, `card`, `pill`, `primary`, `round`, `tomoFont`) before writing a new one.
3. If it is an API-level error, wrap it in a `Build.VERSION.SDK_INT` guard.
4. Re-run `python3 -m unittest tests/python/test_ui_contract.py` after the Java change. It catches copy and structure regressions.

## Contract tests

`tests/python/test_ui_contract.py` checks that the following remain true. Do not remove them without updating the test in the same change.

- The build screen contains `IslandIllustration`, `Choose game folder`, `Check files and build`, `Your island starts here`, and `Everything is ready. Your island is waiting.`
- `configureBuildSpeedPicker()` and `applyGameDriverProfile();` are still called from the build page.
- `buildPort()` calls `buildActivity()`. The build page shows "Build log" and "Your finished game".
- The app has no device tab, no dock, no `addNav(`, no `updateNav`, and no Liquid Glass references.
- Settings has "Services" and "Appearance" sections and no "Environment" section.
- The Advanced page keeps "Save location", "Optional build settings", "Graphics and drivers", and "Build environment".
- The screenshot workflow still captures build, advanced, graphics, and settings screens in light mode and build in dark mode.
- The Tomodachi palette tokens exist (`Color.rgb(214, 240, 255)`, `PINK = dark`, `tomoFont(`, `sans-serif-rounded`), `CORAL` is gone, and this guidelines file is present with its section headings.
