import math

from django.test import SimpleTestCase

from common.testing import jpeg
from vision import geo


class ProjectionTests(SimpleTestCase):
    size = (4000, 3000)

    def test_center_pixel_nadir_is_drone_position(self):
        lat, lon, c = geo.project(-11.66, 27.48, 50, [1990, 1490, 2010, 1510], self.size, yaw=0, pitch=-90)
        self.assertAlmostEqual(lat, -11.66, places=6)
        self.assertAlmostEqual(lon, 27.48, places=6)
        self.assertEqual(c, "estimee")

    def test_offset_scales_with_altitude_and_yaw(self):
        # Pixel en haut de l'image, cap nord : l'animal est au nord du drone
        lat1, lon1, _ = geo.project(0, 0, 50, [1990, 0, 2010, 20], self.size, yaw=0, pitch=-90)
        lat2, _, _ = geo.project(0, 0, 100, [1990, 0, 2010, 20], self.size, yaw=0, pitch=-90)
        self.assertGreater(lat1, 0)
        self.assertAlmostEqual(lat2 / lat1, 2, places=1)
        # Même pixel, cap est : l'animal est à l'est
        lat3, lon3, _ = geo.project(0, 0, 50, [1990, 0, 2010, 20], self.size, yaw=90, pitch=-90)
        self.assertGreater(lon3, 0)
        self.assertAlmostEqual(lat3, 0, places=6)

    def test_ground_footprint_matches_fov(self):
        # Bord droit de l'image à 100 m avec HFOV 82.1° : ~87 m à l'est
        _, lon, _ = geo.project(0, 0, 100, [3999, 1499, 4000, 1501], self.size, yaw=0, pitch=-90)
        self.assertAlmostEqual(lon * 111320, 100 * math.tan(math.radians(41.05)), delta=1)

    def test_oblique_camera(self):
        lat, _, _ = geo.project(0, 0, 50, [1990, 1490, 2010, 1510], self.size, yaw=0, pitch=-45)
        self.assertAlmostEqual(lat * 111320, 50, delta=0.5)  # 45° → distance au sol = hauteur

    def test_missing_data_degrades(self):
        self.assertEqual(geo.project(None, None, 50, [0, 0, 1, 1], self.size)[2], "inconnue")
        self.assertEqual(geo.project(1, 2, None, [0, 0, 1, 1], self.size), (1, 2, "approximative"))
        self.assertEqual(geo.project(1, 2, 50, [0, 0, 1, 1], self.size, pitch=0)[2], "approximative")

    def test_distance(self):
        self.assertAlmostEqual(geo.distance_m(0, 0, 0.0001, 0), 11.13, places=1)


class MetadataTests(SimpleTestCase):
    def test_reads_exif_gps_and_dji_xmp(self, tmp=None):
        f = jpeg(gps=(-11.66, 27.48), xmp='drone-dji:RelativeAltitude="+45.20" drone-dji:GimbalYawDegree="-30.5" drone-dji:GimbalPitchDegree="-89.9"')
        import tempfile, os
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as t:
            t.write(f.read())
        m = geo.read_metadata(t.name)
        os.unlink(t.name)
        self.assertAlmostEqual(m["lat"], -11.66, places=3)
        self.assertAlmostEqual(m["lon"], 27.48, places=3)
        self.assertEqual((m["altitude"], m["yaw"], m["pitch"]), (45.2, -30.5, -89.9))

    def test_no_metadata(self):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".jpg") as t:
            t.write(jpeg().read()); t.flush()
            self.assertIsNone(geo.read_metadata(t.name)["lat"])
