from django.contrib.auth.models import User
from rest_framework import permissions
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from . import halisi


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def register(request):
    username, password = request.data.get("username"), request.data.get("password")
    if not username or not password or User.objects.filter(username=username).exists():
        return Response({"detail": "Identifiants invalides ou déjà utilisés"}, status=400)
    user = User.objects.create_user(username, password=password)
    return Response({"token": Token.objects.create(user=user).key})


@api_view(["POST"])
def halisi_verify(request):
    return Response(halisi.verify_operator(request.data))
