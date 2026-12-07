"""Données de démonstration réalistes (exploitation près de Lubumbashi) : python manage.py seed_demo"""
import io
import random
from datetime import date, timedelta

import numpy as np
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw

from farms.models import Cow, Farm
from missions.models import Alert, Media, Mission, Observation
from missions.services import audit
from reports import certificate

CENTER = (-11.5920, 27.3850)  # périphérie ouest de Lubumbashi
MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
          "novembre", "décembre"]
NAMES = ["Malkia", "Nyota", "Simba", "Zawadi", "Baraka", "Imani", "Jasiri", "Neema", "Tumaini", "Upendo",
         "Furaha", "Amani", "Kito", "Pendo", "Rehema", "Shujaa"]
BREEDS = ["Ankole", "Boran", "Ankole × Boran", "Ndama", "Brahman croisé"]


COATS = [(120, 72, 40), (40, 32, 28), (225, 220, 210), (150, 95, 60)]


def _jpeg(img):
    b = io.BytesIO()
    img.save(b, "JPEG", quality=85)
    return b.getvalue()


def _crop(rng, coat):
    """Vignette d'un animal détecté (vue du dessus), comme celles produites par l'analyse."""
    img = Image.new("RGB", (96, 96), (92 + int(rng.integers(-8, 8)), 128, 60))
    d = ImageDraw.Draw(img)
    d.ellipse([14, 30, 82, 66], fill=coat)
    d.ellipse([74, 40, 92, 56], fill=coat)
    if coat != COATS[2]:
        x = 22 + int(rng.integers(0, 36))
        d.ellipse([x, 36, x + 18, 52], fill=COATS[2])
    return _jpeg(img)


def _photo(rng, n_cows):
    """Vue aérienne schématique (herbe + bovins) servant d'image de mission."""
    img = Image.new("RGB", (960, 540), (92, 128, 60))
    d = ImageDraw.Draw(img)
    for _ in range(400):
        x, y = rng.integers(0, 960), rng.integers(0, 540)
        d.ellipse([x, y, x + 6, y + 4], fill=(84 + int(rng.integers(0, 30)), 118, 52))
    for _ in range(n_cows):
        x, y = rng.integers(20, 920), rng.integers(20, 500)
        d.ellipse([x, y, x + 34, y + 18], fill=COATS[int(rng.integers(0, 4))])
    return _jpeg(img)


class Command(BaseCommand):
    help = "Crée un compte et une exploitation de démonstration complets."

    def add_arguments(self, parser):
        parser.add_argument("--username", default="demo")
        parser.add_argument("--password", default="demo1234")

    @transaction.atomic
    def handle(self, username, password, **_):
        random.seed(7)
        rng = np.random.default_rng(7)
        User.objects.filter(username=username).delete()
        user = User.objects.create_user(username, password=password)
        lat0, lon0 = CENTER
        dl = 0.0045  # ≈ 500 m
        farm = Farm.objects.create(
            user=user, name="Ferme Kasapa", owner="Coopérative des éleveurs de Kasapa", lat=lat0, lon=lon0,
            area_ha=110, capacity_ubt_ha=0.5, currency="USD",
            boundary=[[lat0 + dl, lon0 - dl * 1.1], [lat0 + dl, lon0 + dl * 1.1], [lat0 - dl, lon0 + dl * 1.1],
                      [lat0 - dl, lon0 - dl * 1.1]])
        today = date.today()
        cows = []
        for i in range(52):
            sex = "F" if i % 5 else "M"
            age = float(rng.choice([0.5, 1.5, 2.5, 4, 5, 6, 8]))
            known_birth = i % 3 != 0
            cows.append(Cow(farm=farm, tag=f"KAS-{i + 1:03d}", name=NAMES[i % len(NAMES)] if i < 16 else "",
                            breed=BREEDS[i % len(BREEDS)], sex=sex,
                            birth_date=today - timedelta(days=int(age * 365)) if known_birth else None,
                            age_years=None if known_birth else age, weight_kg=round(150 + 60 * min(age, 5)),
                            id_status="identifie"))
        cows = Cow.objects.bulk_create(cows)
        Cow.objects.filter(farm=farm).update(created_at=timezone.now() - timedelta(days=540))
        for cow, (status, days) in zip(cows[-4:], [("vendu", 200), ("vendu", 90), ("mort", 60), ("perdu", 150)]):
            Cow.objects.filter(id=cow.id).update(status=status, exit_date=today - timedelta(days=days))
        active = farm.cows.filter(status="actif")

        # 4 missions mensuelles : les mêmes 2 animaux manqués deux fois de suite → « prioritaire »
        plan = [(120, {"KAS-012"}, 1), (90, {"KAS-031"}, 2), (60, {"KAS-007", "KAS-019"}, 1),
                (30, {"KAS-007", "KAS-019", "KAS-040"}, 2)]
        for k, (days, missed, unknown) in enumerate(plan):
            day = today - timedelta(days=days)
            mission = Mission.objects.create(farm=farm, name=f"Recensement {MONTHS[day.month - 1]} {day.year}",
                                             type="recensement", date=day, status="terminee")
            center = (lat0 + rng.uniform(-0.6, 0.6) * dl, lon0 + rng.uniform(-0.6, 0.6) * dl)  # zone de pâturage
            media = Media(mission=mission, kind="image", lat=center[0], lon=center[1], altitude=60, yaw=0, pitch=-90)
            photo = _photo(rng, active.count())
            media.file.save(f"demo_{k}.jpg", ContentFile(photo), save=False)
            media.annotated.save(f"demo_{k}_a.jpg", ContentFile(photo), save=False)
            media.save()
            seen = [c for c in mission.expected_cows().order_by("tag") if c.tag not in missed] + [None] * unknown
            observations = []
            for n, c in enumerate(seen):
                o = Observation(media=media, cow=c, bbox=[0, 0, 30, 18], confidence=round(float(rng.uniform(0.6, 0.97)), 2),
                                lat=center[0] + rng.normal(0, 0.0012), lon=center[1] + rng.normal(0, 0.0012),
                                loc_confidence="estimee" if rng.random() > 0.1 else "approximative")
                o.crop.save(f"demo_{k}_{n}.jpg", ContentFile(_crop(rng, COATS[(c.id if c else n) % 4])), save=False)
                observations.append(o)
            Observation.objects.bulk_create(observations)
            mission.detected_count = len(seen)
            mission.save()
            audit.run(mission)
            if k >= 2:
                certificate.issue(mission)
        # les alertes des vols précédents ont été traitées par l'éleveur
        Alert.objects.filter(mission__farm=farm).exclude(mission=mission).update(resolved=True)
        self.stdout.write(self.style.SUCCESS(
            f"Démo prête : identifiant « {username} », mot de passe « {password} » — {active.count()} bovins actifs, 4 missions."))
