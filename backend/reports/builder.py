"""Rapport d'inspection d'une mission (données affichées, exportées et certifiées)."""
from missions.services import audit


def report(mission):
    obs = audit.unique_observations(mission).select_related("cow", "suggested_cow")
    media = list(mission.media.all())
    return {
        "id": mission.id, "farm": mission.farm.name, "owner": mission.farm.owner, "mission": mission.name,
        "type": mission.type, "date": mission.date.isoformat(), "status": mission.status,
        "metrics": audit.metrics(mission),
        "not_observed": [{"tag": a.cow.tag, "level": a.level}
                         for a in mission.alerts.filter(kind="non_observe").select_related("cow").order_by("cow__tag")],
        "observations": [{"id": o.id, "lat": o.lat, "lon": o.lon, "confidence": round(o.confidence, 2),
                          "loc_confidence": o.loc_confidence, "cow": o.cow_id, "cow_tag": o.cow.tag if o.cow else None,
                          "suggested_cow": o.suggested_cow_id,
                          "suggested_tag": o.suggested_cow.tag if o.suggested_cow else None,
                          "match_score": o.match_score, "crop": o.crop.url if o.crop else None} for o in obs],
        "photos": [m.annotated.url for m in media if m.annotated][:6],
        "coverage": [[m.lat, m.lon] for m in media if m.lat is not None],
        "alerts": [{"kind": a.kind, "level": a.level, "message": a.message} for a in mission.alerts.all()],
        "certificate": {"hash": mission.certificate_hash, "issued_at": mission.certificate["issued_at"]}
        if mission.certificate else None,
    }
