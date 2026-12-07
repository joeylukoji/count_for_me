"""Intégration avec le vrai YOLO COCO (ignoré si ultralytics ou yolov8n.pt sont absents).
Faute de photo de bovin libre de droits embarquée, l'image de test est un troupeau de chevaux (classe COCO 17) :
on vérifie la chaîne complète (détection, annotation, suivi vidéo, dédoublonnage), pas la qualité du modèle bovin."""
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest import mock

import cv2
import numpy as np
from django.core.files.uploadedfile import SimpleUploadedFile

from common.testing import DATA, FarmAPITestCase, jpeg
from vision import detection

COCO = Path(detection.WEIGHTS).name == "yolov8n.pt" and Path(detection.WEIGHTS).exists()


@unittest.skipUnless(find_spec("ultralytics") and COCO, "YOLO COCO non disponible")
@mock.patch("vision.detection.CLASSES", [17])
class YoloIntegrationTests(FarmAPITestCase):
    def setUp(self):
        super().setUp()
        self.m = self.mission()["id"]

    def analyze(self):
        self.client.post(f"/api/missions/{self.m}/analyze/")
        return self.client.get(f"/api/missions/{self.m}/report/").data

    def test_image_detection_and_annotation(self):
        self.upload(self.m, jpeg(src=DATA / "herd.jpg", gps=(-11.66, 27.48), name="h.jpg"))
        r = self.analyze()
        self.assertEqual(r["status"], "terminee", r["alerts"])
        self.assertGreaterEqual(r["metrics"]["detected"], 4)
        self.assertEqual(len(r["photos"]), 1)
        self.assertTrue(all(o["crop"] for o in r["observations"]))

    def test_video_tracking_counts_each_animal_once(self):
        img = cv2.imread(str(DATA / "herd.jpg"))
        h, w = img.shape[:2]
        path = Path(self._media) / "herd.mp4"
        vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (w, h))
        for i in range(40):  # léger panoramique : mêmes animaux sur 40 images
            vw.write(cv2.warpAffine(img, np.float32([[1, 0, i], [0, 1, 0]]), (w, h)))
        vw.release()
        self.upload(self.m, SimpleUploadedFile("herd.mp4", path.read_bytes()))
        r = self.analyze()
        self.assertEqual(r["status"], "terminee", r["alerts"])
        self.assertGreaterEqual(r["metrics"]["detected"], 4)
        self.assertLessEqual(r["metrics"]["detected"], 7)  # sans suivi : ≈ 5 × 40 images
