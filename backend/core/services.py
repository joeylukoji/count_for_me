from django.conf import settings
from . import ai
from .models import Alert, Observation


def analyze_mission(mission):
    mission.status = "en_cours"; mission.save()
    try:
        total = 0
        for m in mission.media.all():
            m.observations.all().delete()
            if m.kind == "video":
                dets, size = ai.detect_video(m.file.path)
            else:
                if m.lat is None:
                    m.lat, m.lon, m.altitude = ai.read_exif_gps(m.file.path)
                rel = f"annotated/{m.id}.jpg"
                dets, size = ai.detect_image(m.file.path, settings.MEDIA_ROOT / rel)
                m.annotated = rel
            m.save()
            for d in dets:
                lat, lon, lc = ai.project(m.lat, m.lon, m.altitude, d["bbox"], size)
                Observation.objects.create(media=m, bbox=d["bbox"], confidence=d["conf"], track_id=d["track"],
                                           lat=lat, lon=lon, loc_confidence=lc)
            total += len(dets)  # NB: dédoublonnage inter-photos non traité (MVP)
        mission.detected_count = total
        audit(mission)
        mission.status = "terminee"
    except Exception as e:
        mission.status = "erreur"
        Alert.objects.create(mission=mission, kind="verification", message=f"Erreur d'analyse : {e}")
    mission.save()
    return report(mission)


def audit(mission):
    mission.alerts.all().delete()
    obs = Observation.objects.filter(media__mission=mission)
    seen = set(obs.exclude(cow=None).values_list("cow_id", flat=True))
    for cow in mission.farm.cows.exclude(id__in=seen):
        Alert.objects.create(mission=mission, cow=cow, kind="non_observe",
                             message=f"{cow.tag} : non observé pendant cette mission — à vérifier")
    unknown = obs.filter(cow=None).count()
    if unknown:
        Alert.objects.create(mission=mission, kind="non_identifie",
                             message=f"{unknown} détection(s) sans correspondance avec le registre")


def report(mission):
    obs = Observation.objects.filter(media__mission=mission)
    identified = obs.exclude(cow=None).values("cow").distinct().count()
    return {
        "farm": mission.farm.name, "mission": mission.name, "date": mission.created_at,
        "status": mission.status, "registered": mission.farm.cows.count(),
        "detected": mission.detected_count, "identified": identified,
        "unidentified": mission.detected_count - identified,
        "not_observed": list(mission.alerts.filter(kind="non_observe").values_list("cow__tag", flat=True)),
        "observations": list(obs.values("id", "lat", "lon", "confidence", "loc_confidence", "cow__tag")),
        "alerts": list(mission.alerts.values("kind", "message")),
    }
