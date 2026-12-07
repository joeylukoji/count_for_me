from rest_framework import serializers

from analytics import calculators
from common.views import owned_by_request_user
from .models import Cow, Farm


class FarmSerializer(serializers.ModelSerializer):
    class Meta:
        model = Farm
        fields = "__all__"
        read_only_fields = ("user",)

    def validate_prices(self, prices):
        unknown = set(prices) - set(calculators.CATEGORIES)
        if unknown:
            raise serializers.ValidationError(f"Catégories inconnues : {', '.join(sorted(unknown))}")
        return prices


class CowSerializer(serializers.ModelSerializer):
    age = serializers.FloatField(read_only=True)
    category = serializers.CharField(read_only=True)
    ubt = serializers.SerializerMethodField()

    class Meta:
        model = Cow
        fields = "__all__"
        read_only_fields = ("id_status",)

    validate_farm = owned_by_request_user("user")

    def get_ubt(self, cow):
        return calculators.UBT[cow.category]

    def validate(self, attrs):
        if attrs.get("status", "actif") != "actif" and not attrs.get("exit_date") and not getattr(self.instance, "exit_date", None):
            from datetime import date
            attrs["exit_date"] = date.today()
        if attrs.get("status") == "actif":
            attrs["exit_date"] = None
        return attrs
