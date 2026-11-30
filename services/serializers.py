from rest_framework import serializers
from .models import ServiceRecord

class ServiceRecordSerializer(serializers.ModelSerializer):
    vehicle_registration = serializers.CharField(source="vehicle.registration_number", read_only=True)
    total_amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    class Meta:
        model = ServiceRecord
        fields = ["id", "vehicle", "vehicle_registration", "expense", "service_date", "service_type",
            "work_done", "total_amount", "notes", "created_by", "created_at", "updated_at"]
        read_only_fields = ["expense", "created_by", "created_at", "updated_at"]
