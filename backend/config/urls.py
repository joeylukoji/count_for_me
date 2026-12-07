from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from farms.views import CowViewSet, FarmViewSet
from missions.views import AlertViewSet, MediaViewSet, MissionViewSet, ObservationViewSet

router = DefaultRouter()
router.register("farms", FarmViewSet, basename="farms")
router.register("cows", CowViewSet, basename="cows")
router.register("missions", MissionViewSet, basename="missions")
router.register("media", MediaViewSet, basename="media")
router.register("observations", ObservationViewSet, basename="observations")
router.register("alerts", AlertViewSet, basename="alerts")

api = router.urls + [path("", include(m)) for m in ("accounts.urls", "analytics.urls", "reports.urls")]
urlpatterns = [path("admin/", admin.site.urls), path("api/", include(api))] + \
    static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
