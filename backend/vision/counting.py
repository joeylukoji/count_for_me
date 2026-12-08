"""Fiabilité du comptage : probabilité que chaque détection soit un vrai bovin, intervalle de confiance du total,
détections à faire vérifier par l'éleveur.

La confiance brute d'un réseau de neurones n'est pas une probabilité. ml/calibrate.py mesure, sur des images
annotées jamais vues à l'entraînement, la précision obtenue à chaque niveau de confiance (courbe de calibration)
et le rappel du détecteur (part des animaux trouvés), puis les écrit dans backend/models/cattle.json.
Deux profils sont calibrés séparément, car les conditions diffèrent : « photo » (photos du vol, souvent 10-40 m,
vaches bien visibles) et « video » (images de vidéo, souvent plus haut, vaches de quelques pixels).
Sans ce fichier, une courbe prudente par défaut est utilisée et l'intervalle est volontairement large."""
import json
import math
import os
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

CALIBRATION_FILE = Path(__file__).resolve().parent.parent / "models" / "cattle.json"
REVIEW_BELOW = float(os.getenv("CFM_REVIEW_BELOW", "0.7"))  # en dessous : détection à vérifier par l'éleveur
DEFAULT_CURVE = [[0.0, 0.0], [0.25, 0.5], [0.5, 0.85], [0.8, 0.97], [1.0, 0.99]]
DEFAULT_RECALL = 0.9


def load(path=CALIBRATION_FILE):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


CAL = load()
PROFILES = ("photo", "video")


def profile(name="photo"):
    """Réglages calibrés d'un profil ({conf, tta, slice, recall, calibration}) ; {} si non calibré."""
    p = CAL.get("profiles") or {}
    return p.get(name) or p.get("photo") or {}


def certainty(conf, cal=None, kind="photo"):
    """Probabilité qu'une détection de confiance `conf` soit un vrai bovin (précision mesurée à ce niveau)."""
    xs, ys = zip(*((cal if cal is not None else profile(kind)).get("calibration") or DEFAULT_CURVE))
    return float(np.interp(conf, xs, ys))


def track_certainty(confs, cal=None, k=3):
    """Animal suivi en vidéo : moyenne des k meilleures images. Une pierre détectée à 0,4 sur 50 images reste
    douteuse (erreurs corrélées), alors qu'une vache vue nettement plusieurs fois est sûre."""
    best = sorted(confs, reverse=True)[:k]
    return certainty(sum(best) / len(best), cal, kind="video") if best else 0.0


@dataclass
class Estimate:
    count: int  # animaux retenus par l'IA (une détection par animal après dédoublonnage)
    expected: float  # nombre d'animaux le plus probable, fausses détections et animaux manqués compris
    low: int  # intervalle de confiance à 95 %
    high: int
    sure: int  # animaux dont la probabilité dépasse REVIEW_BELOW
    review: int  # détections douteuses à faire vérifier
    recall: float
    calibrated: bool

    def as_dict(self):
        return asdict(self)


def estimate(probs, recall=None, cal=None, kind="photo", z=1.96):
    """Estimation du total à partir des probabilités des animaux retenus.
    - fausses détections : le nombre de vrais bovins parmi les retenus suit une loi de Poisson-binomiale
      (moyenne Σp, variance Σp(1−p)) ;
    - animaux manqués : chaque animal présent est trouvé avec la probabilité `recall` (rappel mesuré).
    Total ≈ vrais / rappel, avec la variance des deux sources d'erreur (méthode delta)."""
    cal = profile(kind) if cal is None else cal
    p = np.clip(np.asarray(probs, float), 0, 1)
    r = float(recall or cal.get("recall") or DEFAULT_RECALL)
    tp, var_tp = float(p.sum()), float((p * (1 - p)).sum())
    expected = tp / r
    sd = math.sqrt(var_tp / r ** 2 + tp * (1 - r) / r ** 2)
    sure = int((p >= REVIEW_BELOW).sum())
    low = max(0, math.floor(expected - z * sd))
    high = max(math.ceil(expected + z * sd), low)
    return Estimate(count=len(p), expected=round(expected, 1), low=low, high=high, sure=sure,
                    review=len(p) - sure, recall=round(r, 3), calibrated=bool(cal.get("calibration")))
