"""
hook_test_synth.py — synthetic hook-test studies with a planted ΔR², for the end-to-end dry run
of hook_test_analysis.py (PRE-FREEZE-CHECKLIST.md item 4.3).

Every number here is made up. Nothing in these files comes from a clip, an ad or a person.

Each study is n_bases x 4 variants (spoken, visual, text, cold), laid out exactly like the files
the real run reads: features (filename, a_emb_*, a_* scalars, b_*), outcomes (filename,
impressions, plays_3s, plays_15s, rejected) and, optionally, guesses (guesser, role, base,
variant, rank).

How the ΔR² is planted. Inside each base, a clip's logit hook rate is

    base effect + bc*zc + bs*zs + bb*zb + noise

with zc, zs, zb independent standard normals drawn per clip:
    zc  seen only by Model A (added to the a_motion and a_rms scalars)
    zs  seen by both models (added to a_lufs, a_duration and the odd b_* columns): brain
        redundant with content
    zb  seen only by Model B (added to the even b_* columns): the brain increment

Each latent is spread over several columns, as a real response would be across 27 ROI scores.
A latent planted in one column out of 27 is hard for the registered ridge to use, because it
shares one penalty across the block: see HOOK-TEST-DRYRUN.md, finding 4.

The coefficients are solved from the targets, so that over the population of clips the
within-base variance of the logit hook rate splits as

    R²_A  = content + shared        (what Model A could explain at best)
    R²_B  = brain + shared          (what Model B could explain at best)
    ΔR²(C − A) = brain              (the planted increment H2 tests)

and the rest is noise (the binomial sampling noise of ~1,000 impressions included). These are
population (oracle) values. The analysis's cross-validated estimates scatter widely around them
at 72 clips, in either direction.

Scenarios (one per §10 verdict of PREREGISTRATION.md):
    go                  brain 0.30, content 0.20      H1 and H2 should clear
    no-go               brain 0,    content 0.40      both should fail
    inconclusive        brain 0,    shared 0.40       H1 (Model B) clears, H2 does not
    instrument-failure  the go signal, but 9 of 18 bases under-deliver (§9 floor of 750
                        impressions), leaving fewer than the 10 bases §10 requires

Usage:
    .venv/bin/python hook_test_synth.py go /tmp/dryrun/go --guesses
    make hook-test HOOK_FEATURES=/tmp/dryrun/go/hook_features.csv \\
        HOOK_OUTCOMES=/tmp/dryrun/go/hook_outcomes.csv HOOK_GUESSES=/tmp/dryrun/go/hook_guesses.csv \\
        HOOK_RESULTS=/tmp/dryrun/go/hook_results.json
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from validate_stimuli import VARIANTS

SCALARS = ("a_lufs", "a_motion", "a_rms", "a_duration")
LOGIT_VAR = 0.5  # within-base variance of the logit hook rate, before binomial noise
BASE_MEAN = -0.5  # mean logit hook rate across bases: a hook rate near 38%
IMPRESSIONS = 1000  # target impressions per clip; each clip gets 95% to 105% of it
SHORT_IMPRESSIONS = 600  # one clip in each under-delivered base: below the §9 floor of 750


@dataclass(frozen=True)
class Plant:
    """Population shares of the within-base logit variance. brain is the planted ΔR²(C − A)."""
    brain: float = 0.0
    content: float = 0.0
    shared: float = 0.0
    underdelivered_bases: int = 0


SCENARIOS: dict[str, Plant] = {
    "go": Plant(brain=0.30, content=0.20),
    "no-go": Plant(content=0.40),
    "inconclusive": Plant(shared=0.40),
    "instrument-failure": Plant(brain=0.30, content=0.20, underdelivered_bases=9),
}

EXPECTED_VERDICT = {"go": "GO", "no-go": "NO-GO", "inconclusive": "INCONCLUSIVE",
                    "instrument-failure": "INSTRUMENT FAILURE"}


def binomial_var(p: float = 1 / (1 + np.exp(-BASE_MEAN)), n: int = IMPRESSIONS) -> float:
    """Approximate sampling variance of the empirical logit of k ~ Binomial(n, p)."""
    return 1.0 / (n * p * (1 - p))


def coefficients(plant: Plant) -> dict[str, float]:
    """Solve the latent coefficients and the extra noise sd so the shares come out as planted."""
    total = plant.brain + plant.content + plant.shared
    if min(plant.brain, plant.content, plant.shared) < 0 or total >= 1:
        raise ValueError("shares must be non-negative and sum to less than 1")
    v = LOGIT_VAR + binomial_var()  # total within-base variance, sampling noise included
    noise = v * (1 - total) - binomial_var()
    if noise < 0:
        raise ValueError("planted shares leave no room for the binomial sampling noise")
    return {"bc": float(np.sqrt(plant.content * v)), "bs": float(np.sqrt(plant.shared * v)),
            "bb": float(np.sqrt(plant.brain * v)), "noise_sd": float(np.sqrt(noise))}


def make_study(out_dir: Path, plant: Plant, n_bases: int = 18, p_emb: int = 1500, p_b: int = 27,
               seed: int = 0, guesses: bool = False) -> dict:
    """Write hook_features.csv, hook_outcomes.csv (and hook_guesses.csv) under out_dir.

    Returns the truth record (also written as truth.json): the plant, its coefficients, and the
    per-clip latents, so a test can check what the analysis recovered against what was planted.
    """
    if plant.underdelivered_bases > n_bases:
        raise ValueError("more under-delivered bases than bases")
    rng = np.random.default_rng(seed)
    c = coefficients(plant)
    p_a = p_emb + len(SCALARS)
    i_lufs, i_motion, i_rms, i_dur = (p_emb + SCALARS.index(c) for c in SCALARS)
    short = set(rng.choice(np.arange(1, n_bases + 1), plant.underdelivered_bases, replace=False).tolist())

    feats, outs, truth = [], [], []
    for b in range(1, n_bases + 1):
        body_a, body_b = rng.standard_normal(p_a), rng.standard_normal(p_b)
        base_effect = rng.normal(BASE_MEAN, 0.5)
        short_variant = rng.choice(VARIANTS) if b in short else None
        for v in VARIANTS:
            zc, zs, zb = rng.standard_normal(3)
            a = body_a + 0.3 * rng.standard_normal(p_a)
            bb = body_b + 0.3 * rng.standard_normal(p_b)
            a[[i_motion, i_rms]] += zc
            a[[i_lufs, i_dur]] += zs
            bb[1::2] += zs  # odd brain columns
            bb[0::2] += zb  # even brain columns
            logit = base_effect + c["bc"] * zc + c["bs"] * zs + c["bb"] * zb + c["noise_sd"] * rng.standard_normal()
            n = int(IMPRESSIONS * rng.uniform(0.95, 1.05))
            if v == short_variant:
                n = SHORT_IMPRESSIONS
            k = int(rng.binomial(n, 1 / (1 + np.exp(-logit))))
            name = f"base{b:02d}_{v}.mp4"
            feats.append({"filename": name, **{f"a_emb_{i:04d}": a[i] for i in range(p_emb)},
                          **{s: a[p_emb + j] for j, s in enumerate(SCALARS)},
                          **{f"b_{i:02d}": bb[i] for i in range(p_b)}})
            outs.append({"filename": name, "impressions": n, "plays_3s": k,
                         "plays_15s": int(rng.binomial(k, 0.4)), "rejected": ""})
            truth.append({"base": b, "variant": v, "zc": zc, "zs": zs, "zb": zb, "logit": logit})

    out_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(feats).to_csv(out_dir / "hook_features.csv", index=False)
    pd.DataFrame(outs).to_csv(out_dir / "hook_outcomes.csv", index=False)
    truth_df = pd.DataFrame(truth)
    if guesses:  # two guessers who see the hook quality through noise; exploratory input only
        rows = []
        for who, sd in (("synthetic_a", 0.5), ("synthetic_b", 1.5)):
            seen = truth_df.zc + truth_df.zs + truth_df.zb + sd * rng.standard_normal(len(truth_df))
            rank = seen.groupby(truth_df.base).rank(ascending=False).astype(int)
            rows.append(truth_df[["base", "variant"]].assign(guesser=who, role="synthetic", rank=rank))
        pd.concat(rows)[["guesser", "role", "base", "variant", "rank"]].to_csv(out_dir / "hook_guesses.csv", index=False)

    record = {"plant": asdict(plant), "coefficients": c, "seed": seed, "n_bases": n_bases,
              "p_emb": p_emb, "p_b": p_b, "underdelivered": sorted(short),
              "planted": {"r2_a": plant.content + plant.shared, "r2_b": plant.brain + plant.shared,
                          "delta_r2_c_minus_a": plant.brain},
              "clips": truth_df.to_dict(orient="records")}
    (out_dir / "truth.json").write_text(json.dumps(record, indent=2))
    return record


def oracle_delta_r2(truth: pd.DataFrame) -> dict[str, float]:
    """In-sample R² of the true latents on the within-base logit: what the plant delivered in this draw."""
    cols = ["zc", "zs", "zb", "logit"]
    d = truth[cols] - truth.groupby("base")[cols].transform("mean")

    def fit(xs: list[str]) -> float:
        X = d[xs].to_numpy()
        beta, *_ = np.linalg.lstsq(X, d.logit.to_numpy(), rcond=None)
        resid = d.logit.to_numpy() - X @ beta
        return float(1 - resid.var() / d.logit.var(ddof=0))

    r2_a, r2_c = fit(["zc", "zs"]), fit(["zc", "zs", "zb"])
    return {"r2_a": r2_a, "r2_c": r2_c, "delta_r2_c_minus_a": r2_c - r2_a}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("scenario", choices=sorted(SCENARIOS))
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--bases", type=int, default=18)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--guesses", action="store_true", help="also write a synthetic hook_guesses.csv")
    args = parser.parse_args(argv)
    rec = make_study(args.out_dir, SCENARIOS[args.scenario], n_bases=args.bases, seed=args.seed,
                     guesses=args.guesses)
    print(f"{args.scenario}: wrote {args.out_dir}/hook_features.csv, hook_outcomes.csv"
          f"{', hook_guesses.csv' if args.guesses else ''}, truth.json")
    print(f"planted R²_A {rec['planted']['r2_a']:.2f}, R²_B {rec['planted']['r2_b']:.2f}, "
          f"ΔR²(C − A) {rec['planted']['delta_r2_c_minus_a']:.2f}; under-delivered bases: {rec['underdelivered'] or 'none'}")
    print(f"expected verdict: {EXPECTED_VERDICT[args.scenario]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
