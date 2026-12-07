from django.conf import settings
from django.db import models


class Farm(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="farms", null=True)
    name = models.CharField(max_length=120)
    owner = models.CharField(max_length=120)
    lat = models.FloatField(null=True, blank=True)
    lon = models.FloatField(null=True, blank=True)
    area_ha = models.FloatField(null=True, blank=True)
    boundary = models.JSONField(null=True, blank=True)  # [[lat, lon], ...]


class Cow(models.Model):
    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="cows")
    tag = models.CharField(max_length=50)
    name = models.CharField(max_length=80, blank=True)
    breed = models.CharField(max_length=80, blank=True)
    sex = models.CharField(max_length=1, blank=True)
    birth_date = models.DateField(null=True, blank=True)
    age_years = models.FloatField(null=True, blank=True)
    photo = models.ImageField(upload_to="cows/", null=True, blank=True)
    id_status = models.CharField(max_length=20, default="non_identifie")  # non_identifie | suggere | identifie
    created_at = models.DateTimeField(auto_now_add=True)


class Mission(models.Model):
    STATUS = [("creee", "créée"), ("en_cours", "en cours"), ("terminee", "terminée"), ("erreur", "en erreur")]
    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="missions")
    name = models.CharField(max_length=120)
    type = models.CharField(max_length=50, default="recensement")
    source = models.CharField(max_length=10, default="import")  # import | sdk
    status = models.CharField(max_length=10, choices=STATUS, default="creee")
    detected_count = models.IntegerField(default=0)
    date = models.DateField(auto_now_add=True)
    created_at = models.DateTimeField(auto_now_add=True)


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


class Observation(models.Model):
    media = models.ForeignKey(Media, on_delete=models.CASCADE, related_name="observations")
    cow = models.ForeignKey(Cow, on_delete=models.SET_NULL, null=True, blank=True, related_name="observations")
    suggested_cow = models.ForeignKey(Cow, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    match_score = models.FloatField(null=True, blank=True)
    bbox = models.JSONField()
    confidence = models.FloatField()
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
    kind = models.CharField(max_length=30)  # non_observe | non_identifie | incoherence | verification
    message = models.CharField(max_length=255)
    resolved = models.BooleanField(default=False)
