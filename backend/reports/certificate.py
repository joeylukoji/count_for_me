"""Certificat d'audit vérifiable.

À l'émission, on fige un instantané des résultats (sans données personnelles au-delà du nom de
l'exploitation) et on publie son empreinte SHA-256. N'importe qui (banque, assureur, acheteur) peut
vérifier le certificat avec l'empreinte ou le QR code : la vérification indique aussi si les données
ont été modifiées depuis l'émission."""
import hashlib
import json
from datetime import datetime, timezone

from .builder import report


def snapshot(mission):
    r = report(mission)
    m = r["metrics"]
    return {"farm": r["farm"], "mission": r["mission"], "mission_id": r["id"], "date": r["date"],
            "expected": m["expected"], "detected": m["detected"], "identified": m["identified"],
            "confidence_index": m["confidence_index"], "grade": m["grade"],
            "not_observed": [n["tag"] for n in r["not_observed"]]}


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def issue(mission):
    data = snapshot(mission)
    mission.certificate = {"data": data, "issued_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    mission.certificate_hash = fingerprint(data)
    mission.save(update_fields=["certificate", "certificate_hash"])
    return mission.certificate_hash


def verify(mission):
    """{valid, unchanged, issued_at, data} — valid : l'instantané stocké correspond à l'empreinte."""
    data = mission.certificate["data"]
    return {"valid": fingerprint(data) == mission.certificate_hash,
            "unchanged": fingerprint(snapshot(mission)) == mission.certificate_hash,
            "issued_at": mission.certificate["issued_at"], "hash": mission.certificate_hash, "data": data}


def qr_svg(url):
    import segno
    return segno.make(url, error="m").svg_inline(scale=3)
