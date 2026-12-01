"""The published scores.csv is legacy (pre-v0.5, no hook_window_n). The pre-registration
guard must keep refusing it by default, and the explicit opt-in must reproduce the
published pilot number. Also pins the second pipeline's (web-app corpus builder) number."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest
from scipy import stats

RESEARCH = Path(__file__).resolve().parents[1]
SCRIPT = RESEARCH / "phase1b_correlation.py"
WEIGHTS = dict(attention=.25, social=.30, language=.15, valuation=.20,
               auditory=.05, motion=.03, narrative=.02)


def _run(tmp_path, scores=None, legacy=False):
    shutil.copy(scores or RESEARCH / "scores.csv", tmp_path / "scores.csv")
    shutil.copy(RESEARCH / "engagement.csv", tmp_path / "engagement.csv")
    env = {**os.environ, "MPLBACKEND": "Agg"}
    env.pop("TRIBE_ALLOW_LEGACY_SCORES", None)
    if legacy:
        env["TRIBE_ALLOW_LEGACY_SCORES"] = "1"
    return subprocess.run([sys.executable, str(SCRIPT)], cwd=tmp_path, env=env,
                          capture_output=True, text=True, timeout=300)


def test_guard_refuses_legacy_scores_by_default(tmp_path):
    res = _run(tmp_path)
    assert res.returncode != 0
    assert "TRIBE_ALLOW_LEGACY_SCORES=1" in (res.stderr + res.stdout)


def test_opt_in_reproduces_published_phase1b_number(tmp_path):
    res = _run(tmp_path, legacy=True)
    assert res.returncode == 0, res.stderr[-2000:]
    assert "LEGACY MODE" in res.stdout
    m = re.search(r"vs likes_per_view: r=([+-][\d.]+)\s+p=([\d.]+)", res.stdout)
    assert m, res.stdout[-1500:]
    assert (float(m[1]), float(m[2])) == (0.255, 0.2290)


def test_opt_in_does_not_bypass_lagged_hook_window_check(tmp_path):
    df = pd.read_csv(RESEARCH / "scores.csv")
    df["hook_window_n"] = 4
    bad = tmp_path / "lagged.csv"
    df.to_csv(bad, index=False)
    res = _run(tmp_path, scores=bad, legacy=True)
    assert res.returncode != 0
    assert "lagged hook window" in (res.stderr + res.stdout)


def test_web_corpus_builder_number_and_cause_of_difference():
    s = pd.read_csv(RESEARCH / "scores.csv")
    d = s.merge(pd.read_csv(RESEARCH / "engagement.csv"), on="filename")
    lpv = d.likes / d.views
    z = sum(w * stats.zscore(d[f"{r}_mean"]) for r, w in WEIGHTS.items())
    raw = sum(w * d[f"{r}_mean"] for r, w in WEIGHTS.items())
    assert [round(x, 4) for x in stats.pearsonr(z, lpv)] == [0.2551, 0.2290]
    # builder: min-max scaled composite_raw (linear, so r-equivalent), rounded to 0.1,
    # vs likes per 1k views rounded to 0.1
    lo, hi = d.composite_raw.min(), d.composite_raw.max()
    score = ((d.composite_raw - lo) / (hi - lo) * 100).round(1)
    r, p = stats.pearsonr(score, (lpv * 1000).round(1))
    assert (round(r, 4), round(p, 4)) == (0.2495, 0.2397)
    assert abs(raw - d.composite_raw).max() < 1e-5
