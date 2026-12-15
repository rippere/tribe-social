# Commercial brain-encoding model — research notes and next steps

_Last updated: 2026-12-15 (license and dataset tables re-checked against primary sources; see the `Checked` column). Status: research only. Nothing has been built yet._
_Related: `NOTICE` (license terms; VIBE route, lines 35–45) · `docs/VALIDATION-PROTOCOL-AND-ROADMAP.md` (license as a kill switch, line 94)._

## Why this exists

PrePost scores clips with Meta's TRIBE v2. Both the code and the weights are **CC-BY-NC-4.0**, so it can't ship in a commercial product. No commercial-licensing channel from Meta was found. These notes collect what we learned about building or adopting a commercially licensable replacement, with short-form video as the target.

## 1. Licenses

| Item | License | Commercial? | Source | Checked |
|---|---|---|---|---|
| TRIBE v2 code + weights | CC-BY-NC-4.0 (GitHub `LICENSE`; HF tag `cc-by-nc-4.0`) | No | https://github.com/facebookresearch/tribev2/blob/main/LICENSE · https://huggingface.co/facebook/tribev2 | 2026-12-15 |
| VIBE (Algonauts 2025 #2) code | MIT. The README says it only wraps external feature models and that users must comply with each model's own license. | Yes (code only, no weights released) | https://github.com/Bicanski-NCG/VIBE/blob/main/LICENSE | 2026-12-15 |
| MedARC Algonauts 2025 code | MIT | Yes | https://github.com/MedARC-AI/algonauts2025 | 2026-12-15 |
| BrainLM | CC-BY-NC-ND-4.0 | No | https://github.com/vandijklab/BrainLM/blob/main/LICENSE | 2026-12-15 |
| Brain-JEPA | no license file in the repo root | No (default) | https://github.com/Eric-LRL/Brain-JEPA | 2026-12-15 |
| Meta brainmagick (MEG/EEG) | CC-BY-NC-4.0 (repo archived) | No | https://github.com/facebookresearch/brainmagick/blob/main/LICENSE | 2026-12-15 |
| himalaya (GPU ridge) | BSD-3-Clause | Yes | https://github.com/gallantlab/himalaya | 2026-12-15 |
| Algonauts 2025 starter kit + data release | CC0-1.0 | Yes (fMRI data and code; not the movie stimuli, see §2) | https://github.com/courtois-neuromod/algonauts_2025.competitors | 2026-12-15 |

Feature models. A "Yes" covers the license only. It says nothing about the training data behind the weights.

| Model | License | Commercial? | Source | Checked |
|---|---|---|---|---|
| DINOv2 | Apache-2.0 (code and weights, per README) | Yes | https://github.com/facebookresearch/dinov2 · https://huggingface.co/facebook/dinov2-large | 2026-12-15 |
| SigLIP2 | Apache-2.0 | Yes | https://huggingface.co/google/siglip2-so400m-patch14-384 | 2026-12-15 |
| wav2vec2-base-960h | Apache-2.0 | Yes | https://huggingface.co/facebook/wav2vec2-base-960h | 2026-12-15 |
| Qwen2.5-7B / Qwen2.5-14B | Apache-2.0 | Yes | https://huggingface.co/Qwen/Qwen2.5-7B · https://huggingface.co/Qwen/Qwen2.5-14B | 2026-12-15 |
| Qwen2.5-3B (VIBE `features/qwen_text/extract_text_features.py`) | Qwen Research License: "for non-commercial purposes only" | **No** | https://huggingface.co/Qwen/Qwen2.5-3B/blob/main/LICENSE | 2026-12-15 |
| Qwen2.5-72B | Qwen License (custom; not Apache) | Unclear. Read the terms before use. | https://huggingface.co/Qwen/Qwen2.5-72B | 2026-12-15 |
| Qwen2.5-Omni-7B | Apache-2.0 | Yes | https://huggingface.co/Qwen/Qwen2.5-Omni-7B/blob/main/LICENSE | 2026-12-15 |
| Qwen2.5-Omni-3B (VIBE default Omni features) | Qwen Research License, non-commercial only | **No** | https://huggingface.co/Qwen/Qwen2.5-Omni-3B/blob/main/LICENSE | 2026-12-15 |
| V-JEPA 2 | MIT, except three data-utility files, which are Apache-2.0 | Yes | https://github.com/facebookresearch/vjepa2 · https://huggingface.co/facebook/vjepa2-vitl-fpc64-256 | 2026-12-15 |
| CLIP | MIT (repo `LICENSE`). The README and HF card state no separate weights license. | Yes (code); weights unverified | https://github.com/openai/CLIP | 2026-12-15, unverified (weights) |
| Whisper | MIT ("code and model weights", per README; HF card tags `apache-2.0`) | Yes | https://github.com/openai/whisper | 2026-12-15 |
| w2v-BERT 2.0 | MIT | Yes | https://huggingface.co/facebook/w2v-bert-2.0 | 2026-12-15 |
| BEATs (VIBE audio) | MIT, the `microsoft/unilm` repo license. Checkpoints are OneDrive links with no separate terms; they were trained on AudioSet. | Code yes. Weights unverified. | https://github.com/microsoft/unilm/tree/master/beats | 2026-12-15, unverified (weights) |
| SlowFast R101 (VIBE video, via `pytorchvideo` hub) | Apache-2.0 (`pytorchvideo` repo). Weights trained on Kinetics-400. | Code yes. Weights unverified. | https://github.com/facebookresearch/pytorchvideo | 2026-12-15, unverified (weights) |
| LaBSE (VIBE uses `setu4993/LaBSE`) | Apache-2.0 | Yes | https://huggingface.co/setu4993/LaBSE | 2026-12-15 |
| Llama 3.x (e.g. Llama 3.2, used by TRIBE v2) | Llama 3.2 Community License | Avoid: not a permissive license | https://huggingface.co/meta-llama/Llama-3.2-3B | 2026-12-15 |

**VIBE as published is not commercially clean.** The active inputs in its default config (`configs/features_default.yaml`) include Qwen2.5-Omni-3B features, which are under the non-commercial Qwen Research License. Its basic text extractor uses Qwen2.5-3B under the same license, though that input is commented out of the default config. Swap both before any commercial use (§7 step 3). Checked against VIBE commit `a1d6286` on 2026-12-15.

## 2. Datasets

| Dataset | What | License | Commercial? | Source | Checked |
|---|---|---|---|---|---|
| NNDb (OpenNeuro ds002837) | 86 subjects, each watched one full film | CC0 (OpenNeuro v2.0.0) | Yes | https://openneuro.org/datasets/ds002837 | 2026-12-15 |
| Narratives (ds002345) | 345 subjects, ~5 h of spoken stories | CC0 (OpenNeuro v1.1.4) | Yes | https://openneuro.org/datasets/ds002345 | 2026-12-15 |
| studyforrest | ~2 h of *Forrest Gump*, 7T | ODC PDDL 1.0 | Yes | https://www.studyforrest.org/access.html | 2026-12-15 |
| BOLD Moments (ds005165) | 10 subjects, 1,102 three-second everyday-event clips, repeated viewings. The closest public data to short-form. | CC0 for the brain data (OpenNeuro v1.0.4). The clips come from Moments in Time / Memento10k, and the paper says their frames are under licensing restrictions. | Brain data yes. The stimuli's terms are unverified. | https://openneuro.org/datasets/ds005165 · https://pmc.ncbi.nlm.nih.gov/articles/PMC11269733 | 2026-12-15 |
| CNeuroMod via Algonauts 2025 | 4 subjects (sub-01, 02, 03, 05). Per subject: ~65 h of training data (55 h of *Friends* S1–6 and 10 h of Movie10), plus *Friends* S7 and 6 OOD films. | The Algonauts release is CC0-1.0. CNeuroMod docs say 5 of its 6 subjects (sub-01, 02, 03, 05, 06) share their data openly under CC0. The full bank needs a Data Transfer Agreement, and that template is unpublished. | The CC0 subjects' fMRI, yes. The movies are copyrighted and not covered. | https://github.com/courtois-neuromod/algonauts_2025.competitors · https://docs.cneuromod.ca/contents/access.html | 2026-12-15 |
| THINGS-fMRI/MEG/EEG | still images | CC0 (OpenNeuro ds004192, ds004212, ds003825) | Yes (not video) | https://openneuro.org/datasets/ds004192 · https://openneuro.org/datasets/ds004212 · https://openneuro.org/datasets/ds003825 | 2026-12-15 |
| HCP 7T movie | ~1 h of movie clips per subject | WU-Minn HCP Open Access Data Use Terms (click-through). No non-commercial clause. Redistribution is allowed only under the same terms, with acknowledgment required. | Unclear. Needs counsel. | https://www.humanconnectome.org/study/hcp-young-adult/document/wu-minn-hcp-consortium-open-access-data-use-terms | 2026-12-15 |
| Natural Scenes Dataset | still images | NSD Data Access Agreement (a form); the terms are only shown after you submit it | Treat as **No** until the terms are read | https://naturalscenesdataset.org/ | 2026-12-15, unverified |

**Stimulus copyright is separate from the brain-data license.** *Friends*, Hollywood films and Moments-in-Time clips keep their own copyright. Don't redistribute the stimuli. Whether features extracted from them create risk for a commercial model is an open question.

## 3. Landscape

- **VIBE** (Max Planck): fuses video, audio and text features and predicts fMRI parcels.
  - Scores: the official challenge submissions scored r = 0.3198 in-distribution (*Friends* S07) and 0.2096 on six held-out films. The improved 20-seed ensemble reported afterwards scores 0.3225 and 0.2125, but the 0.2125 run was not submitted in time. Sources: https://arxiv.org/html/2507.17958v2 · https://arxiv.org/html/2508.10784v1 (checked 2026-12-15).
  - Feature models: BEATs, Whisper, SlowFast, V-JEPA 2, Qwen2.5-Omni (3B in the default config), Qwen2.5 (3B/14B/72B extractors), LaBSE. Licenses are in §1.
  - Cost: about 60 A100-hours for the full model, about 45 min per single model, about 960 GB of disk.
- **Algonauts 2025 lesson:** the top teams scored close together. Combining all three modalities mattered more than using built-in multimodal backbones. Source: https://arxiv.org/html/2508.10784v1
- **Stanford Digital Brain Project**, announced Nov 2026, Wu Tsai Neurosciences Institute.
  - People: Yamins, Grill-Spector, Gwilliams, Poldrack.
  - Data: 7T fMRI plus OPM-MEG while people view, describe and recall naturalistic videos.
  - Plans to share data and models openly. No license is named yet.
  - Sources: https://news.stanford.edu/stories/2026/11/stanford-digital-brain-project. Scale figures from The Transmitter: about 14k hours from about 100 people, scanning starting 2027. https://www.thetransmitter.org/funding/new-stanford-initiative-aims-to-build-digital-twin-of-human-brain/
- **Enigma Project / OmniMouse** (Tolias, Stanford): mouse visual cortex, not human. Low relevance.
- **Meta "Digital Brain Project"** (Apr 2026): a separate effort, about 15k hours of precision fMRI.
- **Algonauts 2027** (with CNeuroMod): fMRI recorded while people play video games. Launched end of 2026, runs to summer 2027, showcase at CCN 2027. https://neurostars.org/t/algonauts-project-2027-challenge/36372
- **Benchmarks:** Algonauts 2025 (Pearson r per parcel). Its post-challenge leaderboards are still open: Codabench competitions 9482 (in-distribution) and 9483 (OOD) show their phase as "Current" until 2075 (checked 2026-12-15). Brain-Score is another option (MIT license). Caveat: an ICLR 2026 paper argues that alignment benchmarks discriminate poorly between models. https://arxiv.org/html/2604.21780

## 4. Non-fMRI data routes

- **Consumer EEG:**
  - Prices: Muse ~$400–475, Emotiv EPOC X ~$999–1,199, OpenBCI Cyton+Daisy $2,499.
  - Low resolution: only coarse engagement or arousal signals.
- **Webcam eye-tracking:** RealEye charges ~$15 per recruited participant, plus a subscription.
- **Neuromarketing firms:** Neurons prices by quote only, with no data-licensing offer listed.
- **Behavioral proxies:** retention, completion and shares. The cheapest and cleanest option, and it's the outcome customers pay for.
- **Consent and privacy:** collecting neural data needs documented consent. Colorado, California and Montana treat neural data as sensitive data, and Colorado requires opt-in consent. Webcam face data may fall under biometric laws (e.g. Illinois BIPA, unverified).

## 5. How to verify a pipeline is correct

1. **Reproduce VIBE:** train on its data and expect r ≈ 0.29–0.32 on *Friends* S07.
2. **Brain-map sanity check:** visual features should predict visual cortex best, audio features auditory cortex, and language features the language areas.
3. **Shuffle / time-shift null:** misaligning stimulus and brain data should drop accuracy to about 0.
4. **Haemodynamic lag:** accuracy should peak with a ~5 s lag between stimulus and brain response.
5. **Noise ceiling:** use repeated clips (e.g. BOLD Moments) to report accuracy as a percentage of the achievable maximum.
6. **External scoring:** submit to the Algonauts 2025 post-challenge leaderboards (open, see §3).

## 6. Short-form adaptation ideas (untested)

- Train on 15–60 s windows of long-form data. Up-weight windows that look like short-form: fast cuts, faces talking to camera, music, on-screen text.
- Crop training video to vertical 9:16, centered on faces.
- Two stages: pretrain on long-form (Algonauts CC0, NNDb), then fine-tune and evaluate on BOLD Moments.
- Weight the first ~3 s of each clip, where the hook lands.
- Anchor to real short-form retention data through the engagement layer.
- Limitation: the BOLD signal is slow, so a 15 s clip gives only a few TRs.

## 7. Proposed next steps (pilot, stage-gated)

| # | Step | Go criterion |
|---|---|---|
| 1 | Download the Algonauts 2025 CC0 data, NNDb and BOLD Moments. Plan storage: ~960 GB needed vs. 482 GB free on `/mnt/external` (measured with `df -h /mnt/external`, 2026-12-15). | Data on disk |
| 2 | Set up VIBE and reproduce its S07 score on the DGX Spark. Pause the Spark LLM service while training. Expect roughly 2–4× A100 wall time (estimate). | r ≈ 0.29–0.32, and checks 2–4 in §5 pass |
| 3 | Swap all feature models for commercial-licensed ones, one at a time, keeping only swaps that improve held-out r. Try newer models as they're released and their licenses are checked. | Within ~80% of step 2 |
| 4 | Evaluate on BOLD Moments, and compare against TRIBE v2 (research comparison only, never shipped). | Clearly above the null |
| 5 | If steps 2–4 pass: short-form adaptation (§6), then consider Algonauts 2027. | — |

**Rough effort:** ~15–25 hours of hands-on time for steps 1–4, plus unattended compute (estimate).

## Open questions

- ~~Is the Algonauts 2025 post-challenge leaderboard still accepting submissions?~~ Yes (§3, checked 2026-12-15).
- CNeuroMod CC0 scope: the fMRI data and derivatives of sub-01, 02, 03, 05 and 06 are CC0. The *Friends* and Movie10 stimuli are not, so CC0 covering them would be wrong (§2). Still open: does anything in the CNeuroMod consent or ethics terms restrict commercial use of the CC0 subjects?
- Do model features derived from copyrighted stimuli carry legal risk?
- VIBE's backbones are now in §1. Qwen2.5-Omni-3B and Qwen2.5-3B are non-commercial. The terms for the BEATs and SlowFast *weights* are still unverified.
- What license will the Stanford Digital Brain Project use for its releases?
