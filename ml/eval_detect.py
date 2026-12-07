"""Évalue un détecteur sur un jeu annoté.
python ml/eval_detect.py --data aerial --weights yolov8n.pt --classes 19 [--sahi 640]"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))
from datasets import arvin, yolo_split  # noqa
from metrics import Score  # noqa

ap = argparse.ArgumentParser()
ap.add_argument("--data", default="aerial")
ap.add_argument("--root")
ap.add_argument("--weights", default="yolov8n.pt")
ap.add_argument("--classes", default="")
ap.add_argument("--imgsz", type=int, default=640)
ap.add_argument("--conf", type=float, default=0.25)
ap.add_argument("--sahi", type=int, default=0, help="taille des tuiles SAHI (0 = image entière)")
ap.add_argument("--dates", default="")
ap.add_argument("--limit", type=int, default=0)
a = ap.parse_args()

import os  # noqa
os.environ["CFM_WEIGHTS"] = a.weights
if a.classes:
    os.environ["CFM_CLASSES"] = a.classes
from core import ai  # noqa

items = list(yolo_split(a.root, "test") if a.data == "aerial" else arvin(a.root, a.dates.split(",") if a.dates else None))
if a.limit:
    items = items[:a.limit]
s, t0 = Score(), time.time()
for img, gt in items:
    dets = ai.detect(img, conf=a.conf, imgsz=a.imgsz, slice_size=a.sahi)
    s.add([d["bbox"] for d in dets], gt)
r = {"data": a.data, "weights": Path(a.weights).name, "imgsz": a.imgsz, "sahi": a.sahi, "conf": a.conf, "n": len(items),
     **s.summary(), "s/img": round((time.time() - t0) / max(len(items), 1), 2)}
print(json.dumps(r))
with open(Path(__file__).parent / "results.jsonl", "a") as f:
    f.write(json.dumps(r) + "\n")
