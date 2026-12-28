---
name: Lap Zero
description: The race strategy app that tells you what the right call was, proves it, and lets you rewrite the race.
colors:
  ground-night: "#05070a"
  pitwall-black: "#07090c"
  bar-black: "#090c10"
  panel: "#0d1116"
  panel-raised: "#121820"
  hairline: "#1e2630"
  hairline-strong: "#2a3440"
  text: "#e8edf2"
  text-landing: "#eef2f6"
  text-body-landing: "#b8c3ce"
  text-muted-landing: "#a3afbb"
  text-note-landing: "#8b98a5"
  dim: "#9aa6b2"
  faint: "#7d8996"
  signal-red: "#ff3355"
  button-red: "#e0123f"
  button-red-deep: "#c40e36"
  trace-unridden: "#94404f"
  car-white: "#f4f7fa"
  green-flag: "#2fd68a"
  neutralised-amber: "#ffb224"
  info-blue: "#5aa9ff"
  purple: "#b98cff"
  compound-soft: "#ff4b4b"
  compound-medium: "#ffd23f"
  compound-hard: "#e8e8e8"
  compound-inter: "#39b54a"
  compound-wet: "#3d7cff"
typography:
  display:
    fontFamily: "Archivo, system-ui, Segoe UI, sans-serif"
    fontSize: "clamp(60px, 8vw, 6rem)"
    fontWeight: 900
    lineHeight: 0.88
    letterSpacing: "-0.035em"
    fontVariation: "\"wdth\" 118"
  headline:
    fontFamily: "Archivo, system-ui, Segoe UI, sans-serif"
    fontSize: "clamp(38px, 4.6vw, 4.25rem)"
    fontWeight: 900
    lineHeight: 0.95
    letterSpacing: "-0.03em"
    fontVariation: "\"wdth\" 112"
  call:
    fontFamily: "Archivo, system-ui, Segoe UI, sans-serif"
    fontSize: "clamp(46px, 6.2vw, 88px)"
    fontWeight: 900
    lineHeight: 0.95
    letterSpacing: "0.01em"
    fontVariation: "\"wdth\" 125"
  grade-landing:
    fontFamily: "Archivo, system-ui, Segoe UI, sans-serif"
    fontSize: "clamp(150px, 19vw, 280px)"
    fontWeight: 900
    lineHeight: 0.8
    fontVariation: "\"wdth\" 125"
  body-landing:
    fontFamily: "Archivo, system-ui, Segoe UI, sans-serif"
    fontSize: "clamp(18px, 1.45vw, 21px)"
    fontWeight: 400
    lineHeight: 1.5
  figure:
    fontFamily: "JetBrains Mono, ui-monospace, SF Mono, Menlo, Consolas, monospace"
    fontSize: "13px"
    fontWeight: 700
    fontFeature: "\"tnum\" 1"
  body:
    fontFamily: "Archivo, system-ui, -apple-system, Segoe UI, Roboto, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.45
  label:
    fontFamily: "Archivo, system-ui, -apple-system, Segoe UI, Roboto, sans-serif"
    fontSize: "12px"
    fontWeight: 600
    letterSpacing: "0.12em"
  action:
    fontFamily: "ui-monospace, SF Mono, JetBrains Mono, Menlo, Consolas, monospace"
    fontSize: "30px"
    fontWeight: 800
    lineHeight: 1.1
    letterSpacing: "0.06em"
  grade:
    fontFamily: "ui-monospace, SF Mono, JetBrains Mono, Menlo, Consolas, monospace"
    fontSize: "34px"
    fontWeight: 800
    lineHeight: 1
  wordmark:
    fontFamily: "Archivo, system-ui, Segoe UI, sans-serif"
    fontSize: "18px"
    fontWeight: 800
    lineHeight: 1
    letterSpacing: "0.28em"
rounded:
  flag: "3px"
  control: "4px"
  panel: "6px"
  chip: "10px"
  pill: "999px"
spacing:
  tight: "8px"
  grid-gap: "10px"
  panel-pad: "12px"
  gutter: "16px"
  stage-pad: "clamp(16px, 5.5vw, 80px)"
