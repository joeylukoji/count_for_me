from django.urls import path

from . import views

urlpatterns = [
    path("farms/<int:pk>/dashboard/", views.dashboard),
    path("farms/<int:pk>/map/", views.farm_map),
]
