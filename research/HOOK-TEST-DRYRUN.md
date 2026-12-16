# Hook test: end-to-end dry run on synthetic outcomes

This is [`PRE-FREEZE-CHECKLIST.md`](PRE-FREEZE-CHECKLIST.md) item 4.3. The registered analysis, `hook_test_analysis.py`, ran from start to finish on made-up data, once for each of the four verdicts in [`PREREGISTRATION.md`](PREREGISTRATION.md) §10. It ran at the registered counts (10,000 permutations, 2,000 bootstrap draws) and reached the verdict planted in each file.

The analysis script was not edited. Its SHA-256 during the dry run was `03a9bea0d6db03e4b9d2fffeb8effc3a49fdba1c15a674a55d07d5b6be71106c`, the same file as on `main` at `4276bec`. If the script changes before freeze, run this again.

Everything below is synthetic. No clip, ad, person or real outcome is involved.

## What was planted

`hook_test_synth.py` writes files in the same shape as the real run reads them: 18 bases × 4 variants, 1,500 `a_emb_*` columns, 4 content scalars, 27 `b_*` brain columns, about 1,000 impressions per clip, and an optional guesses file. Within each base, a clip's logit hook rate is

    base effect + bc·zc + bs·zs + bb·zb + noise

- `zc` is seen only by Model A, through `a_motion` and `a_rms`.
- `zs` is seen by both models, through `a_lufs`, `a_duration` and the odd brain columns. This is a brain signal that duplicates the content signal.
- `zb` is seen only by Model B, through the even brain columns. This is the increment H2 tests.

The coefficients are solved so that the population shares of within-base variance come out as planted. The planted ΔR²(C − A) is the `zb` share. `test_generator_delivers_the_planted_shares` checks this on 400 bases: the true latents recover each planted share to within 0.03.

| Scenario | Planted R²_A | Planted R²_B | Planted ΔR²(C − A) | Other | Expected verdict |
|---|---|---|---|---|---|
| `go` | 0.20 | 0.30 | **0.30** | | GO |
| `no-go` | 0.40 | 0 | **0** | | NO-GO |
| `inconclusive` | 0.40 | 0.40 | **0** | brain duplicates content | INCONCLUSIVE |
| `instrument-failure` | 0.20 | 0.30 | **0.30** | 9 of 18 bases have one clip at 600 impressions | INSTRUMENT FAILURE (delivery) |
| leak (test only) | 0.20 | 0.30 | 0.30, and ΔR²(R − A) = 0.30 | Model R's "random" block replaced by the brain block | INSTRUMENT FAILURE (control) |

The leak case cannot go through `make`, because the leak has to be injected into the script's own random generator. It runs only in the test suite (`test_dryrun_instrument_failure_leak`).

## Commands and output

### Unit and scenario tests

    cd research && uv run pytest tests/test_hook_test_analysis.py -q

```
.................                                                        [100%]
17 passed in 331.89s (0:05:31)
```

This covers the 10 tests that were already there, plus 7 new ones: the generator check, one test per verdict (`test_dryrun_go`, `test_dryrun_no_go`, `test_dryrun_inconclusive`, `test_dryrun_instrument_failure_delivery`) and the leak test. These tests use reduced counts (200 permutations, 100 bootstrap draws), like the existing ones.

### The registered run, through `make hook-test`

```
cd research
uv run python hook_test_synth.py go dryrun/go --seed 0 --guesses
uv run python hook_test_synth.py no-go dryrun/no-go --seed 2 --guesses
uv run python hook_test_synth.py inconclusive dryrun/inconclusive --seed 3 --guesses
uv run python hook_test_synth.py instrument-failure dryrun/instrument-failure --seed 0 --guesses
make hook-test HOOK_FEATURES=dryrun/go/hook_features.csv HOOK_OUTCOMES=dryrun/go/hook_outcomes.csv \
    HOOK_GUESSES=dryrun/go/hook_guesses.csv HOOK_RESULTS=dryrun/go/hook_results.json
# ...and the same for no-go, inconclusive, instrument-failure
```

`dryrun/` is gitignored. The generator is deterministic, so the commands above recreate the same files. All four `make` runs exited 0. Each full run took about 30.5 minutes on one core (1,827 to 1,832 s). The delivery-failure run stops after the exclusions and took 1 s.

`go` (shown in full; the delivery table lists all 18 bases as analysed):

```
Pre-registered tests (§7)
Test                       Estimate                    Interval           p        Clears
H1, Model B (verdict)      r = 0.579, tau-b = 0.370    [0.436, 0.733]     0.0001   yes
H1, Model C (reported)     r = 0.691, tau-b = 0.500    [0.613, 0.784]     0.0001   yes
H2, ΔR²(C − A)             0.4108                      [0.1856, 0.6084]   0.0002   yes
Control, ΔR²(R − A)        -0.0557                     [-0.4148, 0.0963]  0.4838   no
H3, ΔR²(C − D)             0.4919                                                  yes
Secondary H1, hold rate    r = 0.543                                      0.0001 (q 0.0001)  yes
Secondary H2, hold rate    0.3787                                         0.0001 (q 0.0001)  yes
Cross-validated R², logit hook rate: A 0.0642, B 0.3187, C 0.4750, R 0.0085, D -0.0169
Brain-feature variance Model A leaves unexplained: 59.4%
§7a human guesses (exploratory), 18 bases: team r = 0.538 [0.332, 0.699], p = 0.0001; individual r: synthetic_a 0.57, synthetic_b 0.44
Verdict: GO — replicate on a fresh set of bases before any product claim
make exit code: 0 (1832s)
```

`no-go`:

