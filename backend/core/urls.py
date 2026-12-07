from django.urls import path
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework.routers import DefaultRouter
from . import views as v

r = DefaultRouter()
for name, vs in [("farms", v.FarmVS), ("cows", v.CowVS), ("missions", v.MissionVS), ("media", v.MediaVS),
                 ("observations", v.ObservationVS), ("alerts", v.AlertVS)]:
    r.register(name, vs, basename=name)
urlpatterns = r.urls + [path("auth/login/", obtain_auth_token), path("auth/register/", v.register),
                        path("dashboard/", v.dashboard), path("positions/", v.last_positions),
                        path("halisi/verify/", v.halisi_verify)]
