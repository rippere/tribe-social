"""Tests on synthetic data with a known answer, so a pass means the pipeline is right, not just running."""
import json
import os
import pickle

import numpy as np
import pytest

from bmd_encoding import checks, data, features, model, run


# ---------- data: safe pickle loading ----------

class _Evil:
    def __reduce__(self):
        return (os.system, ("echo pwned",))


def test_safe_unpickler_blocks_code_execution(tmp_path):
    p = tmp_path / "evil.pkl"
    p.write_bytes(pickle.dumps(_Evil()))
    with pytest.raises(pickle.UnpicklingError, match="blocked global"):
        data.safe_load(p)


def test_safe_unpickler_loads_numpy_tuple(tmp_path):
    arr = np.arange(12, dtype=np.float64).reshape(3, 4)
    p = tmp_path / "ok.pkl"
    p.write_bytes(pickle.dumps((arr, ["vid0001", "vid0002"])))
    got, ids = data.safe_load(p)
    np.testing.assert_array_equal(got, arr)
    assert ids == ["vid0001", "vid0002"]


def test_repeat_mean_ignores_nan_repeats():
    b = np.array([[[1.0, 2.0], [3.0, np.nan]]])  # 1 video, 2 repeats, 2 vertices
    np.testing.assert_allclose(data.repeat_mean(b), [[2.0, 2.0]])


def test_select_vertices_drops_nonfinite_and_subcortex():
    n = data.N_CORTEX + 3
    yt, ys, nc = np.zeros((2, n)), np.zeros((2, n)), np.ones(n)
    yt[0, 5] = np.nan
    nc[7] = np.nan
    idx = data.select_vertices(yt, ys, nc, cortex_only=True)
    assert 5 not in idx and 7 not in idx and idx.max() < data.N_CORTEX
    assert len(data.select_vertices(yt, ys, nc, cortex_only=False)) == n - 2


# ---------- features ----------

ANN = {
    "0001": {"objects": [["duck", "bird"], ["duck", "--"]], "scenes": ["pond"], "actions": ["swimming"]},
    "0002": {"objects": [["dog", "--"]], "scenes": ["park"], "actions": ["running", "running"]},
    "0003": {"objects": [["duck", "--"]], "scenes": ["unseen"], "actions": ["swimming"]},
}


def test_label_features_vocab_from_train_only():
    x_tr, vocab = features.label_features(ANN, ["0001", "0002"], min_count=1)
    assert "objects:--" not in vocab
    np.testing.assert_allclose(x_tr.sum(1), 1.0)
    x_te, _ = features.label_features(ANN, ["0003"], vocab=vocab)
    assert "scenes:unseen" not in vocab
    assert x_te[0, vocab.index("objects:duck")] > 0


@pytest.mark.parametrize("n_frames,n_samples", [(90, 8), (5, 8), (1, 1)])
def test_sample_frame_indices_in_range_and_sorted(n_frames, n_samples):
    idx = features.sample_frame_indices(n_frames, n_samples)
    assert len(idx) == min(n_frames, n_samples)
    assert idx.min() >= 0 and idx.max() < n_frames and np.all(np.diff(idx) > 0)


# ---------- model + checks: planted signal ----------

def _planted(n_train=400, n_test=100, d=20, v=300, signal_vertices=150, seed=0):
    """The first `signal_vertices` are a linear function of the features (+noise); the rest are pure noise."""
    rng = np.random.default_rng(seed)
    w = rng.standard_normal((d, v)).astype(np.float32)
    w[:, signal_vertices:] = 0
    x_tr = rng.standard_normal((n_train, d)).astype(np.float32)
    x_te = rng.standard_normal((n_test, d)).astype(np.float32)
    y_tr = x_tr @ w + 3.0 * rng.standard_normal((n_train, v)).astype(np.float32)
    y_te = x_te @ w + 3.0 * rng.standard_normal((n_test, v)).astype(np.float32)
    nc = np.where(np.arange(v) < signal_vertices, 60.0, 0.0).astype(np.float32)
    return x_tr, y_tr, x_te, y_te, nc


def test_pearson_columns_matches_numpy():
    rng = np.random.default_rng(1)
    a, b = rng.standard_normal((50, 4)), rng.standard_normal((50, 4))
    expect = [np.corrcoef(a[:, j], b[:, j])[0, 1] for j in range(4)]
    np.testing.assert_allclose(model.pearson_columns(a, b), expect, atol=1e-5)


def test_ridge_recovers_planted_signal_and_ignores_noise():
    x_tr, y_tr, x_te, y_te, _ = _planted()
    res = model.fit_and_score(x_tr, y_tr, x_te, y_te)
    assert res.r[:150].mean() > 0.7
    assert abs(res.r[150:].mean()) < 0.05


def test_null_checks_collapse_and_verdict_passes():
    x_tr, y_tr, x_te, y_te, nc = _planted()
    real = model.summarize(model.fit_and_score(x_tr, y_tr, x_te, y_te).r, nc)["mean_r_reliable"]
    nulls = checks.null_checks(x_tr, y_tr, x_te, y_te, nc, n_perm=2)
    assert all(abs(v) < 0.1 for v in nulls["shuffle_mean_r_reliable"])  # 1 SE at n_test=100
    assert abs(nulls["random_features_mean_r_reliable"]) < 0.1
    assert checks.verdict(real, nulls, rois=None, n_test=len(x_te))["all_pass"]


