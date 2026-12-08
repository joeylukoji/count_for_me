"""Détection des bovins : YOLO (modèle affiné backend/models/cattle.pt) + tuiles SAHI pour les grandes images.

Fiabilisation (CFM_TTA=1, ou automatique si la calibration l'a retenue) : augmentation au test + fusion pondérée
des boîtes (WBF, bibliothèque open source ensemble-boxes). L'image est analysée telle quelle, retournée et tournée :
vue du dessus, une vache reste une vache dans toutes les orientations, une ombre ou une pierre rarement. Les boîtes
concordantes sont fusionnées ; leur confiance baisse quand peu de passes sont d'accord. Plusieurs modèles peuvent
être combinés de la même façon : CFM_WEIGHTS=cattle.pt,autre.pt.

Seuil, TTA et tuiles par profil (« photo » ou « video ») : backend/models/cattle.json (ml/calibrate.py) ;
les variables CFM_* les remplacent pour tous les profils."""
import os
from pathlib import Path

import numpy as np

from . import counting

# Poids du détecteur : modèle « cow » affiné (ml/train.py) s'il existe, sinon YOLO COCO (classe 19 = cow).
FINETUNED = Path(__file__).resolve().parent.parent / "models" / "cattle.pt"
WEIGHTS_LIST = [w.strip() for w in (os.getenv("CFM_WEIGHTS") or (str(FINETUNED) if FINETUNED.exists() else "yolov8n.pt")).split(",") if w.strip()]
WEIGHTS = WEIGHTS_LIST[0]
# La calibration ne vaut que pour les poids sur lesquels elle a été mesurée.
if counting.CAL.get("weights") != ",".join(Path(w).name for w in WEIGHTS_LIST):
    counting.CAL = {}
CAL = counting.CAL
_default_classes = "0" if Path(WEIGHTS).resolve() == FINETUNED.resolve() else "19"
CLASSES = [int(c) for c in os.getenv("CFM_CLASSES", _default_classes).split(",")]
IMGSZ = int(os.getenv("CFM_IMGSZ") or CAL.get("imgsz") or 640)


def setting(name, kind="photo", default=None):
    """Réglage d'un profil : variable CFM_<NOM> > calibration du profil > défaut."""
    env = os.getenv(f"CFM_{name.upper()}")
    if env is not None:
        return env == "1" if isinstance(default, bool) else type(default)(env)
    return counting.profile(kind).get(name, default)


CONF = setting("conf", default=0.25)
SLICE = setting("slice", default=0)  # taille des tuiles SAHI ; 0 = image entière (voir ml/README.md)
TTA = setting("tta", default=False)
WBF_IOU = 0.55
_models, _sahi = {}, {}


def _device():
    try:
        import torch
        return "cuda:0" if torch.cuda.is_available() else "cpu"
    except ImportError:
        return "cpu"


def model(weights=None):
    weights = weights or WEIGHTS
    if weights not in _models:
        from ultralytics import YOLO
        _models[weights] = YOLO(weights)
    return _models[weights]


def _read(img):
    import cv2
    return cv2.imread(str(img)) if isinstance(img, (str, Path)) else img


def _predict(weights, arr, conf, imgsz, tile):
    """Une passe d'un modèle : [[x1, y1, x2, y2, score]]."""
    h, w = arr.shape[:2]
    if tile and max(h, w) > tile:
        from sahi import AutoDetectionModel
        from sahi.predict import get_sliced_prediction
        key = (weights, conf, imgsz)
        if key not in _sahi:
            _sahi[key] = AutoDetectionModel.from_pretrained(model_type="ultralytics", model_path=weights,
                                                            confidence_threshold=conf, device=_device(), image_size=imgsz)
        res = get_sliced_prediction(arr[:, :, ::-1].copy(), _sahi[key], slice_height=tile, slice_width=tile,
                                    overlap_height_ratio=0.2, overlap_width_ratio=0.2, verbose=0,
                                    postprocess_type="NMS", postprocess_match_threshold=0.5)
        return [[*o.bbox.to_xyxy(), float(o.score.value)] for o in res.object_prediction_list if o.category.id in CLASSES]
    r = model(weights).predict(arr, classes=CLASSES, conf=conf, imgsz=imgsz, verbose=False)[0]
    return [[*b.xyxy[0].tolist(), float(b.conf[0])] for b in r.boxes]


