from rest_framework import serializers

from common.views import owned_by_request_user
from .models import Alert, Media, Mission, Observation

IMAGE_EXT, VIDEO_EXT = {"jpg", "jpeg", "png"}, {"mp4", "mov"}
MAX_UPLOAD = 2 * 1024 ** 3


class MissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Mission
        exclude = ("certificate",)
        read_only_fields = ("status", "detected_count", "certificate_hash", "orthophoto", "orthophoto_bounds")

    validate_farm = owned_by_request_user("user")


class MediaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Media
        fields = "__all__"
        read_only_fields = ("annotated", "kind", "footprint")

    validate_mission = owned_by_request_user("farm__user")

    def validate_file(self, f):
        if f.name.rsplit(".", 1)[-1].lower() not in IMAGE_EXT | VIDEO_EXT:
            raise serializers.ValidationError("Format non pris en charge (JPG, JPEG, PNG, MP4, MOV).")
        if f.size > MAX_UPLOAD:
            raise serializers.ValidationError("Fichier trop volumineux (2 Go max).")
        return f

    def validate(self, attrs):
        if "file" in attrs:
            attrs["kind"] = "video" if attrs["file"].name.rsplit(".", 1)[-1].lower() in VIDEO_EXT else "image"
        return attrs


class ObservationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Observation
        fields = "__all__"


class AlertSerializer(serializers.ModelSerializer):
    cow_tag = serializers.CharField(source="cow.tag", default=None, read_only=True)
    mission_name = serializers.CharField(source="mission.name", read_only=True)

    class Meta:
        model = Alert
        fields = "__all__"
        read_only_fields = ("mission", "cow", "kind", "level", "message")
