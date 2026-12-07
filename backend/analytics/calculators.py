"""Calculs métier de l'élevage — fonctions pures (aucun accès base de données).

Conventions (valeurs indicatives, ajustables par exploitation) :
- Catégories : veau < 1 an ; génisse (F) / taurillon (M) de 1 à 3 ans ; vache (F) / taureau (M) ≥ 3 ans.
- UBT (Unité Bétail Tropical = animal de 250 kg) : coefficients par catégorie ci-dessous.
- Charge : UBT par hectare comparée à la capacité de charge du pâturage (≈ 0,5 UBT/ha en savane
  du Haut-Katanga en saison sèche ; à adapter).
"""
from dataclasses import dataclass
from datetime import date

CATEGORIES = ["veau", "genisse", "taurillon", "vache", "taureau", "adulte", "inconnu"]
LABELS = {"veau": "Veaux", "genisse": "Génisses", "taurillon": "Taurillons", "vache": "Vaches",
          "taureau": "Taureaux", "adulte": "Adultes (sexe inconnu)", "inconnu": "Âge inconnu"}
UBT = {"veau": 0.3, "genisse": 0.7, "taurillon": 0.7, "vache": 1.0, "taureau": 1.2, "adulte": 1.0, "inconnu": 0.8}
DEFAULT_PRICES_USD = {"veau": 150, "genisse": 400, "taurillon": 450, "vache": 600, "taureau": 900, "adulte": 600,
                      "inconnu": 400}


# ---------- Animal ----------
def age_years(birth_date=None, declared_age=None, declared_on=None, today=None):
    """Âge en années : date de naissance si connue, sinon âge déclaré vieilli depuis la déclaration."""
    today = today or date.today()
    if birth_date:
        return round((today - birth_date).days / 365.25, 1)
    if declared_age is not None:
        elapsed = (today - declared_on).days / 365.25 if declared_on else 0
        return round(declared_age + elapsed, 1)
    return None


def category(sex, age):
    if age is None:
        return "inconnu"
    if age < 1:
        return "veau"
    adult = age >= 3
    sex = (sex or "").upper()
    if sex == "F":
        return "vache" if adult else "genisse"
    if sex == "M":
        return "taureau" if adult else "taurillon"
    return "adulte" if adult else "inconnu"


# ---------- Troupeau ----------
def composition(categories):
    """{catégorie: effectif} dans l'ordre de CATEGORIES, sans les catégories vides."""
    counts = {c: 0 for c in CATEGORIES}
    for c in categories:
        counts[c] += 1
    return {c: n for c, n in counts.items() if n}


def total_ubt(categories):
    return round(sum(UBT[c] for c in categories), 1)


def herd_value(categories, prices=None):
    """Valeur estimée du cheptel = Σ effectif × prix unitaire de la catégorie."""
    p = {**DEFAULT_PRICES_USD, **(prices or {})}
    by_cat = {c: n * p[c] for c, n in composition(categories).items()}
    return {"total": sum(by_cat.values()), "by_category": by_cat}


@dataclass
class Stocking:
    ubt: float
    area_ha: float | None
    capacity_ubt_ha: float
    density: float | None = None  # UBT/ha
    load_pct: float | None = None  # charge / capacité
    max_ubt: float | None = None
    status: str = "inconnu"  # ok | attention | surcharge | inconnu


def stocking(ubt, area_ha, capacity_ubt_ha=0.5):
    s = Stocking(ubt, area_ha, capacity_ubt_ha)
    if area_ha and area_ha > 0 and capacity_ubt_ha > 0:
        s.density = round(ubt / area_ha, 2)
        s.max_ubt = round(area_ha * capacity_ubt_ha, 1)
        s.load_pct = round(100 * ubt / s.max_ubt, 0)
        s.status = "ok" if s.load_pct <= 85 else "attention" if s.load_pct <= 100 else "surcharge"
    return s


def movements(entries, exits_by_reason, average_herd):
    """Taux annuels : croît (naissances + achats), sorties par motif, mortalité (%)."""
    avg = max(average_herd, 1)
    exits = sum(exits_by_reason.values())
    return {"entries": entries, "exits": exits, "exits_by_reason": exits_by_reason,
            "net": entries - exits, "growth_pct": round(100 * (entries - exits) / avg, 1),
            "mortality_pct": round(100 * exits_by_reason.get("mort", 0) / avg, 1),
            "loss_pct": round(100 * exits_by_reason.get("perdu", 0) / avg, 1)}


# ---------- Audit ----------
def audit_metrics(expected, detected, identified, located, observations):
    """Indicateurs d'une mission et indice de confiance du cheptel (0-100).

    - concordance du comptage : 1 - |détectés - attendus| / attendus
    - couverture d'identification : identifiés / attendus
    - qualité de localisation : observations géolocalisées (projection estimée) / observations
    Indice = 40 % concordance + 40 % identification + 20 % localisation."""
    gap = detected - expected
    agreement = max(0.0, 1 - abs(gap) / expected) if expected else (1.0 if detected == 0 else 0.0)
    coverage = min(identified / expected, 1.0) if expected else 0.0
    loc = located / observations if observations else 0.0
    index = round(100 * (0.4 * agreement + 0.4 * coverage + 0.2 * loc))
    grade = "A" if index >= 85 else "B" if index >= 70 else "C" if index >= 50 else "D"
    return {"expected": expected, "detected": detected, "identified": identified, "gap": gap,
            "gap_pct": round(100 * gap / expected, 1) if expected else None,
            "count_agreement_pct": round(100 * agreement), "identification_pct": round(100 * coverage),
            "localisation_pct": round(100 * loc), "confidence_index": index, "grade": grade}


def risk_level(missed_in_a_row):
    """Animal non observé lors des dernières missions : 0 → ok, 1 → à vérifier, ≥ 2 → prioritaire."""
    return "ok" if missed_in_a_row == 0 else "a_verifier" if missed_in_a_row == 1 else "prioritaire"


def missed_in_a_row(seen_flags):
    """seen_flags : présence de l'animal dans les missions terminées, de la plus récente à la plus ancienne."""
    n = 0
    for seen in seen_flags:
        if seen:
            break
        n += 1
    return n