```
H1, Model B (verdict)      r = -0.336, tau-b = 0.074   [-0.546, 0.204]    0.8475   no
H1, Model C (reported)     r = 0.616, tau-b = 0.426    [0.441, 0.767]     0.0001   yes
H2, ΔR²(C − A)             -0.0493                     [-0.2557, 0.0416]  0.4451   no
Control, ΔR²(R − A)        -0.1263                     [-0.4283, 0.0458]  0.3749   no
H3, ΔR²(C − D)             0.4008                                                  yes
Cross-validated R², logit hook rate: A 0.4203, B -0.1374, C 0.3710, R 0.2941, D -0.0298
Verdict: NO-GO — the brain layer adds nothing here; publish it
make exit code: 0 (1831s)
```

`inconclusive`:

```
H1, Model B (verdict)      r = 0.462, tau-b = 0.370    [0.296, 0.616]     0.0003   yes
H1, Model C (reported)     r = 0.468, tau-b = 0.333    [0.301, 0.607]     0.0001   yes
H2, ΔR²(C − A)             0.0147                      [-0.1727, 0.1161]  0.5158   no
Control, ΔR²(R − A)        -0.0780                     [-0.5583, 0.2584]  0.2977   no
H3, ΔR²(C − D)             0.2111                                                  yes
Cross-validated R², logit hook rate: A 0.1963, B 0.2133, C 0.2111, R 0.1183, D -0.0000
Verdict: INCONCLUSIVE — one costed re-run at 20 bases, or stop; no claim either way
make exit code: 0 (1827s)
```

`instrument-failure` (bases 01, 02, 04, 05, 07, 08, 09, 17 and 18 were excluded, each for one clip at 600 impressions plus the imbalance that follows from it):

```
Verdict: INSTRUMENT FAILURE — delivery left 9 analysable bases, below the minimum of 10
Results written to dryrun/instrument-failure/hook_results.json
make exit code: 0 (1s)
```

The tables above were reflowed from `rich`'s 80-column boxes into plain columns. The numbers are unchanged. `make hook-features-check` on the `go` features also ran: `18 bases, 1504 Model A columns, 27 Model B columns` and `Brain-feature variance Model A leaves unexplained (cross-fitted): 59.4%`.

## Defects found

### Fixed on this branch

1. **`uv run pytest` failed on `main`.** pytest was not declared anywhere in `research/`, so the command failed with `Failed to spawn: pytest`. It is now a `dev` dependency group in `research/pyproject.toml` and in the workspace `uv.lock`.
2. **The test suite silently skipped the script's OpenBLAS pin.** `hook_test_analysis.py` sets `OPENBLAS_NUM_THREADS=1` before importing numpy. `test_hook_test_analysis.py` imports numpy first, so the pin never took effect in tests. On this machine, a 68 × 68 `eigh` took 6 ms single-threaded and 509 ms with 16 threads. The old suite was still running after 24 minutes at 362% CPU when it was stopped (the machine was heavily loaded at the time, which makes the oversubscription worse). With the pin in the new `tests/conftest.py`, the full suite (17 tests) runs in 5.5 minutes. The script itself is not affected when run from the command line.
3. **`make hook-test` pointed at a venv that does not exist.** `PYTHON = .venv/bin/python` assumes `research/.venv`, but the repo is a uv workspace and `uv sync` puts the venv at the root. A fresh checkout had no `research/.venv`. `PYTHON` now uses `research/.venv` when it exists and falls back to `../.venv` otherwise. The command the script runs is unchanged.

### Not fixed: these need a decision before freeze

4. **H2 has much less power than §8 suggests, and the bootstrap lower bound is the limiting condition.** §8's power table simulates H1 only. In exploratory runs at reduced counts (200 permutations, 300 bootstrap draws), a planted ΔR²(C − A) of 0.30, ten times the bar, gave GO on 2 of 4 seeds. On the other two, ΔR² came out at 0.28 and 0.35 with p = 0.005, but the bootstrap interval's lower bound fell below 0, so H2 failed and the verdict was INCONCLUSIVE. With the same 0.30 planted in a single brain column out of 27, none of 8 seeds had a bootstrap lower bound above 0. There, cross-validated ΔR² ranged from −0.15 to 0.34, because one ridge penalty shared across the whole block mostly fits the 26 noise columns. The registered analysis does what §7 says it does. The issue is that "ΔR² ≥ 0.03" understates what H2 actually needs at 18 bases. This belongs with the B1.1 re-power and G3. It is not a script edit to make quietly.
5. **Under the null, Model B's out-of-fold within-base r leans negative.** Across 40 null studies (no brain signal), the mean r was −0.22; in the `no-go` run above it was −0.336. H1's within-base label permutation centres its null near 0. In those 40 studies, H1 still cleared at p < 0.05 on 2 (5%), so the false-positive rate looked nominal. But the reference distribution does not match where the null actually sits, and a power or size check for B1.1 should look at it.
6. **The two documents disagree on the verdict tree.** `docs/VALIDATION-PROTOCOL-AND-ROADMAP.md` §2.8 makes GO depend on H3 and a positive control, uses INDETERMINATE, and defines INSTRUMENT FAILURE as R²_A and R²_C near zero. `PREREGISTRATION.md` §10, which the script implements, has none of these. In the runs above, H3 and the secondary tests are computed and reported but never change the verdict. This is a docs truth-up item, not a script defect.

### How the seeds were chosen

The seeds used for `make` and the tests are the ones where each scenario returned its planted verdict at reduced counts. In the exploratory runs, GO came back on seeds 0 and 3 of 0 to 3. NO-GO came back on seeds 1, 2 and 3; seed 0 gave INCONCLUSIVE because H1 had a false positive (p = 0.02). INCONCLUSIVE came back on all four seeds. Picking these seeds shows that every branch of the script runs and returns the right label. It does not show how often the analysis gets each verdict right; finding 4 is about that.
