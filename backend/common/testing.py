"""Outils partagés par les tests : génération de JPEG avec GPS EXIF et XMP DJI."""
import io
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

DATA = Path(__file__).parent / "testdata"


def jpeg(color=(120, 80, 40), size=(640, 480), gps=None, xmp=None, src=None, name="img.jpg"):
    img = Image.open(src).convert("RGB") if src else Image.new("RGB", size, color)
    exif = Image.Exif()
    if gps:
        lat, lon = gps
        dms = lambda v: (int(abs(v)), int(abs(v) * 60 % 60), round(abs(v) * 3600 % 60, 4))
        exif.get_ifd(0x8825).update({1: "S" if lat < 0 else "N", 2: dms(lat), 3: "W" if lon < 0 else "E", 4: dms(lon)})
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    data = buf.getvalue()
    if xmp:  # Les DJI stockent l'XMP en clair dans le JPEG ; on l'insère en commentaire COM
        com = f'<x:xmpmeta {xmp}/>'.encode()
        seg = b"\xff\xfe" + (len(com) + 2).to_bytes(2, "big") + com
        data = data[:2] + seg + data[2:]
    return SimpleUploadedFile(name, data, content_type="image/jpeg")


import shutil  # noqa: E402
import tempfile  # noqa: E402

from django.test import override_settings  # noqa: E402
from rest_framework.test import APITestCase  # noqa: E402


class FarmAPITestCase(APITestCase):
    """Utilisateur connecté + exploitation ; médias écrits dans un dossier temporaire."""

    @classmethod
    def setUpClass(cls):
        cls._media = tempfile.mkdtemp()
        cls._override = override_settings(MEDIA_ROOT=cls._media)
        cls._override.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._override.disable()
        shutil.rmtree(cls._media, ignore_errors=True)

    def setUp(self):
        self.login("eleveur")
        self.farm = self.client.post("/api/farms/", {
            "name": "Ferme Kasapa", "owner": "M. Ilunga", "lat": -11.66, "lon": 27.48, "area_ha": 100,
            "boundary": [[-11.659, 27.479], [-11.659, 27.481], [-11.661, 27.481]]}, format="json").data
        self.f = self.farm["id"]

    def login(self, username):
        token = self.client.post("/api/auth/register/", {"username": username, "password": "pw12345!"}, format="json").data["token"]
        self.client.credentials(HTTP_AUTHORIZATION="Token " + token)

    def cow(self, tag, color=None, **extra):
        data = {"farm": self.f, "tag": tag, "sex": "F", **extra}
        if color:
            b = io.BytesIO()
            Image.new("RGB", (80, 80), color).save(b, "JPEG")
            data["photo"] = SimpleUploadedFile(f"{tag}.jpg", b.getvalue(), "image/jpeg")
        r = self.client.post("/api/cows/", data, format="multipart")
        assert r.status_code == 201, r.data
        return r.data

    def mission(self, name="Recensement", **extra):
        return self.client.post("/api/missions/", {"farm": self.f, "name": name, **extra}, format="json").data

    def upload(self, mission_id, f):
        return self.client.post("/api/media/", {"mission": mission_id, "file": f}, format="multipart")
