"""Détection des bovins : YOLO (modèle affiné backend/models/cattle.pt) + tuiles SAHI pour les grandes images."""
import os
from pathlib import Path

# Poids du détecteur : modèle « cow » affiné (ml/train.py) s'il existe, sinon YOLO COCO (classe 19 = cow).
FINETUNED = Path(__file__).resolve().parent.parent / "models" / "cattle.pt"
WEIGHTS = os.getenv("CFM_WEIGHTS") or (str(FINETUNED) if FINETUNED.exists() else "yolov8n.pt")
_default_classes = "0" if Path(WEIGHTS).resolve() == FINETUNED.resolve() else "19"
CLASSES = [int(c) for c in os.getenv("CFM_CLASSES", _default_classes).split(",")]
IMGSZ = int(os.getenv("CFM_IMGSZ", "640"))
CONF = float(os.getenv("CFM_CONF", "0.25"))
SLICE = int(os.getenv("CFM_SLICE", "0"))  # taille des tuiles SAHI ; 0 = auto (tuiles si image > 2×imgsz)
_model, _sahi = None, None


def model():
    global _model
    if _model is None:
        from ultralytics import YOLO
        _model = YOLO(WEIGHTS)
    return _model


def _read(img):
    import cv2
    return cv2.imread(str(img)) if isinstance(img, (str, Path)) else img


def detect(img, conf=None, imgsz=None, slice_size=None):
    """Détections [{bbox, conf}] sur une image (chemin ou BGR). SAHI (tuiles chevauchantes) pour les grandes
    images de drone où les animaux font quelques pixels une fois l'image réduite."""
    global _sahi
    conf, imgsz = conf or CONF, imgsz or IMGSZ
    arr = _read(img)
    h, w = arr.shape[:2]
    tile = SLICE if slice_size is None else slice_size
    if tile == 0 and slice_size is None and max(h, w) > 2 * imgsz:
        tile = imgsz
    if tile and max(h, w) > tile:
        from sahi import AutoDetectionModel
        from sahi.predict import get_sliced_prediction
        if _sahi is None or _sahi.confidence_threshold != conf:
            _sahi = AutoDetectionModel.from_pretrained(model_type="ultralytics", model_path=WEIGHTS,
                                                       confidence_threshold=conf, device="cpu", image_size=imgsz)
        res = get_sliced_prediction(arr[:, :, ::-1].copy(), _sahi, slice_height=tile, slice_width=tile,
                                    overlap_height_ratio=0.2, overlap_width_ratio=0.2, verbose=0,
                                    postprocess_type="NMS", postprocess_match_threshold=0.5)
        return [{"bbox": [round(v, 1) for v in o.bbox.to_xyxy()], "conf": float(o.score.value)}
                for o in res.object_prediction_list if o.category.id in CLASSES]
    r = model().predict(arr, classes=CLASSES, conf=conf, imgsz=imgsz, verbose=False)[0]
    return [{"bbox": [round(x, 1) for x in b.xyxy[0].tolist()], "conf": float(b.conf[0])} for b in r.boxes]


def detect_image(path, out_path=None):
    import cv2
    arr = _read(path)
    dets = detect(arr)
    if out_path:
        vis = arr.copy()
        for d in dets:
            x1, y1, x2, y2 = map(int, d["bbox"])
            cv2.rectangle(vis, (x1, y1), (x2, y2), (0, 0, 255), max(2, vis.shape[1] // 800))
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(out_path), vis)
    for d in dets:
        d["track"] = None
    return dets, (arr.shape[1], arr.shape[0])
