"""Vision : détection YOLO, tracking vidéo, projection au sol, métadonnées DJI, ré-identification simple."""
import math
import os
import re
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


def detect_video(path, stride=int(os.getenv("CFM_VIDEO_STRIDE", "1")), out_path=None):
    """ByteTrack : un track_id = un animal → pas de double comptage dans la vidéo. Garde la meilleure image."""
    best, size, frames = {}, (0, 0), {}
    from ultralytics import YOLO
    tracker_model = YOLO(WEIGHTS)  # instance dédiée : état de tracking propre à chaque vidéo
    for r in tracker_model.track(str(path), classes=CLASSES, persist=False, stream=True, verbose=False, vid_stride=stride):
        size = r.orig_shape[::-1]
        if r.boxes.id is None:
            continue
        for b, tid in zip(r.boxes, r.boxes.id.int().tolist()):
            c = float(b.conf[0])
            if tid not in best or c > best[tid]["conf"]:
                best[tid] = {"bbox": b.xyxy[0].tolist(), "conf": c, "track": tid}
                frames[tid] = r.orig_img
        if out_path and len(best) and not Path(out_path).exists():
            import cv2
            Path(out_path).parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(out_path), r.plot())
    for tid, d in best.items():
        d["frame"] = frames[tid]
    return list(best.values()), size


def project(lat, lon, alt, bbox, size, yaw=None, pitch=None, hfov_deg=82.1):
    """Projection image→sol (modèle sténopé, sol plat). Renvoie (lat, lon, confiance)."""
    if lat is None or lon is None:
        return None, None, "inconnue"
    if not alt or alt <= 0:
        return lat, lon, "approximative"
    w, h = size
    f = (w / 2) / math.tan(math.radians(hfov_deg / 2))  # focale en pixels
    cx, cy = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
    pitch = -90.0 if pitch is None else pitch
    # angle sous l'horizon du rayon passant par le pixel
    depression = -pitch + math.degrees(math.atan2(cy - h / 2, f))
    if depression <= 5:  # rayon quasi horizontal : pas de projection fiable
        return lat, lon, "approximative"
    ground = alt / math.tan(math.radians(depression))  # distance horizontale vers l'avant
    side = (cx - w / 2) / f * math.hypot(alt, ground)  # décalage latéral
    th = math.radians(yaw or 0.0)
    north = ground * math.cos(th) - side * math.sin(th)
    east = ground * math.sin(th) + side * math.cos(th)
    conf = "estimee" if yaw is not None or abs(pitch + 90) < 1 else "approximative"
    return lat + north / 111320, lon + east / (111320 * math.cos(math.radians(lat))), conf


def distance_m(a_lat, a_lon, b_lat, b_lon):
    dy = (a_lat - b_lat) * 111320
    dx = (a_lon - b_lon) * 111320 * math.cos(math.radians(a_lat))
    return math.hypot(dx, dy)


def read_metadata(path):
    """GPS EXIF + XMP DJI (RelativeAltitude, GimbalYaw/Pitch). Renvoie dict (valeurs None si absentes)."""
    out = {"lat": None, "lon": None, "altitude": None, "yaw": None, "pitch": None, "taken_at": None}
    try:
        from PIL import Image
        img = Image.open(path)
        ex = img.getexif()
        gps = ex.get_ifd(0x8825)
        if gps and 2 in gps and 4 in gps:
            dms = lambda v: float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600
            out["lat"] = dms(gps[2]) * (-1 if gps.get(1) == "S" else 1)
            out["lon"] = dms(gps[4]) * (-1 if gps.get(3) == "W" else 1)
        dt = ex.get_ifd(0x8769).get(36867) or ex.get(306)
        if dt:
            from datetime import datetime
            out["taken_at"] = datetime.strptime(dt, "%Y:%m:%d %H:%M:%S")
    except Exception:
        pass
    try:
        raw = Path(path).read_bytes()[:200_000].decode("latin-1")
        for key, field in [("RelativeAltitude", "altitude"), ("GimbalYawDegree", "yaw"), ("GimbalPitchDegree", "pitch")]:
            m = re.search(rf'drone-dji:{key}="?([+-]?[\d.]+)', raw)
            if m:
                out[field] = float(m.group(1))
    except Exception:
        pass
    return out


# ---- Ré-identification simple (signature couleur/motif du pelage) ----
def signature(img):
    """Histogramme HSV normalisé d'une image BGR (np.ndarray)."""
    import cv2
    hsv = cv2.cvtColor(cv2.resize(img, (128, 128)), cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1, 2], None, [12, 4, 4], [0, 180, 0, 256, 0, 256])
    return cv2.normalize(hist, hist).flatten()


def similarity(a, b):
    import cv2
    return float(cv2.compareHist(a, b, cv2.HISTCMP_CORREL))


def match(sig, references, threshold=0.8):
    """references: [(cow_id, sig)]. Renvoie (cow_id, score) du meilleur au-dessus du seuil, sinon (None, best)."""
    best, best_id = -1.0, None
    for cid, ref in references:
        s = similarity(sig, ref)
        if s > best:
            best, best_id = s, cid
    return (best_id, best) if best >= threshold else (None, best if references else None)