def test_verdict_fails_when_shuffle_null_does_not_collapse():
    v = checks.verdict(0.3, {"shuffle_mean_r_reliable": [0.25], "random_features_mean_r_reliable": 0.0},
                       None, n_test=100)
    assert not v["nulls_near_zero"] and not v["all_pass"]


def test_verdict_catches_large_negative_null():
    v = checks.verdict(0.6, {"shuffle_mean_r_reliable": [0.01, -0.4], "random_features_mean_r_reliable": 0.0},
                       None, n_test=100)
    assert not v["nulls_near_zero"]


def test_find_video_rejects_ambiguous_ids(tmp_path):
    for sub in ("a", "b"):
        (tmp_path / sub).mkdir()
        (tmp_path / sub / "0001.mp4").write_bytes(b"")
    with pytest.raises(ValueError, match="ambiguous"):
        features.find_video(tmp_path, "0001")


def test_verdict_fails_when_real_model_does_not_beat_nulls():
    v = checks.verdict(0.08, {"shuffle_mean_r_reliable": [0.02], "random_features_mean_r_reliable": 0.0},
                       None, n_test=100)
    assert v["nulls_near_zero"] and not v["real_beats_nulls"]


def test_verdict_roi_check_uses_best_visual_network():
    rois = {"Visual2": {"mean_r": 0.3}, "Somatomotor": {"mean_r": 0.1}, "Visual1": {"mean_r": 0.05}}
    nulls = {"shuffle_mean_r_reliable": [0.0], "random_features_mean_r_reliable": 0.0}
    assert checks.verdict(0.5, nulls, rois, n_test=100)["visual_beats_somatomotor"]


def test_summarize_noise_normalisation():
    r = np.array([0.5, 0.5, 0.0], dtype=np.float32)
    nc = np.array([100.0, 25.0, 0.0], dtype=np.float32)  # r ceilings: 1.0, 0.5, 0
    s = model.summarize(r, nc, reliable_nc=10)
    assert s["n_reliable"] == 2
    assert s["median_noise_normalized_r_reliable"] == pytest.approx(0.75)


# ---------- end to end on a fake BMD tree ----------

def _write_fake_bmd(root, n_train=200, n_test=40, n_signal=200, seed=0):
    """BMD-shaped tree whose brain responses depend on the label annotations."""
    rng = np.random.default_rng(seed)
    v = data.N_CORTEX + 10
    labels = [f"thing{k}" for k in range(15)]
    ids = [f"{i:04d}" for i in range(1, n_train + n_test + 1)]
    ann = {i: {"objects": [rng.choice(labels, size=3, replace=False).tolist()], "scenes": [],
               "actions": [], "text_descriptions": ["x"] * 5} for i in ids}
    meta = root / "derivatives/stimuli_metadata"
    meta.mkdir(parents=True)
    (meta / "annotations.json").write_text(json.dumps(ann))

    w = np.zeros((len(labels), v), dtype=np.float32)
    w[:, :n_signal] = rng.standard_normal((len(labels), n_signal))

    def betas(sel, reps):
        x = np.array([[float(lab in ann[i]["objects"][0]) for lab in labels] for i in sel], dtype=np.float32)
        return (x @ w)[:, None, :] + 0.5 * rng.standard_normal((len(sel), reps, v)).astype(np.float32)

    d = data.betas_dir(root, 1)
    d.mkdir(parents=True)
    tr, te = ids[:n_train], ids[n_train:]
    (d / "sub-01_organized_betas_task-train_normalized.pkl").write_bytes(
        pickle.dumps((betas(tr, 3), [f"vid{i}" for i in tr])))
    (d / "sub-01_organized_betas_task-test_normalized.pkl").write_bytes(
        pickle.dumps((betas(te, 10), [f"vid{i}" for i in te])))
    nc = np.where(np.arange(v) < n_signal, 80.0, 1.0)
    (d / "sub-01_noiseceiling_task-test_n-10.pkl").write_bytes(pickle.dumps((nc, nc)))


def test_cli_end_to_end_on_fake_bmd(tmp_path):
    root = tmp_path / "bmd"
    _write_fake_bmd(root)
    out = tmp_path / "out"
    run.main(["--bmd-root", str(root), "--features", "labels", "--out", str(out),
              "--cache", str(tmp_path / "cache"), "--n-perm", "1"])
    summary = json.loads((out / "sub-01_labels" / "summary.json").read_text())
    assert summary["n_vertices"] == data.N_CORTEX  # subcortical columns dropped
    assert summary["mean_r_reliable"] > 0.8
    assert summary["checks"]["nulls_near_zero"] and summary["checks"]["real_beats_nulls"]
    assert len(list((tmp_path / "cache").glob("features-labels-*.npz"))) == 1
    assert 0.0 <= summary["frac_alpha_at_grid_edge"] <= 1.0
