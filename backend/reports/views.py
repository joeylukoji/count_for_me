from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from rest_framework import permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from missions.models import Mission
from . import certificate
from .builder import report


def _owned_mission(request, pk):
    return get_object_or_404(Mission, pk=pk, farm__user=request.user)


def verify_url(h):
    return f"{settings.PUBLIC_WEB_URL}/verify/{h}"


@api_view(["GET"])
def mission_report(request, pk):
    """JSON, ou HTML imprimable avec ?export=html."""
    mission = _owned_mission(request, pk)
    data = report(mission)
    if request.query_params.get("export") != "html":
        return Response(data)
    qr = certificate.qr_svg(verify_url(mission.certificate_hash)) if mission.certificate_hash else None
    return HttpResponse(render_to_string("reports/report.html", {"r": data, "qr": qr,
                                                                "verify_url": verify_url(mission.certificate_hash)}))


@api_view(["POST"])
def certify(request, pk):
    mission = _owned_mission(request, pk)
    if mission.status != "terminee":
        return Response({"detail": "Seule une mission terminée peut être certifiée"}, status=400)
    h = certificate.issue(mission)
    return Response({"hash": h, "url": verify_url(h)})


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def public_verify(request, h):
    mission = Mission.objects.filter(certificate_hash=h).first()
    if not mission:
        return Response({"valid": False, "detail": "Certificat inconnu"}, status=404)
    return Response(certificate.verify(mission))
