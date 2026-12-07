"""Tests d'intégration avec le vrai modèle YOLO (ignorés si ultralytics ou les poids sont absents)."""
import os
import shutil
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest import mock

from django.test import override_settings
from rest_framework.test import APITestCase

from .helpers import DATA, jpeg

WEIGHTS = os.getenv("CFM_WEIGHTS", "yolov8n.pt")
TMP = tempfile.mkdtemp()


@unittest.skipUnless(find_spec("ultralytics") and Path(WEIGHTS).exists(), "YOLO non disponible")
@override_settings(MEDIA_ROOT=TMP)
@mock.patch("core.ai.CLASSES", [17])  # pas de photo de bovin accessible hors ligne : troupeau de chevaux (COCO 17)
class YoloIntegrationTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        tok = self.client.post("/api/auth/register/", {"username": "u", "password": "p"}, format="json").data["token"]
        self.client.credentials(HTTP_AUTHORIZATION="Token " + tok)
        f = self.client.post("/api/farms/", {"name": "F", "owner": "O"}, format="json").data["id"]
        self.m = self.client.post("/api/missions/", {"farm": f, "name": "M"}, format="json").data["id"]

    def test_image_detection_and_annotation(self):
        self.client.post("/api/media/", {"mission": self.m, "file": jpeg(src=DATA / "herd.jpg", gps=(-11.66, 27.48), name="h.jpg")}, format="multipart")
        r = self.client.post(f"/api/missions/{self.m}/analyze/").data
        self.assertEqual(r["status"], "terminee", r["alerts"])
        self.assertGreaterEqual(r["detected"], 4)
        self.assertEqual(len(r["photos"]), 1)
        self.assertTrue(all(o["crop"] for o in r["observations"]))

    def test_video_tracking_counts_each_animal_once(self):
        import cv2
        import numpy as np
        img = cv2.imread(str(DATA / "herd.jpg"))
        h, w = img.shape[:2]
        path = Path(TMP) / "herd.mp4"
        vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (w, h))
        for i in range(40):  # léger panoramique : mêmes animaux sur 40 images
            vw.write(cv2.warpAffine(img, np.float32([[1, 0, i], [0, 1, 0]]), (w, h)))
        vw.release()
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.post("/api/media/", {"mission": self.m, "file": SimpleUploadedFile("herd.mp4", path.read_bytes())}, format="multipart")
        r = self.client.post(f"/api/missions/{self.m}/analyze/").data
        self.assertEqual(r["status"], "terminee", r["alerts"])
        self.assertGreaterEqual(r["detected"], 4)
        self.assertLessEqual(r["detected"], 7)  # sans tracking : ~5 × 8 images ≈ 40
