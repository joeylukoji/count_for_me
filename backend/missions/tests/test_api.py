import math
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from common.testing import FarmAPITestCase, jpeg
from farms.models import Cow
from missions.models import Alert, Observation

XMP = 'drone-dji:RelativeAltitude="+40" drone-dji:GimbalYawDegree="0" drone-dji:GimbalPitchDegree="-90"'


def fake_detect(path, out_path=None):
    """2 animaux : un brun à gauche, un noir à droite (image 640×480)."""
    return [{"bbox": [10, 10, 110, 110], "conf": 0.9, "track": None},
            {"bbox": [500, 300, 600, 400], "conf": 0.8, "track": None}], (640, 480)


def herd_image(**kw):
    import io
    img = Image.new("RGB", (640, 480), (40, 160, 40))
    img.paste((140, 70, 30), (10, 10, 110, 110))
    img.paste((15, 15, 15), (500, 300, 600, 400))
    b = io.BytesIO(); img.save(b, "PNG"); b.seek(0)
    return jpeg(src=b, **kw)


@mock.patch("vision.detection.detect_image", side_effect=fake_detect)
class MissionFlowTests(FarmAPITestCase):
    def analyze(self, mid):
        r = self.client.post(f"/api/missions/{mid}/analyze/")
        self.assertEqual(r.status_code, 200, r.data)
        return self.client.get(f"/api/missions/{mid}/report/").data

    def test_full_flow(self, _):
        brown = self.cow("B-001", (140, 70, 30))
        black = self.cow("B-002", (15, 15, 15))
        self.cow("B-003", (240, 240, 240))
        m = self.mission()
        self.assertEqual(m["status"], "creee")
        self.upload(m["id"], herd_image(gps=(-11.66, 27.48), xmp=XMP, name="a.jpg"))
        r = self.analyze(m["id"])
        self.assertEqual(r["status"], "terminee")
        self.assertEqual({k: r["metrics"][k] for k in ("expected", "detected", "identified")},
                         {"expected": 3, "detected": 2, "identified": 0})
        self.assertEqual({o["suggested_tag"] for o in r["observations"]}, {"B-001", "B-002"})
        self.assertTrue(all(o["loc_confidence"] == "estimee" and abs(o["lat"] + 11.66) < 0.001 for o in r["observations"]))
        self.assertEqual(Cow.objects.get(id=brown["id"]).id_status, "suggere")
        self.assertTrue(all("vol" not in a["message"] and "perdu" not in a["message"] for a in r["alerts"]))

        for o in r["observations"]:  # l'éleveur valide les suggestions
            self.assertEqual(self.client.post(f"/api/observations/{o['id']}/assign/", {"cow": o["suggested_cow"]},
                                              format="json").status_code, 200)
        r = self.client.get(f"/api/missions/{m['id']}/report/").data
        self.assertEqual(r["metrics"]["identified"], 2)
        self.assertEqual([n["tag"] for n in r["not_observed"]], ["B-003"])
        self.assertEqual(Cow.objects.get(id=black["id"]).id_status, "identifie")
        self.assertEqual(r["metrics"]["confidence_index"], round(100 * (0.4 * 2 / 3 + 0.4 * 2 / 3 + 0.2)))
        self.assertEqual(self.client.post(f"/api/observations/{o['id']}/assign/", {"cow": 99999}, format="json").status_code, 400)

        d = self.client.get(f"/api/farms/{self.f}/dashboard/").data
        self.assertEqual((d["herd"]["heads"], d["missions"], d["last_audit"]["identified"]), (3, 1, 2))
        self.assertEqual([a["tag"] for a in d["at_risk"]], ["B-003"])
        mp = self.client.get(f"/api/farms/{self.f}/map/").data
        self.assertEqual({c["tag"] for c in mp["cows"]}, {"B-001", "B-002"})
        self.assertEqual((len(mp["coverage"]), len(mp["boundary"])), (1, 3))
        # Cartographie : photo verticale à 40 m → emprise de 2·40·tan(41,05°) ≈ 70 m de large, orthophoto WebP
        fp = mp["coverage"][0]["footprint"]
        self.assertAlmostEqual((fp[1][1] - fp[0][1]) * 111320 * math.cos(math.radians(-11.66)), 69.6, delta=0.5)
        (ortho,) = mp["orthophotos"]
        (s, w), (n, e) = ortho["bounds"]
        self.assertTrue(s < -11.66 < n and w < 27.48 < e)
        self.assertTrue(ortho["url"].endswith(".webp"))
        self.assertEqual(len(self.client.get(f"/api/observations/?cow={brown['id']}").data), 1)

    def test_mapping_flight_builds_map_without_audit(self, detect):
        self.cow("B-001", (140, 70, 30))
        m = self.mission(type="cartographie")
        self.upload(m["id"], herd_image(gps=(-11.66, 27.48), xmp=XMP, name="a.jpg"))
        r = self.analyze(m["id"])
        detect.assert_not_called()  # pas de comptage : la carte seulement
        self.assertEqual((r["status"], r["observations"], r["alerts"]), ("terminee", [], []))
        self.assertTrue(self.client.get(f"/api/missions/{m['id']}/").data["orthophoto"].endswith(".webp"))
        d = self.client.get(f"/api/farms/{self.f}/dashboard/").data
        self.assertEqual((d["trend"], d["last_audit"], d["at_risk"]), ([], None, []))

    def test_accept_all_suggestions(self, _):
        self.cow("B-001", (140, 70, 30))
        self.cow("B-002", (15, 15, 15))
        m = self.mission()
        self.upload(m["id"], herd_image(name="a.jpg"))
        self.analyze(m["id"])
        self.assertEqual(self.client.post(f"/api/missions/{m['id']}/accept-suggestions/").data, {"accepted": 2})
        r = self.client.get(f"/api/missions/{m['id']}/report/").data
        self.assertEqual((r["metrics"]["identified"], r["not_observed"]), (2, []))
        self.assertEqual(self.client.post(f"/api/missions/{m['id']}/accept-suggestions/").data, {"accepted": 0})

    def test_consecutive_misses_become_priority(self, _):
        self.cow("B-001")
        for name in ("M1", "M2"):
            m = self.mission(name)
            self.upload(m["id"], herd_image(name=f"{name}.jpg"))
            r = self.analyze(m["id"])
        self.assertEqual(r["not_observed"], [{"tag": "B-001", "level": "serious"}])
        self.assertIn("2e mission consécutive", Alert.objects.get(kind="non_observe", mission_id=m["id"]).message)

    def test_exited_animals_are_not_expected(self, _):
        self.cow("B-001")
        sold = self.cow("B-002")
        self.client.patch(f"/api/cows/{sold['id']}/", {"status": "vendu", "exit_date": "2020-01-01"}, format="json")
        m = self.mission()
        self.upload(m["id"], herd_image(name="a.jpg"))
        self.assertEqual(self.analyze(m["id"])["metrics"]["expected"], 1)

    def test_cross_photo_dedup_and_incoherence(self, _):
        self.cow("B-001")
        m = self.mission()
        for n in ("a", "b"):  # même point de vue : mêmes animaux
            self.upload(m["id"], herd_image(gps=(-11.66, 27.48), xmp=XMP, name=f"{n}.jpg"))
        r = self.analyze(m["id"])
        self.assertEqual(r["metrics"]["detected"], 2)
        self.assertEqual(Observation.objects.filter(duplicate=True).count(), 2)
        self.assertIn("incoherence", [a["kind"] for a in r["alerts"]])

    @mock.patch("vision.counting.CAL", {"calibration": [[0, 0], [0.3, 0.4], [0.6, 0.9], [1, 0.99]], "recall": 0.95})
    def test_doubtful_detection_can_be_rejected(self, detect):
        detect.side_effect = lambda path, out_path=None: ([
            {"bbox": [10, 10, 110, 110], "conf": 0.95, "track": None},
            {"bbox": [500, 300, 600, 400], "conf": 0.2, "track": None}], (640, 480))  # ombre ? pierre ?
        self.cow("B-001")
        m = self.mission()
        self.upload(m["id"], herd_image(name="a.jpg"))
        r = self.analyze(m["id"])
        est = r["metrics"]["estimate"]
        self.assertEqual((est["count"], est["review"]), (2, 1))
        self.assertTrue(est["low"] <= 1 and est["high"] >= 2)
        self.assertIn("a_confirmer", [a["kind"] for a in r["alerts"]])
        doubtful = min(r["observations"], key=lambda o: o["certainty"])
        self.client.post(f"/api/observations/{doubtful['id']}/reject/", {"rejected": True}, format="json")
        r = self.client.get(f"/api/missions/{m['id']}/report/").data
        self.assertEqual((r["metrics"]["detected"], r["metrics"]["estimate"]["review"]), (1, 0))
        self.assertNotIn("a_confirmer", [a["kind"] for a in r["alerts"]])
        self.assertEqual(self.client.get(f"/api/missions/{m['id']}/").data["detected_count"], 1)

    def test_without_gps(self, _):
        m = self.mission()
        self.upload(m["id"], herd_image(name="a.jpg"))
        r = self.analyze(m["id"])
        self.assertTrue(all(o["lat"] is None and o["loc_confidence"] == "inconnue" for o in r["observations"]))

    def test_upload_validation_and_telemetry(self, _):
        m = self.mission()
        self.assertEqual(self.client.post(f"/api/missions/{m['id']}/analyze/").status_code, 400)
        self.assertEqual(self.upload(m["id"], SimpleUploadedFile("x.exe", b"MZ")).status_code, 400)
        self.assertEqual(self.upload(m["id"], SimpleUploadedFile("v.MOV", b"\x00")).data["kind"], "video")
        self.upload(m["id"], jpeg(name="DJI_0001.JPG"))
        csv = SimpleUploadedFile("t.csv", b"file,lat,lon,altitude,yaw,pitch\nDJI_0001.JPG,-11.66,27.48,40,10,-90\n")
        self.assertEqual(self.client.post(f"/api/missions/{m['id']}/telemetry/", {"file": csv}, format="multipart").data,
                         {"updated": 1})

    def test_alert_resolution(self, _):
        self.cow("B-001")
        m = self.mission()
        self.upload(m["id"], herd_image(name="a.jpg"))
        self.analyze(m["id"])
        alert = self.client.get(f"/api/alerts/?mission__farm={self.f}&resolved=false").data[0]
        r = self.client.patch(f"/api/alerts/{alert['id']}/", {"resolved": True, "message": "piraté"}, format="json")
        self.assertTrue(r.data["resolved"])
        self.assertNotEqual(r.data["message"], "piraté")

    def test_analysis_error(self, detect):
        detect.side_effect = RuntimeError("modèle indisponible")
        m = self.mission()
        self.upload(m["id"], jpeg())
        r = self.analyze(m["id"])
        self.assertEqual(r["status"], "erreur")
        self.assertIn("modèle indisponible", r["alerts"][0]["message"])
