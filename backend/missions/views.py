from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from common.views import OwnedQuerysetMixin, OwnedReadOnlyViewSet, OwnedViewSet
from farms.models import Cow
from .serializers import AlertSerializer, MediaSerializer, MissionSerializer, ObservationSerializer
from .services import analysis, telemetry


class MissionViewSet(OwnedViewSet):
    serializer_class = MissionSerializer
    owner_path = "farm__user"
    filter_fields = ("farm", "status")

    @action(detail=True, methods=["post"])
    def analyze(self, request, pk=None):
        mission = self.get_object()
        if not mission.media.exists():
            return Response({"detail": "Aucun média à analyser"}, status=400)
        analysis.analyze(mission)
        return Response(MissionSerializer(mission).data)

    @action(detail=True, methods=["post"], url_path="accept-suggestions")
    def accept_suggestions(self, request, pk=None):
        return Response({"accepted": analysis.accept_suggestions(self.get_object())})

    @action(detail=True, methods=["post"])
    def telemetry(self, request, pk=None):
        f = request.FILES.get("file")
        if not f:
            return Response({"detail": "Fichier CSV requis"}, status=400)
        return Response({"updated": telemetry.apply_telemetry(self.get_object(), f.read().decode("utf-8-sig"))})


class MediaViewSet(OwnedViewSet):
    serializer_class = MediaSerializer
    owner_path = "mission__farm__user"
    filter_fields = ("mission",)


class ObservationViewSet(OwnedReadOnlyViewSet):
    serializer_class = ObservationSerializer
    owner_path = "media__mission__farm__user"
    filter_fields = ("cow", "media__mission")

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        obs = self.get_object()
        cow_id = request.data.get("cow")
        cow = Cow.objects.filter(id=cow_id, farm=obs.media.mission.farm).first() if cow_id else None
        if cow_id and not cow:
            return Response({"detail": "Bovin inconnu pour cette exploitation"}, status=400)
        return Response(ObservationSerializer(analysis.assign(obs, cow)).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        """{"rejected": true} : pas un bovin ; false : annule."""
        return Response(ObservationSerializer(analysis.reject(self.get_object(), bool(request.data.get("rejected", True)))).data)


class AlertViewSet(OwnedQuerysetMixin, mixins.ListModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """Liste des alertes ; seule la résolution (resolved) est modifiable."""
    serializer_class = AlertSerializer
    owner_path = "mission__farm__user"
    filter_fields = ("mission", "mission__farm", "resolved")
