from django.urls import path
from rest_framework.routers import DefaultRouter
from . import views as v

r = DefaultRouter()
for name, vs in [("farms", v.FarmVS), ("cows", v.CowVS), ("missions", v.MissionVS), ("media", v.MediaVS),
                 ("observations", v.ObservationVS), ("alerts", v.AlertVS)]:
    r.register(name, vs, basename=name)
urlpatterns = r.urls + [path("dashboard/", v.dashboard), path("positions/", v.last_positions),
                        path("halisi/verify/", v.halisi_verify)]
