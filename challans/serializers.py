from rest_framework import serializers
from common.uploads import validate_document
from .models import Challan

class RentalSuggestionSerializer(serializers.Serializer):
    vehicle = serializers.IntegerField(min_value=1)
    challan_date = serializers.DateField(required=False)
    incident_at = serializers.DateTimeField(required=False)

    def validate(self, attrs):
        if "challan_date" not in attrs and "incident_at" not in attrs:
            raise serializers.ValidationError({"challan_date": "Provide the challan date."})
        return attrs

class ChallanSerializer(serializers.ModelSerializer):
    vehicle_registration = serializers.CharField(source="vehicle.registration_number", read_only=True)
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    has_document = serializers.SerializerMethodField()
    document = serializers.FileField(write_only=True, required=False, validators=[validate_document])
    class Meta:
        model = Challan
        fields = ["id", "vehicle", "vehicle_registration", "rental", "customer", "customer_name", "challan_number", "challan_date",
            "location", "violation_type", "amount", "payment_status", "paid_date", "notes", "document",
            "has_document", "created_at", "updated_at"]
    def get_has_document(self, obj):
        return bool(obj.document)
    def validate_amount(self, value):
        if value < 0:
            raise serializers.ValidationError("Cannot be negative.")
        return value
    def validate(self, attrs):
        rental = attrs.get("rental", getattr(self.instance, "rental", None))
        vehicle = attrs.get("vehicle", getattr(self.instance, "vehicle", None))
        customer = attrs.get("customer", getattr(self.instance, "customer", None))
        if rental and (rental.vehicle_id != vehicle.id or (customer and rental.customer_id != customer.id)):
            raise serializers.ValidationError({"rental": "Rental must match the vehicle and customer."})
        if rental and not customer:
            attrs["customer"] = rental.customer
        if attrs.get("payment_status", getattr(self.instance, "payment_status", None)) == Challan.PaymentStatus.PAID and not attrs.get("paid_date", getattr(self.instance, "paid_date", None)):
            raise serializers.ValidationError({"paid_date": "Required when paid."})
        return attrs
