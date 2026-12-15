"""Fit one feature set on several BMD subjects and test whether the network ordering agrees.

    bmd-encode-all --bmd-root data/bold_moments --features labels               # subjects 1-10
    bmd-encode-all --bmd-root data/bold_moments --subjects 1 2 3 --features text

Each subject is fitted and checked exactly as `bmd-encode` does (outputs/sub-XX_<features>/).
Then the Cole-Anticevic networks are ranked by mean r within each subject, and the rankings are
compared pairwise with Spearman's rho. The result goes to outputs/across_subjects.json.

The pass rule (PASS_RULE below, and the README) was written before any multi-subject run.
Change it only in a commit that says why, before looking at the data it will be applied to.
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import time
from pathlib import Path

import numpy as np
from scipy.stats import rankdata

from .run import FEATURE_SETS, fit_subject

# Pre-registered thresholds for the A3 gate. See README "Across subjects: the pass rule".
MIN_SUBJECTS = 3
MIN_MEAN_PAIRWISE_RHO = 0.70
MIN_SUBJECT_RHO = 0.50  # each subject's mean rho with every other subject
MAX_PERM_P = 0.01
N_PERM = 10_000
PERM_SEED = 0

PASS_RULE = (
    f"pass iff (1) at least {MIN_SUBJECTS} subjects were requested and every one was fitted and passed "
    f"its own checks (nulls near zero, real beats nulls, visual beats somatomotor); "
    f"(2) mean pairwise Spearman rho of the per-network mean-r ordering >= {MIN_MEAN_PAIRWISE_RHO}; "
    f"(3) every subject's mean rho with the other subjects >= {MIN_SUBJECT_RHO}; "
    f"(4) label-permutation p < {MAX_PERM_P} ({N_PERM} permutations, seed {PERM_SEED})."
)


def network_rank_spearman(network_r: dict[int, dict[str, float]], n_perm: int = N_PERM,
                          seed: int = PERM_SEED) -> dict:
    """Agreement of per-network mean r orderings across subjects.

    network_r maps subject -> {network name: mean r}. Only networks present in every subject
    are compared. Spearman rho is Pearson r on ranks (average ranks for ties). The permutation
    null shuffles each subject's network labels independently and recomputes the mean pairwise rho.
    """
    subjects = sorted(network_r)
    if len(subjects) < 2:
        raise ValueError("need at least two subjects to compare orderings")
    networks = sorted(set.intersection(*(set(network_r[s]) for s in subjects)))
    if len(networks) < 3:
        raise ValueError(f"need at least three shared networks, got {networks}")
    ranks = np.array([rankdata([network_r[s][n] for n in networks]) for s in subjects])  # (S, N)

    rho = _rank_corr(ranks)  # (S, S)
    iu = np.triu_indices(len(subjects), k=1)
    pairs = {f"{subjects[i]}-{subjects[j]}": float(rho[i, j]) for i, j in zip(*iu)}
    mean_rho = float(np.nanmean(rho[iu]))
    off = rho.copy()
    np.fill_diagonal(off, np.nan)
    per_subject = {str(s): float(np.nanmean(off[k])) for k, s in enumerate(subjects)}

    rng = np.random.default_rng(seed)
    shuffled = rng.permuted(np.broadcast_to(ranks, (n_perm, *ranks.shape)), axis=2)  # (B, S, N)
    z = shuffled - shuffled.mean(2, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        z = z / np.linalg.norm(z, axis=2, keepdims=True)
        null = np.nanmean(np.einsum("bsn,btn->bst", z, z)[:, iu[0], iu[1]], axis=1)
    p = float((1 + np.sum(null >= mean_rho - 1e-12)) / (1 + n_perm))

    consensus = ranks.mean(0)
    order = [networks[k] for k in np.argsort(-consensus, kind="stable")]
    return {
        "networks": networks,
        "mean_pairwise_rho": mean_rho,
        "min_pairwise_rho": float(np.nanmin(rho[iu])),
        "per_subject_mean_rho": per_subject,
        "pairwise_rho": pairs,
        "perm_p": p,
        "perm_null_mean": float(null.mean()),
        "perm_null_p95": float(np.quantile(null, 0.95)),
        "n_perm": n_perm,
        "consensus_order": order,
    }


def _rank_corr(ranks: np.ndarray) -> np.ndarray:
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.corrcoef(ranks)


def _worst_abs_null(nulls: dict) -> float:
    """Largest |mean r| over the shuffle and random-feature nulls (the number checks.verdict tests)."""
    return float(max(abs(v) for v in nulls["shuffle_mean_r_reliable"] + [nulls["random_features_mean_r_reliable"]]))


def across_verdict(per_subject: dict[str, dict], stat: dict | None, n_requested: int) -> dict:
    """Apply PASS_RULE. per_subject maps subject -> {"ok": bool, "checks_pass": bool, ...}."""
    crit = {
        "enough_subjects": n_requested >= MIN_SUBJECTS,
        "all_subjects_fit_and_pass_checks": bool(per_subject) and len(per_subject) == n_requested
        and all(v.get("ok") and v.get("checks_pass") for v in per_subject.values()),
    }
    if stat is None:
        crit.update(mean_rho_ok=False, every_subject_rho_ok=False, perm_p_ok=False)
    else:
        crit["mean_rho_ok"] = bool(stat["mean_pairwise_rho"] >= MIN_MEAN_PAIRWISE_RHO)
        crit["every_subject_rho_ok"] = bool(all(v >= MIN_SUBJECT_RHO for v in stat["per_subject_mean_rho"].values()))
        crit["perm_p_ok"] = bool(stat["perm_p"] < MAX_PERM_P)
    return crit


def run_all(bmd_root: Path, subjects: list[int], feature_set: str, out_dir: Path, cache_dir: Path,
            stimuli_dir: Path | None = None, backend: str = "numpy", n_perm: int = 3,
            rank_perm: int = N_PERM, verbose: bool = True) -> dict:
    log = print if verbose else (lambda *a, **k: None)
    t0 = time.time()
    per_subject: dict[str, dict] = {}
    network_r: dict[int, dict[str, float]] = {}
    for s in subjects:
        try:
            summary = fit_subject(bmd_root, s, feature_set, out_dir=out_dir, cache_dir=cache_dir,
                                  stimuli_dir=stimuli_dir, backend=backend, n_perm=n_perm, verbose=verbose)
        except (OSError, ValueError, KeyError) as e:  # missing or malformed subject data is a fail, not a skip
            per_subject[str(s)] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            log(f"sub-{s:02d}: FAILED ({per_subject[str(s)]['error']})")
            continue
        rois = summary.get("rois") or {}
        per_subject[str(s)] = {
            "ok": True,
            "mean_r_reliable": summary["mean_r_reliable"],
            "checks": summary["checks"],
            "checks_pass": bool(summary["checks"]["all_pass"]),
            "nulls": summary["nulls"],
            "worst_abs_null": _worst_abs_null(summary["nulls"]),
            "network_mean_r": {k: v["mean_r"] for k, v in rois.items()},
            "summary": str(Path(out_dir) / f"sub-{s:02d}_{feature_set}" / "summary.json"),
        }
        if rois:
            network_r[s] = per_subject[str(s)]["network_mean_r"]

    stat, stat_error = None, None
    try:
        stat = network_rank_spearman(network_r, n_perm=rank_perm)
    except ValueError as e:
        stat_error = str(e)
    criteria = across_verdict(per_subject, stat, n_requested=len(subjects))
    result = {
        "feature_set": feature_set,
        "subjects": list(subjects),
        "per_subject": per_subject,
        "network_rank_spearman": stat if stat is not None else {"error": stat_error},
        "pass_rule": PASS_RULE,
        "criteria": criteria,
        "pass": bool(all(criteria.values())),
        "seconds": round(time.time() - t0, 1),
    }
    out = Path(out_dir) / "across_subjects.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2))
    if stat is not None:
        log(f"network order, mean pairwise Spearman rho = {stat['mean_pairwise_rho']:+.3f} "
            f"(min {stat['min_pairwise_rho']:+.3f}, perm p = {stat['perm_p']:.4f})")
        log("consensus order: " + " > ".join(stat["consensus_order"]))
    log(f"criteria: {criteria}")
    log(f"PASS: {result['pass']}  -> {out}")
    return result


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--bmd-root", type=Path, default=os.environ.get("BMD_ROOT"),
                   help="dir holding derivatives/ (env BMD_ROOT)")
    p.add_argument("--subjects", type=int, nargs="+", default=list(range(1, 11)))
    p.add_argument("--features", choices=FEATURE_SETS, default="labels")
    p.add_argument("--stimuli-dir", type=Path, default=None)
    p.add_argument("--out", type=Path, default=Path("outputs"))
    p.add_argument("--cache", type=Path, default=Path("cache"))
    p.add_argument("--backend", default="numpy", help="himalaya backend: numpy | torch | torch_cuda")
    p.add_argument("--n-perm", type=int, default=3, help="shuffle-null refits per subject")
    args = p.parse_args(argv)
    if args.bmd_root is None:
        p.error("--bmd-root or BMD_ROOT is required")
    if len(set(args.subjects)) != len(args.subjects):
        p.error("--subjects has duplicates")
    result = run_all(args.bmd_root, args.subjects, args.features, out_dir=args.out, cache_dir=args.cache,
                     stimuli_dir=args.stimuli_dir, backend=args.backend, n_perm=args.n_perm)
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
