"""Cartographie d'une mission : orthomosaïque des photos du vol et emprise au sol de chaque photo."""
from django.core.files.base import ContentFile

from cartography import orthomosaic
from missions.models import Alert

FAILED = "Cartographie du vol impossible"


def build(mission, refine=True):
    """(Re)construit l'orthophoto de la mission. Renvoie True si au moins une photo a pu être cartographiée.
    refine=False : pas de recalage des photos entre elles (géométrie de prise de vue déjà exacte)."""
    media = list(mission.media.filter(kind="image").exclude(lat=None).exclude(lon=None).order_by("id"))
    shots = [orthomosaic.Shot(m.file.path, m.lat, m.lon, m.altitude, m.yaw, m.pitch) for m in media]
    mission.alerts.filter(kind="verification", message__startswith=FAILED).delete()
    try:
        mosaic = orthomosaic.build(shots, refine=refine)
    except Exception as e:  # la cartographie ne doit jamais faire échouer l'audit
        Alert.objects.create(mission=mission, kind="verification", level="warning",
                             message=f"{FAILED} : {e}"[:255])
        mosaic = None
    for m, fp in zip(media, mosaic.footprints if mosaic else [None] * len(media)):
        m.footprint = fp
        m.save(update_fields=["footprint"])
    if mission.orthophoto:
        mission.orthophoto.delete(save=False)
    mission.orthophoto_bounds = None
    if mosaic:
        s, w, n, e = mosaic.bounds
        mission.orthophoto.save(f"mission_{mission.id}.webp", ContentFile(orthomosaic.encode(mosaic)), save=False)
        mission.orthophoto_bounds = [[s, w], [n, e]]
    mission.save(update_fields=["orthophoto", "orthophoto_bounds"])
    return mosaic is not None
