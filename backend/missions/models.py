from datetime import date

from django.db import models

from farms.models import Cow, Farm


class MissionQuerySet(models.QuerySet):
    def censuses(self):
        """Missions terminées qui comptent le troupeau (les vols de cartographie seule sont exclus)."""
        return self.filter(status="terminee").exclude(type=Mission.MAPPING)


class Mission(models.Model):
    MAPPING = "cartographie"  # vol de cartographie seule : ni comptage ni audit
    STATUS = [("creee", "créée"), ("en_cours", "en cours"), ("terminee", "terminée"), ("erreur", "en erreur")]
    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="missions")
    name = models.CharField(max_length=120)
    type = models.CharField(max_length=50, default="recensement")
    source = models.CharField(max_length=10, default="import")  # import | sdk
    status = models.CharField(max_length=10, choices=STATUS, default="creee")
    date = models.DateField(default=date.today)  # date du vol
    detected_count = models.IntegerField(default=0)
    certificate = models.JSONField(null=True, blank=True)  # instantané certifié {hash, issued_at, data}
    certificate_hash = models.CharField(max_length=64, blank=True, db_index=True)
    orthophoto = models.FileField(upload_to="orthophotos/", blank=True)  # mosaïque WebP nord en haut
    orthophoto_bounds = models.JSONField(null=True, blank=True)  # [[sud, ouest], [nord, est]]
    created_at = models.DateTimeField(auto_now_add=True)
    objects = MissionQuerySet.as_manager()

    @property
    def counts_animals(self):
        return self.type != self.MAPPING

    def expected_cows(self):
        """Bovins censés être présents le jour du vol : actifs, ou sortis après la mission."""
        return self.farm.cows.filter(models.Q(status="actif") | models.Q(exit_date__gt=self.date))


class Media(models.Model):
    mission = models.ForeignKey(Mission, on_delete=models.CASCADE, related_name="media")
    file = models.FileField(upload_to="missions/")
    kind = models.CharField(max_length=5, blank=True)  # image | video
    lat = models.FloatField(null=True, blank=True)
    lon = models.FloatField(null=True, blank=True)
    altitude = models.FloatField(null=True, blank=True)  # hauteur relative au décollage (m)
    yaw = models.FloatField(null=True, blank=True)  # cap caméra (°)
    pitch = models.FloatField(null=True, blank=True)  # inclinaison nacelle (°, -90 = nadir)
    taken_at = models.DateTimeField(null=True, blank=True)
    annotated = models.ImageField(upload_to="annotated/", null=True, blank=True)
    footprint = models.JSONField(null=True, blank=True)  # emprise au sol : 4 coins [lat, lon]


class Observation(models.Model):
    media = models.ForeignKey(Media, on_delete=models.CASCADE, related_name="observations")
    cow = models.ForeignKey(Cow, on_delete=models.SET_NULL, null=True, blank=True, related_name="observations")
    suggested_cow = models.ForeignKey(Cow, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    match_score = models.FloatField(null=True, blank=True)
    bbox = models.JSONField()
    confidence = models.FloatField()
    certainty = models.FloatField(null=True, blank=True)  # probabilité calibrée d'être un vrai bovin
    rejected = models.BooleanField(default=False)  # écartée par l'éleveur : pas un bovin
    track_id = models.IntegerField(null=True, blank=True)
    duplicate = models.BooleanField(default=False)  # même animal déjà vu sur un autre média
    lat = models.FloatField(null=True, blank=True)
    lon = models.FloatField(null=True, blank=True)
    loc_confidence = models.CharField(max_length=13, default="inconnue")  # estimee | approximative | inconnue
    crop = models.ImageField(upload_to="crops/", null=True, blank=True)
    observed_at = models.DateTimeField(auto_now_add=True)


class Alert(models.Model):
    mission = models.ForeignKey(Mission, on_delete=models.CASCADE, related_name="alerts")
    cow = models.ForeignKey(Cow, on_delete=models.CASCADE, null=True, blank=True)
    kind = models.CharField(max_length=30)  # non_observe | non_identifie | incoherence | surcharge | verification
    level = models.CharField(max_length=12, default="warning")  # warning | serious | critical
    message = models.CharField(max_length=255)
    resolved = models.BooleanField(default=False)
