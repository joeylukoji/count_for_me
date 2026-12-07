"""Construit le jeu d'entraînement YOLO « cow » à partir de jeux open source :
- LibreYOLO/aerial-cows (Roboflow-100, CC-BY-4.0) : images de vidéos DJI à haute altitude, vaches minuscules
- Arvin26/cattle-detection (UAV 10/15/20 m, DJI, annotations LabelMe) : dates de test exclues
python ml/prepare_data.py <aerial_root> <arvin_root> <out> [test_dates]"""
import os
import random
import shutil
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).parent))
from datasets import arvin  # noqa

aerial, arv, out = map(Path, sys.argv[1:4])
test_dates = (sys.argv[4] if len(sys.argv) > 4 else "20241012,20241019,20241027").split(",")
for s in ["train", "val"]:
    (out / s / "images").mkdir(parents=True, exist_ok=True)
    (out / s / "labels").mkdir(parents=True, exist_ok=True)

for src, dst in [("train", "train"), ("valid", "val")]:
    for f in (aerial / src / "images").glob("*.jpg"):
        shutil.copy(f, out / dst / "images" / f.name)
        shutil.copy(aerial / src / "labels" / (f.stem + ".txt"), out / dst / "labels" / (f.stem + ".txt"))

random.seed(0)
items = [(i, b) for i, b in arvin(arv) if os.path.basename(i).split("_")[0] not in test_dates]
for img, boxes in items:
    split = "val" if random.random() < 0.15 else "train"
    a = cv2.imread(img)
    h, w = a.shape[:2]
    k = 1280 / max(h, w)  # réduit les 4864×3648 : vaches ≈ 60-130 px, suffisant
    a = cv2.resize(a, (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA)
    stem = "uav_" + Path(img).stem
    cv2.imwrite(str(out / split / "images" / f"{stem}.jpg"), a, [cv2.IMWRITE_JPEG_QUALITY, 92])
    with open(out / split / "labels" / f"{stem}.txt", "w") as f:
        for x1, y1, x2, y2 in boxes:
            f.write(f"0 {(x1 + x2) / 2 / w:.6f} {(y1 + y2) / 2 / h:.6f} {(x2 - x1) / w:.6f} {(y2 - y1) / h:.6f}\n")

(out / "data.yaml").write_text(f"path: {out.resolve()}\ntrain: train/images\nval: val/images\nnames:\n  0: cow\n")
for s in ["train", "val"]:
    print(s, len(list((out / s / "images").iterdir())))
