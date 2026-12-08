import math

import numpy as np
from django.test import SimpleTestCase

from vision import counting, dedup, detection, geo

CAL = {"calibration": [[0, 0], [0.3, 0.4], [0.6, 0.9], [1, 0.99]], "recall": 0.95}


class DedupTests(SimpleTestCase):
    def test_same_animal_on_overlapping_photos_is_one(self):
        # 3 vaches vues sur 2 photos, positions recalées à ~0,5 m près
        pts = [("a", 0, 0), ("a", 5, 0), ("a", 10, 0), ("b", 0.4, 0.3), ("b", 5.2, -0.4), ("b", 9.6, 0.2)]
        self.assertEqual(sorted(map(sorted, dedup.groups(pts, 2.0))), [[0, 3], [1, 4], [2, 5]])

    def test_neighbours_on_the_same_photo_are_never_merged(self):
        # deux vaches qui se touchent (1 m) sur la photo a, une seule vue de b entre les deux :
        # un rayon de 3 m fusionnerait tout ; l'appariement un-à-un garde 2 animaux
        pts = [("a", 0, 0), ("a", 1, 0), ("b", 0.4, 0)]
        g = dedup.groups(pts, 2.0)
        self.assertEqual(len(g), 2)
        self.assertIn([0, 2], [sorted(x) for x in g])

    def test_far_apart_animals_stay_distinct(self):
        self.assertEqual(len(dedup.groups([("a", 0, 0), ("b", 10, 0), ("c", 20, 0)], 2.0)), 3)

    def test_chain_across_three_photos(self):
        pts = [("a", 0, 0), ("b", 0.5, 0), ("c", 1.0, 0)]
        self.assertEqual(len(dedup.groups(pts, 2.0)), 1)


class EstimateTests(SimpleTestCase):
    def test_certainty_follows_calibration_curve(self):
        self.assertAlmostEqual(counting.certainty(0.6, CAL), 0.9)
        self.assertAlmostEqual(counting.certainty(0.45, CAL), 0.65)
        self.assertEqual(counting.track_certainty([0.9, 0.2, 0.9, 0.9, 0.1], CAL), counting.certainty(0.9, CAL))

    def test_sure_animals_give_a_tight_interval(self):
        e = counting.estimate([1.0] * 50, recall=1.0, cal=CAL)
        self.assertEqual((e.count, e.low, e.high, e.review), (50, 50, 50, 0))

    def test_doubtful_detections_widen_the_interval(self):
        e = counting.estimate([0.99] * 45 + [0.5] * 5, recall=0.95, cal=CAL)
        self.assertEqual((e.count, e.review), (50, 5))
        self.assertLess(e.low, 50)
        self.assertGreaterEqual(e.high, math.ceil((45 * 0.99 + 2.5) / 0.95))
        self.assertTrue(e.low <= e.expected <= e.high)

    def test_missed_animals_raise_the_expected_total(self):
        e = counting.estimate([1.0] * 90, recall=0.9, cal=CAL)
        self.assertAlmostEqual(e.expected, 100)
        self.assertTrue(e.low <= 100 <= e.high)

    def test_empty(self):
        e = counting.estimate([], cal=CAL)
        self.assertEqual((e.count, e.low, e.high), (0, 0, 0))


class FusionTests(SimpleTestCase):
    def test_agreeing_passes_are_fused_and_lone_boxes_penalised(self):
        cow = [100, 100, 160, 140]
        passes = [[[*cow, 0.8], [400, 400, 420, 420, 0.5]],  # la 2e boîte n'est vue qu'une fois
                  [[102, 99, 161, 141, 0.7]], [[99, 101, 159, 139, 0.9]], [[101, 100, 160, 140, 0.8]]]
        out = detection.fuse(passes, (640, 480), conf=0.2)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["votes"], 4)
        self.assertAlmostEqual(out[0]["conf"], 0.8, places=2)
        np.testing.assert_allclose(out[0]["bbox"], cow, atol=1.5)

    def test_augmentations_map_boxes_back(self):
        img = np.zeros((300, 400, 3), np.uint8)
        img[50:90, 220:300] = 255  # boîte (x1, y1, x2, y2) = (220, 50, 300, 90)
        for aug, back in detection._augment(img):
            ys, xs = np.nonzero(aug[:, :, 0])
            np.testing.assert_allclose(back([xs.min(), ys.min(), xs.max() + 1, ys.max() + 1]), [220, 50, 300, 90])


class FootprintPointTests(SimpleTestCase):
    def test_matches_pinhole_projection(self):
        size, alt = (4000, 3000), 50
        fp = [geo.offset_latlon(-11.66, 27.48, *geo.ground_offset(u, v, size, alt, 30, -90))
              for u, v in ((0, 0), (4000, 0), (4000, 3000), (0, 3000))]
        bbox = [3000, 500, 3040, 540]
        lat, lon, _ = geo.project(-11.66, 27.48, alt, bbox, size, 30, -90)
        lat2, lon2 = geo.footprint_point(fp, size, 3020, 520)
        self.assertLess(geo.distance_m(lat, lon, lat2, lon2), 0.05)
