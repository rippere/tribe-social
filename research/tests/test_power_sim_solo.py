"""power_sim_solo.py: the solo re-power table for gate G3."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

RESEARCH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RESEARCH))

import power_sim_solo as ps  # noqa: E402


def test_registered_design_constants_unchanged():
    # Same parameters as power_sim2.py and PREREGISTRATION.md section 8.
    assert ps.SEED == 20260917
    assert (ps.P0, ps.SD_BASE, ps.SD_HOOK) == (0.25, 0.30, 0.25)
    assert ps.N_IMP == 1_000 and ps.COST_PER_CLIP == 8.0
    assert ps.REGISTERED_18x4 == (0.69, 0.91, 0.98)


@pytest.mark.parametrize("variants", [3, 4])
def test_simulate_shapes_and_within_base_centring(variants):
    pred, y = ps.simulate(ps._rng(5, variants, 1), 5, variants, 0.4, sims=50)
    assert pred.shape == y.shape == (50, 5, variants)
    r = ps.within_r(pred, y)
    assert r.shape == (50,)
    assert np.all(np.abs(r[~np.isnan(r)]) <= 1 + 1e-12)
    # Adding a per-base constant to the outcome must not change the within-base r.
    shifted = y + np.arange(5)[None, :, None] * 3.0
    np.testing.assert_allclose(ps.within_r(pred, shifted), r)


def test_cells_are_reproducible_and_order_independent():
    a = ps.power(10, 3, 0.4, sims=2_000, crit=0.36)
    ps.power(18, 4, 0.5, sims=2_000, crit=0.22)  # another cell in between
    b = ps.power(10, 3, 0.4, sims=2_000, crit=0.36)
    assert a == b


def test_null_has_five_percent_false_positives():
    crit = ps.critical_r(12, 3, sims=20_000)
    pred, y = ps.simulate(np.random.default_rng(1), 12, 3, 0.0, sims=20_000)
    fpr = (ps.within_r(pred, y) >= crit).mean()
    assert 0.04 <= fpr <= 0.06


def test_power_rises_with_bases_variants_and_skill():
    crit = {(b, k): ps.critical_r(b, k, sims=20_000) for b in (10, 18) for k in (3, 4)}
    p = {(b, k, r): ps.power(b, k, r, sims=4_000, crit=crit[b, k])
         for b in (10, 18) for k in (3, 4) for r in (0.3, 0.5)}
    for k in (3, 4):
        for r in (0.3, 0.5):
            assert p[18, k, r] > p[10, k, r]
    for b in (10, 18):
        for r in (0.3, 0.5):
            assert p[b, 4, r] > p[b, 3, r]
        for k in (3, 4):
            assert p[b, k, 0.5] > p[b, k, 0.3]


def test_reproduces_registered_18x4_row():
    """The script's 18 x 4 row matches PREREGISTRATION.md section 8 within 0.02."""
    row = ps.table(bases=(18,), variants=(4,))[0]
    assert row["clips"] == 72 and row["spend"] == 576
    for got, want in zip(row["power"], ps.REGISTERED_18x4):
        assert abs(got - want) <= 0.02, (row["power"], ps.REGISTERED_18x4)


def test_spend_and_shoot_days():
    rows = {(r["bases"], r["variants"]): r
            for r in ps.table(bases=(10, 15), variants=(3, 4), sims=200, null_sims=2_000)}
    assert rows[10, 3]["clips"] == 30 and rows[10, 3]["spend"] == 240
    assert rows[15, 4]["clips"] == 60 and rows[15, 4]["spend"] == 480
    lo, hi = ps.shoot_days(18, 4)
    assert 0 < lo < hi
    assert ps.shoot_days(18, 3)[0] <= lo  # fewer openings never takes longer
    assert ps.shoot_days(10, 4)[0] < lo   # fewer bases never takes longer


def test_main_exit_code_reports_match(capsys):
    assert ps.main(["--bases", "18", "--variants", "4"]) == 0
    out = capsys.readouterr().out
    assert "| 18 | 4 | 72 | $576 |" in out
    assert "MATCH (within 0.02)" in out
