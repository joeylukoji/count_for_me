import math
import tempfile
from pathlib import Path

import cv2
import numpy as np
from django.test import SimpleTestCase

from cartography import orthomosaic as om

LAT, LON = -11.592, 27.385
GSD = 0.05  # m/pixel du terrain synthétique
K = om.M_PER_DEG * math.cos(math.radians(LAT))


def terrain(seed=0, size=2400):
    """Sol texturé (herbe, taches, cercles) : assez de détails pour l'appariement de points."""
    rng = np.random.default_rng(seed)
    noise = lambda sigma: cv2.GaussianBlur(rng.random((size, size, 3), np.float32), (0, 0), sigma)
    img = noise(1.5) - noise(1.5).mean() + 6 * (noise(8) - noise(8).mean())
    img = cv2.normalize(img, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    for _ in range(1500):
        c = tuple(int(v) for v in rng.integers(0, size, 2))
        cv2.circle(img, c, int(rng.integers(3, 25)), tuple(int(v) for v in rng.integers(0, 255, 3)), -1)
    return img


class FootprintTests(SimpleTestCase):
    def test_nadir_footprint_matches_field_of_view(self):
        fp = om.footprint(om.Shot("", LAT, LON, 100, yaw=0, pitch=-90), (4000, 3000))
        half_w = 100 * math.tan(math.radians(om.HFOV / 2))
        (n0, e0), (n1, e1), (n2, e2), _ = fp
        self.assertAlmostEqual(e0, -half_w, places=1)  # coin haut-gauche : nord-ouest
        self.assertAlmostEqual(e1, half_w, places=1)
        self.assertAlmostEqual(n0, half_w * 0.75, places=1)
        self.assertAlmostEqual(n2, -half_w * 0.75, places=1)

    def test_heading_rotates_footprint(self):
        fp = om.footprint(om.Shot("", LAT, LON, 100, yaw=90, pitch=-90), (4000, 3000))
        north, east = fp[0]  # haut de l'image vers l'est : le coin haut-gauche est au nord-est
        self.assertGreater(north, 0)
        self.assertGreater(east, 0)

    def test_oblique_photo_seeing_horizon_is_not_mapped(self):
        self.assertIsNone(om.footprint(om.Shot("", LAT, LON, 50, yaw=0, pitch=-20), (4000, 3000)))


class MosaicTests(SimpleTestCase):
    """Deux photos verticales à 50 % de recouvrement découpées dans un terrain connu."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.ground = terrain()
        self.alt = 800 * GSD / 2 / math.tan(math.radians(om.HFOV / 2))  # 800 px de large = 40 m

    def shot(self, name, cx, cy, north_err=0.0, east_err=0.0, yaw=0.0):
        """Photo nord en haut centrée sur le pixel (cx, cy) du terrain, avec une erreur GPS et un cap déclaré."""
        path = self.tmp / f"{name}.jpg"
        cv2.imwrite(str(path), self.ground[cy - 300:cy + 300, cx - 400:cx + 400])
        north, east = (1200 - cy) * GSD + north_err, (cx - 1200) * GSD + east_err
        return om.Shot(str(path), LAT + north / om.M_PER_DEG, LON + east / K, self.alt, yaw=yaw, pitch=-90)

    def seam_ratio(self, m):
        """Décalage entre les centres des deux photos rapporté à la largeur d'une photo : 0,5 si elles se
        raccordent sans couture (20 m de décalage pour 40 m de large), quelle que soit l'échelle du bloc."""
        a, b = [np.array(fp) * [om.M_PER_DEG, K] for fp in m.footprints]
        return np.linalg.norm(b.mean(0) - a.mean(0)) / np.linalg.norm(a[1] - a[0])

    def test_mosaic_is_georeferenced_and_transparent_outside(self):
        m = om.build([self.shot("a", 800, 1200), self.shot("b", 1200, 1200)], refine=False)
        s, w, n, e = m.bounds
        self.assertAlmostEqual((e - w) * K, 60, delta=0.5)  # 40 m + 20 m de décalage
        self.assertAlmostEqual((n - s) * om.M_PER_DEG, 30, delta=0.5)
        self.assertAlmostEqual(m.gsd, GSD, delta=0.005)
        self.assertEqual(m.image.shape[2], 4)
        self.assertGreater((m.image[..., 3] == 255).mean(), 0.99)  # deux rectangles alignés : pas de trou
        self.assertTrue(om.encode(m).startswith(b"RIFF"))  # WebP

    def test_alignment_removes_seam_from_gps_error(self):
        shots = [self.shot("a", 800, 1200), self.shot("b", 1200, 1200, north_err=3, east_err=4)]
        self.assertGreater(self.seam_ratio(om.build(shots, refine=False)), 0.6)  # 5 m de couture
        self.assertAlmostEqual(self.seam_ratio(om.build(shots)), 0.5, delta=0.01)

    def test_alignment_keeps_correct_data_in_place(self):
        shots = [self.shot("a", 800, 1200), self.shot("b", 1200, 1200)]
        raw, aligned = om.build(shots, refine=False), om.build(shots)
        for fr, fa in zip(raw.footprints, aligned.footprints):
            err = (np.array(fa) - np.array(fr)) * [om.M_PER_DEG, K]
            self.assertLess(np.abs(err).max(), 0.2)  # mètres

    def test_alignment_corrects_wrong_heading(self):
        # Le drone revient en marche arrière : cap déclaré 180° alors que la photo est orientée nord.
        shots = [self.shot("a", 800, 1200), self.shot("b", 1200, 1200, yaw=180)]
        fp = om.build(shots).footprints[1]
        (n0, e0), (n1, e1) = fp[0], fp[1]  # coins haut-gauche et haut-droit
        self.assertLess(e0, e1)  # le haut de l'image est revenu au nord
        self.assertAlmostEqual(n0, n1, delta=1e-5)

    def test_photo_without_altitude_is_skipped(self):
        m = om.build([self.shot("a", 800, 1200), om.Shot(str(self.tmp / "a.jpg"), LAT, LON, None)], refine=False)
        self.assertIsNotNone(m.footprints[0])
        self.assertIsNone(m.footprints[1])
        self.assertIsNone(om.build([om.Shot("/absent.jpg", LAT, LON, 50)]))
