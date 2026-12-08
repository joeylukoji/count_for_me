"""Affine un YOLO (pré-entraîné COCO) sur le jeu « cow » de ml/prepare_data.py,
puis copie le meilleur modèle vers backend/models/cattle.pt (utilisé automatiquement par l'application).

GPU conseillé :  python ml/train.py data/cattle_yolo/data.yaml --model yolo11s.pt --epochs 80 --imgsz 960
CPU (lent)    :  python ml/train.py data/cattle_yolo/data.yaml --time 3        # budget en heures
"""
import sys
sys.stdout.reconfigure(encoding="utf-8")
import argparse
import shutil
from pathlib import Path

from ultralytics import YOLO


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("--model", default="yolo11n.pt", help="yolo11n.pt (rapide) | yolo11s.pt | yolo11m.pt (plus précis)")
    ap.add_argument("--epochs", type=int, default=80)
    ap.add_argument("--time", type=float, default=None, help="budget en heures (remplace --epochs)")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--batch", type=int, default=16, help="-1 = automatique selon la mémoire GPU")
    ap.add_argument("--device", default=None, help="0 (GPU), cpu, mps… ; auto par défaut")
    ap.add_argument("--cache", default="ram", help="ram (rapide) | disk (si la mémoire du PC est juste) | none")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--save-period", type=int, default=1,
                    help="garde les poids toutes les N époques (runs/cattle/weights/epochN.pt) ; -1 = seulement best/last")
    a = ap.parse_args()

    m = YOLO(a.model)
    r = m.train(data=a.data, epochs=a.epochs, time=a.time, imgsz=a.imgsz, batch=a.batch, device=a.device,
                patience=15, cache=False if a.cache == "none" else a.cache, workers=a.workers, save_period=a.save_period, project="runs", name="cattle", exist_ok=True,
                # Vue aérienne : toutes les orientations sont valides ; mosaïque utile pour les petits objets
                degrees=90, flipud=0.5, fliplr=0.5, mosaic=1.0, close_mosaic=10, scale=0.5)
    best = Path(r.save_dir) / "weights" / "best.pt"
    dst = Path(__file__).resolve().parent.parent / "backend" / "models" / "cattle.pt"
    dst.parent.mkdir(exist_ok=True)
    shutil.copy(best, dst)
    print("Modèle installé →", dst)
    old = dst.with_suffix(".json")
    if old.exists():  # l'ancienne calibration ne vaut plus pour ces poids
        old.unlink()
    print("Étape suivante : python ml/calibrate.py --data", Path(a.data).parent)


if __name__ == "__main__":  # Windows : les workers de données relancent ce fichier
    main()
