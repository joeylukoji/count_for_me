"""Audit du cheptel : registre attendu vs observations d'une mission → indicateurs et alertes."""
from analytics import calculators
from vision import counting
from ..models import Alert, Mission, Observation


def unique_observations(mission):
    """Un enregistrement par animal : ni doublon d'une autre photo, ni détection écartée par l'éleveur."""
    return Observation.objects.filter(media__mission=mission, duplicate=False, rejected=False)


def count_estimate(mission):
    """Intervalle de confiance du comptage. Un animal identifié par l'éleveur est certain."""
    obs = unique_observations(mission)
    probs = [1.0 if cow else counting.certainty(conf) if p is None else p
             for cow, p, conf in obs.values_list("cow", "certainty", "confidence")]
    videos = obs.filter(media__kind="video").count()
    return counting.estimate(probs, kind="video" if videos > len(probs) / 2 else "photo")


def metrics(mission):
    obs = unique_observations(mission)
    return {**calculators.audit_metrics(
        expected=mission.expected_cows().count(), detected=obs.count(),
        identified=obs.exclude(cow=None).values("cow").distinct().count(),
        located=obs.filter(loc_confidence="estimee").count(), observations=obs.count()),
        "estimate": count_estimate(mission).as_dict()}


def missed_streaks(farm, until=None):
    """{cow_id: nombre de missions terminées consécutives (les plus récentes) sans observation validée}."""
    missions = Mission.objects.filter(farm=farm).censuses().order_by("-date", "-id")
    if until:
        missions = missions.filter(date__lte=until.date).exclude(date=until.date, id__gt=until.id)
    seen = {m.id: set(unique_observations(m).exclude(cow=None).values_list("cow_id", flat=True)) for m in missions}
    return {cow.id: calculators.missed_in_a_row([cow.id in seen[m.id] for m in missions if m.date >= cow.created_at.date()])
            for cow in farm.cows.filter(status="actif")}


def run(mission):
    """Recalcule les alertes de la mission (les erreurs d'analyse sont conservées)."""
    mission.alerts.exclude(kind="verification").delete()
    if not mission.counts_animals:
        return
    obs = unique_observations(mission)
    seen = set(obs.exclude(cow=None).values_list("cow_id", flat=True))
    suggested = set(obs.filter(cow=None).exclude(suggested_cow=None).values_list("suggested_cow_id", flat=True))
    streaks = missed_streaks(mission.farm, until=mission) if mission.status == "terminee" else {}
    alerts = []
    for cow in mission.expected_cows().exclude(id__in=seen):
        n = max(streaks.get(cow.id, 1), 1)
        level = "serious" if calculators.risk_level(n) == "prioritaire" else "warning"
        detail = f" ({n}e mission consécutive)" if n > 1 else ""
        hint = " — correspondance suggérée à valider" if cow.id in suggested else ""
        alerts.append(Alert(mission=mission, cow=cow, kind="non_observe", level=level,
                            message=f"{cow.tag} : non observé pendant cette mission{detail} — à vérifier{hint}"))
    unknown = obs.filter(cow=None).count()
    if unknown:
        alerts.append(Alert(mission=mission, kind="non_identifie",
                            message=f"{unknown} détection(s) sans correspondance validée avec le registre"))
    est = count_estimate(mission)
    if est.review:
        alerts.append(Alert(mission=mission, kind="a_confirmer",
                            message=f"{est.review} détection(s) douteuse(s) : confirmer ou écarter sur les photos"))
    expected = mission.expected_cows().count()
    if mission.status != "creee" and obs.count() > expected:
        doubt = f", dont {est.review} douteuse(s)" if est.review else ""
        alerts.append(Alert(mission=mission, kind="incoherence", level="serious" if est.low > expected else "warning",
                            message=f"{obs.count()} animaux détectés{doubt} pour {expected} attendus — vérifier le registre"))
    Alert.objects.bulk_create(alerts)
