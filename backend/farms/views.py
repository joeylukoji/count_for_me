from django.http import HttpResponse
from rest_framework.decorators import action
from rest_framework.response import Response

from common.views import OwnedViewSet
from .models import Farm
from .serializers import CowSerializer, FarmSerializer
from .services import registry_csv


class FarmViewSet(OwnedViewSet):
    serializer_class = FarmSerializer

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=True, methods=["get", "post"], url_path="registry")
    def registry(self, request, pk=None):
        """GET : export CSV du registre ; POST (fichier « file ») : import CSV."""
        farm = self.get_object()
        if request.method == "GET":
            resp = HttpResponse(registry_csv.export_csv(farm.cows.order_by("tag")), content_type="text/csv")
            resp["Content-Disposition"] = f'attachment; filename="registre_{farm.id}.csv"'
            return resp
        f = request.FILES.get("file")
        if not f:
            return Response({"detail": "Fichier CSV requis"}, status=400)
        return Response(registry_csv.import_csv(farm, f.read().decode("utf-8-sig")))


class CowViewSet(OwnedViewSet):
    serializer_class = CowSerializer
    owner_path = "farm__user"
    filter_fields = ("farm", "status")
