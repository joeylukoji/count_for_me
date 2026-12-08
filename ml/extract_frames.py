"""Extrait des images d'une vidéo de drone pour les annoter (CVAT, Label Studio, Roboflow…) et enrichir
l'entraînement avec VOS conditions : altitude, angle, races locales, saison, poussière.
Pré-annotation optionnelle avec le modèle courant (fichiers YOLO .txt à corriger, pas à refaire).

python ml/extract_frames.py ma_video.MP4 --every 1.0 --out data/mes_images --prelabel
"""
import argparse
import sys
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

ap = argparse.ArgumentParser()
ap.add_argument("video")
ap.add_argument("--every", type=float, default=1.0, help="secondes entre deux images")
ap.add_argument("--out", default="data/mes_images")
ap.add_argument("--prelabel", action="store_true")
a = ap.parse_args()
out = Path(a.out); (out / "images").mkdir(parents=True, exist_ok=True); (out / "labels").mkdir(exist_ok=True)
if a.prelabel:
    from vision import detection as ai
cap = cv2.VideoCapture(a.video)
fps = cap.get(cv2.CAP_PROP_FPS) or 30
step, i, n = max(1, int(fps * a.every)), 0, 0
while cap.grab():
    if i % step == 0:
        _, f = cap.retrieve()
        name = f"{Path(a.video).stem}_{i:06d}"
        cv2.imwrite(str(out / "images" / f"{name}.jpg"), f)
        if a.prelabel:
            h, w = f.shape[:2]
            with open(out / "labels" / f"{name}.txt", "w") as t:
                for d in ai.detect(f):
                    x1, y1, x2, y2 = d["bbox"]
                    t.write(f"0 {(x1 + x2) / 2 / w:.6f} {(y1 + y2) / 2 / h:.6f} {(x2 - x1) / w:.6f} {(y2 - y1) / h:.6f}\n")
        n += 1
    i += 1
print(f"{n} images → {out}")
