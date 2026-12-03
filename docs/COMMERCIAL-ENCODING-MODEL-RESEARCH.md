# Commercial brain-encoding model — research notes and next steps

_Last updated: 2026-12-03. Status: research only. Nothing has been built yet._
_Related: `NOTICE` (license terms; VIBE route, lines 35–45) · `docs/VALIDATION-PROTOCOL-AND-ROADMAP.md` (license as a kill switch, line 94)._

## Why this exists

PrePost scores clips with Meta's TRIBE v2. Both the code and the weights are **CC-BY-NC-4.0**, so it can't ship in a commercial product. No commercial-licensing channel from Meta was found. These notes collect what we learned about building or adopting a commercially licensable replacement, with short-form video as the target.

## 1. Licenses

| Item | License | Commercial? | Source |
|---|---|---|---|
| TRIBE v2 code + weights | CC-BY-NC-4.0 | No | https://github.com/facebookresearch/tribev2 · https://huggingface.co/facebook/tribev2 |
| VIBE (Algonauts 2025 #2) code | MIT | Yes (code only, no weights released) | https://github.com/Bicanski-NCG/VIBE |
| MedARC Algonauts 2025 code | MIT | Yes | https://github.com/MedARC-AI/algonauts2025 |
| BrainLM | CC-BY-NC-ND | No | https://github.com/vandijklab/BrainLM |
| Brain-JEPA | no license file | No (default) | https://github.com/Eric-LRL/Brain-JEPA |
| Meta brainmagick (MEG/EEG) | CC-BY-NC | No | https://github.com/facebookresearch/brainmagick |
| himalaya (GPU ridge) | BSD-3 | Yes | https://github.com/gallantlab/himalaya |
| Algonauts 2025 starter kit | CC0 | Yes | https://github.com/courtois-neuromod/algonauts_2025.competitors |

Feature models (verify each one again before use):
- **Apache-2.0:** DINOv2, SigLIP2, wav2vec2-base-960h, Qwen2.5-7B.
- **MIT:** V-JEPA 2, CLIP, Whisper, w2v-BERT 2.0.
- **Avoid:** Llama 3.x, which is under the community license, not a permissive one.
- **Not yet checked:** VIBE's other backbones (BEATs, SlowFast, Qwen-Omni, Qwen2.5-14B, LaBSE).

## 2. Datasets

| Dataset | What | License | Commercial? |
|---|---|---|---|
| NNDb (OpenNeuro ds002837) | 86 subjects, each watched one full film | CC0 | Yes |
| Narratives (ds002345) | 345 subjects, ~5 h of spoken stories | CC0 | Yes |
| studyforrest | ~2 h of *Forrest Gump*, 7T | PDDL | Yes |
| BOLD Moments (ds005165) | 10 subjects, ~1,000 three-second everyday-action clips, repeated viewings. The closest public data to short-form. | CC0 | Yes |
| CNeuroMod via Algonauts 2025 | ~65–80 h/subject of *Friends* and films | Algonauts release CC0. The full CNeuroMod bank is registered access with no redistribution. | Only the Algonauts CC0 subjects. Confirm with CNeuroMod. |
| THINGS-fMRI/MEG/EEG | still images | CC0 | Yes (not video) |
| HCP 7T movie | ~1 h of movie clips per subject | click-through data-use terms | Unclear. Needs counsel. |
| Natural Scenes Dataset | still images | research/education only | **No** |

**Stimulus copyright is separate from the brain-data license.** *Friends*, Hollywood films and Moments-in-Time clips keep their own copyright. Don't redistribute the stimuli. Whether features extracted from them create risk for a commercial model is an open question.

## 3. Landscape

- **VIBE** (Max Planck): fuses video, audio and text features and predicts fMRI parcels.
  - Scores: r ≈ 0.3225 in-distribution (*Friends* S07) and 0.2125 on six held-out films.
  - Feature models: BEATs, Whisper, SlowFast, V-JEPA 2, Qwen-Omni, Qwen2.5-14B, LaBSE.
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
- **Benchmarks:** Algonauts 2025 (Pearson r per parcel; whether the post-challenge leaderboard is still open is unverified) and Brain-Score (MIT license). Caveat: an ICLR 2026 paper argues that alignment benchmarks discriminate poorly between models. https://arxiv.org/html/2604.21780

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
6. **External scoring:** submit to the Algonauts leaderboard if it's still open.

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
| 1 | Download the Algonauts 2025 CC0 data, NNDb and BOLD Moments. Plan storage: ~960 GB needed vs. 559 GB free on `/mnt/external` (2026-12-03). | Data on disk |
| 2 | Set up VIBE and reproduce its S07 score on the DGX Spark. Pause the Spark LLM service while training. Expect roughly 2–4× A100 wall time (estimate). | r ≈ 0.29–0.32, and checks 2–4 in §5 pass |
| 3 | Swap all feature models for commercial-licensed ones, one at a time, keeping only swaps that improve held-out r. Try newer models as they're released and their licenses are checked. | Within ~80% of step 2 |
| 4 | Evaluate on BOLD Moments, and compare against TRIBE v2 (research comparison only, never shipped). | Clearly above the null |
| 5 | If steps 2–4 pass: short-form adaptation (§6), then consider Algonauts 2027. | — |

**Rough effort:** ~15–25 hours of hands-on time for steps 1–4, plus unattended compute (estimate).

## Open questions

- Is the Algonauts 2025 post-challenge leaderboard still accepting submissions?
- What's the exact CC0 scope of the CNeuroMod subjects in the Algonauts release?
- Do model features derived from copyrighted stimuli carry legal risk?
- What are the licenses of VIBE's remaining backbones (BEATs, SlowFast, Qwen-Omni, LaBSE)?
- What license will the Stanford Digital Brain Project use for its releases?
