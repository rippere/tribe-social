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
.venv/bin/python -m pytest -q                   # 18 synthetic-data tests
.venv/bin/bmd-encode --subject 1 --features labels
.venv/bin/bmd-encode --subject 1 --features text
```

Each run writes `outputs/sub-XX_<features>/{summary.json, r.npy, vertex_index.npy}`. `summary.json` also reports `frac_alpha_at_grid_edge` (0.0 for both sub-01 runs; if it's well above 0, widen the alpha grid). Features are cached under `cache/`, keyed by a hash of the feature model, its parameters and the annotation file. The exit code is non-zero if any check fails. A fit takes about 1 minute on CPU.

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
2. Repeat across all 10 subjects (~30 GB).
3. The brain-alignment experiment: does aligning a vision model to TRIBE v2's synthetic responses beat plain feature distillation? It reuses this pipeline as the real-fMRI arm.
4. The VIBE reproduction (research doc §7, step 2).
