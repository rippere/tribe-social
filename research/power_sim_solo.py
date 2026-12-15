"""Power re-run for a one-shooter hook test: fewer bases, and 3 or 4 variants per base.

PREREGISTRATION.md v0.5 assumes six shooters producing 18 bases x 4 variants (72 clips).
With one shooter, the clip count is the open question (gate G3). This script reruns the
section 8 simulation for 10, 12, 15 and 18 bases at 3 and 4 variants per base, so the
choice can be read off one table. It decides nothing.

The model and the primary test are the ones in power_sim2.py, generalised from 4 to K
variants per base:

- true hook quality q ~ N(0, SD_HOOK) per clip, logit units
- model prediction = rho * q/SD_HOOK + sqrt(1 - rho^2) * noise, so rho is the model's
  incremental skill after the content baseline
- hook rate = logistic(logit(P0) + base effect + q), measured on N_IMP impressions
- H1: centre prediction and logit hook rate inside each base, correlate across all clips,
  one-sided 5% test against the null rho = 0 (the 95th percentile of the null run)

Every cell draws from its own stream, seeded from SEED and the cell's (bases, variants,
rho), so a cell's value does not depend on which other cells were run.

The shooting-day column is an estimate, not a simulation output. It uses the step times
in build_shooting_guide.py (swipe file 30 min, plan 15, camera setup 5, shot list about 45,
edit about 45) and assumes 6 productive hours in a day. See SOLO-REPLAN.md.

Run:  uv run python power_sim_solo.py
"""
from __future__ import annotations

import argparse
import math

import numpy as np

SEED = 20260917
P0, SD_BASE, SD_HOOK = 0.25, 0.30, 0.25
N_IMP = 1_000
CPM = 8.0
COST_PER_CLIP = CPM * N_IMP / 1_000  # $8.00

SIMS = 8_000          # power runs per cell, as in power_sim2.py
NULL_SIMS = 40_000    # null runs per (bases, variants), as in power_sim2.py
RHOS = (0.3, 0.4, 0.5)
BASES = (10, 12, 15, 18)
VARIANTS = (3, 4)

# Registered section 8 row for 18 bases x 4 variants, rho 0.3 / 0.4 / 0.5.
REGISTERED_18x4 = (0.69, 0.91, 0.98)

# Shooting-day estimate. Minutes per base from build_shooting_guide.py: swipe file 30,
# plan 15, camera setup 5, shot list 45, edit 45. The split of the shot list and the edit
# into a body part and a per-opening part is an assumption (body 25 + 5 per opening, for
# 4 openings = 45), used only to scale the estimate to 3 variants.
FIXED_MIN_PER_BASE = 30 + 15 + 5
BODY_MIN = 25 + 25            # body share of shot list + edit
OPENING_MIN = 5 + 5           # per opening: film + edit
HIGH_FACTOR = 2.0             # high end: first-time solo, reshoots, gate failures
DAY_MIN = 6 * 60


def _rng(*key: int) -> np.random.Generator:
    return np.random.default_rng(np.random.SeedSequence(SEED, spawn_key=key))


def simulate(rng: np.random.Generator, bases: int, variants: int, rho: float,
             sims: int, n_imp: int = N_IMP, sd_hook: float = SD_HOOK):
    """Return (prediction, logit observed hook rate), each shaped (sims, bases, variants)."""
    shape = (sims, bases, variants)
    q = rng.normal(0, sd_hook, size=shape)
    pred = rho * (q / sd_hook) + math.sqrt(1 - rho ** 2) * rng.normal(0, 1, size=shape)
    base = rng.normal(0, SD_BASE, size=(sims, bases, 1))
    p = 1 / (1 + np.exp(-(np.log(P0 / (1 - P0)) + base + q)))
    obs = np.clip(rng.binomial(n_imp, p) / n_imp, 1e-4, 1 - 1e-4)
    return pred, np.log(obs / (1 - obs))


def within_r(pred: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Correlation across all clips after centring both inside each base (H1)."""
    a = pred - pred.mean(axis=2, keepdims=True)
    b = y - y.mean(axis=2, keepdims=True)
    num = (a * b).sum(axis=(1, 2))
    den = np.sqrt((a ** 2).sum(axis=(1, 2)) * (b ** 2).sum(axis=(1, 2)))
    return num / np.where(den == 0, np.nan, den)


def critical_r(bases: int, variants: int, sims: int = NULL_SIMS) -> float:
    """One-sided 5% critical value of within-base r when the model has no skill."""
    pred, y = simulate(_rng(bases, variants, 0), bases, variants, 0.0, sims)
    return float(np.quantile(within_r(pred, y), 0.95))


def power(bases: int, variants: int, rho: float, sims: int = SIMS,
          crit: float | None = None) -> float:
    if crit is None:
        crit = critical_r(bases, variants)
    pred, y = simulate(_rng(bases, variants, int(round(rho * 1000))), bases, variants, rho, sims)
    return float((within_r(pred, y) >= crit).mean())


def shoot_days(bases: int, variants: int) -> tuple[float, float]:
    """(low, high) working days for one person to plan, film and edit, rounded up to half days."""
    per_base = FIXED_MIN_PER_BASE + BODY_MIN + OPENING_MIN * variants
    low = bases * per_base / DAY_MIN
    high = low * HIGH_FACTOR
    return math.ceil(low * 2) / 2, math.ceil(high * 2) / 2


def table(bases=BASES, variants=VARIANTS, rhos=RHOS, sims=SIMS, null_sims=NULL_SIMS):
    rows = []
    for b in bases:
        for k in variants:
            crit = critical_r(b, k, null_sims)
            pw = tuple(power(b, k, r, sims, crit) for r in rhos)
            clips = b * k
            rows.append({"bases": b, "variants": k, "clips": clips,
                         "spend": int(round(clips * COST_PER_CLIP)), "crit": crit,
                         "power": pw, "days": shoot_days(b, k)})
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--bases", type=int, nargs="+", default=list(BASES))
    ap.add_argument("--variants", type=int, nargs="+", default=list(VARIANTS))
    ap.add_argument("--sims", type=int, default=SIMS)
    args = ap.parse_args(argv)

    rows = table(args.bases, args.variants, sims=args.sims)
    print(f"Solo re-power, seed {SEED}: {N_IMP:,} impressions/clip, ${CPM:.0f} CPM, "
          f"{args.sims:,} sims per cell, {NULL_SIMS:,} null sims, one-sided 5% within-base test\n")
    print("| Bases | Variants | Clips | Ad spend | Power rho=0.3 | Power rho=0.4 | Power rho=0.5 "
          "| 5% crit r | Shoot days, one person (est.) |")
    print("|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        p = r["power"]
        lo, hi = r["days"]
        print(f"| {r['bases']} | {r['variants']} | {r['clips']} | ${r['spend']:,} | {p[0]:.2f} | "
              f"{p[1]:.2f} | {p[2]:.2f} | {r['crit']:.3f} | {lo:g} to {hi:g} |")

    ref = next((r for r in rows if r["bases"] == 18 and r["variants"] == 4), None)
    if ref is not None:
        diffs = [abs(a - b) for a, b in zip(ref["power"], REGISTERED_18x4)]
        ok = max(diffs) <= 0.02
        print(f"\nCheck against registered 18 x 4 row {' / '.join(f'{v:.2f}' for v in REGISTERED_18x4)}: "
              f"{' / '.join(f'{v:.2f}' for v in ref['power'])}, max diff {max(diffs):.3f} "
              f"-> {'MATCH (within 0.02)' if ok else 'MISMATCH'}")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
