"""Données de démonstration réalistes (exploitation près de Lubumbashi) : python manage.py seed_demo"""
import math
import random
from datetime import date, timedelta

import cv2
import numpy as np
from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from farms.models import Cow, Farm
from missions.models import Alert, Media, Mission, Observation
from missions.services import audit, orthophoto
from reports import certificate
from ._pasture import ALTITUDE, COATS, PHOTO, Pasture

CENTER = (-11.5920, 27.3850)  # périphérie ouest de Lubumbashi
MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
          "novembre", "décembre"]
NAMES = ["Malkia", "Nyota", "Simba", "Zawadi", "Baraka", "Imani", "Jasiri", "Neema", "Tumaini", "Upendo",
         "Furaha", "Amani", "Kito", "Pendo", "Rehema", "Shujaa"]
BREEDS = ["Ankole", "Boran", "Ankole × Boran", "Ndama", "Brahman croisé"]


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
        pasture = Pasture(rng, lat0, lon0)
        centre = lambda f: (f[0] + PHOTO[0] * f[2] / 2, f[1] + PHOTO[1] * f[2] / 2)  # centre d'une photo (terrain)

        # 4 missions mensuelles : les mêmes 2 animaux manqués deux fois de suite → « prioritaire »
        plan = [(120, {"KAS-012"}, 1), (90, {"KAS-031"}, 2), (60, {"KAS-007", "KAS-019"}, 1),
                (30, {"KAS-007", "KAS-019", "KAS-040"}, 2)]
        for k, (days, missed, unknown) in enumerate(plan):
            day = today - timedelta(days=days)
            mission = Mission.objects.create(farm=farm, name=f"Recensement {MONTHS[day.month - 1]} {day.year}",
                                             type="recensement", date=day, status="terminee")
            seen = [c for c in mission.expected_cows().order_by("tag") if c.tag not in missed] + [None] * unknown
            positions = pasture.herd(len(seen))
            scene = pasture.scene(positions, [COATS[(c.id if c else n) % 4] for n, c in enumerate(seen)])
            shots = []
            for n, (photo, lat, lon, frame) in enumerate(pasture.flight(scene)):
                media = Media(mission=mission, kind="image", lat=lat, lon=lon, altitude=ALTITUDE, yaw=0, pitch=-90)
                media.file.save(f"demo_{k}_{n}.jpg", ContentFile(photo), save=False)
                media.annotated.save(f"demo_{k}_{n}_a.jpg", ContentFile(photo), save=False)
                media.save()
                shots.append((media, cv2.imdecode(np.frombuffer(photo, np.uint8), cv2.IMREAD_COLOR), frame))
            observations = []
            for n, (c, (x, y)) in enumerate(zip(seen, positions)):
                # photo où l'animal est le plus central ; boîte et vignette prises dans cette photo
                media, img, (x0, y0, scale) = min(shots, key=lambda s: math.dist((x, y), centre(s[2])))
                u, v = (x - x0) / scale, (y - y0) / scale
                lat, lon = pasture.to_latlon(x + rng.normal(0, 10), y + rng.normal(0, 10))  # ≈ 1 m d'erreur
                o = Observation(media=media, cow=c, bbox=[u - 13, v - 13, u + 13, v + 13],
                                confidence=round(float(rng.uniform(0.6, 0.97)), 2), lat=lat, lon=lon,
                                loc_confidence="estimee")
                crop = img[max(int(v) - 24, 0):int(v) + 24, max(int(u) - 24, 0):int(u) + 24]
                crop = cv2.resize(crop, (96, 96), interpolation=cv2.INTER_CUBIC)
                o.crop.save(f"demo_{k}_{n}.jpg", ContentFile(cv2.imencode(".jpg", crop)[1].tobytes()), save=False)
                observations.append(o)
            Observation.objects.bulk_create(observations)
            orthophoto.build(mission, refine=False)  # géométrie de prise de vue exacte : pas de recalage
            mission.detected_count = len(seen)
            mission.save()
            audit.run(mission)
            if k >= 2:
                certificate.issue(mission)
        # les alertes des vols précédents ont été traitées par l'éleveur
        Alert.objects.filter(mission__farm=farm).exclude(mission=mission).update(resolved=True)
        self.stdout.write(self.style.SUCCESS(
            f"Démo prête : identifiant « {username} », mot de passe « {password} » — {active.count()} bovins actifs, 4 missions."))
