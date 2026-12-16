"""Cross-subject network-order check, tested on fake multi-subject BMD trees with a planted answer."""
import json
import pickle

import numpy as np
import pytest
from scipy.stats import spearmanr

from bmd_encoding import across, checks, data

# Planted ordering, best first. Visual networks lead so each subject's own ROI check passes.
ORDER = ["Visual1", "Visual2", "Dorsal-attention", "Posterior-Multimodal", "Language", "Auditory",
         "Ventral-Multimodal", "Frontoparietal", "Default", "Cingulo-Opercular", "Orbito-Affective",
         "Somatomotor"]
_TARGET_R = np.linspace(0.85, 0.15, len(ORDER))  # roughly the test r each rank should reach
GAINS = 0.3 * _TARGET_R / np.sqrt(1 - _TARGET_R**2)  # signal gain for rank 0..11 (unsaturated, evenly spaced r)
PER_NETWORK = 150  # finite vertices kept per network; every other column is NaN and gets dropped


# ---------- the statistic on its own ----------

def _tables(orders):
    return {s: {n: float(len(o) - o.index(n)) for n in o} for s, o in orders.items()}


def test_identical_orderings_give_rho_one_and_small_p():
    stat = across.network_rank_spearman(_tables({1: ORDER, 2: ORDER, 3: ORDER}), n_perm=2000)
    assert stat["mean_pairwise_rho"] == pytest.approx(1.0)
    assert stat["perm_p"] < 0.01
    assert stat["consensus_order"] == ORDER


def test_reversed_ordering_gives_rho_minus_one():
    stat = across.network_rank_spearman(_tables({1: ORDER, 2: ORDER[::-1]}), n_perm=200)
    assert stat["mean_pairwise_rho"] == pytest.approx(-1.0)
    assert stat["perm_p"] > 0.5


def test_spearman_matches_scipy_and_uses_shared_networks_only():
    rng = np.random.default_rng(3)
    a = {n: float(v) for n, v in zip(ORDER, rng.standard_normal(12))}
    b = {n: float(v) for n, v in zip(ORDER, rng.standard_normal(12))}
    b["Extra"] = 9.0  # only in one subject: ignored
    stat = across.network_rank_spearman({1: a, 2: b}, n_perm=10)
    expect = spearmanr([a[n] for n in sorted(ORDER)], [b[n] for n in sorted(ORDER)]).statistic
    assert stat["mean_pairwise_rho"] == pytest.approx(expect)
    assert "Extra" not in stat["networks"]


def test_permutation_null_is_centred_on_zero():
    rng = np.random.default_rng(0)
    tables = {s: {n: float(v) for n, v in zip(ORDER, rng.standard_normal(12))} for s in range(1, 11)}
    stat = across.network_rank_spearman(tables, n_perm=2000)
    assert abs(stat["perm_null_mean"]) < 0.02


def test_verdict_needs_every_criterion():
    ok_subj = {str(s): {"ok": True, "checks_pass": True} for s in (1, 2, 3)}
    good = {"mean_pairwise_rho": 0.9, "per_subject_mean_rho": {"1": 0.9, "2": 0.9, "3": 0.9}, "perm_p": 0.001}
    assert all(across.across_verdict(ok_subj, good, 3).values())
    assert not across.across_verdict(ok_subj, good, 2)["enough_subjects"]
    outlier = dict(good, per_subject_mean_rho={"1": 0.95, "2": 0.95, "3": 0.4})
    assert not across.across_verdict(ok_subj, outlier, 3)["every_subject_rho_ok"]
    failed = dict(ok_subj, **{"3": {"ok": False, "error": "missing"}})
    assert not across.across_verdict(failed, good, 3)["all_subjects_fit_and_pass_checks"]
    assert not any(across.across_verdict(ok_subj, None, 3)[k] for k in ("mean_rho_ok", "perm_p_ok"))


# ---------- end to end on fake 3-subject BMD trees ----------

def _write_fake_multi_bmd(root, orders: dict[int, list[str]], n_train=120, n_test=40, seed=0):
    """BMD tree for several subjects. Subject s's network k carries signal gain GAINS[orders[s].index(k)]."""
    atlas = checks.load_ca_network()
    assert atlas is not None, "hcp-utils atlas missing; it is a core dependency"
    map_all, labels = atlas
    name_to_id = {v: k for k, v in labels.items() if k}
    rng = np.random.default_rng(seed)
    cortex_net = map_all[:data.N_CORTEX]
    keep = {n: np.sort(rng.choice(np.flatnonzero(cortex_net == name_to_id[n]), PER_NETWORK, replace=False))
            for n in ORDER}

    labs = [f"thing{k}" for k in range(15)]
    ids = [f"{i:04d}" for i in range(1, n_train + n_test + 1)]
    ann = {i: {"objects": [rng.choice(labs, size=3, replace=False).tolist()], "scenes": [], "actions": [],
               "text_descriptions": ["x"] * 5} for i in ids}
    meta = root / "derivatives/stimuli_metadata"
    meta.mkdir(parents=True)
    (meta / "annotations.json").write_text(json.dumps(ann))
    x_all = {i: np.array([float(lab in ann[i]["objects"][0]) for lab in labs], dtype=np.float32) for i in ids}
    tr, te = ids[:n_train], ids[n_train:]
    v = data.N_CORTEX + 10

    for s, order in orders.items():
        w = np.zeros((len(labs), v), dtype=np.float32)
        for n, cols in keep.items():
            w[:, cols] = GAINS[order.index(n)] * rng.standard_normal((len(labs), len(cols)))
        finite = np.zeros(v, dtype=bool)
        finite[np.concatenate(list(keep.values()))] = True

        def betas(sel, reps):
            x = np.stack([x_all[i] for i in sel])
            b = (x @ w)[:, None, :] + rng.standard_normal((len(sel), reps, v)).astype(np.float32)
            b[:, :, ~finite] = np.nan
            return b

        d = data.betas_dir(root, s)
        d.mkdir(parents=True)
        sub = f"sub-{s:02d}"
        (d / f"{sub}_organized_betas_task-train_normalized.pkl").write_bytes(
            pickle.dumps((betas(tr, 2), [f"vid{i}" for i in tr])))
        (d / f"{sub}_organized_betas_task-test_normalized.pkl").write_bytes(
            pickle.dumps((betas(te, 5), [f"vid{i}" for i in te])))
        nc = np.where(finite, 80.0, np.nan)
        (d / f"{sub}_noiseceiling_task-test_n-10.pkl").write_bytes(pickle.dumps((nc, nc)))


