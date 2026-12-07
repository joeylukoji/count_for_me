"""Numérisation des photos de drone sur la carte.

Chaque photo verticale est redressée au sol par une homographie : avec un sol plat et une caméra sténopé, les
4 coins de l'image (projetés via la position GPS, la hauteur et les angles de nacelle) suffisent. Les photos
sont assemblées sur une grille « nord en haut » ; dans les recouvrements, on garde le pixel le plus proche du
centre de sa photo (le plus vertical, donc le moins déformé).
Le GPS d'un drone grand public dérive de quelques mètres et le cap de nacelle peut être faux (drone qui revient
en marche arrière) : les photos voisines sont donc recalées entre elles par appariement de points SIFT et
moindres carrés (une similitude par photo), le GPS restant l'ancrage absolu à quelques mètres près."""
import math
from dataclasses import dataclass

import cv2
import numpy as np

from vision.geo import ground_offset

M_PER_DEG = 111320
HFOV = 82.1  # champ horizontal par défaut (DJI Mavic / Mini / Phantom)


@dataclass
class Shot:
    path: str
    lat: float
    lon: float
    altitude: float  # hauteur au-dessus du sol (m)
    yaw: float | None = None
    pitch: float | None = None


@dataclass
class Mosaic:
    image: np.ndarray  # BGRA, nord en haut, transparent hors des photos
    bounds: tuple[float, float, float, float]  # (sud, ouest, nord, est)
    gsd: float  # taille d'un pixel au sol (m)
    footprints: list  # par photo d'entrée : 4 coins [lat, lon] recalés, ou None si non cartographiable


def footprint(shot: Shot, size, hfov=HFOV):
    """Coins (nord, est) en mètres depuis l'aplomb du drone : haut-gauche, haut-droit, bas-droit, bas-gauche.
    None si une partie de la photo voit l'horizon (photo trop oblique pour être cartographiée)."""
    w, h = size
    pts = [ground_offset(u, v, size, shot.altitude, shot.yaw, shot.pitch, hfov) for u, v in ((0, 0), (w, 0), (w, h), (0, h))]
    return None if None in pts else pts


def _centrality(w, h):
    """Poids ∈ ]0, 1] : 1 au centre de la photo, décroissant vers les coins."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2)) / math.sqrt(2)
    return 1.0 - 0.99 * r


def _warp(img, corners, origin, gsd, shape):
    """Projette une photo sur la grille (origine = coin nord-ouest en mètres, gsd en m/pixel)."""
    n_max, e_min = origin
    h, w = img.shape[:2]
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32([[(e - e_min) / gsd, (n_max - n) / gsd] for n, e in corners])
    hom = cv2.getPerspectiveTransform(src, dst)
    return hom, cv2.warpPerspective(img, hom, shape[::-1], flags=cv2.INTER_LINEAR)


def _similarity(m, pts):
    """Applique une similitude m = (a, b, tx, ty) : [a −b; b a]·p + t."""
    a, b, tx, ty = m
    return np.stack([a * pts[:, 0] - b * pts[:, 1] + tx, b * pts[:, 0] + a * pts[:, 1] + ty], axis=1)


def _align(placed, origin, shape, gsd, gps_sigma_m=3.0, per_pair=60):
    """Corrections (similitude par photo, en mètres est/nord) qui font coïncider les points communs des photos
    voisines. Les points SIFT (invariants en rotation) corrigent aussi un cap de nacelle erroné ou absent ;
    la position GPS de chaque photo ancre l'ensemble (écart-type supposé `gps_sigma_m`)."""
    sift, bf = cv2.SIFT_create(4000), cv2.BFMatcher()
    n_max, e_min = origin
    to_m = lambda px: np.stack([e_min + px[:, 0] * gsd, n_max - px[:, 1] * gsd], axis=1)  # (est, nord)
    feats = []
    for img, corners, _ in placed:
        _, g = _warp(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), corners, origin, gsd, shape)
        kp, des = sift.detectAndCompute(g, (g > 0).astype(np.uint8) * 255)
        feats.append((to_m(np.float32([k.pt for k in kp]).reshape(-1, 2)), des))
    n = len(placed)
    rows, rhs = [], []

    def add(i, p, j, q, w):  # C_i(p) − C_j(q) = 0 (j = None : C_i(p) = q)
        for k in range(len(p)):
            for axis in (0, 1):
                r = np.zeros(4 * n)
                x, y = p[k]
                r[4 * i:4 * i + 4] = (x, -y, 1, 0) if axis == 0 else (y, x, 0, 1)
                if j is not None:
                    x, y = q[k]
                    r[4 * j:4 * j + 4] = (-x, y, -1, 0) if axis == 0 else (-y, -x, 0, -1)
                rows.append(r * w), rhs.append(0.0 if j is not None else q[k][axis] * w)

    rng = np.random.default_rng(0)
    for i in range(n):
        for j in range(i + 1, n):
            (pi, di), (pj, dj) = feats[i], feats[j]
            if di is None or dj is None or len(di) < 30 or len(dj) < 30:
                continue
            good = [a for a, b in bf.knnMatch(di, dj, k=2) if a.distance < 0.7 * b.distance]
            if len(good) < 30:
                continue
            a, b = pi[[m.queryIdx for m in good]], pj[[m.trainIdx for m in good]]
            _, inl = cv2.estimateAffinePartial2D(b, a, method=cv2.RANSAC, ransacReprojThreshold=0.6)
            if inl is None or inl.sum() < 30:
                continue
            keep = np.flatnonzero(inl.ravel())
            keep = rng.choice(keep, min(per_pair, len(keep)), replace=False)
            add(i, a[keep], j, b[keep], 1.0)
    for i, (_, corners, _) in enumerate(placed):
        c = np.array([[np.mean([e for _, e in corners]), np.mean([nn for nn, _ in corners])]])
        add(i, c, None, c, math.sqrt(per_pair) / gps_sigma_m)  # ancrage GPS
        for k, target in ((0, 1.0), (1, 0.0)):  # régularisation minime : une photo isolée n'est pas corrigée
            r = np.zeros(4 * n)
            r[4 * i + k] = 1e-3
            rows.append(r), rhs.append(target * 1e-3)
    sol = np.linalg.lstsq(np.array(rows), np.array(rhs), rcond=None)[0]
    return sol.reshape(n, 4)


