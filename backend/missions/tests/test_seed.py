import os

from django.core.management import call_command

from common.testing import FarmAPITestCase


class SeedDemoTests(FarmAPITestCase):
    def test_seed_produces_a_complete_demo(self):
        call_command("seed_demo", stdout=open(os.devnull, "w"))
        token = self.client.post("/api/auth/login/", {"username": "demo", "password": "demo1234"}, format="json").data["token"]
        self.client.credentials(HTTP_AUTHORIZATION="Token " + token)
        farm = self.client.get("/api/farms/").data[0]
        d = self.client.get(f"/api/farms/{farm['id']}/dashboard/").data
        self.assertEqual((d["herd"]["heads"], d["missions"], len(d["trend"])), (48, 4, 4))
        self.assertEqual([r["tag"] for r in d["at_risk"] if r["level"] == "prioritaire"], ["KAS-007", "KAS-019"])
        self.assertEqual(d["herd"]["stocking"]["status"], "ok")
        self.assertEqual(d["herd"]["movements"]["exits_by_reason"], {"vendu": 2, "mort": 1, "perdu": 1})
        self.assertEqual(d["last_audit"]["grade"], "A")
        call_command("seed_demo", stdout=open(os.devnull, "w"))  # relançable
