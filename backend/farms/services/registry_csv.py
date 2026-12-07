"""Import / export du registre des bovins en CSV (séparateur , ou ;) — mise à jour par identifiant."""
import csv
import io
from datetime import date

from ..models import Cow

COLUMNS = ["tag", "name", "breed", "sex", "birth_date", "age_years", "weight_kg", "status", "exit_date"]


def export_csv(cows):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(COLUMNS + ["category", "age"])
    for c in cows:
        w.writerow([getattr(c, k) if getattr(c, k) is not None else "" for k in COLUMNS] + [c.category, c.age or ""])
    return out.getvalue()


def _value(key, raw):
    raw = (raw or "").strip()
    if raw == "":
        return None if key in ("birth_date", "age_years", "weight_kg", "exit_date") else ""
    if key in ("birth_date", "exit_date"):
        return date.fromisoformat(raw)
    if key in ("age_years", "weight_kg"):
        return float(raw.replace(",", "."))
    if key == "sex":
        return raw[0].upper()
    return raw


def import_csv(farm, text):
    """Renvoie {created, updated, errors:[(ligne, message)]}. Les lignes valides sont enregistrées."""
    dialect = csv.Sniffer().sniff(text.splitlines()[0], delimiters=",;") if text.strip() else csv.excel
    created = updated = 0
    errors = []
    for n, row in enumerate(csv.DictReader(io.StringIO(text), dialect=dialect), start=2):
        row = {(k or "").strip().lower(): v for k, v in row.items()}
        tag = (row.get("tag") or "").strip()
        if not tag:
            errors.append((n, "identifiant (tag) manquant"))
            continue
        try:
            data = {k: _value(k, row[k]) for k in COLUMNS[1:] if k in row}
            if data.get("status") and data["status"] not in dict(Cow.STATUS):
                raise ValueError(f"statut inconnu « {data['status']} »")
            if data.get("sex") and data["sex"] not in ("F", "M"):
                raise ValueError("sexe attendu : F ou M")
        except ValueError as e:
            errors.append((n, str(e)))
            continue
        data = {k: v for k, v in data.items() if v not in ("", None) or k in ("exit_date",)}
        _, new = Cow.objects.update_or_create(farm=farm, tag=tag, defaults=data)
        created += new
        updated += not new
    return {"created": created, "updated": updated, "errors": errors}
