"""Module d'intégration Halisi isolé. Endpoints à confirmer via la documentation officielle :
aucune biométrie bovine n'est supposée ; usage visé = vérification d'identité de l'opérateur."""
import json, os, urllib.request

BASE = os.getenv("HALISI_BASE_URL")
KEY = os.getenv("HALISI_API_KEY")


def verify_operator(payload: dict):
    if not (BASE and KEY):
        return {"available": False, "detail": "Halisi non configuré"}
    req = urllib.request.Request(f"{BASE}/verify", data=json.dumps(payload).encode(),  # endpoint à valider
                                 headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)
