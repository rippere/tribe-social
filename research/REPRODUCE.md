# Reproducing the published Phase 1b correlation

The published pilot number is **r = 0.26, p = 0.23, n = 24**: the pre-registered script
(section 1) at two decimal places. Two pipelines read `research/scores.csv` +
`research/engagement.csv` and print slightly different values. This file lists both, verbatim.

Setup (from the repo root):

```bash
uv sync --all-packages
```

## 1. Pre-registered script: `research/phase1b_correlation.py`

`scores.csv` is a pre-v0.5 file (index-range ROI masks, no `hook_window_n` column), so the
script's pre-registration guard refuses it by default. That guard is deliberate and stays on.
To reproduce the published legacy numbers, opt in explicitly:

```bash
cd research
MPLBACKEND=Agg TRIBE_ALLOW_LEGACY_SCORES=1 ../.venv/bin/python phase1b_correlation.py
```

It prints a `*** LEGACY MODE ... ***` banner, then (composite vs the primary metric):

```
Composite r:
  vs likes_per_view: r=+0.255  p=0.2290
```

(Figure 1's panel B shows `r = 0.255, p = 0.2290`.) The opt-in only skips the "no
`hook_window_n`" check; a file that has `hook_window_n` > 3 (lagged hook window) is still refused.

The run also re-renders figures in `research/`: it overwrites the tracked
`figure1_correlation_panel.{png,pdf}` (the bytes depend on the matplotlib/font environment)
and writes untracked `figure2_roi_deepdive.{png,pdf}`. To leave the tree clean afterwards:

```bash
git checkout -- research/figure1_correlation_panel.png research/figure1_correlation_panel.pdf
rm -f research/figure2_roi_deepdive.png research/figure2_roi_deepdive.pdf
```

## 2. Web-app corpus builder: `apps/api/scripts/build_corpus_json.py`

```bash
.venv/bin/python apps/api/scripts/build_corpus_json.py
```

Prints (last lines of its summary):

```
  composite_r:         0.2495  p=0.2397
```

It rewrites `apps/api/data/corpus.json`; on this commit that file is unchanged.

## Why they differ

Same 24 videos, different composite and metric:

- `phase1b_correlation.py` z-scores each of the 7 ROI means across the corpus, then applies
  the weights (`composite_z`), and correlates with unrounded `likes / views`.
- The corpus builder correlates the stored `composite_raw` (the same weights applied to the
  raw, un-normalised ROI means), min-max scaled to 0-100 and rounded to 0.1, with
  `likes_per_1k` rounded to 0.1. Min-max scaling does not change r, so the gap comes
  almost entirely from weighting raw vs z-scored ROI means (ROIs have different scales, so
  the effective weights differ); the rounding moves p only in the 4th decimal.

Checked directly: z-composite vs likes/views gives 0.2551 / 0.2290; raw composite vs
likes/views gives 0.2496 / 0.2395; the builder's rounded variants give 0.2495 / 0.2397.
`research/tests/test_phase1b_reproduction.py` pins these numbers.

The canonical number is the pre-registered script's (section 1): r = 0.2551, p = 0.2290,
published at two decimal places as r = 0.26, p = 0.23. The README, CLAUDE.md, docs and site
quote that value. The corpus builder's 0.2495 / 0.2397 is a second pipeline and is not
quoted as the pilot result. The web dashboard's go/no-go card still shows the builder's r
("composite vs Likes/1K"), read from `corpus.json`.
