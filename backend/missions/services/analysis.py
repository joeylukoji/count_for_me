"""Analyse d'une mission : cartographie, détection / suivi (vision), géolocalisation, dédoublonnage,
probabilité de chaque animal, ré-identification."""
import math
import os
from pathlib import Path

import cv2
from django.conf import settings
from django.core.files.base import ContentFile

from farms.models import Cow
from vision import counting, dedup, detection, geo, reid, tracking
from . import audit, orthophoto
from ..models import Alert, Observation

DEDUP_M = float(os.getenv("CFM_DEDUP_M", "2.0"))  # écart max. au sol entre deux vues d'un même animal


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
        dets = [{"bbox": a["bbox"], "conf": a["conf"], "track": a["track"], "views": a["views"],
                 "certainty": a["certainty"]} for a in animals]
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


def _locate(media, det, size):
    """Position au sol : emprise de la photo recalée sur ses voisines si la cartographie l'a produite (corrige la
    dérive GPS et un cap de nacelle faux), sinon projection depuis la position et les angles du drone."""
    u, v = (det["bbox"][0] + det["bbox"][2]) / 2, (det["bbox"][1] + det["bbox"][3]) / 2
    if media.kind == "image" and media.footprint:
        return (*geo.footprint_point(media.footprint, size, u, v), "estimee")
    return geo.project(media.lat, media.lon, media.altitude, det["bbox"], size, media.yaw, media.pitch)


def _observe(media, det, size):
    """Observation (non enregistrée) et vues de l'animal. o.off_centre ∈ [0, 1] : 0 au centre de la photo."""
    lat, lon, lc = _locate(media, det, size)
    conf = det["conf"]
    o = Observation(media=media, bbox=det["bbox"], confidence=conf, track_id=det["track"], lat=lat, lon=lon,
                    loc_confidence=lc, certainty=round(det.get("certainty", counting.certainty(conf)), 3))
    views = [v for v in det["views"] if v is not None and v.size]
    if views:
        x1, y1 = int(det["bbox"][0]), int(det["bbox"][1])
        o.crop.save(f"{media.id}_{x1}_{y1}.jpg", ContentFile(cv2.imencode(".jpg", views[0])[1].tobytes()), save=False)
    w, h = size
    o.off_centre = math.hypot((det["bbox"][0] + det["bbox"][2]) / w - 1, (det["bbox"][1] + det["bbox"][3]) / h - 1) / math.sqrt(2)
    return o, views


def _deduplicate(found):
    """Un seul animal par groupe de vues (vision.dedup) : on garde la vue la plus sûre et la plus centrale (animal
    entier, image la moins déformée), placée à la position moyenne du groupe ; les autres sont des doublons."""
    located = [o for o, _ in found if o.loc_confidence == "estimee"]
    if len(located) < 2:
        return
    lat0, lon0 = located[0].lat, located[0].lon
    pts = [(o.media_id, *geo.to_metres(o.lat, o.lon, lat0, lon0)) for o in located]
    for g in dedup.groups(pts, DEDUP_M):
        members = [located[i] for i in g]
        keep = max(members, key=lambda o: o.certainty - 0.3 * o.off_centre)
        for o in members:
            o.duplicate = o is not keep
        if len(members) > 1:
            keep.lat = sum(o.lat for o in members) / len(members)
            keep.lon = sum(o.lon for o in members) / len(members)
            keep.certainty = max(o.certainty for o in members)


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
        for media in mission.media.all():
            _fill_metadata(media)
            media.save()
        orthophoto.build(mission)  # emprises recalées des photos : base de la géolocalisation et du dédoublonnage
        if mission.counts_animals:  # cartographie seule : métadonnées de vol et orthophoto, pas de détection
            found = []
            for media in mission.media.all():
                dets, size = _detections(media)
                media.save(update_fields=["annotated"])
                found += [_observe(media, det, size) for det in dets]
            _deduplicate(found)
            for o, _ in found:
                o.save()
            _suggest_identities(mission.farm, [(o, v) for o, v in found if not o.duplicate and v])
            mission.detected_count = sum(not o.duplicate for o, _ in found)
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
    if cow:
        obs.rejected = False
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


def reject(obs, rejected=True):
    """L'éleveur écarte une détection (ombre, pierre, autre animal…) ou revient sur ce choix."""
    obs.rejected = rejected
    if rejected:
        obs.cow = None
    obs.save()
    mission = obs.media.mission
    mission.detected_count = audit.unique_observations(mission).count()
    mission.save(update_fields=["detected_count"])
    audit.run(mission)
    return obs
