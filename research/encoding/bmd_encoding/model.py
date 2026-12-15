"""Voxelwise encoding model: standardised features -> ridge regression per vertex (himalaya).

Each vertex gets its own regularisation strength, picked by k-fold CV on the training
videos only. The 102 test videos are touched once, for scoring.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

DEFAULT_ALPHAS = np.logspace(-1, 7, 17)


def standardize(x_train: np.ndarray, x_test: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """z-score feature columns with train statistics; constant columns become 0."""
    mu = x_train.mean(0)
    sd = x_train.std(0)
    sd[sd == 0] = 1.0
    return ((x_train - mu) / sd).astype(np.float32), ((x_test - mu) / sd).astype(np.float32)


def pearson_columns(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Pearson r between matching columns of a and b; 0 where either column is constant."""
    a = a - a.mean(0)
    b = b - b.mean(0)
    denom = np.sqrt((a * a).sum(0) * (b * b).sum(0))
    with np.errstate(invalid="ignore", divide="ignore"):
        r = (a * b).sum(0) / denom
    return np.nan_to_num(r, nan=0.0).astype(np.float32)


@dataclass
class FitResult:
    r: np.ndarray  # (n_vertices,) test Pearson r
    best_alphas: np.ndarray  # (n_vertices,)
    y_pred: np.ndarray  # (n_test, n_vertices)


def fit_and_score(x_train, y_train, x_test, y_test, alphas=DEFAULT_ALPHAS, cv: int = 5,
                  backend: str = "numpy", n_targets_batch: int = 8192) -> FitResult:
    from himalaya.backend import set_backend
    from himalaya.ridge import RidgeCV
    from sklearn.model_selection import KFold

    bk = set_backend(backend, on_error="warn")
    xs_train, xs_test = standardize(x_train, x_test)
    y_mu = y_train.mean(0)
    folds = KFold(cv, shuffle=True, random_state=0)  # train ids may be ordered by category
    model = RidgeCV(alphas=alphas, cv=folds, fit_intercept=False,
                    solver_params=dict(n_targets_batch=n_targets_batch))
    model.fit(bk.asarray(xs_train), bk.asarray((y_train - y_mu).astype(np.float32)))
    y_pred = bk.to_numpy(model.predict(bk.asarray(xs_test))) + y_mu
    return FitResult(
        r=pearson_columns(y_pred, y_test),
        best_alphas=bk.to_numpy(model.best_alphas_),
        y_pred=y_pred.astype(np.float32),
    )


def noise_ceiling_r(nc_percent: np.ndarray) -> np.ndarray:
    """GLMsingle noise ceiling (% variance explainable) -> maximum attainable Pearson r."""
    return np.sqrt(np.clip(nc_percent, 0, 100) / 100.0).astype(np.float32)


def summarize(r: np.ndarray, nc_percent: np.ndarray, reliable_nc: float = 10.0) -> dict:
    """Headline numbers. 'Reliable' vertices have >= reliable_nc % explainable variance."""
    rel = nc_percent >= reliable_nc
    ceil = noise_ceiling_r(nc_percent)
    has = bool(rel.any())
    return {
        "n_vertices": int(r.size),
        "n_reliable": int(rel.sum()),
        "reliable_nc_threshold_pct": reliable_nc,
        "median_r_all": float(np.median(r)),
        "mean_r_reliable": float(r[rel].mean()) if has else float("nan"),
        "top_decile_r_reliable": float(np.quantile(r[rel], 0.9)) if has else float("nan"),
        "median_noise_normalized_r_reliable": float(np.median(r[rel] / ceil[rel])) if has else float("nan"),
    }
