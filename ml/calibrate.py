"""Calibre le détecteur sur des images annotées qui n'ont pas servi à l'entraînement des poids
(validation de ml/prepare_data.py) et écrit backend/models/cattle.json, lu automatiquement par l'application :
- seuil de confiance qui minimise l'erreur de comptage par image ;
- avec ou sans augmentation au test (TTA + fusion WBF) : on garde ce qui compte le plus juste ;
- courbe de calibration confiance → précision (probabilité qu'une détection soit un vrai bovin) ;
- rappel du détecteur à ce seuil (part des animaux trouvés), pour l'intervalle de confiance du comptage.

Un profil par type de média (les conditions de vol diffèrent) :
python ml/calibrate.py --profile photo --include "uav_*"        photos de vol (jeu UAV, 10-20 m)
python ml/calibrate.py --profile video --exclude "uav_*"        images de vidéo (aerial-cows, haute altitude)
Options : --data data/cattle_yolo (split « val »), --tta 0 (sans essayer la TTA, plus rapide)."""
import fnmatch
import argparse
import json
import os
import sys
import time
from datetime import date
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ml"))
sys.path.insert(0, str(ROOT / "backend"))
from datasets import yolo_split  # noqa
from metrics import iou  # noqa

ap = argparse.ArgumentParser()
ap.add_argument("--data", default="data/cattle_yolo")
ap.add_argument("--split", default="val")
ap.add_argument("--profile", default="photo", choices=["photo", "video"])
ap.add_argument("--include", default="*", help="motif des noms d'images retenues")
ap.add_argument("--exclude", default="", help="motif des noms d'images écartées")
ap.add_argument("--weights", default="", help="défaut : backend/models/cattle.pt (plusieurs : a.pt,b.pt)")
ap.add_argument("--imgsz", type=int, default=0, help="défaut : celle de l'entraînement (runs/cattle/args.yaml)")
ap.add_argument("--tta", default="0,1", help="configurations essayées : 0 (sans), 1 (avec), 0,1 (les deux)")
ap.add_argument("--iou", type=float, default=0.3)
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--out", default=str(ROOT / "backend" / "models" / "cattle.json"))
a = ap.parse_args()
if a.weights:
    os.environ["CFM_WEIGHTS"] = a.weights
for k in ("CFM_CONF", "CFM_TTA", "CFM_SLICE"):  # tout est fixé explicitement ci-dessous
    os.environ.pop(k, None)
from vision import detection  # noqa

imgsz = a.imgsz
if not imgsz:
    args = ROOT / "runs" / "cattle" / "args.yaml"
    imgsz = next((int(l.split(":")[1]) for l in args.read_text().splitlines() if l.startswith("imgsz:")), 640) if args.exists() else 640
keep = lambda p: fnmatch.fnmatch(Path(p).name, a.include) and not (a.exclude and fnmatch.fnmatch(Path(p).name, a.exclude))
items = [it for it in yolo_split(a.data, a.split) if keep(it[0])][: a.limit or None]
print(f"{len(items)} images de {a.data}/{a.split}, poids {detection.WEIGHTS_LIST}, imgsz {imgsz}")


def collect(tta):
    """Par image : (scores des détections, drapeaux vrai positif, nombre réel)."""
    rows = []
    for img, gt in items:
        dets = sorted(detection.detect(img, conf=0.05, imgsz=imgsz, tta=tta, slice_size=0), key=lambda d: -d["conf"])
        m = iou([d["bbox"] for d in dets], gt)
        used, tp = set(), []
        for i in range(len(dets)):  # appariement glouton par confiance décroissante
            j = max((j for j in range(len(gt)) if j not in used), key=lambda j: m[i, j], default=None)
            ok = j is not None and m[i, j] >= a.iou
            if ok:
                used.add(j)
            tp.append(ok)
        rows.append((np.array([d["conf"] for d in dets]), np.array(tp, bool), len(gt)))
    return rows


def at(rows, t):
    err = np.array([(s >= t).sum() - n for s, _, n in rows])
    tp = sum(f[s >= t].sum() for s, f, _ in rows)
    det = sum((s >= t).sum() for s, _, _ in rows)
    gt = sum(n for *_, n in rows)
    p, r = tp / max(det, 1), tp / max(gt, 1)
    return {"conf": round(float(t), 3), "count_MAE": round(float(np.abs(err).mean()), 3),
            "exact_count_%": round(100 * float((err == 0).mean()), 1), "bias": round(float(err.mean()), 3),
            "precision": round(p, 3), "recall": round(r, 3), "f1": round(2 * p * r / max(p + r, 1e-9), 3)}


def curve(rows, bins=12):
    """Précision par tranche de confiance, rendue croissante (régression isotone, pool-adjacent-violators)."""
    s = np.concatenate([r[0] for r in rows]); f = np.concatenate([r[1] for r in rows]).astype(float)
    if not len(s):
        return [[0, 0], [1, 1]]
    order = np.argsort(s); s, f = s[order], f[order]
    blocks = [[float(x.mean()), float(y.mean()), len(x)] for x, y in zip(np.array_split(s, bins), np.array_split(f, bins)) if len(x)]
    out = []
    for b in blocks:
        out.append(b)
        while len(out) > 1 and out[-2][1] > out[-1][1]:
            (x1, y1, n1), (x2, y2, n2) = out.pop(-2), out.pop(-1)
            out.append([(x1 * n1 + x2 * n2) / (n1 + n2), (y1 * n1 + y2 * n2) / (n1 + n2), n1 + n2])
    return [[0.0, 0.0]] + [[round(x, 3), round(y, 3)] for x, y, _ in out] + [[1.0, round(out[-1][1], 3)]]


best = None
for tta in [c == "1" for c in a.tta.split(",")]:
    t0 = time.time()
    rows = collect(tta)
    grid = [at(rows, t) for t in np.arange(0.05, 0.91, 0.01)]
    pick = min(grid, key=lambda g: (g["count_MAE"], -g["f1"]))
    res = {"tta": tta, **pick, "s/img": round((time.time() - t0) / max(len(items), 1), 2)}
    print(json.dumps(res))
    if best is None or (pick["count_MAE"], -pick["f1"]) < (best[0]["count_MAE"], -best[0]["f1"]):
        best = (res, curve(rows))

res, cal = best
out = json.loads(Path(a.out).read_text(encoding="utf-8")) if Path(a.out).exists() else {}
weights = ",".join(Path(w).name for w in detection.WEIGHTS_LIST)
if out.get("weights") != weights or out.get("imgsz") != imgsz:  # calibration d'autres poids : on repart de zéro
    out = {}
out.update(weights=weights, imgsz=imgsz)
out.setdefault("profiles", {})[a.profile] = {
    "conf": res["conf"], "tta": res["tta"], "slice": 0, "recall": res["recall"], "calibration": cal,
    "validation": {k: res[k] for k in ("count_MAE", "exact_count_%", "bias", "precision", "recall", "f1", "s/img")},
    "data": f"{a.data}/{a.split} ({a.include}{' sauf ' + a.exclude if a.exclude else ''})", "images": len(items),
    "date": date.today().isoformat()}
Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
print(f"Calibration du profil {a.profile} →", a.out)
print(json.dumps(out["profiles"][a.profile], ensure_ascii=False))
