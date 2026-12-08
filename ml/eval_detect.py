"""Évalue un détecteur sur un jeu annoté.
python ml/eval_detect.py --data aerial --root data/aerial-cows                 (modèle de l'application)
python ml/eval_detect.py --data uav --root data/uav --weights yolov8n.pt --classes 19   (référence COCO)"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))
from datasets import arvin, yolo_split  # noqa
from metrics import Score  # noqa

ap = argparse.ArgumentParser()
ap.add_argument("--data", default="aerial")
ap.add_argument("--root")
ap.add_argument("--weights", default="")
ap.add_argument("--classes", default="")
ap.add_argument("--imgsz", type=int, default=None, help="défaut : celle de la calibration (backend/models/cattle.json)")
ap.add_argument("--conf", type=float, default=None, help="défaut : seuil calibré")
ap.add_argument("--tta", type=int, default=None, help="1 = augmentation au test + WBF, 0 = sans ; défaut : calibration")
ap.add_argument("--sahi", type=int, default=None, help="taille des tuiles SAHI (0 = image entière ; défaut = auto)")
ap.add_argument("--dates", default="20241012,20241019,20241027", help="uav : dates de test")
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--kind", default=None, help="profil calibré : photo | video ; défaut : photo pour uav, video pour aerial")
a = ap.parse_args()

import os  # noqa
if a.weights:
    os.environ["CFM_WEIGHTS"] = a.weights
if a.classes:
    os.environ["CFM_CLASSES"] = a.classes
from vision import detection as ai  # noqa

items = list(yolo_split(a.root, "test") if a.data == "aerial" else arvin(a.root, a.dates.split(",") if a.dates else None))
if a.limit:
    items = items[:a.limit]
kind = a.kind or ("video" if a.data == "aerial" else "photo")
s, t0 = Score(), time.time()
for img, gt in items:
    dets = ai.detect(img, conf=a.conf, imgsz=a.imgsz, slice_size=a.sahi, tta=None if a.tta is None else bool(a.tta), kind=kind)
    s.add([d["bbox"] for d in dets], gt)
r = {"data": a.data, "weights": Path(ai.WEIGHTS).name, "imgsz": a.imgsz or ai.IMGSZ, "kind": kind, "sahi": a.sahi if a.sahi is not None else ai.setting("slice", kind, 0),
     "conf": a.conf or ai.setting("conf", kind, 0.25), "tta": ai.setting("tta", kind, False) if a.tta is None else bool(a.tta), "n": len(items),
     **s.summary(), "s/img": round((time.time() - t0) / max(len(items), 1), 2)}
print(json.dumps(r))
with open(Path(__file__).parent / "results.jsonl", "a") as f:
    f.write(json.dumps(r) + "\n")
