from django.urls import path

from . import views

urlpatterns = [
    path("missions/<int:pk>/report/", views.mission_report),
    path("missions/<int:pk>/certify/", views.certify),
    path("public/certificates/<str:h>/", views.public_verify),
]
