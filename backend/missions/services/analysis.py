"""Analyse d'une mission : détection / suivi (vision), géolocalisation, dédoublonnage, ré-identification."""
from pathlib import Path

import cv2
from django.conf import settings
from django.core.files.base import ContentFile

from farms.models import Cow
from vision import detection, geo, reid, tracking
from . import audit
from ..models import Alert, Observation

DEDUP_RADIUS_M = 3.0


def gallery(farm):
    """Vues de référence par bovin actif : photo du registre + recadrages déjà validés par l'éleveur."""
    out = []
    for cow in farm.cows.filter(status="actif"):
        imgs = [cv2.imread(cow.photo.path)] if cow.photo else []
        imgs += [cv2.imread(o.crop.path) for o in cow.observations.exclude(crop="").order_by("-id")[:5]]
        feats = reid.embed([i for i in imgs if i is not None])
        if len(feats):
            out.append((cow.id, feats))
    return out


def _detections(media):
    """[{bbox, conf, track, views}] et taille de l'image ; écrit l'image annotée."""
    rel = f"annotated/{media.id}.jpg"
    out = Path(settings.MEDIA_ROOT) / rel
    if media.kind == "video":
        animals, size, _ = tracking.track_video(media.file.path, out_path=out)
        dets = [{"bbox": a["bbox"], "conf": a["conf"], "track": a["track"], "views": a["views"]} for a in animals]
    else:
        dets, size = detection.detect_image(media.file.path, out)
        img = cv2.imread(media.file.path)
        for d in dets:
            x1, y1, x2, y2 = map(int, d["bbox"])
            d["views"] = [img[max(y1, 0):y2, max(x1, 0):x2]]
    if out.exists():
        media.annotated = rel
    return dets, size


def _fill_metadata(media):
    if media.kind == "image":
        for k, v in geo.read_metadata(media.file.path).items():
            if getattr(media, k) is None and v is not None:
                setattr(media, k, v)


def _observe(media, det, size, kept):
    lat, lon, lc = geo.project(media.lat, media.lon, media.altitude, det["bbox"], size, media.yaw, media.pitch)
    o = Observation(media=media, bbox=det["bbox"], confidence=det["conf"], track_id=det["track"],
                    lat=lat, lon=lon, loc_confidence=lc)
    views = [v for v in det["views"] if v is not None and v.size]
    if views:
        x1, y1 = int(det["bbox"][0]), int(det["bbox"][1])
        o.crop.save(f"{media.id}_{x1}_{y1}.jpg", ContentFile(cv2.imencode(".jpg", views[0])[1].tobytes()), save=False)
    if lc == "estimee":
        o.duplicate = any(k.media_id != media.id and geo.distance_m(lat, lon, k.lat, k.lon) < DEDUP_RADIUS_M
                          for k in kept if k.loc_confidence == "estimee")
    o.save()
    return o, views


def _suggest_identities(farm, pending):
    refs = gallery(farm)
    if not refs or not pending:
        return
    protos = [reid.prototype(reid.embed(v)) for _, v in pending]
    for (obs, _), (cow_id, score) in zip(pending, reid.assign(protos, refs)):
        obs.suggested_cow_id, obs.match_score = cow_id, score
        obs.save()
        if cow_id:
            Cow.objects.filter(id=cow_id).exclude(id_status="identifie").update(id_status="suggere")


def analyze(mission):
    mission.status = "en_cours"
    mission.save()
    try:
        Observation.objects.filter(media__mission=mission).delete()
        kept, pending = [], []
        for media in mission.media.all():
            _fill_metadata(media)
            if not mission.counts_animals:  # cartographie seule : métadonnées de vol, pas de détection
                media.save()
                continue
            dets, size = _detections(media)
            media.save()
            for det in dets:
                obs, views = _observe(media, det, size, kept)
                if not obs.duplicate:
                    kept.append(obs)
                    if views:
                        pending.append((obs, views))
        _suggest_identities(mission.farm, pending)
        mission.detected_count = len(kept)
        mission.status = "terminee"
    except Exception as e:
        mission.status = "erreur"
        Alert.objects.create(mission=mission, kind="verification", level="critical",
                             message=f"Erreur d'analyse : {e}"[:255])
    mission.save()
    audit.run(mission)


def assign(obs, cow):
    """Validation (ou correction) par l'éleveur de l'identité d'une observation."""
    obs.cow = cow
    obs.save()
    if cow:
        Cow.objects.filter(id=cow.id).update(id_status="identifie")
    audit.run(obs.media.mission)
    return obs


def accept_suggestions(mission):
    """Valide d'un coup toutes les suggestions d'identité de la mission ; renvoie le nombre validé."""
    pending = list(audit.unique_observations(mission).filter(cow=None).exclude(suggested_cow=None))
    for obs in pending:
        obs.cow_id = obs.suggested_cow_id
    Observation.objects.bulk_update(pending, ["cow"])
    Cow.objects.filter(id__in=[o.cow_id for o in pending]).update(id_status="identifie")
    audit.run(mission)
    return len(pending)
