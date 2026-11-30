from rest_framework import serializers
from .models import Vehicle

class VehicleSerializer(serializers.ModelSerializer):
    status = serializers.SerializerMethodField()
    class Meta:
        model = Vehicle
        fields = "__all__"
    def get_status(self, obj):
        if obj.operational_state != Vehicle.State.AVAILABLE:
            return obj.operational_state
        if getattr(obj, "has_active", False):
            return "RENTED"
        if getattr(obj, "has_current_reservation", False):
            return "RESERVED"
        return "AVAILABLE"
    def validate_registration_number(self, value):
        normalized = "".join(value.upper().split())
        qs = Vehicle.objects.filter(registration_number=normalized)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A vehicle with this registration number already exists.")
        return normalized
    def validate(self, attrs):
        if self.instance and "operational_state" in attrs and attrs["operational_state"] != Vehicle.State.AVAILABLE:
            from rentals.models import Rental
            if Rental.objects.filter(vehicle=self.instance, status=Rental.Status.ACTIVE).exists():
                raise serializers.ValidationError({"operational_state": "Return the active rental first."})
        return attrs
