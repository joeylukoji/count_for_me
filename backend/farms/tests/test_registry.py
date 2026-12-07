from django.core.files.uploadedfile import SimpleUploadedFile

from common.testing import FarmAPITestCase


class RegistryTests(FarmAPITestCase):
    def test_auth_required(self):
        self.client.credentials()
        self.assertEqual(self.client.get("/api/farms/").status_code, 401)
        r = self.client.post("/api/auth/login/", {"username": "eleveur", "password": "pw12345!"}, format="json")
        self.assertIn("token", r.data)
        self.assertEqual(self.client.post("/api/auth/register/", {"username": "eleveur", "password": "x"}).status_code, 400)

    def test_users_are_isolated(self):
        self.cow("A1")
        self.login("voisin")
        self.assertEqual(self.client.get("/api/farms/").data, [])
        self.assertEqual(self.client.get("/api/cows/").data, [])
        self.assertEqual(self.client.post("/api/cows/", {"farm": self.f, "tag": "X"}).status_code, 400)
        self.assertEqual(self.client.get(f"/api/farms/{self.f}/dashboard/").status_code, 404)

    def test_computed_fields(self):
        c = self.cow("B-001", birth_date="2020-01-01")
        self.assertEqual((c["category"], c["ubt"], c["id_status"], c["status"]), ("vache", 1.0, "non_identifie", "actif"))
        self.assertEqual(self.cow("B-002", sex="M", age_years=0.5)["category"], "veau")

    def test_tag_unique_per_farm(self):
        self.cow("B-001")
        self.assertEqual(self.client.post("/api/cows/", {"farm": self.f, "tag": "B-001"}).status_code, 400)

    def test_exit_sets_date_and_reactivation_clears_it(self):
        c = self.cow("B-001")
        r = self.client.patch(f"/api/cows/{c['id']}/", {"status": "vendu"}, format="json")
        self.assertIsNotNone(r.data["exit_date"])
        r = self.client.patch(f"/api/cows/{c['id']}/", {"status": "actif"}, format="json")
        self.assertIsNone(r.data["exit_date"])

    def test_invalid_price_category(self):
        r = self.client.patch(f"/api/farms/{self.f}/", {"prices": {"licorne": 5}}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_csv_import_and_export(self):
        self.cow("B-001", name="Ancien nom")
        csv = ("tag;name;breed;sex;birth_date;age_years;weight_kg;status\n"
               "B-001;Malkia;Ankole;F;2019-03-01;;420;actif\n"
               "B-002;Simba;Boran;M;;2,5;380,5;\n"
               ";sans identifiant;;;;;;\n"
               "B-003;;;X;;;;\n"
               "B-004;;;F;pas-une-date;;;\n")
        r = self.client.post(f"/api/farms/{self.f}/registry/", {"file": SimpleUploadedFile("r.csv", csv.encode())},
                             format="multipart")
        self.assertEqual((r.data["created"], r.data["updated"]), (1, 1))
        self.assertEqual([e[0] for e in r.data["errors"]], [4, 5, 6])
        cows = {c["tag"]: c for c in self.client.get(f"/api/cows/?farm={self.f}").data}
        self.assertEqual((cows["B-001"]["name"], cows["B-002"]["weight_kg"], cows["B-002"]["category"]),
                         ("Malkia", 380.5, "taurillon"))
        out = self.client.get(f"/api/farms/{self.f}/registry/")
        self.assertEqual(out["Content-Type"], "text/csv")
        text = out.content.decode()
        self.assertTrue(text.startswith("tag,name,breed,sex"))
        self.assertIn("B-002,Simba,Boran,M", text)
