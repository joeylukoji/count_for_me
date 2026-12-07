import shutil
import tempfile
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from pathlib import Path
from rest_framework.test import APITestCase

from core.models import Alert, Cow, Observation
from .helpers import jpeg

TMP = tempfile.mkdtemp()


def fake_detect(path, out_path=None):
    """2 animaux : un brun à gauche, un noir à droite (sur une image 640x480)."""
    return [{"bbox": [10, 10, 110, 110], "conf": 0.9, "track": None},
            {"bbox": [500, 300, 600, 400], "conf": 0.8, "track": None}], (640, 480)


def herd_image(**kw):
    from PIL import Image
    import io
    img = Image.new("RGB", (640, 480), (40, 160, 40))
    img.paste((140, 70, 30), (10, 10, 110, 110))   # bovin brun (RGB)
    img.paste((15, 15, 15), (500, 300, 600, 400))  # bovin noir
    b = io.BytesIO(); img.save(b, "PNG"); b.seek(0)
    return jpeg(src=b, **kw)


@override_settings(MEDIA_ROOT=TMP)
class ApiTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        r = self.client.post("/api/auth/register/", {"username": "eleveur", "password": "pw12345!"}, format="json")
        self.client.credentials(HTTP_AUTHORIZATION="Token " + r.data["token"])
        self.farm = self.client.post("/api/farms/", {"name": "Ferme Kasapa", "owner": "M. Ilunga", "lat": -11.66, "lon": 27.48,
                                                     "boundary": [[-11.659, 27.479], [-11.659, 27.481], [-11.661, 27.481]]}, format="json").data
        self.f = self.farm["id"]

    def cow(self, tag, color=None):
        data = {"farm": self.f, "tag": tag, "sex": "F"}
        if color:
            from PIL import Image
            import io
            b = io.BytesIO(); Image.new("RGB", (80, 80), color).save(b, "JPEG")
            data["photo"] = SimpleUploadedFile(f"{tag}.jpg", b.getvalue(), "image/jpeg")
        r = self.client.post("/api/cows/", data, format="multipart")
        self.assertEqual(r.status_code, 201, r.data)
        return r.data

    def mission(self, name="Recensement"):
        return self.client.post("/api/missions/", {"farm": self.f, "name": name}, format="json").data

    def upload(self, mid, f):
        return self.client.post("/api/media/", {"mission": mid, "file": f}, format="multipart")

    # ---- Authentification & cloisonnement ----
    def test_auth_required_and_login(self):
        self.client.credentials()
        self.assertEqual(self.client.get("/api/farms/").status_code, 401)
        r = self.client.post("/api/auth/login/", {"username": "eleveur", "password": "pw12345!"}, format="json")
        self.assertIn("token", r.data)
        self.assertEqual(self.client.post("/api/auth/register/", {"username": "eleveur", "password": "x"}).status_code, 400)

    def test_users_are_isolated(self):
        self.cow("A1")
        tok = self.client.post("/api/auth/register/", {"username": "autre", "password": "pw"}, format="json").data["token"]
        self.client.credentials(HTTP_AUTHORIZATION="Token " + tok)
        self.assertEqual(self.client.get("/api/farms/").data, [])
        self.assertEqual(self.client.get("/api/cows/").data, [])
        self.assertEqual(self.client.post("/api/cows/", {"farm": self.f, "tag": "X"}).status_code, 400)
        self.assertEqual(self.client.get(f"/api/farms/{self.f}/").status_code, 404)

    # ---- Exploitation & registre ----
    def test_farm_and_registry_crud(self):
        self.assertEqual(self.farm["owner"], "M. Ilunga")
        c = self.cow("B-001")
        self.assertEqual(c["id_status"], "non_identifie")
        self.assertIsNone(c["breed"] or None)  # champs facultatifs vides
        r = self.client.patch(f"/api/cows/{c['id']}/", {"breed": "Ankole"}, format="json")
        self.assertEqual(r.data["breed"], "Ankole")
        self.assertEqual(len(self.client.get(f"/api/cows/?farm={self.f}").data), 1)

    # ---- Missions & import ----
    def test_mission_lifecycle_and_upload_validation(self):
        m = self.mission()
        self.assertEqual(m["status"], "creee")
        self.assertEqual(self.client.post(f"/api/missions/{m['id']}/analyze/").status_code, 400)  # pas de média
        bad = self.upload(m["id"], SimpleUploadedFile("x.exe", b"MZ"))
        self.assertEqual(bad.status_code, 400)
        r = self.upload(m["id"], SimpleUploadedFile("v.MOV", b"\x00" * 10))
        self.assertEqual(r.data["kind"], "video")
        r = self.upload(m["id"], jpeg(name="p.png"))
        self.assertEqual(r.data["kind"], "image")

    def test_telemetry_csv(self):
        m = self.mission()
        self.upload(m["id"], jpeg(name="DJI_0001.JPG"))
        csv = SimpleUploadedFile("t.csv", b"file,lat,lon,altitude,yaw,pitch\nDJI_0001.JPG,-11.66,27.48,40,10,-90\n")
        r = self.client.post(f"/api/missions/{m['id']}/telemetry/", {"file": csv}, format="multipart")
        self.assertEqual(r.data["updated"], 1)
        media = self.client.get(f"/api/media/?mission={m['id']}").data[0]
        self.assertEqual((media["altitude"], media["yaw"]), (40.0, 10.0))

    # ---- Analyse, identification, audit, rapport ----
    @mock.patch("core.ai.detect_image", side_effect=fake_detect)
    def test_full_analysis_flow(self, _):
        brown = self.cow("B-001", (140, 70, 30))
        black = self.cow("B-002", (15, 15, 15))
        absent = self.cow("B-003", (240, 240, 240))
        m = self.mission()
        xmp = 'drone-dji:RelativeAltitude="+40" drone-dji:GimbalYawDegree="0" drone-dji:GimbalPitchDegree="-90"'
        self.upload(m["id"], herd_image(gps=(-11.66, 27.48), xmp=xmp, name="a.jpg"))

        r = self.client.post(f"/api/missions/{m['id']}/analyze/").data
        self.assertEqual(r["status"], "terminee")
        self.assertEqual((r["registered"], r["detected"], r["identified"]), (3, 2, 0))
        # Ré-identification : suggestions correctes, mais non validées
        sug = {o["suggested_tag"] for o in r["observations"]}
        self.assertEqual(sug, {"B-001", "B-002"})
        self.assertTrue(all(o["loc_confidence"] == "estimee" for o in r["observations"]))
        self.assertTrue(all(abs(o["lat"] + 11.66) < 0.001 for o in r["observations"]))
        self.assertEqual(Cow.objects.get(id=brown["id"]).id_status, "suggere")
        # Aucun animal n'est déclaré volé/perdu, seulement « à vérifier »
        self.assertEqual(sorted(r["not_observed"]), ["B-001", "B-002", "B-003"])
        self.assertTrue(all("vol" not in a["message"] and "perdu" not in a["message"] for a in r["alerts"]))

        # Validation manuelle des suggestions
        for o in r["observations"]:
            x = self.client.post(f"/api/observations/{o['id']}/assign/", {"cow": o["suggested_cow"]}, format="json")
            self.assertEqual(x.status_code, 200)
        r = self.client.get(f"/api/missions/{m['id']}/report/").data
        self.assertEqual((r["identified"], r["unidentified"], r["not_observed"]), (2, 0, ["B-003"]))
        self.assertEqual(Cow.objects.get(id=black["id"]).id_status, "identifie")
        self.assertFalse(Alert.objects.filter(kind="non_identifie").exists())

        # Carte, historique, tableau de bord, export
        p = self.client.get(f"/api/positions/?farm={self.f}").data
        self.assertEqual({c["tag"] for c in p["cows"]}, {"B-001", "B-002"})
        self.assertEqual(len(p["coverage"]), 1)
        self.assertEqual(len(p["boundary"]), 3)
        self.assertEqual(len(self.client.get(f"/api/observations/?cow={brown['id']}").data), 1)
        d = self.client.get(f"/api/dashboard/?farm={self.f}").data
        self.assertEqual((d["cows"], d["missions"], d["alerts"]), (3, 1, 1))
        html = self.client.get(f"/api/missions/{m['id']}/report/?export=html").content.decode()
        self.assertIn("Ferme Kasapa", html); self.assertIn("B-003", html)
        # Assignation à un bovin d'une autre exploitation refusée
        self.assertEqual(self.client.post(f"/api/observations/{o['id']}/assign/", {"cow": 99999}, format="json").status_code, 400)

    @mock.patch("core.ai.detect_image", side_effect=fake_detect)
    def test_cross_photo_dedup_and_incoherence(self, _):
        self.cow("B-001")
        m = self.mission()
        xmp = 'drone-dji:RelativeAltitude="+40" drone-dji:GimbalYawDegree="0" drone-dji:GimbalPitchDegree="-90"'
        # Deux photos prises au même point : mêmes animaux → pas de double comptage
        self.upload(m["id"], herd_image(gps=(-11.66, 27.48), xmp=xmp, name="a.jpg"))
        self.upload(m["id"], herd_image(gps=(-11.66, 27.48), xmp=xmp, name="b.jpg"))
        r = self.client.post(f"/api/missions/{m['id']}/analyze/").data
        self.assertEqual(r["detected"], 2)
        self.assertEqual(Observation.objects.filter(duplicate=True).count(), 2)
        self.assertIn("incoherence", [a["kind"] for a in r["alerts"]])
        # Photos éloignées (≈1 km) : animaux distincts
        m2 = self.mission("M2")
        self.upload(m2["id"], herd_image(gps=(-11.66, 27.48), xmp=xmp, name="c.jpg"))
        self.upload(m2["id"], herd_image(gps=(-11.67, 27.48), xmp=xmp, name="d.jpg"))
        self.assertEqual(self.client.post(f"/api/missions/{m2['id']}/analyze/").data["detected"], 4)

    @mock.patch("core.ai.detect_image", side_effect=fake_detect)
    def test_without_gps_position_unknown(self, _):
        m = self.mission()
        self.upload(m["id"], herd_image(name="a.jpg"))
        r = self.client.post(f"/api/missions/{m['id']}/analyze/").data
        self.assertEqual(r["detected"], 2)
        self.assertTrue(all(o["lat"] is None and o["loc_confidence"] == "inconnue" for o in r["observations"]))

    @mock.patch("core.ai.detect_image", side_effect=RuntimeError("modèle indisponible"))
    def test_analysis_error_sets_status(self, _):
        m = self.mission()
        self.upload(m["id"], jpeg())
        r = self.client.post(f"/api/missions/{m['id']}/analyze/").data
        self.assertEqual(r["status"], "erreur")
        self.assertIn("modèle indisponible", r["alerts"][0]["message"])

    def test_halisi_not_configured(self):
        self.assertFalse(self.client.post("/api/halisi/verify/", {}, format="json").data["available"])