# Augmentations : (image transformée, fonction qui ramène une boîte dans le repère de l'image d'origine)
def _augment(arr):
    import cv2
    h, w = arr.shape[:2]
    yield arr, lambda b: b
    yield arr[:, ::-1], lambda b: [w - b[2], b[1], w - b[0], b[3]]
    yield arr[::-1], lambda b: [b[0], h - b[3], b[2], h - b[1]]
    # rotation horaire : (x, y) → (h − y, x)
    yield cv2.rotate(arr, cv2.ROTATE_90_CLOCKWISE), lambda b: [b[1], h - b[2], b[3], h - b[0]]


def _iou(a, b):
    x1, y1 = np.maximum(a[:, None, 0], b[None, :, 0]), np.maximum(a[:, None, 1], b[None, :, 1])
    x2, y2 = np.minimum(a[:, None, 2], b[None, :, 2]), np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area = lambda r: (r[:, 2] - r[:, 0]) * (r[:, 3] - r[:, 1])
    return inter / (area(a)[:, None] + area(b)[None, :] - inter + 1e-9)


def fuse(passes, size, conf):
    """Fusion pondérée (WBF) de plusieurs passes [[x1, y1, x2, y2, score]] → [{bbox, conf, votes}].
    votes = nombre de passes qui ont vu l'animal."""
    from ensemble_boxes import weighted_boxes_fusion
    w, h = size
    norm = np.array([w, h, w, h], float)
    boxes = [np.clip(np.array([p[:4] for p in ps], float).reshape(-1, 4) / norm, 0, 1) for ps in passes]
    scores = [np.array([p[4] for p in ps], float) for ps in passes]
    fb, fs, _ = weighted_boxes_fusion([b.tolist() for b in boxes], [s.tolist() for s in scores],
                                      [[0] * len(s) for s in scores], iou_thr=WBF_IOU, conf_type="avg")
    out = []
    for b, s in zip(fb, fs):
        if s < conf:
            continue
        votes = sum(int(len(pb) and _iou(np.array([b]), pb).max() >= WBF_IOU) for pb in boxes)
        out.append({"bbox": [round(float(v), 1) for v in np.array(b) * norm], "conf": float(s), "votes": votes})
    return out


def detect(img, conf=None, imgsz=None, slice_size=None, tta=None, kind="photo"):
    """Détections [{bbox, conf, votes}] sur une image (chemin ou BGR). kind : profil calibré (« photo » ou « video »).
    SAHI (tuiles chevauchantes) pour les vols hauts où les animaux font quelques pixels une fois l'image réduite :
    à ne pas activer quand les vaches sont déjà grandes, le modèle y détecterait des morceaux de vache."""
    conf = conf or setting("conf", kind, 0.25)
    imgsz = imgsz or IMGSZ
    tta = setting("tta", kind, False) if tta is None else tta
    arr = _read(img)
    h, w = arr.shape[:2]
    tile = setting("slice", kind, 0) if slice_size is None else slice_size
    if not tta and len(WEIGHTS_LIST) == 1:
        return [{"bbox": [round(v, 1) for v in p[:4]], "conf": p[4], "votes": 1}
                for p in _predict(WEIGHTS, arr, conf, imgsz, tile)]
    # chaque passe garde les candidats faibles : c'est la concordance entre passes qui décide
    passes = [[[*back(p[:4]), p[4]] for p in _predict(wt, np.ascontiguousarray(a), conf / 2, imgsz, tile)]
              for wt in WEIGHTS_LIST for a, back in (_augment(arr) if tta else [(arr, lambda b: b)])]
    return fuse(passes, (w, h), conf)


def detect_image(path, out_path=None):
    import cv2
    arr = _read(path)
    dets = detect(arr)
    if out_path:
        vis = arr.copy()
        t = max(2, vis.shape[1] // 800)
        for d in dets:
            x1, y1, x2, y2 = map(int, d["bbox"])
            sure = counting.certainty(d["conf"]) >= counting.REVIEW_BELOW
            cv2.rectangle(vis, (x1, y1), (x2, y2), (0, 0, 255) if sure else (0, 200, 255), t)  # orange : à vérifier
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(out_path), vis)
    for d in dets:
        d["track"] = None
    return dets, (arr.shape[1], arr.shape[0])
