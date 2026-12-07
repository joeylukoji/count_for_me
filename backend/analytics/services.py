"""Lecture des données de l'exploitation → indicateurs (via les calculateurs purs)."""
from datetime import date, timedelta

from django.db.models import Max

from missions.models import Alert, Media, Observation
from missions.services import audit
from . import calculators


def herd(farm, today=None):
    today = today or date.today()
    active = list(farm.cows.filter(status="actif"))
    cats = [c.category for c in active]
    year_ago = today - timedelta(days=365)
    entries = farm.cows.filter(created_at__date__gt=year_ago).count() + \
        farm.cows.filter(birth_date__gt=year_ago, created_at__date__lte=year_ago).count()
    exits = {}
    for c in farm.cows.filter(exit_date__gt=year_ago).exclude(status="actif"):
        exits[c.status] = exits.get(c.status, 0) + 1
    ubt = calculators.total_ubt(cats)
    return {
        "heads": len(active),
        "composition": [{"category": k, "label": calculators.LABELS[k], "count": n}
                        for k, n in calculators.composition(cats).items()],
        "ubt": ubt,
        "value": {**calculators.herd_value(cats, farm.prices), "currency": farm.currency},
        "stocking": vars(calculators.stocking(ubt, farm.area_ha, farm.capacity_ubt_ha)),
        "movements": calculators.movements(entries, exits, len(active) + sum(exits.values()) / 2),
    }


def trend(farm):
    return [{"mission": m.id, "name": m.name, "date": m.date.isoformat(), **audit.metrics(m)}
            for m in farm.missions.censuses().order_by("date", "id")]


def at_risk(farm):
    streaks = audit.missed_streaks(farm)
    last_seen = dict(Observation.objects.filter(cow__farm=farm).values("cow").annotate(d=Max("media__mission__date"))
                     .values_list("cow", "d"))
    rows = [{"cow": c.id, "tag": c.tag, "name": c.name, "missed": streaks[c.id],
             "level": calculators.risk_level(streaks[c.id]),
             "last_seen": last_seen[c.id].isoformat() if c.id in last_seen else None}
            for c in farm.cows.filter(status="actif", id__in=[k for k, n in streaks.items() if n])]
    return sorted(rows, key=lambda r: (-r["missed"], r["tag"]))


def dashboard(farm):
    t = trend(farm)
    return {"farm": {"id": farm.id, "name": farm.name, "area_ha": farm.area_ha},
            "herd": herd(farm), "trend": t, "last_audit": t[-1] if t else None,
            "missions": farm.missions.count(), "at_risk": at_risk(farm),
            "open_alerts": Alert.objects.filter(mission__farm=farm, resolved=False).count()}


def map_data(farm):
    """Dernière position observée de chaque bovin identifié, détections non identifiées de la dernière mission,
    emprises des photos, orthophotos des vols et limites de l'exploitation."""
    cows = []
    for c in farm.cows.annotate(last=Max("observations__id")).exclude(last=None):
        o = Observation.objects.select_related("media__mission").get(id=c.last)
        cows.append({"cow": c.id, "tag": c.tag, "lat": o.lat, "lon": o.lon, "date": o.media.mission.date,
                     "loc": o.loc_confidence, "mission": o.media.mission.name,
                     "history": list(c.observations.exclude(lat=None).order_by("media__mission__date", "id")
                                     .values_list("lat", "lon"))})
    last = farm.missions.censuses().order_by("-date", "-id").first()
    unknown = list(audit.unique_observations(last).filter(cow=None).exclude(lat=None)
                   .values("id", "lat", "lon", "loc_confidence")) if last else []
    coverage = list(Media.objects.filter(mission__farm=farm).exclude(lat=None).values("mission", "lat", "lon", "footprint"))
    orthophotos = [{"mission": m.id, "name": m.name, "date": m.date, "url": m.orthophoto.url, "bounds": m.orthophoto_bounds}
                   for m in farm.missions.exclude(orthophoto="").order_by("-date", "-id")]
    return {"cows": [c for c in cows if c["lat"] is not None], "unidentified": unknown, "coverage": coverage,
            "orthophotos": orthophotos, "boundary": farm.boundary,
            "center": [farm.lat, farm.lon] if farm.lat is not None else None}
