"""Évalue la ré-identification individuelle et calibre le seuil de décision.

Jeu de données : soit OpenCows2020 (bovins vus du dessus, Bristol), soit VOS photos rangées par animal :
    mes_vaches/B-001/*.jpg, mes_vaches/B-002/*.jpg, …   (recadrées sur l'animal)
python ml/eval_reid.py --folder mes_vaches
python ml/eval_reid.py --opencows data/OpenCows2020
python ml/eval_reid.py --folder mes_vaches --backend hsv    # comparaison avec le repli couleur

Protocole : pour chaque animal, K images de référence (galerie), le reste = requêtes.
- top-1 : la requête est-elle attribuée au bon animal ?
- seuil : plus petite similarité donnant une précision ≥ --precision quand on n'accepte que les scores au-dessus
  (les autres restent « non identifiés ») → valeur à mettre dans CFM_REID_THRESHOLD.
⚠ MegaDescriptor a été entraîné sur des jeux publics incluant OpenCows2020 : le score y est optimiste.
  La mesure qui compte est celle sur VOS animaux (races locales, robes unies plus difficiles).
"""
import argparse
import glob
import json
import os
import sys
sys.stdout.reconfigure(encoding="utf-8")
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

ap = argparse.ArgumentParser()
ap.add_argument("--folder")
ap.add_argument("--opencows")
ap.add_argument("--backend", default="auto", help="auto (MegaDescriptor) | hsv")
ap.add_argument("--k", type=int, default=2, help="images de référence par animal")
ap.add_argument("--precision", type=float, default=0.95)
ap.add_argument("--max-ids", type=int, default=0)
a = ap.parse_args()
os.environ["CFM_REID"] = a.backend
from vision import reid  # noqa

ids = defaultdict(list)
if a.folder:
    for f in sorted(glob.glob(f"{a.folder}/*/*")):
        if f.lower().endswith((".jpg", ".jpeg", ".png")):
            ids[Path(f).parent.name].append(f)
elif a.opencows:
    from wildlife_datasets import datasets
    df = datasets.OpenCows2020(a.opencows).df
    for _, r in df.iterrows():
        ids[str(r["identity"])].append(os.path.join(a.opencows, r["path"]))
else:
    sys.exit("--folder ou --opencows requis")
ids = {k: v for k, v in ids.items() if len(v) > a.k}
if a.max_ids:
    ids = dict(list(ids.items())[: a.max_ids])
print(f"{len(ids)} animaux, {sum(map(len, ids.values()))} images, moteur : {reid.backend().name}")


def emb(paths):
    out = []
    for i in range(0, len(paths), 32):
        out.append(reid.embed([cv2.imread(p) for p in paths[i:i + 32]]))
    return np.concatenate(out)


gallery, queries = [], []
for k, paths in ids.items():
    gallery.append((k, emb(paths[: a.k])))
    queries += [(k, p) for p in paths[a.k:]]
Q = emb([p for _, p in queries])
S = np.array([[float((g @ q).max()) for _, g in gallery] for q in Q])
pred = S.argmax(1)
truth = np.array([[g[0] for g in gallery].index(k) for k, _ in queries])
correct = pred == truth
best = S.max(1)
top1 = float(correct.mean())
top5 = float(np.mean([t in np.argsort(-s)[:5] for s, t in zip(S, truth)]))

# Calibration : seuil minimal atteignant la précision visée
order = np.argsort(-best)
prec = np.cumsum(correct[order]) / np.arange(1, len(order) + 1)
ok = np.where(prec >= a.precision)[0]
thr = float(best[order][ok.max()]) if len(ok) else None
cover = (ok.max() + 1) / len(order) if len(ok) else 0.0
res = {"eval": "reid", "backend": reid.backend().name, "ids": len(ids), "queries": len(queries), "k": a.k,
       "top1": round(top1, 3), "top5": round(top5, 3), "threshold_for_precision": thr,
       "precision_target": a.precision, "coverage_at_threshold": round(float(cover), 3)}
print(json.dumps(res))
print(f"→ export CFM_REID_THRESHOLD={thr:.3f}" if thr else "→ précision visée jamais atteinte : garder la validation manuelle")
with open(ROOT / "ml" / "results.jsonl", "a") as f:
    f.write(json.dumps(res) + "\n")