components:
  button-primary:
    backgroundColor: "{colors.button-red}"
    textColor: "#ffffff"
    rounded: "{rounded.control}"
    padding: "6px 12px"
  button:
    backgroundColor: "{colors.panel-raised}"
    textColor: "{colors.text}"
    rounded: "{rounded.control}"
    padding: "6px 12px"
  landing-cta:
    backgroundColor: "{colors.button-red}"
    textColor: "#ffffff"
    rounded: "{rounded.pill}"
    padding: "17px 32px"
  landing-cta-hover:
    backgroundColor: "{colors.button-red-deep}"
  panel:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.text}"
    rounded: "{rounded.panel}"
    padding: "{spacing.panel-pad}"
  chip:
    textColor: "{colors.dim}"
    rounded: "{rounded.chip}"
    padding: "1px 7px"
  tab:
    textColor: "{colors.dim}"
    padding: "10px 12px"
  tab-current:
    textColor: "{colors.text}"
  tyre-badge:
    size: "20px"
    typography: "{typography.label}"
---

# Design System: Lap Zero

## Overview

**Creative North Star: "The Pit Wall at Night"**

Lap Zero has two rooms under one roof. The **front page** (Home route, mode: Persuade) is a single lap-time trace you ride in 3D: the race's real data is the world, and scrolling is time. The **app** (Replay, Planner, What-If, Verdicts, Predictions, Accuracy, Model, About; mode: Operate) is a dense pit-wall engineer screen: timing tower, engineer call, stint charts, 1px borders. The front page sells the judgement; the app lets you check it.

Both rooms share the same night: a near-black ground, one signal red that means "the call" or "the cost", amber for neutralised laps (safety car, VSC), and monospace figures for every number. The front page is loud with one voice (giant wide Archivo, one glowing red trace, almost nothing else). The app is quiet and dense, and colour appears only where it carries meaning. Neither room decorates: no stock imagery, no generated pictures, no feature-card grids on the front page, no glass panels anywhere.

The world was dealt as "Ride the data" (seed 124e8101c08a413f, form position 7). It rejects the category default of a headline, three feature cards and a screenshot.

