"""Détection YOLO + tracking (vidéo) + projection au sol. Dégradé proprement si ultralytics absent."""
import math
from pathlib import Path

COW_CLASS = 19  # COCO "cow"
_model = None


def model():
    global _model
    if _model is None:
        from ultralytics import YOLO
        _model = YOLO("yolov8n.pt")
    return _model


def detect_image(path, out_path=None):
    r = model().predict(str(path), classes=[COW_CLASS], verbose=False)[0]
    if out_path:
        import cv2
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(out_path), r.plot())
    h, w = r.orig_shape
    return [{"bbox": b.xyxy[0].tolist(), "conf": float(b.conf[0]), "track": None} for b in r.boxes], (w, h)


def detect_video(path, stride=5):
    """Tracking ByteTrack : un animal = un track_id unique -> pas de double comptage."""
    best, size = {}, (0, 0)
    for i, r in enumerate(model().track(str(path), classes=[COW_CLASS], persist=True, stream=True,
                                        verbose=False, vid_stride=stride)):
        size = r.orig_shape[::-1]
        if r.boxes.id is None:
            continue
        for b, tid in zip(r.boxes, r.boxes.id.int().tolist()):
            c = float(b.conf[0])
            if tid not in best or c > best[tid]["conf"]:
                best[tid] = {"bbox": b.xyxy[0].tolist(), "conf": c, "track": tid}
    return list(best.values()), size


def project(lat, lon, alt, bbox, size, hfov_deg=82.1):
    """Projection nadir simplifiée (caméra verticale, cap nord). Renvoie (lat, lon, confiance)."""
    if lat is None or lon is None:
        return None, None, "inconnue"
    if not alt:
        return lat, lon, "approximative"
    w, h = size
    gsd = 2 * alt * math.tan(math.radians(hfov_deg / 2)) / w  # m/pixel
    cx, cy = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
    dx, dy = (cx - w / 2) * gsd, (h / 2 - cy) * gsd
    return lat + dy / 111320, lon + dx / (111320 * math.cos(math.radians(lat))), "estimee"


def read_exif_gps(path):
    try:
        from PIL import Image
        gps = Image.open(path).getexif().get_ifd(0x8825)
        if not gps:
            return None, None, None
        dms = lambda v: float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600
        lat = dms(gps[2]) * (-1 if gps.get(1) == "S" else 1)
        lon = dms(gps[4]) * (-1 if gps.get(3) == "W" else 1)
        alt = float(gps[6]) if 6 in gps else None  # altitude absolue : remplacer par alt. relative si dispo (XMP DJI)
        return lat, lon, alt
    except Exception:
        return None, None, None
