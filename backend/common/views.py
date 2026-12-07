"""Accès aux données cloisonné par propriétaire : chaque utilisateur ne voit que ses exploitations
et tout ce qui en dépend. Chaque ViewSet déclare le chemin vers l'utilisateur et ses filtres."""
from rest_framework import serializers, viewsets


class OwnedQuerysetMixin:
    owner_path = "user"  # chemin ORM vers l'utilisateur propriétaire
    filter_fields = ()  # paramètres de requête acceptés comme filtres exacts

    def get_queryset(self):
        qs = self.serializer_class.Meta.model.objects.filter(**{self.owner_path: self.request.user}).order_by("-id")
        for f in self.filter_fields:
            if (v := self.request.query_params.get(f)) not in (None, ""):
                qs = qs.filter(**{f: {"true": True, "false": False}.get(v, v)})
        return qs


class OwnedViewSet(OwnedQuerysetMixin, viewsets.ModelViewSet):
    pass


class OwnedReadOnlyViewSet(OwnedQuerysetMixin, viewsets.ReadOnlyModelViewSet):
    pass


def owned_by_request_user(path):
    """Validateur de champ : l'objet référencé (exploitation, mission) doit appartenir à l'utilisateur."""
    def validate(self, obj):
        target = obj
        for part in path.split("__"):
            target = getattr(target, part)
        if target != self.context["request"].user:
            raise serializers.ValidationError("Accès non autorisé.")
        return obj
    return validate
