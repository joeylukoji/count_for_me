"""Métriques de détection / comptage : précision, rappel, F1 (appariement glouton IoU), erreur de comptage."""
import numpy as np


def iou(a, b):
    """a: (N,4) b: (M,4) xyxy → (N,M)"""
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    a, b = np.asarray(a, float), np.asarray(b, float)
    x1 = np.maximum(a[:, None, 0], b[None, :, 0]); y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2]); y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area = lambda r: (r[:, 2] - r[:, 0]) * (r[:, 3] - r[:, 1])
    return inter / (area(a)[:, None] + area(b)[None, :] - inter + 1e-9)


def match(pred, gt, thr=0.3):
    """Renvoie (TP, FP, FN)."""
    m = iou(pred, gt)
    tp, used = 0, set()
    for i in np.argsort(-m.max(1)) if len(pred) and len(gt) else []:
        j = int(np.argmax(np.where([k in used for k in range(len(gt))], -1, m[i])))
        if m[i, j] >= thr and j not in used:
            used.add(j); tp += 1
    return tp, len(pred) - tp, len(gt) - tp


class Score:
    def __init__(self):
        self.tp = self.fp = self.fn = 0
        self.err = []

    def add(self, pred, gt, thr=0.3):
        tp, fp, fn = match(pred, gt, thr)
        self.tp += tp; self.fp += fp; self.fn += fn
        self.err.append(len(pred) - len(gt))

    def summary(self):
        p = self.tp / max(self.tp + self.fp, 1); r = self.tp / max(self.tp + self.fn, 1)
        e = np.abs(self.err)
        return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(2 * p * r / max(p + r, 1e-9), 3),
                "count_MAE": round(float(e.mean()), 2), "exact_count_%": round(100 * float((e == 0).mean()), 1)}