**Key Characteristics:**
- Night ground (#05070a on the front page, #07090c in the app) with thin hairlines, not boxes, doing the structure.
- One red (#ff3355) for the call, the cost and the active state; a deeper red (#e0123f) only as a filled button, because it passes AA with white text.
- Every figure set in monospace with tabular digits, so numbers line up and read as data.
- Scroll is time on the front page; the app responds instantly.
- Every number on the front page comes from the API; the demo season is labelled simulated.

## Colors

A night palette with one signal colour and a small set of meaning colours borrowed from the track: red for the call, amber for neutralised running, green for green flag and gains, and the five tyre compounds.

### Primary
- **Signal Red** (#ff3355): the second line of the headline, the BOX call, the F grade, the ridden part of the 3D trace, the active-tab underline, the Replay cursor, the red half of the wordmark. It means "this is the decision, or what it cost".
- **Button Red** (#e0123f): fill for the primary button in both rooms (4.85:1 with white text). Hover on the landing pill deepens to **Button Red Deep** (#c40e36).

### Secondary
- **Neutralised Amber** (#ffb224): safety car and VSC laps: the lit spike on the trace, the "Safety car" label, the SC flag, SC shading in charts (at 12% opacity), pit markers in the tower, the call-meta line.
- **Green Flag** (#2fd68a): green-flag state, STAY OUT calls, the what-if time gain, good chips, A grades.
- **Info Blue** (#5aa9ff): focus rings, links in the app, probability bars.

### Tertiary (tyre compounds, app only)
- **Soft** (#ff4b4b), **Medium** (#ffd23f), **Hard** (#e8e8e8), **Intermediate** (#39b54a), **Wet** (#3d7cff). Always paired with the letter S/M/H/I/W.

### Neutral
- **Ground Night** (#05070a): the front page's sky, fog colour, scrims and footer there.
- **Pit-wall Black** (#07090c): the app background (also the browser theme colour). The top bar and tabs share one sticky bar of **Bar Black** at 82% opacity with a 14px backdrop blur, so content scrolls under it.
- **Panel** (#0d1116), **Panel Raised** (#121820) and **Panel Hover** (#161d27): app panels; then inputs, buttons and key-value tiles inside them; then a hovered control.
- **Hairline** (#1e2630) and **Hairline Strong** (#2a3440): all borders and dividers. **Hairline Bright** (#4a5561): link underlines and hovered control borders.
- **Text** (#e8edf2 app, #eef2f6 front page); **Dim** (#9aa6b2, 7.9:1) for labels; **Faint** (#7d8996, 5.4:1) for notes, axis text and the footer.
- Front page body copy (#b8c3ce), muted nav/tags (#a3afbb), the synthetic-data note (#8b98a5).
- **Trace Unridden** (#94404f): the part of the 3D trace still ahead of the car. **Car White** (#f4f7fa): the car itself and the "Rewrite" line.

### Named Rules
**The Meaning-Only Rule.** Colour appears only where it carries meaning: a call, a flag state, a compound, a grade, a gain. If you remove the colour and nothing is lost, it should not have been there.

**The Two Reds Rule.** Signal Red (#ff3355) is for text, lines and marks; Button Red (#e0123f) is for filled buttons with white text. Do not swap them: white text on #ff3355 fails AA.

**The Letter-and-Colour Rule.** A tyre compound is never shown by colour alone; the letter S/M/H/I/W always goes with it.

## Typography

**Display font (front page):** Archivo variable, self-hosted (`/fonts/archivo-var-latin.woff2`, width 62–125%, weight 100–900, preloaded, `font-display: swap`). It is set heavy (900) and wide (112–125%) so headlines feel like a timing screen shouted across a garage.

**Figure font:** JetBrains Mono, self-hosted (latin and latin-ext subsets). Every number on the front page uses it. The app uses it too: `--mono` leads with JetBrains Mono, with tabular digits (`.num`).

**App UI font:** Archivo, the same self-hosted file as the front page, at normal width, 14px / 1.5. One family across the front page and the app, so entering the pit wall does not feel like a different site.

### Hierarchy (front page)
- **Display** (Archivo 900, wdth 118, clamp(60px, 8vw, 6rem), line-height 0.88, tracking -0.035em): the hero headline "Box, box. / Prove it." only.
- **Headline** (Archivo 900, wdth 112, clamp(38px, 4.6vw, 4.25rem), line-height 0.95, -0.03em, balanced): one per chapter.
- **Call** (Archivo 900, wdth 125, clamp(46px, 6.2vw, 88px)): the BOX call, in Signal Red. The result figure "P4 → P2" uses the same voice at clamp(54px, 7.4vw, 104px), white.
- **Grade** (Archivo 900, wdth 125, clamp(150px, 19vw, 280px), 140px on phones, line-height 0.8): the single verdict letter.
- **Body** (Archivo 400, clamp(18px, 1.45vw, 21px), line-height 1.5, max 31em).
- **Figures and tags** (JetBrains Mono 12–16px, 700 for inline figures): HUD rows, scene labels (uppercase, 0.06em), call meta, tags, the engineering line.

### Hierarchy (app)
- **Action** (mono 800, 30px / 1.1, 0.06em; 24px on phones): BOX / STAY OUT / BOX IN k.
- **Grade** (mono 800, 34px): verdict cards.
- **Big** (sans 700, 22px / 1.25): headline numbers in panels. Page titles clamp(22px, 4vw, 34px).
- **Body** (sans 14px / 1.45); tables 12–13px with mono cells in the tower.
- **Label** (sans 600, 12px, 0.12–0.14em, uppercase, Dim): panel titles and field labels; this is the pit-wall small-caps label.
- **Wordmark**: `LAP ZERO`, ZERO in Signal Red, Archivo 900, wdth 125, 15px, 0.3em, identical in the app and on the front page.

### Named Rules
**The Mono Figures Rule.** Any number a visitor might compare (lap, position, time, delta, percentage) is set in monospace with tabular digits.

## Layout

**App:** 16px gutter, content capped at 1600px. Panels sit in CSS grid with 12px gaps; inner rows use 8px gaps; panels pad 14px. Replay is a three-column grid (tower | call | feed, stints and scrubber spanning), two columns under 1100px, and a single column under 768px (call first, then scrubber, tower, feed, stints). Cards use `auto-fill, minmax(290px, 1fr)`. Density is deliberate: it is a working screen.

**Front page:** seven full-height scroll chapters (`--h` from 120 to 240 viewport heights each), each with a sticky stage. Copy sits in the left column (max 600px, stage padding clamp(16px, 5.5vw, 80px)) over a left-to-right scrim; the 3D trace fills the right two-thirds. Under 768px the copy drops to the bottom of the viewport (9vh padding) over a bottom-up scrim, the HUD moves to the top right, and the nav keeps only GitHub. The synthetic-data note sits directly under the CTAs so it is visible without scrolling at every size.

Works from 360px phones to 4K.

## Elevation & Depth

Flat. Structure comes from tonal layers (Ground Night → Panel → Panel Raised) and 1px hairlines, not shadows. On the front page, depth comes from the 3D scene itself: fog from 40 to 210 world units fades the trace and the floor grid into the night.

**Shadow Vocabulary**
- Tooltip (`0 6px 18px rgba(0,0,0,.5)`): the only drop shadow in the app, so a hover tooltip lifts above dense charts.
- Panel top edge (`inset 0 1px 0 rgba(255,255,255,.025)`): a barely visible lit edge, so panels read as surfaces rather than outlines.
- Front page "pools": a radial gradient of Ground Night (88–90% at the centre, fading out) behind each chapter's copy and the HUD, so the trace can pass behind text without cutting through it. This is legibility, not elevation.

**The Glow-Means-Now Rule.** On the front page, light means the present: the trace glows only at the car's position (an additive halo and a bright head on the ribbon). Everything behind is solid red; everything ahead is the dim unridden colour.

## Shapes

Quiet corners in the app: 3px for flags, 6px for controls, inputs, call boxes and feed items (`--radius-s`), 8px for panels (`--radius`), full pills for chips and the two segmented switches, full circles for tyre badges (20px, 3px ring in the compound colour). The front page has almost no boxes; its one shape is the full pill (999px) of the main CTA. Links everywhere are thin underlines in Hairline Bright that turn red on hover. No side bars: a call box or a highlighted feed item is tinted on all four sides in its meaning colour.

## Components

### Buttons
Plain and functional in the app, one loud pill on the front page.
- **App button** (`.btn`): Panel Raised fill, Hairline Strong 1px border, 6px radius, 34px tall, 13.5px 500 text. Hover: Panel Hover fill, Hairline Bright border. Selected (`aria-pressed=true`, the What-If presets): red border and a 8% red tint. Disabled: 50% opacity.
- **App primary** (`.btn.primary`): Button Red fill and border, white 600 text; darker red on hover. One per screen, for the action that runs something (Re-run the race, Score it).
- **Segmented switch** (`.mode`, `.seg`): a pill track in Panel with a Hairline Strong border; the chosen side fills with Hairline Strong. Used for Beginner/Expert and This race/Season table, never red.
- **Front page CTA** (`.lz-btn`, "Enter the pit wall"): Button Red, white 700 17px, 17px 32px, full pill. Hover Button Red Deep. Focus: 2px Info Blue outline, 4px offset. It opens Replay on demo round 1 at KAI, lap 31.
- **Front page link** (`.lz-link`, "View the code"): white 17px text, 1px #4a5561 underline at 6px offset, red underline on hover.

### Navigation
- **App bar** (`.appbar`): one sticky translucent bar holding the top row (wordmark, season/race pickers, Beginner/Expert switch) and the tabs, with a single bottom hairline. Not sticky on phones, where screen height matters more.
- **Selects**: 34px tall, Panel Raised fill, 6px radius, the browser arrow replaced by a thin Dim chevron.
- **Tabs**: 13.5px 500 Dim text, Text on hover; the current tab turns Text with a 2px Signal Red underline. Scrolls sideways on phones. Hidden on the front page.
- **Front page nav**: fixed, transparent-to-night gradient, Archivo wordmark left, five quiet text links right (#a3afbb, white on hover).

### Panels and chips (app)
- **Panel**: Panel fill, Hairline border, 8px radius, 14px padding, a Label-style uppercase title.
- **Chip**: 12px Dim text in a pill hairline outline; good / bad / warn variants colour the text and border green, red or amber over a 6% tint of the same colour.
- **Loading** (`.skel`): placeholder panels in the shape of the coming screen with a slow 1.4s sheen, instead of a line of "Loading…" text. The front page skips them; it draws its own first screen.
- **Never empty**: What-If opens with its most interesting preset already run, and Replay's radio feed opens with the engineer's last few calls before the chosen lap.
- **Error**: dark red box (#1a0b10, border #6a1f2d, text #ffc3cd) with a human message.

### Signature components
- **Engineer call** (app): a box tinted and outlined in the call's colour (green STAY OUT, red BOX, amber BOX IN k) with a mono 800 action word.
- **Timing tower** (app): mono 13px tabular rows, a 3px team-colour bar, row hover in Panel Raised, the focused driver tinted red at 12%.
- **Tyre badge** (app): 20px ring in the compound colour with the letter inside.
- **The ridden trace** (front page, `landing/scene.js`, Three.js r170 vendored, MIT, loaded through an importmap, lazy-imported): one driver's lap times as a ribbon, height = lap time on a log scale so a 1 s change reads and the safety car spikes. Ridden part Signal Red, unridden part #94404f, safety-car laps amber, car and rewrite line white, a floor grid (#34404e / #222b36) fading into fog. At the what-if it splits into "Reality" and "Rewrite". If WebGL fails, a 2D SVG fallback draws the same trace; if the API fails, the copy still reads.
- **Race HUD** (front page): fixed 220px mono readout (driver, lap, position, tyre, lap time, flag) with a hairline under the name; the flag reads green, or amber under the safety car.
- **Scene labels** (front page): uppercase mono 12px tags pinned to points on the trace (Lap 1, Pit stop, Safety car, Reality, Rewrite); the call tag shows "BOX, BOX" in Archivo red above its lap line.

### Motion
- **Scroll is time** (front page): each chapter maps its scroll progress to a lap, a camera shot, the reveal of the rewrite and the safety-car glow. The camera eases toward its target with exponential damping (`CAMERA_FOLLOW = 9` per second, about 0.3 s to catch up).
- **Copy**: rises in as its chapter arrives and leaves as it scrolls away, driven by one value: opacity, a 28px rise and up to 8px blur.
- **HUD**: fades and lifts 10px in over 450ms, cubic-bezier(.16, 1, .3, 1). Scene labels fade over 300ms.
- **Landing ↔ app**: View Transitions only between the front page and the app. Old page fades out in 95ms (ease-in); new page fades in over 240ms, cubic-bezier(.16, 1, .3, 1), rising 10px, after a 40ms delay.
- **Tabs**: switch instantly; buttons, tabs, toggles, tower rows and chips get a 150ms colour feedback only.
- **Reduced motion**: one fixed camera per chapter, no halo pulse, opacity-only copy, no view transitions, and all app transitions off.

**The Instant Tool Rule.** The app never animates content into place (the loading sheen is a placeholder, not content). Speed is the feature (interactions under 100 ms); motion is reserved for the front page and the one doorway between them.

## Do's and Don'ts

### Do:
- **Do** keep the night ground (#05070a front page, #07090c app) and structure with 1px hairlines (#1e2630, #2a3440).
- **Do** use Signal Red (#ff3355) only for the call, the cost, the current state and the wordmark's ZERO; use Button Red (#e0123f) for filled buttons with white text.
- **Do** use amber (#ffb224) for safety car and VSC, everywhere, and nothing else decorative.
- **Do** set every comparable number in monospace with tabular digits.
- **Do** show tyre compounds with both letter and colour (S #ff4b4b, M #ffd23f, H #e8e8e8, I #39b54a, W #3d7cff).
- **Do** pull every figure on the front page from the API, label the demo season as simulated, and phrase verdicts as model estimates.
- **Do** keep the footer disclaimer on every page, the front page included.
- **Do** give every motion a reduced-motion version and keep text contrast at WCAG AA.

### Don't:
- **Don't** put feature-card grids, glass panels or screenshots on the front page; the data trace is the picture.
- **Don't** hardcode figures in front page copy; if the API cannot supply a number, the sentence does without it.
- **Don't** animate content in the app tabs; switch instantly with a 150ms colour change at most.
- **Don't** use "F1", "Formula 1", the F1 logo, team logos or official fonts anywhere in Lap Zero's name, logo or marketing.
- **Don't** put white text on #ff3355, or show a compound by colour alone.
- **Don't** ship generated rasters; everything visual is drawn in code (SVG, Canvas, WebGL).
- **Don't** add small uppercase lines above headlines as decoration; uppercase mono is for data labels (the HUD, scene tags, panel titles, figure captions).
