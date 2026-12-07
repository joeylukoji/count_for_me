from django.db.models import Max
from rest_framework import viewsets
from rest_framework.decorators import action, api_view
from rest_framework.response import Response
from . import halisi, serializers as s, services
from .models import Alert, Cow, Farm, Media, Mission, Observation


def VS(model, ser, filt=()):
    def get_queryset(self):
        qs = model.objects.all().order_by("-id")
        for f in filt:
            if v := self.request.query_params.get(f):
                qs = qs.filter(**{f: v})
        return qs
    return type(f"{model.__name__}VS", (viewsets.ModelViewSet,), {"serializer_class": ser, "get_queryset": get_queryset})


FarmVS = VS(Farm, s.FarmS)
CowVS = VS(Cow, s.CowS, ["farm"])
MediaVS = VS(Media, s.MediaS, ["mission"])
ObservationVS = VS(Observation, s.ObservationS, ["cow", "media__mission"])
AlertVS = VS(Alert, s.AlertS, ["mission"])


class MissionVS(VS(Mission, s.MissionS, ["farm"])):
    @action(detail=True, methods=["post"])
    def analyze(self, request, pk=None):
        return Response(services.analyze_mission(self.get_object()))

    @action(detail=True)
    def report(self, request, pk=None):
        return Response(services.report(self.get_object()))


@api_view(["GET"])
def dashboard(request):
    last = Mission.objects.order_by("-id").first()
    return Response({"cows": Cow.objects.count(), "missions": Mission.objects.count(),
                     "alerts": Alert.objects.filter(resolved=False).count(),
                     "last_mission": services.report(last) if last else None})


@api_view(["GET"])
def last_positions(request):
    """Dernière position observée par bovin identifié + détections non identifiées."""
    out = []
    for c in Cow.objects.annotate(last=Max("observations__id")).exclude(last=None):
        o = Observation.objects.get(id=c.last)
        out.append({"cow": c.id, "tag": c.tag, "lat": o.lat, "lon": o.lon, "at": o.observed_at, "loc": o.loc_confidence})
    unk = Observation.objects.filter(cow=None).exclude(lat=None).values("lat", "lon", "observed_at", "loc_confidence")[:500]
    return Response({"cows": out, "unidentified": list(unk)})


@api_view(["POST"])
def halisi_verify(request):
    return Response(halisi.verify_operator(request.data))
