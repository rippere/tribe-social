"""Stimulus feature spaces for the encoding model. Each returns (n_videos, n_features) float32.

- labels: multi-hot bag of the human object/scene/action labels. No ML model, no GPU.
- text:   sentence-embedding of the 5 human captions, averaged (sentence-transformers).
- video:  DINOv2 CLS embedding averaged over frames sampled from the clip. Needs the
          BMD stimulus set, which is gated behind a terms-of-use form (see README).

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


def find_video(stimuli_dir: Path, vid: str) -> Path:
    """Locate a clip by BMD id ('0001'): accepts 0001.mp4, vid0001.mp4 or vid_idx0001.mp4 under stimuli_dir."""
    for name in (f"{vid}.mp4", f"vid{vid}.mp4", f"vid_idx{vid}.mp4"):
        hits = list(Path(stimuli_dir).rglob(name))
        if len(hits) > 1:
            raise ValueError(f"ambiguous clip id {vid}: {len(hits)} files named {name} under {stimuli_dir}")
        if hits:
            return hits[0]
    raise FileNotFoundError(f"no clip for id {vid} under {stimuli_dir}")


def video_features(stimuli_dir: Path, ids: list[str], model_name: str = DEFAULT_VIDEO_MODEL,
                   n_frames: int = 8, device: str | None = None) -> np.ndarray:
    import torch
    from transformers import AutoImageProcessor, AutoModel

    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    proc = AutoImageProcessor.from_pretrained(model_name)
    model = AutoModel.from_pretrained(model_name).to(device).eval()
    rows = []
    with torch.inference_mode():
        for vid in ids:
            frames = _read_frames(find_video(stimuli_dir, vid), n_frames)
            batch = proc(images=frames, return_tensors="pt").to(device)
            cls = model(**batch).last_hidden_state[:, 0]  # (frames, dim)
            rows.append(cls.mean(0).float().cpu().numpy())
    return np.stack(rows).astype(np.float32)
