import numpy as np
from django.test import SimpleTestCase


class ReidTests(SimpleTestCase):
    def setUp(self):
        from vision import reid
        self.reid = reid
        mk = lambda c: np.zeros((100, 100, 3), np.uint8) + np.array(c, np.uint8)
        self.black, self.white, self.brown, self.green = mk((20, 20, 20)), mk((230, 230, 230)), mk((30, 70, 140)), mk((40, 200, 40))

    def test_backend_is_hsv_in_tests(self):
        self.assertEqual(self.reid.backend().name, "hsv")

    def test_embeddings_normalised(self):
        e = self.reid.embed([self.black, self.brown])
        self.assertTrue(np.allclose(np.linalg.norm(e, axis=1), 1, atol=1e-5))
        self.assertEqual(len(self.reid.embed([])), 0)

    def test_one_to_one_assignment(self):
        rng = np.random.default_rng(0)
        noisy = lambda i: np.clip(i.astype(int) + rng.integers(-5, 5, i.shape), 0, 255).astype(np.uint8)
        gal = [(1, self.reid.embed([self.black])), (2, self.reid.embed([self.white])), (3, self.reid.embed([self.brown]))]
        q = self.reid.embed([noisy(self.brown), noisy(self.black), self.green])
        res = self.reid.assign(q, gal)
        self.assertEqual([r[0] for r in res], [3, 1, None])
        # Deux observations quasi identiques ne peuvent pas être affectées au même bovin
        q2 = self.reid.embed([noisy(self.brown), noisy(self.brown)])
        ids = [r[0] for r in self.reid.assign(q2, gal)]
        self.assertEqual(ids.count(3), 1)
        self.assertEqual(self.reid.assign(q, []), [(None, None)] * 3)

    def test_prototype_of_several_views(self):
        p = self.reid.prototype(self.reid.embed([self.brown, self.brown]))
        self.assertAlmostEqual(float(np.linalg.norm(p)), 1, places=5)
