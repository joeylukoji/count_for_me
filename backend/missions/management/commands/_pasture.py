"""Pâturage de savane synthétique pour la démo : un terrain fixe (herbe sèche, pistes, arbres, mare, kraal) sur
lequel chaque vol dessine le troupeau à des positions connues, puis prend des photos verticales comme un drone
(grille 3 × 3 à 100 m de hauteur). Les photos portent la vraie géométrie de prise de vue, donc l'orthophoto
reconstruite et les positions des animaux sont cohérentes sur la carte."""
import math

import cv2
import numpy as np

from cartography.orthomosaic import HFOV, M_PER_DEG

GSD = 0.1  # m/pixel du terrain
SIZE_M = (420, 250)  # est-ouest, nord-sud
PHOTO = (1600, 900)  # pixels d'une photo (16:9)
ALTITUDE = 100.0
COATS = [(40, 72, 120), (28, 32, 40), (210, 220, 225), (60, 95, 150)]  # BGR : brun, noir, blanc, fauve


class Pasture:
    def __init__(self, rng, lat, lon):
        self.rng, self.lat, self.lon = rng, lat, lon  # (lat, lon) = centre du terrain
        w, h = int(SIZE_M[0] / GSD), int(SIZE_M[1] / GSD)
        noise = lambda sigma: cv2.GaussianBlur(rng.random((h, w), np.float32), (0, 0), sigma)
        tone = cv2.normalize(noise(2) + 3 * noise(25) + 4 * noise(120), None, 0, 1, cv2.NORM_MINMAX)
        dry, green = np.array([96, 150, 170], np.float32), np.array([60, 125, 105], np.float32)  # BGR
        self.ground = (dry + (green - dry) * tone[..., None]).astype(np.uint8)
        g = self.ground
        for _ in range(3):  # pistes de terre : légèrement sinueuses, d'un bord à l'autre
            heading = np.cumsum(rng.normal(0, 0.15, 30)) + rng.uniform(0, 2 * math.pi)
            pts = rng.uniform(0, 1, 2) * [w, h] + np.cumsum(250 * np.stack([np.cos(heading), np.sin(heading)], 1), 0)
            cv2.polylines(g, [np.int32(pts)], False, (88, 118, 150), 18)
        cv2.ellipse(g, (int(w * 0.72), int(h * 0.3)), (160, 110), 20, 0, 360, (90, 80, 60), -1)  # mare
        cv2.circle(g, (int(w * 0.2), int(h * 0.7)), 140, (70, 90, 110), 10)  # kraal
        for _ in range(70):  # acacias et leur ombre
            c = rng.uniform(0, 1, 2) * [w, h]
            r = int(rng.uniform(20, 60))
            cv2.circle(g, tuple(np.int32(c + [r * 0.4, r * 0.5])), r, (40, 70, 60), -1)
            cv2.circle(g, tuple(np.int32(c)), r, (40, 95, 55), -1)

    def to_latlon(self, x, y):
        k = M_PER_DEG * math.cos(math.radians(self.lat))
        return self.lat + (SIZE_M[1] / 2 - y * GSD) / M_PER_DEG, self.lon + (x * GSD - SIZE_M[0] / 2) / k

    def herd(self, n):
        """Positions (pixels du terrain) d'un troupeau groupé, différent à chaque vol."""
        c = self.rng.uniform([0.35, 0.35], [0.65, 0.65]) * self.ground.shape[1::-1]
        return [np.clip(c + self.rng.normal(0, [450, 300]), 60, np.array(self.ground.shape[1::-1]) - 60) for _ in range(n)]

    def scene(self, positions, coats):
        img = self.ground.copy()
        for (x, y), coat in zip(positions, coats):
            angle = float(self.rng.uniform(0, 180))
            cv2.ellipse(img, (int(x + 4), int(y + 4)), (12, 6), angle, 0, 360, (50, 80, 90), -1)  # ombre
            cv2.ellipse(img, (int(x), int(y)), (12, 6), angle, 0, 360, coat, -1)
        return img

    def flight(self, scene):
        """Photos verticales (cap nord) en grille 3 × 3 : [(jpeg, lat, lon, (x0, y0) du coin de la photo)]."""
        span_x = 2 * ALTITUDE * math.tan(math.radians(HFOV / 2)) / GSD  # largeur au sol en pixels du terrain
        span_y = span_x * PHOTO[1] / PHOTO[0]
        h, w = scene.shape[:2]
        shots = []
        for cy in np.linspace(span_y / 2, h - span_y / 2, 3):
            for cx in np.linspace(span_x / 2, w - span_x / 2, 3):
                x0, y0 = int(cx - span_x / 2), int(cy - span_y / 2)
                crop = cv2.resize(scene[y0:y0 + int(span_y), x0:x0 + int(span_x)], PHOTO, interpolation=cv2.INTER_AREA)
                lat, lon = self.to_latlon(cx, cy)
                shots.append((cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes(), lat, lon,
                              (x0, y0, span_x / PHOTO[0])))
        return shots
