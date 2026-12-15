"""The video run, proven before the real clips exist.

A fake BMD tree plus a fake stimulus tree of real (tiny, generated) mp4 files whose pixels drive
the planted brain responses. The decode path (OpenCV -> PIL frames) is the real one; only the
DINOv2 forward pass is swapped for a pixel-statistics encoder, so the tests need no model
download and no GPU. When the BMD clips arrive, the same command runs with DINOv2 unchanged.
"""
import json
import pickle

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")  # part of the [video] extra

from bmd_encoding import checks, data, features, run  # noqa: E402

SIDE = 32  # clip is SIDE x SIDE, split into 2x2 solid-colour quadrants (16x16 = one codec macroblock)


def _quadrant_means(rgb: np.ndarray) -> np.ndarray:
    h = SIDE // 2
    return np.concatenate([rgb[r:r + h, c:c + h].reshape(-1, 3).mean(0)
                           for r in (0, h) for c in (0, h)]) / 255.0


def _pixel_encoder(model_name=features.DEFAULT_VIDEO_MODEL, device=None):
    """Stand-in for DINOv2: per frame, the mean RGB of each quadrant (12 dims)."""
    return lambda frames: np.stack([_quadrant_means(np.asarray(f, dtype=np.float32)) for f in frames])


def _write_clip(path, colours_rgb: np.ndarray, n_frames=12):
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 8, (SIDE, SIDE))
    assert w.isOpened(), "OpenCV build cannot encode mp4v"
    frame = np.zeros((SIDE, SIDE, 3), np.uint8)
    h = SIDE // 2
    for q, (r, c) in enumerate([(0, 0), (0, h), (h, 0), (h, h)]):
        frame[r:r + h, c:c + h] = colours_rgb[q][::-1]  # RGB -> BGR for OpenCV
    for _ in range(n_frames):
        w.write(frame)
    w.release()


def _signal_vertices(n_fallback=200) -> np.ndarray:
    """Plant signal in visual cortex when the atlas is installed, so the ROI check is exercised too."""
    atlas = checks.load_ca_network()
    if atlas is None:
        return np.arange(n_fallback)
    net = atlas[0][:data.N_CORTEX]
    return np.flatnonzero((net == 1) | (net == 2))


def _write_fake_video_bmd(tmp_path, n_train=200, n_test=40, seed=0, name_form="vid{vid}.mp4"):
    """BMD-shaped betas + annotations + a stimulus tree; responses are a linear function of clip colours."""
    rng = np.random.default_rng(seed)
    root, stim = tmp_path / "bmd", tmp_path / "stimuli"
    ids = [f"{i:04d}" for i in range(1, n_train + n_test + 1)]
    ann = {i: {"objects": [], "scenes": [], "actions": [], "text_descriptions": [f"clip {i}"] * 5} for i in ids}
    meta = root / "derivatives/stimuli_metadata"
    meta.mkdir(parents=True)
    (meta / "annotations.json").write_text(json.dumps(ann))

    colours = rng.integers(0, 256, size=(len(ids), 4, 3)).astype(np.uint8)
    for k, vid in enumerate(ids):  # nested subdirectories, as an unpacked download might be
        sub = stim / f"batch{k // 100}"
        sub.mkdir(parents=True, exist_ok=True)
        _write_clip(sub / name_form.format(vid=vid), colours[k])

    v = data.N_CORTEX + 10
    sig = _signal_vertices()
    w = np.zeros((12, v), dtype=np.float32)
    w[:, sig] = rng.standard_normal((12, len(sig)))
    z = colours.reshape(len(ids), 12).astype(np.float32) / 255.0
    z = (z - z.mean(0)) / z.std(0)

    def betas(rows, reps):
        return (z[rows] @ w)[:, None, :] + 0.5 * rng.standard_normal((len(rows), reps, v)).astype(np.float32)

    d = data.betas_dir(root, 1)
    d.mkdir(parents=True)
    tr, te = np.arange(n_train), np.arange(n_train, n_train + n_test)
    (d / "sub-01_organized_betas_task-train_normalized.pkl").write_bytes(
        pickle.dumps((betas(tr, 3), [f"vid{ids[i]}" for i in tr])))
    (d / "sub-01_organized_betas_task-test_normalized.pkl").write_bytes(
        pickle.dumps((betas(te, 10), [f"vid{ids[i]}" for i in te])))
    nc = np.full(v, 1.0)
    nc[sig] = 80.0
    (d / "sub-01_noiseceiling_task-test_n-10.pkl").write_bytes(pickle.dumps((nc, nc)))
    return root, stim, ids


