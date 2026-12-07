"""Géométrie et métadonnées de vol : projection image→sol, distances, EXIF/XMP DJI."""
import math
import re
from pathlib import Path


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
