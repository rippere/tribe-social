"""CLI: fit and check one encoding model on one BMD subject.

    bmd-encode --bmd-root data/bold_moments --subject 1 --features labels
    bmd-encode --bmd-root data/bold_moments --subject 1 --features text
    bmd-encode --bmd-root data/bold_moments --subject 1 --features video --stimuli-dir data/bmd_stimuli
    bmd-encode --bmd-root data/bold_moments --subject 1 --features text+video --stimuli-dir data/bmd_stimuli
    bmd-encode --bmd-root data/bold_moments --check-stimuli --stimuli-dir data/bmd_stimuli   # validate only

Any video feature set first checks that --stimuli-dir holds a clip for every annotation id,
and exits 2 naming the missing ones before loading a model or any betas.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

from . import checks, data, features, model

FEATURE_SETS = ("labels", "text", "video", "text+video")


def needs_stimuli(kind: str) -> bool:
    return "video" in kind.split("+")


def build_features(kind: str, root: Path, train_ids, test_ids, stimuli_dir: Path | None,
                   cache_dir: Path) -> tuple[np.ndarray, np.ndarray]:
    if "+" in kind:  # concatenation: each block cached on its own, joined with equal weight
        blocks = [build_features(k, root, train_ids, test_ids, stimuli_dir, cache_dir) for k in kind.split("+")]
        return features.concat_blocks([b[0] for b in blocks], [b[1] for b in blocks])
    params = {"kind": kind, "text_model": features.DEFAULT_TEXT_MODEL, "video_model": features.DEFAULT_VIDEO_MODEL,
              "n_frames": 8, "min_count": 3, "stimuli_dir": str(stimuli_dir) if stimuli_dir else None,
              "annotations_sha1": _sha1(Path(root) / "derivatives/stimuli_metadata/annotations.json"),
              "ids_train": list(train_ids), "ids_test": list(test_ids)}
    key = hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()[:12]
    cache = cache_dir / f"features-{kind}-{key}.npz"
    if cache.exists():
        z = np.load(cache)
        return z["train"], z["test"]
    ann = data.load_annotations(root)
    if kind == "labels":
        x_train, vocab = features.label_features(ann, train_ids)
        x_test, _ = features.label_features(ann, test_ids, vocab=vocab)
    elif kind == "text":
        x_train = features.text_features(ann, train_ids)
        x_test = features.text_features(ann, test_ids)
    elif kind == "video":
        if stimuli_dir is None:
            raise SystemExit("--features video needs --stimuli-dir (BMD stimulus set; see README)")
        x_all = features.video_features(stimuli_dir, list(train_ids) + list(test_ids))  # model loaded once
        x_train, x_test = x_all[:len(train_ids)], x_all[len(train_ids):]
    else:
        raise SystemExit(f"unknown feature set {kind!r}")
    cache_dir.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(".tmp")
    with open(tmp, "wb") as f:  # write-then-rename so an interrupted run never leaves a corrupt cache
        np.savez(f, train=x_train, test=x_test)
    os.replace(tmp, cache)
    return x_train, x_test


def _sha1(path: Path) -> str:
    return hashlib.sha1(Path(path).read_bytes()).hexdigest()


def fit_subject(bmd_root: Path, subject: int, feature_set: str, out_dir: Path, cache_dir: Path,
                stimuli_dir: Path | None = None, backend: str = "numpy", n_perm: int = 3,
                skip_checks: bool = False, verbose: bool = True) -> dict:
    """Fit, check and save one subject. Writes out_dir/sub-XX_<features>/ and returns its summary."""
    log = print if verbose else (lambda *a, **k: None)
    t0 = time.time()
    if needs_stimuli(feature_set):
        if stimuli_dir is None:
            raise SystemExit(f"--features {feature_set} needs --stimuli-dir (BMD stimulus set; see README)")
        check_stimuli(bmd_root, stimuli_dir, log)
    subj = data.load_subject(bmd_root, subject)
    log(f"sub-{subject:02d}: train {subj.y_train.shape}, test {subj.y_test.shape} "
        f"({time.time() - t0:.0f}s)")
    x_train, x_test = build_features(feature_set, bmd_root, subj.train_ids, subj.test_ids,
                                     stimuli_dir, cache_dir)
    log(f"features[{feature_set}]: {x_train.shape[1]} dims")

    fit_kw = dict(backend=backend)
    res = model.fit_and_score(x_train, subj.y_train, x_test, subj.y_test, **fit_kw)
    summary = {"subject": subject, "feature_set": feature_set, "n_features": int(x_train.shape[1]),
               **model.summarize(res.r, subj.nc_test),
               "frac_alpha_at_grid_edge": float(np.isin(res.best_alphas, model.DEFAULT_ALPHAS[[0, -1]]).mean())}
    if not skip_checks:
        nulls = checks.null_checks(x_train, subj.y_train, x_test, subj.y_test, subj.nc_test,
                                   n_perm=n_perm, **fit_kw)
        rois = checks.roi_table(res.r, subj.vertex_index)
        summary.update(nulls=nulls, rois=rois,
                       checks=checks.verdict(summary["mean_r_reliable"], nulls, rois, n_test=len(x_test)))
    summary["seconds"] = round(time.time() - t0, 1)

    out = Path(out_dir) / f"sub-{subject:02d}_{feature_set}"
    out.mkdir(parents=True, exist_ok=True)
    np.save(out / "r.npy", res.r)
    np.save(out / "vertex_index.npy", subj.vertex_index)
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    log(json.dumps({k: v for k, v in summary.items() if k != "rois"}, indent=2))
    if summary.get("rois"):
        log("ROI (Cole-Anticevic network)   mean_r   p90_r")
        for name, v in summary["rois"].items():
            log(f"  {name:<28} {v['mean_r']:+.3f}  {v['p90_r']:+.3f}")
    log(f"-> {out}")
    return summary


def check_stimuli(bmd_root: Path, stimuli_dir: Path, log=print) -> dict[str, Path]:
    """Every annotation id must have exactly one clip under stimuli_dir (raises MissingClipsError)."""
    ids = sorted(data.load_annotations(bmd_root))
    paths = features.check_stimuli(stimuli_dir, ids)
    log(f"stimuli: all {len(ids)} annotated clips present under {stimuli_dir}")
    return paths


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--bmd-root", type=Path, default=os.environ.get("BMD_ROOT"),
                   help="dir holding derivatives/ (env BMD_ROOT)")
    p.add_argument("--subject", type=int, default=1)
    p.add_argument("--features", choices=FEATURE_SETS, default="labels")
    p.add_argument("--stimuli-dir", type=Path, default=None)
    p.add_argument("--out", type=Path, default=Path("outputs"))
    p.add_argument("--cache", type=Path, default=Path("cache"))
    p.add_argument("--backend", default="numpy", help="himalaya backend: numpy | torch | torch_cuda")
    p.add_argument("--n-perm", type=int, default=3, help="shuffle-null refits")
    p.add_argument("--skip-checks", action="store_true")
    p.add_argument("--check-stimuli", action="store_true",
                   help="only validate --stimuli-dir against the annotation ids, then exit")
    args = p.parse_args(argv)
    if args.bmd_root is None:
        p.error("--bmd-root or BMD_ROOT is required")
    if args.check_stimuli and args.stimuli_dir is None:
        p.error("--check-stimuli needs --stimuli-dir")

    try:
        if args.check_stimuli:
            check_stimuli(args.bmd_root, args.stimuli_dir)
            return 0
        summary = fit_subject(args.bmd_root, args.subject, args.features, out_dir=args.out, cache_dir=args.cache,
                              stimuli_dir=args.stimuli_dir, backend=args.backend, n_perm=args.n_perm,
                              skip_checks=args.skip_checks)
    except features.MissingClipsError as e:
        args.out.mkdir(parents=True, exist_ok=True)
        listing = args.out / "missing_clips.txt"
        listing.write_text("".join(f"{vid}\n" for vid in e.missing))
        print(f"error: {e}\nfull list of missing ids: {listing}", file=sys.stderr)
        return 2
    return 0 if summary.get("checks", {}).get("all_pass", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
