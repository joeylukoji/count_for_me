"""Ré-identification individuelle des bovins.

Moteur principal : MegaDescriptor (WildlifeDatasets, open source, entraîné sur de nombreuses espèces dont
des bovins : OpenCows2020, Cows2021, FriesianCattle…) via timm / Hugging Face Hub.
Repli automatique : signature couleur HSV (si timm/torch ou le modèle ne sont pas disponibles).

Toutes les fonctions prennent des images BGR (numpy) et renvoient des vecteurs L2-normalisés,
de sorte que similarité = produit scalaire (cosinus)."""
import os

import numpy as np

MODEL_NAME = os.getenv("CFM_REID_MODEL", "hf-hub:BVRA/MegaDescriptor-T-224")
# Seuils de similarité cosinus au-dessus desquels on PROPOSE une correspondance (validation humaine ensuite).
THRESHOLDS = {"mega": float(os.getenv("CFM_REID_THRESHOLD", "0.55")), "hsv": 0.80}

_backend = None


class _Mega:
    name = "mega"

    def __init__(self):
        import timm
        import torch
        self.torch = torch
        self.model = timm.create_model(MODEL_NAME, num_classes=0, pretrained=True).eval()
        self.size = 224
        self.mean = np.array([0.5, 0.5, 0.5], np.float32)
        self.std = np.array([0.5, 0.5, 0.5], np.float32)

    def __call__(self, imgs):
        import cv2
        x = np.stack([(cv2.resize(i, (self.size, self.size))[:, :, ::-1].astype(np.float32) / 255 - self.mean) / self.std
                      for i in imgs]).transpose(0, 3, 1, 2)
        with self.torch.no_grad():
            f = self.model(self.torch.from_numpy(x)).numpy()
        return f / (np.linalg.norm(f, axis=1, keepdims=True) + 1e-9)


class _Hsv:
    name = "hsv"

    def __call__(self, imgs):
        import cv2
        out = []
        for i in imgs:
            hsv = cv2.cvtColor(cv2.resize(i, (128, 128)), cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(int)
            # teinte sur 12 classes ; pixels peu saturés ou sombres (robes noires, blanches, grises) : classe 12
            hue = np.where((hsv[:, 1] < 50) | (hsv[:, 2] < 50), 12, hsv[:, 0] * 12 // 180)
            h = np.bincount(hue * 4 + hsv[:, 2] * 4 // 256, minlength=52).astype(np.float32)
            h = h - h.mean()  # centré → le cosinus équivaut à la corrélation
            out.append(h / (np.linalg.norm(h) + 1e-9))
        return np.array(out)


def backend():
    global _backend
    if _backend is None:
        if os.getenv("CFM_REID", "auto") != "hsv":
            try:
                _backend = _Mega()
            except Exception as e:  # pas de timm/torch, pas de réseau…
                print(f"[reid] MegaDescriptor indisponible ({e}); repli sur la signature couleur")
        _backend = _backend or _Hsv()
    return _backend


def embed(imgs):
    imgs = [i for i in imgs if i is not None and i.size]
    return backend()(imgs) if imgs else np.zeros((0, 1))


def threshold():
    return THRESHOLDS[backend().name]


def prototype(feats):
    """Moyenne normalisée de plusieurs vues d'un même animal (plusieurs images d'une piste vidéo)."""
    m = np.asarray(feats).mean(0)
    return m / (np.linalg.norm(m) + 1e-9)


def assign(queries, gallery, thr=None):
    """Affectation un-à-un (algorithme hongrois) entre animaux observés et bovins du registre.
    queries: (N,D) ; gallery: liste de (cow_id, (K,D) vues de référence).
    Renvoie une liste de N (cow_id|None, score|None)."""
    thr = threshold() if thr is None else thr
    out = [(None, None)] * len(queries)
    if not len(queries) or not gallery:
        return out
    # score animal×bovin = meilleure similarité avec l'une des vues de référence
    S = np.array([[float((np.asarray(refs) @ q).max()) for _, refs in gallery] for q in queries])
    from scipy.optimize import linear_sum_assignment
    rows, cols = linear_sum_assignment(-S)
    best = S.max(1)
    out = [(None, float(best[i])) for i in range(len(queries))]
    for r, c in zip(rows, cols):
        if S[r, c] >= thr:
            out[r] = (gallery[c][0], float(S[r, c]))
    return out
