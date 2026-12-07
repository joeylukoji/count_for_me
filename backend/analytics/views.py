from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.response import Response

from farms.models import Farm
from . import services


def _farm(request, pk):
    return get_object_or_404(Farm, pk=pk, user=request.user)


@api_view(["GET"])
def dashboard(request, pk):
    return Response(services.dashboard(_farm(request, pk)))


@api_view(["GET"])
def farm_map(request, pk):
    return Response(services.map_data(_farm(request, pk)))
