---
version: 1
slug: "web-js-views-home-js"
primary_target: "web/js/views/home.js"
related_targets: []
---

# Surface: 3D front page (Home route, web/js/views/home.js)

- Scope: replace the Home view with an immersive, scroll-driven Three.js story; existing tabs keep their pit-wall look (plus smoother transitions, separate task).
- Mode: Persuade. Audience: recruiters / hiring managers, laptop first, phones second.
- Job: in under a minute, believe "this student builds serious, verified, polished things", then press "Enter the pit wall" (opens Replay on demo round 1). GitHub is secondary.
- Proof (all real demo-season data, labelled synthetic): KAI, Port Aurora GP, lap 31 safety car, P4 on 11-lap hards; engine called BOX (high confidence); team stayed out; verdict F, cost 13.3 s and 2 places; what-if pit lap 31 → P2. Accuracy: 0.98 rank correlation, 0.36 s RMSE, 45% window hits (shown honestly).
- Constraints: no hype or invented claims; says plainly it's a simulated season and a student project; smooth (60 fps target, lazy-loaded 3D, reduced-motion fallback); not a template; no F1 branding; footer disclaimer stays.

## Direction contract

THESIS: The page is one lap-time trace you ride. The race's real data is the 3D world, and scrolling is time. It refuses the category default of a headline, three feature cards and a screenshot.

OWN-WORLD: Night-black ground, one red trace that glows where the car is, amber for neutralised laps, white for the car itself. Archivo at full width for display, JetBrains Mono for every figure. Thin floor grid fading into fog; no cards, no glass panels.

STORY: The visitor sees a call ("Box, box. Prove it."), rides KAI's race to the lap-31 safety car, watches the engineer call BOX and the team stay out, sees the trace split into reality versus the rewrite (P4 to P2), reads the F verdict and how accurate the engine is (misses included), then enters the app.

FIRST VIEWPORT: Left third: giant two-line headline "Box, box. / Prove it." (red second line), one sentence, red pill "Enter the pit wall" plus underlined "View the code". Right two-thirds: the 3D trace rising from bottom-left to the horizon, lap-31 spike lit amber with the BOX, BOX call tag. Synthetic-data line at the bottom.

FORM: Ride the data, dealt position 7 (lead). seed:124e8101c08a413f

FINISH: "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance"

## Open decisions
- Signature interaction: scroll-scrubbed camera along the trace with damped easing; the trace splits into two at the what-if.

## Decisions after review
- Synthetic-data note sits directly under the CTAs, not at the viewport bottom: at 390×844 the bottom of the first view is taken by the copy block, and the note must be visible without scrolling on every size.
- The what-if re-runs the exact stop the engine called (mediums, P4 → P2, 11.6 s), so the page proves the call it shows; the verdict names its own best alternative (hards, 13.3 s) separately.
- No hardcoded figures on the page: the engineering line carries no numbers.