def _run_cli(tmp_path, orders):
    root = tmp_path / "bmd"
    _write_fake_multi_bmd(root, orders)
    out = tmp_path / "outputs"
    code = across.main(["--bmd-root", str(root), "--subjects", *map(str, orders), "--features", "labels",
                        "--out", str(out), "--cache", str(tmp_path / "cache"), "--n-perm", "1"])
    return code, json.loads((out / "across_subjects.json").read_text()), out


def test_cli_planted_identical_ordering_gives_rho_one_and_passes(tmp_path):
    code, res, out = _run_cli(tmp_path, {1: ORDER, 2: ORDER, 3: ORDER})
    assert {"per_subject", "network_rank_spearman", "pass"} <= set(res)
    stat = res["network_rank_spearman"]
    assert stat["mean_pairwise_rho"] == pytest.approx(1.0)
    assert stat["consensus_order"] == ORDER
    assert res["pass"] is True and code == 0
    assert set(res["per_subject"]) == {"1", "2", "3"}
    for s in (1, 2, 3):
        assert (out / f"sub-{s:02d}_labels" / "summary.json").exists()
        assert res["per_subject"][str(s)]["checks_pass"]
    assert len(list((tmp_path / "cache").glob("features-labels-*.npz"))) == 1  # shared across subjects


SHUFFLED = {1: ORDER,
            2: [ORDER[k] for k in (6, 2, 9, 0, 11, 4, 7, 1, 10, 3, 5, 8)],
            3: [ORDER[k] for k in (9, 5, 1, 7, 3, 11, 0, 8, 2, 10, 6, 4)]}


def test_shuffled_planted_orders_are_near_independent():
    """Guard on the fixture itself: the planted orders really do disagree."""
    stat = across.network_rank_spearman(_tables(SHUFFLED), n_perm=10)
    assert abs(stat["mean_pairwise_rho"]) < 0.3


def test_cli_planted_shuffled_ordering_gives_low_rho_and_fails(tmp_path):
    code, res, _ = _run_cli(tmp_path, SHUFFLED)
    stat = res["network_rank_spearman"]
    assert abs(stat["mean_pairwise_rho"]) < 0.5
    assert res["pass"] is False and code == 1
    assert not res["criteria"]["mean_rho_ok"]


def test_cli_missing_subject_fails_the_gate_without_crashing(tmp_path):
    root = tmp_path / "bmd"
    _write_fake_multi_bmd(root, {1: ORDER, 2: ORDER})
    out = tmp_path / "outputs"
    code = across.main(["--bmd-root", str(root), "--subjects", "1", "2", "3", "--out", str(out),
                        "--cache", str(tmp_path / "cache"), "--n-perm", "1"])
    res = json.loads((out / "across_subjects.json").read_text())
    assert code == 1 and res["pass"] is False
    assert res["per_subject"]["3"]["ok"] is False and "error" in res["per_subject"]["3"]
    assert res["network_rank_spearman"]["mean_pairwise_rho"] == pytest.approx(1.0)  # 1 vs 2 still compared


# ---------- README table generated from the JSON ----------

def test_report_table_comes_from_the_json(tmp_path):
    from bmd_encoding import report

    code, res, out = _run_cli(tmp_path, {1: ORDER, 2: ORDER, 3: ORDER})
    for s in ("1", "2", "3"):
        row = res["per_subject"][s]
        assert row["worst_abs_null"] == pytest.approx(
            max(abs(v) for v in row["nulls"]["shuffle_mean_r_reliable"]
                + [row["nulls"]["random_features_mean_r_reliable"]]))
    block = report.render(res)
    for s in (1, 2, 3):
        row = res["per_subject"][str(s)]
        assert f"| sub-{s:02d} | {row['mean_r_reliable']:.3f} |" in block
        assert f"{row['worst_abs_null']:.3f}" in block
    assert "A3 gate (`labels`): PASS" in block

    readme = tmp_path / "README.md"
    readme.write_text("before\n<!-- across-table:labels:start -->\nstale\n<!-- across-table:labels:end -->\nafter\n")
    report.main([str(out / "across_subjects.json"), "--readme", str(readme)])
    text = readme.read_text()
    assert "stale" not in text and block in text and text.startswith("before\n") and text.endswith("after\n")


def test_report_marks_errored_and_failing_subjects(tmp_path):
    from bmd_encoding import report

    root = tmp_path / "bmd"
    _write_fake_multi_bmd(root, {1: ORDER, 2: ORDER})
    out = tmp_path / "outputs"
    across.main(["--bmd-root", str(root), "--subjects", "1", "2", "3", "--out", str(out),
                 "--cache", str(tmp_path / "cache"), "--n-perm", "1"])
    block = report.render(json.loads((out / "across_subjects.json").read_text()))
    assert "| sub-03 | error:" in block
    assert "A3 gate (`labels`): FAIL" in block
