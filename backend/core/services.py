import csv
import io

from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile

from . import ai, reid, video
from .models import Alert, Cow, Observation

DEDUP_RADIUS_M = 3.0


def gallery(farm):
    """Vues de référence par bovin : photo du registre + recadrages déjà validés par l'éleveur."""
    import cv2
    out = []
    for c in farm.cows.all():
        imgs = [cv2.imread(c.photo.path)] if c.photo else []
        for o in c.observations.exclude(crop="").order_by("-id")[:5]:
            imgs.append(cv2.imread(o.crop.path))
        feats = reid.embed([i for i in imgs if i is not None])
        if len(feats):
            out.append((c.id, feats))
    return out


def apply_telemetry(mission, text):
    """CSV : file,lat,lon,altitude[,yaw,pitch]. Associe par nom de fichier."""
    n = 0
    rows = {r["file"].strip(): r for r in csv.DictReader(io.StringIO(text))}
    for m in mission.media.all():
        name = m.file.name.split("/")[-1]
        r = rows.get(name) or next((v for k, v in rows.items() if name.startswith(k.rsplit(".", 1)[0])), None)
        if not r:
            continue
        for f in ["lat", "lon", "altitude", "yaw", "pitch"]:
            if r.get(f) not in (None, ""):
                setattr(m, f, float(r[f]))
        m.save(); n += 1
    return n


def _detections(m):
    """Détections d'un média : [{bbox, conf, track, views}], taille image."""
    import cv2
    rel = f"annotated/{m.id}.jpg"
    out = Path(settings.MEDIA_ROOT) / rel
    if m.kind == "video":
        animals, size, _ = video.track_video(m.file.path, out_path=out)
        dets = [{"bbox": a["bbox"], "conf": a["conf"], "track": a["track"], "views": a["views"]} for a in animals]
    else:
        dets, size = ai.detect_image(m.file.path, out)
        img = cv2.imread(m.file.path)
        for d in dets:
            x1, y1, x2, y2 = map(int, d["bbox"])
            d["views"] = [img[max(y1, 0):y2, max(x1, 0):x2]]
    if out.exists():
        m.annotated = rel
    return dets, size


def analyze_mission(mission):
    import cv2
    mission.status = "en_cours"; mission.save()
    try:
        Observation.objects.filter(media__mission=mission).delete()
        kept, pending = [], []  # observations uniques (dédoublonnage inter-médias), + leurs vues pour la ré-id
        for m in mission.media.all():
            if m.kind == "image":
                for k, v in ai.read_metadata(m.file.path).items():
                    if getattr(m, k) is None and v is not None:
                        setattr(m, k, v)
            dets, size = _detections(m)
            m.save()
            for d in dets:
                lat, lon, lc = ai.project(m.lat, m.lon, m.altitude, d["bbox"], size, m.yaw, m.pitch)
                o = Observation(media=m, bbox=d["bbox"], confidence=d["conf"], track_id=d["track"],
                                lat=lat, lon=lon, loc_confidence=lc)
                views = [v for v in d["views"] if v is not None and v.size]
                if views:
                    o.crop.save(f"{m.id}_{int(d['bbox'][0])}_{int(d['bbox'][1])}.jpg",
                                ContentFile(cv2.imencode(".jpg", views[0])[1].tobytes()), save=False)
                if lc == "estimee" and lat is not None:
                    o.duplicate = any(k.media_id != m.id and ai.distance_m(lat, lon, k.lat, k.lon) < DEDUP_RADIUS_M for k in kept)
                o.save()
                if not o.duplicate:
                    kept.append(o)
                    if views:
                        pending.append((o, views))
        # Ré-identification : affectation un-à-un animaux observés ↔ registre (suggestions à valider)
        refs = gallery(mission.farm)
        if refs and pending:
            protos = [reid.prototype(reid.embed(v)) for _, v in pending]
            for (o, _), (cid, score) in zip(pending, reid.assign(protos, refs)):
                o.suggested_cow_id, o.match_score = cid, score
                o.save()
                if cid:
                    Cow.objects.filter(id=cid).exclude(id_status="identifie").update(id_status="suggere")
        mission.detected_count = len(kept)
        audit(mission)
        mission.status = "terminee"
    except Exception as e:
        mission.status = "erreur"
        Alert.objects.create(mission=mission, kind="verification", message=f"Erreur d'analyse : {e}"[:255])
    mission.save()
    return report(mission)


def assign(obs, cow):
    """Validation manuelle (ou confirmation d'une suggestion) d'une observation."""
    obs.cow = cow
    obs.save()
    if cow:
        cow.id_status = "identifie"; cow.save()
    audit(obs.media.mission)
    return obs


def audit(mission):
    mission.alerts.exclude(kind="verification").delete()
    obs = Observation.objects.filter(media__mission=mission, duplicate=False)
    seen = set(obs.exclude(cow=None).values_list("cow_id", flat=True))
    suggested = set(obs.filter(cow=None).exclude(suggested_cow=None).values_list("suggested_cow_id", flat=True))
    for cow in mission.farm.cows.exclude(id__in=seen):
        extra = " (correspondance suggérée à valider)" if cow.id in suggested else ""
        Alert.objects.create(mission=mission, cow=cow, kind="non_observe",
                             message=f"{cow.tag} : non observé pendant cette mission — à vérifier{extra}")
    unknown = obs.filter(cow=None).count()
    if unknown:
        Alert.objects.create(mission=mission, kind="non_identifie",
                             message=f"{unknown} détection(s) sans correspondance validée avec le registre")
    registered = mission.farm.cows.count()
    if mission.status != "creee" and obs.count() > registered:
        Alert.objects.create(mission=mission, kind="incoherence",
                             message=f"{obs.count()} animaux détectés pour {registered} enregistrés — vérifier le registre")


def report(mission):
    obs = Observation.objects.filter(media__mission=mission, duplicate=False)
    identified = obs.exclude(cow=None).values("cow").distinct().count()
    detected = obs.count()
    return {
        "id": mission.id, "farm": mission.farm.name, "owner": mission.farm.owner, "mission": mission.name,
        "date": mission.created_at, "status": mission.status, "registered": mission.farm.cows.count(),
        "detected": detected, "identified": identified, "unidentified": detected - identified,
        "not_observed": list(mission.alerts.filter(kind="non_observe").values_list("cow__tag", flat=True)),
        "observations": [{"id": o.id, "lat": o.lat, "lon": o.lon, "confidence": round(o.confidence, 2),
                          "loc_confidence": o.loc_confidence, "cow": o.cow_id, "cow_tag": o.cow.tag if o.cow else None,
                          "suggested_cow": o.suggested_cow_id,
                          "suggested_tag": o.suggested_cow.tag if o.suggested_cow else None,
                          "match_score": o.match_score, "crop": o.crop.url if o.crop else None} for o in obs],
        "photos": [m.annotated.url for m in mission.media.all() if m.annotated][:6],
        "coverage": [[m.lat, m.lon] for m in mission.media.all() if m.lat is not None],
        "alerts": list(mission.alerts.values("kind", "message")),
    }
