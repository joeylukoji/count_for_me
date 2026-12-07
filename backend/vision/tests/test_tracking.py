import os
import tempfile
from unittest import mock

from django.test import SimpleTestCase

from vision import tracking
from .flyover import make, oracle_detector, visible_frames

VIEW, WORLD, FRAMES = (640, 360), (1600, 600), 150


class VideoCountTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.dir = tempfile.mkdtemp()
        cls.path = os.path.join(cls.dir, "flyover.mp4")
        cls.cows = make(cls.path, n_cows=8, frames=FRAMES, view=VIEW, world=WORLD)
        cls.stride = 3  # 30 fps → 10 fps analysées

    def run_video(self, **kw):
        det = oracle_detector(self.cows, FRAMES, VIEW, WORLD, self.stride, **kw)
        return tracking.track_video(self.path, detector=det)

    def test_each_cow_counted_once_while_camera_moves(self):
        animals, size, stats = self.run_video()
        self.assertEqual(size, VIEW)
        self.assertEqual(len(animals), 8, stats)
        self.assertTrue(all(a["views"] for a in animals))

    def test_flicker_false_positive_is_ignored(self):
        animals, _, stats = self.run_video(false_pos={30, 90})
        self.assertEqual(len(animals), 8, stats)

    def test_fragmented_tracks_are_merged(self):
        # Les 2 vaches visibles le plus longtemps ne sont plus détectées au milieu de leur passage, plus
        # longtemps que la mémoire du traqueur : il les perd et crée de nouvelles pistes à leur retour.
        vis = visible_frames(self.cows, FRAMES, VIEW, WORLD)
        longest = sorted(vis, key=lambda k: -len(vis[k]))[:2]
        miss = {k: (vis[k][len(vis[k]) // 2 - 12], vis[k][len(vis[k]) // 2 + 12]) for k in longest}
        with mock.patch.object(tracking, "LOST_SECONDS", 0.5):
            with mock.patch.object(tracking, "MERGE_DIST", 0.0):  # recollage désactivé
                raw, _, s_raw = self.run_video(miss=miss)
            merged, _, s = self.run_video(miss=miss)
        self.assertEqual(len(raw), 10, s_raw)  # 8 + 2 fragments : sur-comptage sans recollage
        self.assertEqual(len(merged), 8, s)

    def test_keyframe_written(self):
        out = os.path.join(self.dir, "key.jpg")
        det = oracle_detector(self.cows, FRAMES, VIEW, WORLD, self.stride)
        tracking.track_video(self.path, out_path=out, detector=det)
        self.assertTrue(os.path.getsize(out) > 1000)

    def test_unreadable_video(self):
        bad = os.path.join(self.dir, "bad.mp4")
        open(bad, "wb").write(b"\x00" * 100)
        with self.assertRaises(ValueError):
            tracking.track_video(bad, detector=lambda f: [])
