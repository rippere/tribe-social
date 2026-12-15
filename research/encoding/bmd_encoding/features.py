"""Stimulus feature spaces for the encoding model. Each returns (n_videos, n_features) float32.

- labels: multi-hot bag of the human object/scene/action labels. No ML model, no GPU.
- text:   sentence-embedding of the 5 human captions, averaged (sentence-transformers).
- video:  DINOv2 CLS embedding averaged over frames sampled from the clip. Needs the
          BMD stimulus set, which is gated behind a terms-of-use form (see README).
- text+video: both, each block z-scored on train and weighted equally (concat_blocks).

All feature models used here are permissively licensed (Apache-2.0); keep it that way
so anything built on this stays commercially clean (docs/COMMERCIAL-ENCODING-MODEL-RESEARCH.md).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

DEFAULT_TEXT_MODEL = "sentence-transformers/all-MiniLM-L6-v2"  # Apache-2.0
DEFAULT_VIDEO_MODEL = "facebook/dinov2-small"  # Apache-2.0


def _flat_labels(entry: dict) -> list[str]:
    out: list[str] = []
    for group in ("objects", "scenes", "actions"):
        for item in entry.get(group, []):
            for lab in item if isinstance(item, list) else [item]:
                if lab and lab != "--":
                    out.append(f"{group}:{lab}")
    return out


def label_features(annotations: dict, ids: list[str], vocab: list[str] | None = None,
                   min_count: int = 3) -> tuple[np.ndarray, list[str]]:
    """Label counts normalised per video. Build `vocab` on train ids only, then pass it for test."""
    per_video = [_flat_labels(annotations[i]) for i in ids]
    if vocab is None:
        counts: dict[str, int] = {}
        for labs in per_video:
            for lab in set(labs):
                counts[lab] = counts.get(lab, 0) + 1
        vocab = sorted(k for k, c in counts.items() if c >= min_count)
    col = {lab: j for j, lab in enumerate(vocab)}
    x = np.zeros((len(ids), len(vocab)), dtype=np.float32)
    for r, labs in enumerate(per_video):
        for lab in labs:
            if lab in col:
                x[r, col[lab]] += 1.0
        total = x[r].sum()
        if total:
            x[r] /= total
    return x, vocab


def text_features(annotations: dict, ids: list[str], model_name: str = DEFAULT_TEXT_MODEL,
                  device: str | None = None) -> np.ndarray:
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(model_name, device=device)
    caps = [annotations[i]["text_descriptions"] for i in ids]
    flat = [c for group in caps for c in group]
    emb = model.encode(flat, batch_size=128, convert_to_numpy=True, normalize_embeddings=True)
    out, k = np.zeros((len(ids), emb.shape[1]), dtype=np.float32), 0
    for r, group in enumerate(caps):
        out[r] = emb[k:k + len(group)].mean(0)
        k += len(group)
    return out


def sample_frame_indices(n_frames: int, n_samples: int) -> np.ndarray:
    """Evenly spaced frame indices covering the whole clip (centre of each segment)."""
    if n_frames <= 0:
        raise ValueError("clip has no frames")
    n = min(n_samples, n_frames)
    edges = np.linspace(0, n_frames, n + 1)
    return np.floor((edges[:-1] + edges[1:]) / 2).astype(int)


def _read_frames(path: Path, n_samples: int) -> list:
    import cv2
    from PIL import Image

    cap = cv2.VideoCapture(str(path))
    try:
        n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        frames = []
        for i in sample_frame_indices(n_frames, n_samples):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
            ok, bgr = cap.read()
            if ok:
                frames.append(Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)))
    finally:
        cap.release()
    if not frames:
        raise ValueError(f"could not decode frames from {path}")
    return frames


VIDEO_NAME_FORMS = ("{vid}.mp4", "vid{vid}.mp4", "vid_idx{vid}.mp4")


class MissingClipsError(FileNotFoundError):
    """Stimulus directory lacks clips for some annotation ids. `.missing` lists them, sorted."""

    def __init__(self, stimuli_dir: Path, missing: list[str], n_expected: int):
        self.stimuli_dir, self.missing, self.n_expected = Path(stimuli_dir), sorted(missing), n_expected
        shown = ", ".join(self.missing[:50]) + (f", ... (+{len(self.missing) - 50} more)" if len(self.missing) > 50 else "")
        super().__init__(f"{len(self.missing)} of {n_expected} clips missing under {stimuli_dir}: {shown}")


def _id_from_name(name: str) -> str | None:
    """'0001.mp4' / 'vid0001.mp4' / 'vid_idx0001.mp4' -> '0001'; anything else -> None."""
    if not name.endswith(".mp4"):
        return None
    stem = name[:-4]
    for prefix in ("vid_idx", "vid", ""):
        if stem.startswith(prefix) and stem[len(prefix):].isdigit():
            return stem[len(prefix):]
    return None


def index_stimuli(stimuli_dir: Path) -> dict[str, list[Path]]:
    """One walk of stimuli_dir: clip id -> every file that names it (any accepted form, any depth)."""
    root = Path(stimuli_dir)
    if not root.is_dir():
        raise FileNotFoundError(f"stimulus directory {root} does not exist")
    found: dict[str, list[Path]] = {}
    for path in sorted(root.rglob("*.mp4")):
        vid = _id_from_name(path.name)
        if vid is not None and path.is_file():
            found.setdefault(vid, []).append(path)
    return found


def check_stimuli(stimuli_dir: Path, ids: list[str]) -> dict[str, Path]:
    """Map every id to exactly one clip, or fail naming every missing (and every ambiguous) id.

    Run this before loading a feature model, so a half-finished download fails in seconds
    with the list of clips still to fetch rather than partway through a GPU run.
    """
    found = index_stimuli(stimuli_dir)
    missing = [i for i in ids if i not in found]
    if missing:
        raise MissingClipsError(stimuli_dir, missing, n_expected=len(ids))
    ambiguous = {i: found[i] for i in ids if len(found[i]) > 1}
    if ambiguous:
        detail = "; ".join(f"{i}: {', '.join(str(p) for p in ps)}" for i, ps in sorted(ambiguous.items()))
        raise ValueError(f"ambiguous clip ids under {stimuli_dir} ({len(ambiguous)}): {detail}")
    return {i: found[i][0] for i in ids}


def find_video(stimuli_dir: Path, vid: str) -> Path:
    """Locate one clip by BMD id ('0001'): accepts 0001.mp4, vid0001.mp4 or vid_idx0001.mp4 under stimuli_dir."""
    return check_stimuli(stimuli_dir, [vid])[vid]


def load_frame_encoder(model_name: str = DEFAULT_VIDEO_MODEL, device: str | None = None):
    """Return encode(frames: list[PIL.Image]) -> (n_frames, dim) float32: the DINOv2 CLS token per frame."""
    import torch
    from transformers import AutoImageProcessor, AutoModel

    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    proc = AutoImageProcessor.from_pretrained(model_name)
    model = AutoModel.from_pretrained(model_name).to(device).eval()

    def encode(frames: list) -> np.ndarray:
        with torch.inference_mode():
            batch = proc(images=frames, return_tensors="pt").to(device)
            return model(**batch).last_hidden_state[:, 0].float().cpu().numpy()

    return encode


def video_features(stimuli_dir: Path, ids: list[str], model_name: str = DEFAULT_VIDEO_MODEL,
                   n_frames: int = 8, device: str | None = None) -> np.ndarray:
    """Frame-averaged DINOv2 CLS embedding per clip. Checks every clip exists before loading the model."""
    paths = check_stimuli(stimuli_dir, ids)
    encode = load_frame_encoder(model_name, device)
    rows = [encode(_read_frames(paths[vid], n_frames)).mean(0) for vid in ids]
    return np.stack(rows).astype(np.float32)


def concat_blocks(train_blocks: list[np.ndarray], test_blocks: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Join feature blocks so each gets equal weight under one ridge penalty.

    Each block is z-scored with its train-set mean/SD (test reuses them, so nothing leaks
    from test), then divided by sqrt(its width): every block then carries the same total
    variance, and a 384-d block can't swamp a 12-d one just by having more columns.
    """
    tr_out, te_out = [], []
    for tr, te in zip(train_blocks, test_blocks, strict=True):
        mu, sd = tr.mean(0), tr.std(0)
        sd[sd == 0] = 1.0
        scale = sd * np.sqrt(tr.shape[1])
        tr_out.append((tr - mu) / scale)
        te_out.append((te - mu) / scale)
    return np.hstack(tr_out).astype(np.float32), np.hstack(te_out).astype(np.float32)
