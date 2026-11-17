# Quality bar: before / after (Phase 17)

Measured on the demo season with headless Chromium (Playwright) and Lighthouse 12.6.1,
server running locally. Lighthouse emulates a mid-range phone.

| Check | Target | Before | After | |
|---|---|---|---|---|
| Published race renders | < 2 s | 84–178 ms (all tabs, 1366 px and 360 px) | 84–178 ms | ✅ |
| Lap step (tower redraw) | < 100 ms | 0.3–3 ms | same | ✅ |
| Live call request (uncached / cached) | < 100 ms | 41–54 ms / 4 ms | same | ✅ |
| What-if | < 1 s | 37 ms | 8–37 ms | ✅ |
| What-if Monte Carlo (200 runs) | < 5 s | 0.69 s | 0.69 s | ✅ |
| No sideways scroll at 360 px, single column < 768 px | none | 0 pages overflow | 0 | ✅ |
| Console errors (10 views × 2 widths) | 0 | 0 | 0 | ✅ |
| Visible keyboard focus | yes | 2 px outline on focus | same | ✅ |
| Keyboard control of Replay | ←/→, space | works | works | ✅ |
| Lighthouse performance | ≥ 90 | Replay **79** (layout shift 0.51) | 98–100 | ✅ fixed |
| Lighthouse accessibility | ≥ 90 | 95–100 (contrast, label mismatch) | 100 on every page | ✅ fixed |
| Lighthouse best practices | ≥ 90 | Replay 96 (small text) | 100 | ✅ fixed |
| Lighthouse SEO | ≥ 90 | 100 | 100 | ✅ |
| Text contrast WCAG AA (≥ 4.5:1) | all text | primary buttons **3.58:1** | 4.85:1 | ✅ fixed |
| Test coverage on `lapzero/` | ≥ 80% | 86% (data.py 64%) | **88%** (data.py 89%) | ✅ |

## What was fixed
1. **Layout shift on Replay (CLS 0.51 → 0.08).** Panels were filled after the data
   arrived, pushing content down. Fix: reserve space (minimum heights for the
   engineer panel, a skeleton for the key numbers, the stint chart's height computed
   from the number of drivers) and keep the footer from jumping while loading.
2. **Contrast.** White on the red primary button was 3.58:1; the button red is now
   `#e0123f` (4.85:1). All other text colours measure ≥ 5:1 on every background.
3. **Accessible names.** The wordmark had a screen-reader label that didn't contain
   its visible text, and one What-If dropdown had no label. Both fixed.
4. **Small text.** Labels, table headers, chips and chart text raised to 12 px.
5. **Untested real-data path.** `data.py`'s FastF1 code now runs in tests against a
   fake FastF1 built from the demo's FastF1-shaped data (coverage 64% → 89%).
