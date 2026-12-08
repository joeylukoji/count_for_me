"""Évalue le comptage vidéo (détection + suivi + recollage).

1) Survols synthétiques à vérité terrain connue, construits sur de VRAIES photos DJI annotées (dates de test
   jamais vues à l'entraînement) : une caméra virtuelle balaie l'image comme un drone.
   python ml/eval_video.py flyover --uav data/uav --dates 20241012,20241019,20241027 --n 20
2) Vraies vidéos de drone (pas de vérité terrain) : nombre compté + vidéo annotée à vérifier à l'œil.
   python ml/eval_video.py real --videos data/videos --out runs/videos
3) Séquences d'images de vidéos DJI (aerial-cows) remontées en vidéo :
   python ml/eval_video.py frames --aerial data/aerial-cows --out runs/videos

Le détecteur utilisé est celui de l'application (backend/models/cattle.pt s'il existe, sinon CFM_WEIGHTS).
"""
import argparse
import glob
import json
import os
import re
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ml"))
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("CFM_REID", "auto")
sys.stdout.reconfigure(encoding="utf-8")
from datasets import arvin  # noqa
from vision import detection as ai, tracking as video  # noqa


def flyover_from_photo(img_path, boxes, out, view=(1280, 720), scale=0.5, seconds=8, fps=30, seed=0):
    """Vidéo de balayage sur une photo réelle. Renvoie le nombre de vaches réellement survolées."""
    img = cv2.imread(img_path)
    img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    H, W = img.shape[:2]
    boxes = np.array(boxes) * scale
    rng = np.random.default_rng(seed)
    n = int(seconds * fps)
    # trajectoire : diagonale avec léger zigzag (vol manuel)
    xs = np.linspace(0, W - view[0], n) + rng.normal(0, 3, n).cumsum() * 0
    ys = (H - view[1]) * (0.5 + 0.45 * np.sin(np.linspace(0, np.pi * 1.5, n) + rng.uniform(0, 3)))
    vw = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"mp4v"), fps, view)
    seen = np.zeros(len(boxes), int)
    for x, y in zip(xs.astype(int), ys.astype(int)):
        vw.write(img[y:y + view[1], x:x + view[0]])
        if len(boxes):
            inside = (boxes[:, 0] >= x) & (boxes[:, 1] >= y) & (boxes[:, 2] <= x + view[0]) & (boxes[:, 3] <= y + view[1])
            seen += inside
    vw.release()
    # vérité terrain : vaches entièrement visibles pendant au moins ~0,5 s
    return int((seen >= fps // 2).sum())


def naive_counts(path):
    """Méthodes naïves pour comparaison : max par image, somme par image (sans suivi)."""
    cap, mx, tot, i = cv2.VideoCapture(str(path)), 0, 0, 0
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    stride = max(1, int(round(fps / video.TARGET_FPS)))
    while cap.grab():
        if i % stride == 0:
            _, f = cap.retrieve()
            k = len(ai.detect(f)); mx = max(mx, k); tot += k
        i += 1
    return mx, tot


def cmd_flyover(a):
    items = list(arvin(a.uav, a.dates.split(",")))[: a.n]
    tmp, rows = Path(tempfile.mkdtemp()), []
    for k, (img, boxes) in enumerate(items):
        p = tmp / f"fly{k}.mp4"
        gt = flyover_from_photo(img, boxes, p, seed=k)
        animals, _, st = video.track_video(p, vis_video=(Path(a.out) / f"fly{k}.mp4") if a.out and k < 3 else None)
        mx, _ = naive_counts(p) if a.naive else (None, None)
        rows.append({"img": Path(img).name, "gt": gt, "count": len(animals), "raw_tracks": st["raw_tracks"],
                     "kept": st["kept_tracks"], "max_per_frame": mx})
        print(json.dumps(rows[-1]))
    err = np.array([r["count"] - r["gt"] for r in rows])
    res = {"videos": len(rows), "gt_total": sum(r["gt"] for r in rows), "count_total": sum(r["count"] for r in rows),
           "MAE": round(float(np.abs(err).mean()), 2), "exact_%": round(100 * float((err == 0).mean()), 1),
           "bias": round(float(err.mean()), 2),
           "rel_error_%": round(100 * float(np.abs(err).sum() / max(sum(r["gt"] for r in rows), 1)), 1)}
    if a.naive:
        e2 = np.array([r["max_per_frame"] - r["gt"] for r in rows])
        res["MAE_max_per_frame"] = round(float(np.abs(e2).mean()), 2)
    print("RÉSULTAT", json.dumps(res))
    with open(ROOT / "ml" / "results.jsonl", "a") as f:
        f.write(json.dumps({"eval": "video_flyover", "weights": Path(ai.WEIGHTS).name, **res}) + "\n")


def cmd_real(a):
    Path(a.out).mkdir(parents=True, exist_ok=True)
    for v in sorted(glob.glob(f"{a.videos}/*.webm") + glob.glob(f"{a.videos}/*.mp4") + glob.glob(f"{a.videos}/*.MOV")):
        name = Path(v).stem
        animals, size, st = video.track_video(v, out_path=Path(a.out) / f"{name}_key.jpg",
                                              vis_video=Path(a.out) / f"{name}_tracks.mp4", max_frames=a.max_frames)
        print(json.dumps({"video": name, "size": size, **st}))


def cmd_frames(a):
    """Remonte les images aerial-cows de chaque vidéo DJI dans l'ordre et compte."""
    Path(a.out).mkdir(parents=True, exist_ok=True)
    seqs = {}
    for f in glob.glob(f"{a.aerial}/*/images/*.jpg"):
        m = re.match(r"(DJI_\d+_MOV)-(\d+)_jpg", Path(f).name)
        if m:
            seqs.setdefault(m.group(1), []).append((int(m.group(2)), f))
    for name, fr in sorted(seqs.items()):
        fr.sort()
        p = Path(a.out) / f"{name}.mp4"
        first = cv2.imread(fr[0][1])
        vw = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 10, first.shape[1::-1])
        for _, f in fr:
            vw.write(cv2.imread(f))
        vw.release()
        animals, _, st = video.track_video(p, vis_video=Path(a.out) / f"{name}_tracks.mp4")
        print(json.dumps({"sequence": name, "images": len(fr), "frame_gaps_median": int(np.median(np.diff([i for i, _ in fr]))), **st}))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("flyover"); f.add_argument("--uav", default="data/uav")
    f.add_argument("--dates", default="20241012,20241019,20241027"); f.add_argument("--n", type=int, default=20)
    f.add_argument("--out", default="runs/videos"); f.add_argument("--naive", action="store_true")
    r = sub.add_parser("real"); r.add_argument("--videos", default="data/videos"); r.add_argument("--out", default="runs/videos")
    r.add_argument("--max-frames", type=int, default=None)
    s = sub.add_parser("frames"); s.add_argument("--aerial", default="data/aerial-cows"); s.add_argument("--out", default="runs/videos")
    a = ap.parse_args()
    if getattr(a, "out", None):
        Path(a.out).mkdir(parents=True, exist_ok=True)
    {"flyover": cmd_flyover, "real": cmd_real, "frames": cmd_frames}[a.cmd](a)
