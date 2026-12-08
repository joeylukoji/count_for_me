"""Géométrie et métadonnées de vol : projection image→sol, distances, EXIF/XMP DJI."""
import math
import re
from pathlib import Path


def ground_offset(u, v, size, alt, yaw=None, pitch=None, hfov_deg=82.1):
    """Point au sol vu par le pixel (u, v) : intersection exacte du rayon de la caméra (sténopé) avec un sol plat
    situé `alt` mètres sous le drone. Renvoie (nord, est) en mètres depuis l'aplomb du drone, ou None si le rayon
    ne coupe pas le sol nettement (au-dessus de l'horizon ou rasant à moins de 5°)."""
    w, h = size
    f = (w / 2) / math.tan(math.radians(hfov_deg / 2))  # focale en pixels
    x, y = (u - w / 2) / f, (v - h / 2) / f  # rayon caméra (x à droite, y vers le bas, z = axe optique)
    p = math.radians(-90.0 if pitch is None else pitch)
    # axe optique = cos p · avant + sin p · haut ; « bas de l'image » = sin p · avant − cos p · haut
    up = math.sin(p) - y * math.cos(p)
    if -up / math.sqrt(1 + x * x + y * y) <= math.sin(math.radians(5)):
        return None
    t = alt / -up
    forward, right = t * (math.cos(p) + y * math.sin(p)), t * x
    th = math.radians(yaw or 0.0)
    return forward * math.cos(th) - right * math.sin(th), forward * math.sin(th) + right * math.cos(th)


def offset_latlon(lat, lon, north, east):
    return lat + north / 111320, lon + east / (111320 * math.cos(math.radians(lat)))


def project(lat, lon, alt, bbox, size, yaw=None, pitch=None, hfov_deg=82.1):
    """Projection image→sol du centre d'une boîte (modèle sténopé, sol plat). Renvoie (lat, lon, confiance)."""
    if lat is None or lon is None:
        return None, None, "inconnue"
    if not alt or alt <= 0:
        return lat, lon, "approximative"
    g = ground_offset((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2, size, alt, yaw, pitch, hfov_deg)
    if g is None:
        return lat, lon, "approximative"
    conf = "estimee" if yaw is not None or abs((-90 if pitch is None else pitch) + 90) < 1 else "approximative"
    return (*offset_latlon(lat, lon, *g), conf)


def footprint_point(footprint, size, u, v):
    """Point au sol (lat, lon) du pixel (u, v) d'après l'emprise de la photo (4 coins [lat, lon] : haut-gauche,
    haut-droit, bas-droit, bas-gauche), recalée sur les photos voisines par la cartographie. Sol plat + sténopé :
    l'image et le sol sont liés par une homographie, exacte à l'échelle d'une parcelle."""
    import cv2
    import numpy as np
    w, h = size
    lat0, lon0 = footprint[0]  # calcul en mètres locaux : en float32, des degrés perdraient ≈ 0,2 m
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    hom = cv2.getPerspectiveTransform(src, np.float32([to_metres(lat, lon, lat0, lon0) for lat, lon in footprint]))
    east, north = cv2.perspectiveTransform(np.float32([[[u, v]]]), hom)[0, 0]
    return offset_latlon(lat0, lon0, float(north), float(east))


def to_metres(lat, lon, lat0, lon0):
    """(est, nord) en mètres depuis (lat0, lon0)."""
    return (lon - lon0) * 111320 * math.cos(math.radians(lat0)), (lat - lat0) * 111320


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
