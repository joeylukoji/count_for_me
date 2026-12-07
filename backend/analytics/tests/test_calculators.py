from datetime import date

from django.test import SimpleTestCase

from analytics import calculators as c


class AnimalTests(SimpleTestCase):
    def test_age_from_birth_date_or_declared_age(self):
        today = date(2026, 12, 7)
        self.assertEqual(c.age_years(date(2024, 12, 7), today=today), 2.0)
        self.assertEqual(c.age_years(None, 3, date(2025, 12, 7), today=today), 4.0)  # âge déclaré vieillit
        self.assertIsNone(c.age_years(None, None, today=today))

    def test_category(self):
        self.assertEqual(c.category("F", 0.5), "veau")
        self.assertEqual(c.category("F", 2), "genisse")
        self.assertEqual(c.category("m", 2), "taurillon")
        self.assertEqual(c.category("F", 3), "vache")
        self.assertEqual(c.category("M", 7), "taureau")
        self.assertEqual(c.category("", 6), "adulte")
        self.assertEqual(c.category("F", None), "inconnu")


class HerdTests(SimpleTestCase):
    cats = ["vache", "vache", "taureau", "veau", "genisse"]

    def test_composition_ubt_value(self):
        self.assertEqual(c.composition(self.cats), {"veau": 1, "genisse": 1, "vache": 2, "taureau": 1})
        self.assertEqual(c.total_ubt(self.cats), 1 + 1 + 1.2 + 0.3 + 0.7)
        v = c.herd_value(self.cats, {"vache": 700})
        self.assertEqual(v["by_category"]["vache"], 1400)
        self.assertEqual(v["total"], 1400 + 900 + 150 + 400)

    def test_stocking_levels(self):
        self.assertEqual(c.stocking(40, 100, 0.5).status, "ok")  # 80 %
        self.assertEqual(c.stocking(48, 100, 0.5).status, "attention")  # 96 %
        s = c.stocking(60, 100, 0.5)
        self.assertEqual((s.status, s.load_pct, s.max_ubt, s.density), ("surcharge", 120, 50, 0.6))
        self.assertEqual(c.stocking(60, None).status, "inconnu")

    def test_movements(self):
        m = c.movements(10, {"vendu": 3, "mort": 2}, 50)
        self.assertEqual((m["net"], m["growth_pct"], m["mortality_pct"], m["loss_pct"]), (5, 10.0, 4.0, 0.0))


class AuditTests(SimpleTestCase):
    def test_perfect_mission(self):
        m = c.audit_metrics(expected=20, detected=20, identified=20, located=20, observations=20)
        self.assertEqual((m["confidence_index"], m["grade"], m["gap"]), (100, "A", 0))

    def test_partial_mission(self):
        m = c.audit_metrics(expected=20, detected=18, identified=10, located=9, observations=18)
        # 0.4×0.9 + 0.4×0.5 + 0.2×0.5 = 0.66
        self.assertEqual((m["confidence_index"], m["grade"], m["gap_pct"]), (66, "C", -10.0))

    def test_empty_registry(self):
        self.assertEqual(c.audit_metrics(0, 0, 0, 0, 0)["gap_pct"], None)

    def test_risk(self):
        self.assertEqual(c.missed_in_a_row([False, False, True, False]), 2)
        self.assertEqual(c.missed_in_a_row([True, False]), 0)
        self.assertEqual([c.risk_level(n) for n in (0, 1, 3)], ["ok", "a_verifier", "prioritaire"])
