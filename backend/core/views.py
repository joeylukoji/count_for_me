from django.contrib.auth.models import User
from django.db.models import Max
from django.http import HttpResponse
from django.template.loader import render_to_string
from rest_framework import permissions, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response
from . import halisi, serializers as s, services
from .models import Alert, Cow, Farm, Media, Mission, Observation

OWNER = {Farm: "user", Cow: "farm__user", Mission: "farm__user", Media: "mission__farm__user",
         Observation: "media__mission__farm__user", Alert: "mission__farm__user"}


def VS(model, ser, filt=(), readonly=False):
    base = viewsets.ReadOnlyModelViewSet if readonly else viewsets.ModelViewSet

    def get_queryset(self):
        qs = model.objects.filter(**{OWNER[model]: self.request.user}).order_by("-id")
        for f in filt:
            if (v := self.request.query_params.get(f)) is not None:
                qs = qs.filter(**{f: v})
        return qs
    return type(f"{model.__name__}VS", (base,), {"serializer_class": ser, "get_queryset": get_queryset})


class FarmVS(VS(Farm, s.FarmS)):
    def perform_create(self, ser):
        ser.save(user=self.request.user)


CowVS = VS(Cow, s.CowS, ["farm"])
MediaVS = VS(Media, s.MediaS, ["mission"])
AlertVS = VS(Alert, s.AlertS, ["mission", "resolved"])


class ObservationVS(VS(Observation, s.ObservationS, ["cow", "media__mission"], readonly=True)):
    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        obs = self.get_object()
        cid = request.data.get("cow")
        cow = Cow.objects.filter(id=cid, farm=obs.media.mission.farm).first() if cid else None
        if cid and not cow:
            return Response({"detail": "Bovin inconnu pour cette exploitation"}, status=400)
        return Response(s.ObservationS(services.assign(obs, cow)).data)


class MissionVS(VS(Mission, s.MissionS, ["farm"])):
    @action(detail=True, methods=["post"])
    def analyze(self, request, pk=None):
        m = self.get_object()
        if not m.media.exists():
            return Response({"detail": "Aucun média à analyser"}, status=400)
        return Response(services.analyze_mission(m))

    @action(detail=True, methods=["post"])
    def telemetry(self, request, pk=None):
        f = request.FILES.get("file")
        if not f:
            return Response({"detail": "Fichier CSV requis"}, status=400)
        return Response({"updated": services.apply_telemetry(self.get_object(), f.read().decode("utf-8-sig"))})

    @action(detail=True)
    def report(self, request, pk=None):
        r = services.report(self.get_object())
        if request.query_params.get("export") == "html":
            return HttpResponse(render_to_string("report.html", {"r": r}))
        return Response(r)


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def register(request):
    u, p = request.data.get("username"), request.data.get("password")
    if not u or not p or User.objects.filter(username=u).exists():
        return Response({"detail": "Identifiants invalides ou déjà utilisés"}, status=400)
    user = User.objects.create_user(u, password=p)
    return Response({"token": Token.objects.create(user=user).key})


@api_view(["GET"])
def dashboard(request):
    ms = Mission.objects.filter(farm__user=request.user)
    if f := request.query_params.get("farm"):
        ms = ms.filter(farm=f)
    last = ms.order_by("-id").first()
    return Response({"cows": Cow.objects.filter(farm__user=request.user, **({"farm": f} if f else {})).count(),
                     "missions": ms.count(),
                     "alerts": Alert.objects.filter(mission__in=ms, resolved=False).count(),
                     "last_mission": services.report(last) if last else None})


@api_view(["GET"])
def last_positions(request):
    """Dernière position observée par bovin identifié + détections non identifiées de la dernière mission."""
    farm = Farm.objects.filter(user=request.user, id=request.query_params.get("farm")).first()
    if not farm:
        return Response({"cows": [], "unidentified": [], "coverage": [], "boundary": None})
    out = []
    for c in farm.cows.annotate(last=Max("observations__id")).exclude(last=None):
        o = Observation.objects.get(id=c.last)
        out.append({"cow": c.id, "tag": c.tag, "lat": o.lat, "lon": o.lon, "at": o.observed_at,
                    "loc": o.loc_confidence, "mission": o.media.mission.name,
                    "history": list(c.observations.exclude(lat=None).order_by("id").values_list("lat", "lon"))})
    last = farm.missions.order_by("-id").first()
    unk = Observation.objects.filter(media__mission=last, cow=None, duplicate=False).exclude(lat=None) \
        .values("id", "lat", "lon", "observed_at", "loc_confidence") if last else []
    cov = list(Media.objects.filter(mission__farm=farm).exclude(lat=None).values_list("lat", "lon"))
    return Response({"cows": out, "unidentified": list(unk), "coverage": cov, "boundary": farm.boundary})


@api_view(["POST"])
def halisi_verify(request):
    return Response(halisi.verify_operator(request.data))
