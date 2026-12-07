from django.urls import path
from rest_framework.authtoken.views import obtain_auth_token

from . import views

urlpatterns = [
    path("auth/login/", obtain_auth_token),
    path("auth/register/", views.register),
    path("halisi/verify/", views.halisi_verify),
]
