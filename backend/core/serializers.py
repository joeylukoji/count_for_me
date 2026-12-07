from rest_framework import serializers
from .models import Alert, Cow, Farm, Media, Mission, Observation


def S(m):
    return type(f"{m.__name__}Serializer", (serializers.ModelSerializer,), {"Meta": type("Meta", (), {"model": m, "fields": "__all__"})})


FarmS, CowS, MissionS, MediaS, ObservationS, AlertS = map(S, [Farm, Cow, Mission, Media, Observation, Alert])
