from unittest import mock

from missions.tests.test_api import fake_detect, herd_image
from common.testing import FarmAPITestCase
from missions.models import Observation


@mock.patch("vision.detection.detect_image", side_effect=fake_detect)
class CertificateTests(FarmAPITestCase):
    def setUp(self):
        super().setUp()
        self.cow("B-001")
        self.m = self.mission()["id"]

    def test_only_completed_missions(self, _):
        self.assertEqual(self.client.post(f"/api/missions/{self.m}/certify/").status_code, 400)

    def test_issue_verify_and_detect_tampering(self, _):
        self.upload(self.m, herd_image(name="a.jpg"))
        self.client.post(f"/api/missions/{self.m}/analyze/")
        h = self.client.post(f"/api/missions/{self.m}/certify/").data["hash"]
        self.assertEqual(len(h), 64)

        self.client.credentials()  # vérification publique, sans compte
        v = self.client.get(f"/api/public/certificates/{h}/").data
        self.assertEqual((v["valid"], v["unchanged"], v["data"]["farm"], v["data"]["detected"]), (True, True, "Ferme Kasapa", 2))
        self.assertEqual(self.client.get("/api/public/certificates/inconnu/").status_code, 404)

        Observation.objects.filter(media__mission_id=self.m).first().delete()  # modification après émission
        v = self.client.get(f"/api/public/certificates/{h}/").data
        self.assertEqual((v["valid"], v["unchanged"]), (True, False))

    def test_html_report_with_qr(self, _):
        self.upload(self.m, herd_image(name="a.jpg"))
        self.client.post(f"/api/missions/{self.m}/analyze/")
        self.client.post(f"/api/missions/{self.m}/certify/")
        html = self.client.get(f"/api/missions/{self.m}/report/?export=html").content.decode()
        self.assertIn("Ferme Kasapa", html)
        self.assertIn("<svg", html)
        self.assertIn("Certificat d'audit", html)

    def test_other_users_cannot_certify(self, _):
        self.login("voisin")
        self.assertEqual(self.client.post(f"/api/missions/{self.m}/certify/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/missions/{self.m}/report/").status_code, 404)
