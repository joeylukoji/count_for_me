"""Construit le jeu d'entraînement YOLO « cow » à partir de jeux open source :
- LibreYOLO/aerial-cows (Roboflow-100, CC-BY-4.0) : images de vidéos DJI à haute altitude, vaches minuscules
- Arvin26/cattle-detection (UAV 10/15/20 m, DJI, annotations LabelMe) : dates de test exclues
- vos propres images annotées (ml/extract_frames.py puis annotation) : --extra data/mes_images
python ml/prepare_data.py --data data --out data/cattle_yolo [--extra data/mes_images]"""
import argparse
import os
import random
import shutil
import sys
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).parent))
from datasets import arvin  # noqa

ap = argparse.ArgumentParser()
ap.add_argument("--data", default="data")
ap.add_argument("--out", default="data/cattle_yolo")
ap.add_argument("--test-dates", default="20241012,20241019,20241027", help="dates UAV réservées au test")
ap.add_argument("--extra", nargs="*", default=[], help="dossiers YOLO supplémentaires (images/ + labels/)")
a = ap.parse_args()
aerial, arv, out = Path(a.data) / "aerial-cows", Path(a.data) / "uav", Path(a.out)
test_dates = a.test_dates.split(",")
for s in ["train", "val"]:
    (out / s / "images").mkdir(parents=True, exist_ok=True)
    (out / s / "labels").mkdir(parents=True, exist_ok=True)

random.seed(0)
has_valid = (aerial / "valid" / "images").is_dir()  # absent de la copie Hugging Face : 15 % du train à la place
for src in ["train", "valid"]:
    for f in sorted((aerial / src / "images").glob("*.jpg")):
        dst = "val" if src == "valid" or (not has_valid and random.random() < 0.15) else "train"
        shutil.copy(f, out / dst / "images" / f.name)
        shutil.copy(aerial / src / "labels" / (f.stem + ".txt"), out / dst / "labels" / (f.stem + ".txt"))

items = [(i, b) for i, b in arvin(arv) if os.path.basename(i).split("_")[0] not in test_dates]
for img, boxes in items:
    split = "val" if random.random() < 0.15 else "train"
    arr = cv2.imread(img)
    h, w = arr.shape[:2]
    k = 1280 / max(h, w)  # réduit les 4864×3648 : vaches ≈ 60-130 px, suffisant
    arr = cv2.resize(arr, (int(w * k), int(h * k)), interpolation=cv2.INTER_AREA)
    stem = "uav_" + Path(img).stem
    cv2.imwrite(str(out / split / "images" / f"{stem}.jpg"), arr, [cv2.IMWRITE_JPEG_QUALITY, 92])
    with open(out / split / "labels" / f"{stem}.txt", "w") as f:
        for x1, y1, x2, y2 in boxes:
            f.write(f"0 {(x1 + x2) / 2 / w:.6f} {(y1 + y2) / 2 / h:.6f} {(x2 - x1) / w:.6f} {(y2 - y1) / h:.6f}\n")

for extra in a.extra:  # vos images : 85 % entraînement / 15 % validation
    for f in sorted((Path(extra) / "images").glob("*.jpg")):
        lab = Path(extra) / "labels" / (f.stem + ".txt")
        if lab.exists():
            split = "val" if random.random() < 0.15 else "train"
            shutil.copy(f, out / split / "images" / f.name)
            shutil.copy(lab, out / split / "labels" / lab.name)

(out / "data.yaml").write_text(f"path: {out.resolve()}\ntrain: train/images\nval: val/images\nnames:\n  0: cow\n")
for s in ["train", "val"]:
    print(s, len(list((out / s / "images").iterdir())))