@pytest.fixture(scope="module")
def fake_tree(tmp_path_factory):
    return _write_fake_video_bmd(tmp_path_factory.mktemp("video"))


# ---------- (a) stimulus directory validated against the annotation ids ----------

def test_check_stimuli_names_every_missing_clip(tmp_path):
    for name in ("0001.mp4", "vid0002.mp4", "vid_idx0004.mp4", "notes.txt", "vid0005.mov"):
        (tmp_path / name).write_bytes(b"")
    with pytest.raises(features.MissingClipsError) as e:
        features.check_stimuli(tmp_path, ["0001", "0002", "0003", "0004", "0005"])
    assert e.value.missing == ["0003", "0005"]
    assert "2 of 5 clips missing" in str(e.value) and "0003, 0005" in str(e.value)


def test_check_stimuli_maps_all_accepted_name_forms(tmp_path):
    (tmp_path / "a").mkdir()
    for name in ("0001.mp4", "a/vid0002.mp4", "vid_idx0003.mp4"):
        (tmp_path / name).write_bytes(b"")
    got = features.check_stimuli(tmp_path, ["0001", "0002", "0003"])
    assert got == {"0001": tmp_path / "0001.mp4", "0002": tmp_path / "a/vid0002.mp4",
                   "0003": tmp_path / "vid_idx0003.mp4"}


def test_check_stimuli_rejects_missing_directory(tmp_path):
    with pytest.raises(FileNotFoundError, match="does not exist"):
        features.check_stimuli(tmp_path / "nope", ["0001"])


def test_cli_fails_fast_naming_missing_clips(tmp_path, monkeypatch, capsys):
    root, stim, ids = _write_fake_video_bmd(tmp_path, n_train=20, n_test=5)
    gone = [ids[3], ids[17]]
    for vid in gone:
        next(stim.rglob(f"vid{vid}.mp4")).unlink()

    def must_not_run(*a, **k):
        raise AssertionError("loaded betas or a model before validating the stimulus directory")

    monkeypatch.setattr(data, "load_subject", must_not_run)
    monkeypatch.setattr(features, "load_frame_encoder", must_not_run)
    for extra in (["--features", "video"], ["--features", "text+video"], ["--check-stimuli"]):
        code = run.main(["--bmd-root", str(root), "--stimuli-dir", str(stim), "--out", str(tmp_path / "out"),
                         "--cache", str(tmp_path / "cache"), *extra])
        err = capsys.readouterr().err
        assert code == 2, extra
        assert f"2 of {len(ids)} clips missing" in err and ", ".join(gone) in err, err
        assert (tmp_path / "out" / "missing_clips.txt").read_text().split() == gone


def test_cli_check_stimuli_passes_on_complete_tree(fake_tree, capsys):
    root, stim, ids = fake_tree
    assert run.main(["--bmd-root", str(root), "--stimuli-dir", str(stim), "--check-stimuli"]) == 0
    assert f"all {len(ids)} annotated clips present" in capsys.readouterr().out


def test_video_features_need_stimuli_dir(fake_tree, tmp_path):
    root, _, _ = fake_tree
    with pytest.raises(SystemExit, match="needs --stimuli-dir"):
        run.main(["--bmd-root", str(root), "--features", "text+video", "--out", str(tmp_path)])


# ---------- (b) bmd-encode --features video, end to end on the fake tree ----------

def test_read_frames_decodes_generated_clip(fake_tree):
    _, stim, ids = fake_tree
    frames = features._read_frames(features.find_video(stim, ids[0]), n_samples=8)
    assert len(frames) == 8 and frames[0].size == (SIDE, SIDE) and frames[0].mode == "RGB"


