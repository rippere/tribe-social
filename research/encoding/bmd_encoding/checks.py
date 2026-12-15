"""Sanity checks that tell a real encoding model from a broken pipeline.

1. Shuffle null: break the video<->brain pairing in training. Test r must collapse to ~0.
2. Random-feature null: same dimensionality, pure noise features. Test r must be ~0.
3. ROI map: mean r per Cole-Anticevic network. Visual networks should beat e.g. somatomotor.
4. Noise ceiling: reported in model.summarize (r as a fraction of the attainable maximum).

The haemodynamic-lag check from docs/COMMERCIAL-ENCODING-MODEL-RESEARCH.md §5 does not
apply here: GLMsingle betas already fold the lag in. It belongs to the time-series stage (VIBE).
"""
from __future__ import annotations

import numpy as np

from .model import fit_and_score, summarize


def null_checks(x_train, y_train, x_test, y_test, nc, n_perm: int = 3, seed: int = 0,
                **fit_kwargs) -> dict:
    rng = np.random.default_rng(seed)
    shuffle = []
    for _ in range(n_perm):
        perm = rng.permutation(len(x_train))
        res = fit_and_score(x_train[perm], y_train, x_test, y_test, **fit_kwargs)
        shuffle.append(summarize(res.r, nc)["mean_r_reliable"])
    noise_train = rng.standard_normal(x_train.shape).astype(np.float32)
    noise_test = rng.standard_normal(x_test.shape).astype(np.float32)
    rand = fit_and_score(noise_train, y_train, noise_test, y_test, **fit_kwargs)
    return {
        "shuffle_mean_r_reliable": [float(v) for v in shuffle],
        "random_features_mean_r_reliable": summarize(rand.r, nc)["mean_r_reliable"],
    }


def load_ca_network() -> tuple[np.ndarray, dict[int, str]] | None:
    """Cole-Anticevic network atlas on the 91,282 fsLR32k grayordinates.

    Read from the .npz that ships inside the hcp-utils package. The package itself is not
    imported: its import-time surface loading fails on current nibabel.
    """
    import importlib.util
    from pathlib import Path

    spec = importlib.util.find_spec("hcp_utils")  # locates the package without executing it
    if spec is None or not spec.submodule_search_locations:
        return None
    path = Path(next(iter(spec.submodule_search_locations))) / "data" / "ca_network_1.1.npz"
    if not path.exists():
        return None
    z = np.load(path, allow_pickle=False)
    return z["map_all"], {int(i): str(lab) for i, lab in zip(z["ids"], z["labels"])}


def roi_table(r: np.ndarray, vertex_index: np.ndarray) -> dict[str, dict] | None:
    """Mean/p90 r per Cole-Anticevic network, best first. None if the atlas is unavailable."""
    atlas = load_ca_network()
    if atlas is None:
        return None
    map_all, labels = atlas
    net = map_all[vertex_index]
    out = {}
    for key, name in labels.items():
        mask = net == key
        if key == 0 or not mask.any():
            continue
        out[name] = {"n": int(mask.sum()), "mean_r": float(r[mask].mean()),
                     "p90_r": float(np.quantile(r[mask], 0.9))}
    return dict(sorted(out.items(), key=lambda kv: -kv[1]["mean_r"]))


def verdict(real_mean_r: float, nulls: dict, rois: dict | None, n_test: int) -> dict:
    """Pass/fail per check. These catch pipeline bugs; they do not grade the science.

    Tolerances scale with the test-set size: with n test videos the sampling SE of a null
    Pearson r is ~1/sqrt(n), and averaging over vertices barely shrinks it because the
    vertices share the same n test points. Every null must be within 1 SE of zero (either
    sign), and the real model has to clear the largest |null| by 1 SE.
    """
    se = 1.0 / np.sqrt(n_test)
    worst_null = max(abs(v) for v in nulls["shuffle_mean_r_reliable"] + [nulls["random_features_mean_r_reliable"]])
    checks = {
        "nulls_near_zero": bool(worst_null < se),
        "real_beats_nulls": bool(real_mean_r > worst_null + se),
    }
    if rois:
        visual = max((v["mean_r"] for k, v in rois.items() if k.lower().startswith("visual")), default=np.nan)
        somat = rois.get("Somatomotor", {}).get("mean_r", np.nan)
        checks["visual_beats_somatomotor"] = bool(visual > somat)
    checks["all_pass"] = all(checks.values())
    return checks
