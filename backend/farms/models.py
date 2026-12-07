from django.conf import settings
from django.db import models

from analytics import calculators


class Farm(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="farms")
    name = models.CharField(max_length=120)
    owner = models.CharField(max_length=120)
    lat = models.FloatField(null=True, blank=True)
    lon = models.FloatField(null=True, blank=True)
    area_ha = models.FloatField(null=True, blank=True)
    boundary = models.JSONField(null=True, blank=True)  # [[lat, lon], ...]
    capacity_ubt_ha = models.FloatField(default=0.5)  # capacité de charge du pâturage
    currency = models.CharField(max_length=3, default="USD")
    prices = models.JSONField(default=dict, blank=True)  # {catégorie: prix unitaire}, complète les prix par défaut

    def __str__(self):
        return self.name


class Cow(models.Model):
    STATUS = [("actif", "actif"), ("vendu", "vendu"), ("mort", "mort"), ("perdu", "perdu")]
    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="cows")
    tag = models.CharField(max_length=50)
    name = models.CharField(max_length=80, blank=True)
    breed = models.CharField(max_length=80, blank=True)
    sex = models.CharField(max_length=1, blank=True)  # F | M
    birth_date = models.DateField(null=True, blank=True)
    age_years = models.FloatField(null=True, blank=True)  # âge déclaré si la date de naissance est inconnue
    weight_kg = models.FloatField(null=True, blank=True)
    photo = models.ImageField(upload_to="cows/", null=True, blank=True)
    id_status = models.CharField(max_length=20, default="non_identifie")  # non_identifie | suggere | identifie
    status = models.CharField(max_length=6, choices=STATUS, default="actif")
    exit_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["farm", "tag"], name="unique_tag_per_farm")]

    def __str__(self):
        return self.tag

    @property
    def age(self):
        return calculators.age_years(self.birth_date, self.age_years, self.created_at.date() if self.created_at else None)

    @property
    def category(self):
        return calculators.category(self.sex, self.age)
