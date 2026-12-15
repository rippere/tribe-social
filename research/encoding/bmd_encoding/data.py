"""Load BOLD Moments Dataset (BMD) betas, noise ceilings and annotations.

BMD ships its prepared betas as Python pickles. Unpickling can run arbitrary
code, so every pickle here goes through SafeUnpickler, which only resolves the
numpy constructors these files actually contain and refuses anything else.
"""
from __future__ import annotations

import json
import pickle
import warnings
from dataclasses import dataclass
from pathlib import Path

import numpy as np

N_CORTEX = 59412  # fsLR32k grayordinates 0..59411 are cortex; the rest are subcortical

_ALLOWED_GLOBALS = {
    ("numpy.core.multiarray", "_reconstruct"),
    ("numpy._core.multiarray", "_reconstruct"),
    ("numpy.core.numeric", "_frombuffer"),
    ("numpy._core.numeric", "_frombuffer"),
    ("numpy", "ndarray"),
    ("numpy", "dtype"),
}


class SafeUnpickler(pickle.Unpickler):
    """Unpickler that only builds numpy arrays and plain Python containers."""

    def find_class(self, module: str, name: str):
        if (module, name) not in _ALLOWED_GLOBALS:
            raise pickle.UnpicklingError(f"blocked global in pickle: {module}.{name}")
        if module.startswith("numpy.core."):  # numpy 2 moved numpy.core -> numpy._core
            module = "numpy._core." + module.removeprefix("numpy.core.")
        return super().find_class(module, name)


def safe_load(path: Path):
    with open(path, "rb") as f:
        return SafeUnpickler(f).load()


@dataclass
class SubjectData:
    subject: int
    train_ids: list[str]  # annotation keys, e.g. "0001"
    test_ids: list[str]
    y_train: np.ndarray  # (n_train_videos, n_vertices), mean over repeats
    y_test: np.ndarray  # (n_test_videos, n_vertices), mean over repeats
    nc_test: np.ndarray  # (n_vertices,) noise ceiling: % variance explainable in the 10-repeat test mean
    vertex_index: np.ndarray  # (n_vertices,) grayordinate index of each kept column


def video_key(stim_id: str) -> str:
    """'vid0001' -> '0001' (the annotations.json key)."""
    return stim_id.removeprefix("vid")


def betas_dir(root: Path, subject: int) -> Path:
    return Path(root) / "derivatives/versionB/fsLR32k/GLM" / f"sub-{subject:02d}" / "prepared_betas"


def repeat_mean(betas: np.ndarray) -> np.ndarray:
    """(videos, repeats, vertices) -> (videos, vertices); NaN repeats ignored, all-NaN stays NaN."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        return np.nanmean(betas, axis=1).astype(np.float32)


def select_vertices(y_train, y_test, nc, cortex_only: bool) -> np.ndarray:
    keep = np.isfinite(y_train).all(0) & np.isfinite(y_test).all(0) & np.isfinite(nc)
    if cortex_only:
        keep[N_CORTEX:] = False
    return np.flatnonzero(keep)


def load_subject(root: Path, subject: int, cortex_only: bool = True) -> SubjectData:
    """Load one subject's repeat-averaged train/test betas, keeping finite (cortical) vertices."""
    d = betas_dir(root, subject)
    sub = f"sub-{subject:02d}"
    train_betas, train_stim = safe_load(d / f"{sub}_organized_betas_task-train_normalized.pkl")
    y_train = repeat_mean(train_betas)
    del train_betas
    test_betas, test_stim = safe_load(d / f"{sub}_organized_betas_task-test_normalized.pkl")
    y_test = repeat_mean(test_betas)
    del test_betas
    _, nc_test = safe_load(d / f"{sub}_noiseceiling_task-test_n-10.pkl")

    idx = select_vertices(y_train, y_test, nc_test, cortex_only)
    return SubjectData(
        subject=subject,
        train_ids=[video_key(s) for s in train_stim],
        test_ids=[video_key(s) for s in test_stim],
        y_train=y_train[:, idx],
        y_test=y_test[:, idx],
        nc_test=nc_test[idx].astype(np.float32),
        vertex_index=idx,
    )


def load_annotations(root: Path) -> dict:
    with open(Path(root) / "derivatives/stimuli_metadata/annotations.json") as f:
        return json.load(f)