def test_cli_video_end_to_end_exit_0(fake_tree, tmp_path, monkeypatch):
    root, stim, _ = fake_tree
    calls = []
    monkeypatch.setattr(features, "load_frame_encoder", lambda *a, **k: calls.append(1) or _pixel_encoder())
    out, cache = tmp_path / "out", tmp_path / "cache"
    argv = ["--bmd-root", str(root), "--features", "video", "--stimuli-dir", str(stim),
            "--out", str(out), "--cache", str(cache), "--n-perm", "1"]
    assert run.main(argv) == 0
    assert calls == [1]  # one model load for train and test together
    s = json.loads((out / "sub-01_video" / "summary.json").read_text())
    assert s["feature_set"] == "video" and s["n_features"] == 12
    assert s["mean_r_reliable"] > 0.8
    assert s["checks"]["all_pass"] and s["checks"]["nulls_near_zero"] and s["checks"]["real_beats_nulls"]
    if s.get("rois"):  # atlas installed: the planted visual signal must win the ROI check
        assert s["checks"]["visual_beats_somatomotor"]
        assert next(iter(s["rois"])).startswith("Visual")
    assert len(list(cache.glob("features-video-*.npz"))) == 1

    _, _, ids = fake_tree  # rebuilding the same features reads the cache: no second model load
    run.build_features("video", root, ids[:200], ids[200:], stim, cache)
    assert calls == [1]


# ---------- (c) text+video concatenated feature set ----------

def test_concat_blocks_equal_weight_and_train_only_stats():
    rng = np.random.default_rng(0)
    a_tr, a_te = 100 * rng.standard_normal((50, 384)), rng.standard_normal((10, 384))
    b_tr, b_te = rng.standard_normal((50, 12)) + 5, rng.standard_normal((10, 12))
    b_tr[:, 0] = 3.0  # constant column must not divide by zero
    x_tr, x_te = features.concat_blocks([a_tr, b_tr], [a_te, b_te])
    assert x_tr.shape == (50, 396) and x_te.shape == (10, 396) and x_tr.dtype == np.float32
    assert np.isfinite(x_tr).all() and np.isfinite(x_te).all()
    np.testing.assert_allclose(x_tr.mean(0), 0, atol=1e-5)
    var_a, var_b = x_tr[:, :384].var(0).sum(), x_tr[:, 384:].var(0).sum()
    assert var_a == pytest.approx(1.0, rel=1e-4) and var_b == pytest.approx(11 / 12, rel=1e-4)
    # test rows use the train mean/SD: the 1st test row of block a is (a_te - mean_tr) / (sd_tr * sqrt(384))
    expect = (a_te[0] - a_tr.mean(0)) / (a_tr.std(0) * np.sqrt(384))
    np.testing.assert_allclose(x_te[0, :384], expect, rtol=1e-4)


def test_cli_text_plus_video_end_to_end(fake_tree, tmp_path, monkeypatch):
    root, stim, _ = fake_tree
    monkeypatch.setattr(features, "load_frame_encoder", lambda *a, **k: _pixel_encoder())

    def fake_text(ann, ids, **k):  # 16-d noise stands in for MiniLM; the brain ignores it
        rng = np.random.default_rng(int(ids[0]))
        return rng.standard_normal((len(ids), 16)).astype(np.float32)

    monkeypatch.setattr(features, "text_features", fake_text)
    out, cache = tmp_path / "out", tmp_path / "cache"
    code = run.main(["--bmd-root", str(root), "--features", "text+video", "--stimuli-dir", str(stim),
                     "--out", str(out), "--cache", str(cache), "--n-perm", "1"])
    assert code == 0
    s = json.loads((out / "sub-01_text+video" / "summary.json").read_text())
    assert s["n_features"] == 16 + 12
    assert s["mean_r_reliable"] > 0.7 and s["checks"]["all_pass"]
    assert {p.name.split("-")[1] for p in cache.glob("features-*.npz")} == {"text", "video"}  # per block


def test_text_plus_video_is_a_cli_and_across_choice():
    assert "text+video" in run.FEATURE_SETS
    assert run.needs_stimuli("text+video") and run.needs_stimuli("video") and not run.needs_stimuli("text")