def build(shots, max_side=4096, work_width=1600, hfov=HFOV, refine=True):
    """Assemble les photos cartographiables en une orthomosaïque. None si aucune ne l'est."""
    if not shots:
        return None
    lat0 = sum(s.lat for s in shots) / len(shots)
    lon0 = sum(s.lon for s in shots) / len(shots)
    k = M_PER_DEG * math.cos(math.radians(lat0))
    placed, index = [], []
    for idx, s in enumerate(shots):
        img = cv2.imread(s.path)
        if img is None or not s.altitude or s.altitude <= 0:
            continue
        h, w = img.shape[:2]
        fp = footprint(s, (w, h), hfov)
        if not fp:
            continue
        if w > work_width:
            img = cv2.resize(img, (work_width, round(h * work_width / w)), interpolation=cv2.INTER_AREA)
        dn, de = (s.lat - lat0) * M_PER_DEG, (s.lon - lon0) * k
        native_gsd = 2 * s.altitude * math.tan(math.radians(hfov / 2)) / img.shape[1]
        placed.append((img, [(n + dn, e + de) for n, e in fp], native_gsd))
        index.append(idx)
    if not placed:
        return None

    def extent(items):
        ns = [n for _, c, _ in items for n, _ in c]
        es = [e for _, c, _ in items for _, e in c]
        return max(ns), min(ns), min(es), max(es)

    if refine and len(placed) > 1:
        n_max, n_min, e_min, e_max = extent(placed)
        coarse = max(n_max - n_min, e_max - e_min) / 2000
        shape = (math.ceil((n_max - n_min) / coarse), math.ceil((e_max - e_min) / coarse))
        fix = _align(placed, (n_max, e_min), shape, coarse)
        placed = [(img, [(nn, ee) for ee, nn in _similarity(m, np.array([[e, n] for n, e in c]))], g)
                  for (img, c, g), m in zip(placed, fix)]

    n_max, n_min, e_min, e_max = extent(placed)
    gsd = max(min(g for *_, g in placed), max(n_max - n_min, e_max - e_min) / max_side)
    shape = (math.ceil((n_max - n_min) / gsd), math.ceil((e_max - e_min) / gsd))
    canvas = np.zeros((*shape, 4), np.uint8)
    best = np.zeros(shape, np.float32)
    for img, corners, _ in placed:
        hom, warped = _warp(img, corners, (n_max, e_min), gsd, shape)
        h, w = img.shape[:2]
        weight = cv2.warpPerspective(_centrality(w, h), hom, shape[::-1], flags=cv2.INTER_NEAREST)
        take = weight > best
        canvas[take, :3] = warped[take]
        canvas[take, 3] = 255
        best[take] = weight[take]
    to_latlon = lambda n, e: [lat0 + n / M_PER_DEG, lon0 + e / k]
    footprints = [None] * len(shots)
    for idx, (_, corners, _) in zip(index, placed):
        footprints[idx] = [to_latlon(n, e) for n, e in corners]
    return Mosaic(canvas, (*to_latlon(n_min, e_min), *to_latlon(n_max, e_max)), gsd, footprints)


def encode(mosaic: Mosaic, quality=85) -> bytes:
    """WebP avec transparence (bien plus léger qu'un PNG pour une photo)."""
    return cv2.imencode(".webp", mosaic.image, [cv2.IMWRITE_WEBP_QUALITY, quality])[1].tobytes()
