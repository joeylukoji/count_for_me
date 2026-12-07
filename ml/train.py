"""Affinage YOLO11 sur le jeu « cow » (ml/prepare_data.py) puis copie vers backend/models/cattle.pt.
python ml/train.py <data.yaml> [heures=2.5] [base=yolo11n.pt] [imgsz=640]"""
import shutil
import sys
from pathlib import Path

from ultralytics import YOLO

data = sys.argv[1]
hours = float(sys.argv[2]) if len(sys.argv) > 2 else 2.5
base = sys.argv[3] if len(sys.argv) > 3 else "yolo11n.pt"
imgsz = int(sys.argv[4]) if len(sys.argv) > 4 else 640

m = YOLO(base)
r = m.train(data=data, time=hours, epochs=100, imgsz=imgsz, batch=16, workers=4, device="cpu", patience=12,
            cache="ram", project="runs", name="cattle", exist_ok=True, plots=False,
            # Vue aérienne : rotations/flip vertical valides, mosaïque utile pour les petits objets
            degrees=90, flipud=0.5, fliplr=0.5, mosaic=1.0, close_mosaic=2, scale=0.5)
best = Path(r.save_dir) / "weights" / "best.pt"
dst = Path(__file__).resolve().parent.parent / "backend" / "models" / "cattle.pt"
dst.parent.mkdir(exist_ok=True)
shutil.copy(best, dst)
print("→", dst)
