# Step 1: a voxelwise encoding model on BOLD Moments

This is step 1 of the brain-encoding track. It builds a small, real encoding model end to end, with the checks that prove it isn't fooling us, before scaling up to the VIBE reproduction in [`docs/COMMERCIAL-ENCODING-MODEL-RESEARCH.md`](../../docs/COMMERCIAL-ENCODING-MODEL-RESEARCH.md) §7.

The pipeline: **stimulus features → ridge regression per cortical vertex → Pearson r on held-out videos.**

- **Data.** The [BOLD Moments Dataset](https://openneuro.org/datasets/ds005165) (OpenNeuro ds005165, CC0; [Lahner et al. 2024](https://doi.org/10.1038/s41467-024-50310-3)): 10 subjects watched 1,102 three-second everyday-action clips.
  - Training set: 1,000 clips, each shown 3 times. Test set: 102 clips, each shown 10 times.
  - We use the versionB GLMsingle betas on the fsLR32k surface: one response per clip per vertex, so the HRF lag is already modelled.
- **Model.** [himalaya](https://github.com/gallantlab/himalaya) `RidgeCV` (BSD-3). Each vertex gets its own regularisation, chosen by 5-fold CV on the training clips only. The test clips are scored once.

## Results, sub-01 (59k cortical vertices; 34.8k "reliable", i.e. ≥10 % explainable variance)

| Features | Dims | Mean r (reliable) | Top-decile r | Median r / noise ceiling | Shuffle nulls | All checks |
|---|---|---|---|---|---|---|
| `labels`: multi-hot object/scene/action labels | 893 | 0.183 | 0.417 | 0.31 | 0.008, −0.001, 0.007 | pass |
| `text`: MiniLM embedding of 5 human captions | 384 | **0.287** | **0.560** | **0.52** | 0.005, 0.035, 0.015 | pass |
| `video`: DINOv2 frames | 384 | not yet run (stimuli gated, see below) | | | | |

Best networks (Cole-Anticevic) for `text`:
- Posterior-Multimodal: r 0.52
- Visual2: r 0.38
- Dorsal-attention: r 0.36
- Visual1 (primary visual cortex): r 0.25

That ordering is what semantic features should produce: higher visual and semantic cortex beat early visual cortex. Expect `video` features to pull Visual1 and Visual2 up.

## The checks (all in `bmd_encoding/checks.py`, run on every fit)

| Check | What it rules out | Pass rule |
|---|---|---|
| Shuffle null (3 refits) | Leakage, or the model learning dataset structure rather than stimulus→brain mapping | \|null r\| < 1/√n_test (≈0.10) |
| Random-feature null | Ridge fitting noise | Same rule |
| Real beats nulls | No signal at all | real > largest \|null\| + 1/√n_test |
| ROI map | Mis-registered vertices or a scrambled atlas | best Visual network > Somatomotor |
| Noise ceiling | Reading raw r out of context | Reported as r ÷ √(NC/100) |

The HRF-lag check from the research doc doesn't apply here, because GLMsingle betas already absorb the lag. It comes back at the time-series (VIBE) stage.

## Run it

```bash
cd research/encoding
uv venv && uv pip install -e '.[dev,text]'      # add ,video for DINOv2
./download_bmd.sh data/bold_moments 1           # ~3 GB for one subject
export BMD_ROOT=data/bold_moments
.venv/bin/python -m pytest -q                   # 29 synthetic-data tests
.venv/bin/bmd-encode --subject 1 --features labels
.venv/bin/bmd-encode --subject 1 --features text
```

Each run writes `outputs/sub-XX_<features>/{summary.json, r.npy, vertex_index.npy}`. `summary.json` also reports `frac_alpha_at_grid_edge` (0.0 for both sub-01 runs; if it's well above 0, widen the alpha grid). Features are cached under `cache/`, keyed by a hash of the feature model, its parameters and the annotation file. The exit code is non-zero if any check fails. A fit takes about 1 minute on CPU.

## Across subjects: the pass rule

Gate A3 asks one question: does the same network ordering hold in every subject? The rule below was written, and committed with `bmd_encoding/across.py` (constants at the top), before any multi-subject run on real data. Only sub-01 had been fitted when it was written. If the rule ever changes, the change goes in its own commit that says why, before the data it will be applied to has been looked at.

```bash
./download_bmd.sh data/bold_moments 1 2 3 4 5 6 7 8 9 10   # about 30 GB
.venv/bin/bmd-encode-all --features labels                  # subjects 1-10 by default
.venv/bin/bmd-encode-all --subjects 1 2 3 --features text
```

Each subject is fitted and checked exactly as `bmd-encode` does, into `outputs/sub-XX_<features>/`. Then `outputs/across_subjects.json` gets:

- `per_subject`: each subject's mean r, its own checks, and mean r per Cole-Anticevic network (or the error if it could not be fitted).
- `network_rank_spearman`: the statistic below, with every pairwise rho, each subject's mean rho with the others, the permutation p and null, and the consensus order.
- `pass`: true or false, with `criteria` showing which part failed.

**The statistic.** Within each subject, rank the 12 Cole-Anticevic networks by mean test r over their cortical vertices. Compare every pair of subjects with Spearman's rho on those ranks. Report the mean over pairs.

**The rule.** `pass` is true only if all four hold:

| # | Criterion | Threshold | Why this number |
|---|---|---|---|
| 1 | Every requested subject (at least 3) was fitted and passed its own checks | all of them | A subject whose pipeline fails its nulls can't vouch for an ordering. A subject that errors counts as a fail, not a skip. |
| 2 | Mean pairwise Spearman rho | ≥ 0.70 | Strong agreement on 12 items, well clear of the null (mean 0). |
| 3 | Each subject's mean rho with the others | ≥ 0.50 | Stops a high mean hiding one subject that disagrees. 0.50 is about the one-sided p = 0.05 critical rho for one pair at n = 12. |
| 4 | Permutation p: shuffle each subject's network labels independently, 10,000 times, seed 0 | < 0.01 | The agreement must be unlikely by chance. |

A fail is a result, not a bug to tune away. It gets reported as it lands.

**Tested on planted data** (`tests/test_across.py`): three fake subjects with the same planted network order give mean rho = 1.0 and pass; three with near-independent planted orders give |rho| < 0.5 and fail; a missing subject fails the gate without crashing the run.

### Results, all 10 subjects (`text` and `labels`)

Run on the real BOLD Moments betas for subjects 1-10, with the rule above unchanged:

```bash
./download_bmd.sh data/bold_moments 1 2 3 4 5 6 7 8 9 10
.venv/bin/bmd-encode-all --subjects 1 2 3 4 5 6 7 8 9 10 --features text   --backend torch_cuda --out results/text
.venv/bin/bmd-encode-all --subjects 1 2 3 4 5 6 7 8 9 10 --features labels --backend torch_cuda --out results/labels
.venv/bin/bmd-across-table results/text/across_subjects.json results/labels/across_subjects.json --readme README.md
```

These runs used the GPU backend (one RTX 5070), only for speed. On sub-01 `text` it gives the same numbers as the CPU (`numpy`) backend used for the sub-01 table above: mean r 0.28736 on both; every null and every network mean agrees within 1e-6.

`results/<features>/across_subjects.json` and each subject's `summary.json` are committed; the `r.npy` maps are not. The tables below are written by `bmd-across-table` (`bmd_encoding/report.py`) from those JSON files. Don't edit them by hand. "Worst |null| r" is the largest absolute mean r over the three shuffle refits and the random-feature null, which is the number each subject's `nulls_near_zero` check tests against 1/√102 ≈ 0.099.

<!-- across-table:text:start -->
**`text` features, subjects 1, 2, 3, 4, 5, 6, 7, 8, 9, 10**

| Subject | Mean r (reliable) | Worst \|null\| r | Own checks | Mean rho with others |
|---|---|---|---|---|
| sub-01 | 0.287 | 0.034 | pass | 0.85 |
| sub-02 | 0.192 | 0.048 | pass | 0.89 |
| sub-03 | 0.189 | 0.038 | pass | 0.87 |
| sub-04 | 0.213 | 0.049 | pass | 0.87 |
| sub-05 | 0.226 | 0.014 | pass | 0.89 |
| sub-06 | 0.199 | 0.042 | pass | 0.90 |
| sub-07 | 0.156 | 0.050 | pass | 0.82 |
| sub-08 | 0.230 | 0.037 | pass | 0.90 |
| sub-09 | 0.241 | 0.043 | pass | 0.89 |
| sub-10 | 0.213 | 0.022 | pass | 0.90 |

- Mean pairwise Spearman rho of the network order: **0.877** (min pair +0.706; permutation p = 0.0001, null 95th percentile +0.082, 10000 permutations)
- Consensus order: Posterior-Multimodal > Visual2 > Dorsal-attention > Visual1 > Language > Cingulo-Opercular > Ventral-Multimodal > Somatomotor > Auditory > Frontoparietal > Default > Orbito-Affective
- Gate criteria: enough_subjects yes, all_subjects_fit_and_pass_checks yes, mean_rho_ok yes, every_subject_rho_ok yes, perm_p_ok yes
- **A3 gate (`text`): PASS**
<!-- across-table:text:end -->

<!-- across-table:labels:start -->
**`labels` features, subjects 1, 2, 3, 4, 5, 6, 7, 8, 9, 10**

| Subject | Mean r (reliable) | Worst \|null\| r | Own checks | Mean rho with others |
|---|---|---|---|---|
| sub-01 | 0.183 | 0.031 | pass | 0.91 |
| sub-02 | 0.124 | 0.033 | fail (real_beats_nulls) | 0.87 |
| sub-03 | 0.117 | 0.014 | pass | 0.87 |
| sub-04 | 0.154 | 0.024 | pass | 0.82 |
| sub-05 | 0.157 | 0.019 | pass | 0.89 |
| sub-06 | 0.132 | 0.015 | pass | 0.86 |
| sub-07 | 0.111 | 0.030 | fail (real_beats_nulls) | 0.91 |
| sub-08 | 0.158 | 0.030 | pass | 0.84 |
| sub-09 | 0.160 | 0.005 | pass | 0.90 |
| sub-10 | 0.132 | 0.016 | pass | 0.87 |

- Mean pairwise Spearman rho of the network order: **0.873** (min pair +0.706; permutation p = 0.0001, null 95th percentile +0.083, 10000 permutations)
- Consensus order: Posterior-Multimodal > Visual2 > Dorsal-attention > Visual1 > Language > Ventral-Multimodal > Cingulo-Opercular > Somatomotor > Auditory > Default > Frontoparietal > Orbito-Affective
- Gate criteria: enough_subjects yes, all_subjects_fit_and_pass_checks NO, mean_rho_ok yes, every_subject_rho_ok yes, perm_p_ok yes
- **A3 gate (`labels`): FAIL**
<!-- across-table:labels:end -->

**What this says.** With `text` features, A3 passes: every subject clears its own nulls, and the network order agrees across all ten (mean rho 0.877; the weakest pair, 0.706, is still well above the permutation null's 95th percentile). With `labels` features, A3 fails as written. The network order agrees just as well (mean rho 0.873), but sub-02 and sub-07 fail their own `real_beats_nulls` check: their mean r (0.124 and 0.111) is below the largest |null| plus 1/√102 (0.132 and 0.129). Criterion 1 makes that a gate fail. The rule is not loosened after the fact. The plain reading is that the 893-dim multi-hot labels are too weak a feature set for that margin in every subject, not that the ordering disagrees.

### Video features (needs a human step)

The clips come from Moments in Time and are not on OpenNeuro. Download them from the [BMD stimulus page](https://boldmomentsdataset.csail.mit.edu/stimuli_metadata) after reading and accepting its terms of use; the page gives you the password. Never commit or redistribute the clips. Then:

```bash
uv pip install -e '.[video]'
.venv/bin/bmd-encode --subject 1 --features video --stimuli-dir data/bmd_stimuli
```

## Safety and licensing notes

- **Pickles.** BMD ships its betas as pickles. `data.SafeUnpickler` only rebuilds numpy arrays and refuses any other global, and a test proves it blocks a code-execution payload.
- **Commercially clean feature models.** MiniLM and DINOv2 are both Apache-2.0. himalaya is BSD-3 and BMD is CC0.
- **hcp-utils.** It is installed only to carry its Cole-Anticevic atlas `.npz`. It is never imported, because its import-time surface loading breaks on nibabel 5.

## Next

1. Video features, once the stimulus set is downloaded.
2. ~~Repeat across all 10 subjects with `bmd-encode-all`.~~ Done for `text` (pass) and `labels` (fail on two subjects' own checks); see the tables above. `video` follows once the stimuli are downloaded.
3. The brain-alignment experiment: does aligning a vision model to TRIBE v2's synthetic responses beat plain feature distillation? It reuses this pipeline as the real-fMRI arm.
4. The VIBE reproduction (research doc §7, step 2).
