from rest_framework import serializers
from .models import Alert, Cow, Farm, Media, Mission, Observation

IMG = {"jpg", "jpeg", "png"}
VID = {"mp4", "mov"}


def S(m, **extra):
    meta = type("Meta", (), {"model": m, "fields": "__all__", "read_only_fields": extra.pop("ro", ())})
    return type(f"{m.__name__}Serializer", (serializers.ModelSerializer,), {"Meta": meta, **extra})


def validate_file(self, f):
    ext = f.name.rsplit(".", 1)[-1].lower()
    if ext not in IMG | VID:
        raise serializers.ValidationError("Format non pris en charge (JPG, JPEG, PNG, MP4, MOV).")
    if f.size > 2 * 1024 ** 3:
        raise serializers.ValidationError("Fichier trop volumineux.")
    return f


def media_validate(self, attrs):
    if "file" in attrs:
        attrs["kind"] = "video" if attrs["file"].name.rsplit(".", 1)[-1].lower() in VID else "image"
    return attrs


def validate_mission(self, mission):
    if mission.farm.user_id != self.context["request"].user.id:
        raise serializers.ValidationError("Mission non autorisée.")
    return mission


def validate_farm(self, farm):
    if farm.user_id != self.context["request"].user.id:
        raise serializers.ValidationError("Exploitation non autorisée.")
    return farm


FarmS = S(Farm, ro=("user",))
CowS = S(Cow, ro=("id_status",), validate_farm=validate_farm)
MissionS = S(Mission, ro=("status", "detected_count"), validate_farm=validate_farm)
MediaS = S(Media, ro=("annotated", "kind"), validate_file=validate_file, validate=media_validate, validate_mission=validate_mission)
ObservationS = S(Observation)
AlertS = S(Alert)
