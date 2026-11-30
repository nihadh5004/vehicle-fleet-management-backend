from datetime import datetime, time
from decimal import Decimal
from django.utils import timezone
from rest_framework import serializers
from .models import Rental, RentalExtension, RentalReturn

class BookingDateField(serializers.DateField):
    """Expose calendar dates while retaining timestamps for allocation checks."""
    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        return timezone.make_aware(datetime.combine(value, time.min))

    def to_representation(self, value):
        return super().to_representation(timezone.localtime(value).date())

class RentalExtensionSerializer(serializers.ModelSerializer):
    extended_by_name = serializers.CharField(source="extended_by.username", read_only=True)
    class Meta:
        model = RentalExtension
        fields = ["id", "previous_return_datetime", "new_return_datetime", "additional_amount", "reason", "extended_by_name", "created_at"]

class RentalReturnSerializer(serializers.ModelSerializer):
    class Meta:
        model = RentalReturn
        fields = ["actual_return_datetime", "ending_odometer", "late_fee", "additional_charge", "notes", "next_vehicle_state"]

class RentalSerializer(serializers.ModelSerializer):
    rental_start_date = BookingDateField(source="rental_start_datetime")
    expected_return_date = BookingDateField(source="expected_return_datetime")
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    customer_phone = serializers.CharField(source="customer.phone", read_only=True)
    vehicle_registration = serializers.CharField(source="vehicle.registration_number", read_only=True)
    total_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    balance_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    extensions = RentalExtensionSerializer(many=True, read_only=True)
    return_record = RentalReturnSerializer(read_only=True)
    class Meta:
        model = Rental
        fields = ["id", "booking_number", "customer", "customer_name", "customer_phone", "vehicle", "vehicle_registration",
            "booking_date", "rental_start_date", "expected_return_date", "rental_start_datetime", "expected_return_datetime", "actual_start_datetime", "actual_return_datetime",
            "start_odometer", "return_odometer", "total_price",
            "amount_paid", "total_amount", "balance_amount", "status",
            "notes", "attention_required", "attention_note", "created_by", "created_at", "updated_at", "extensions", "return_record"]
        read_only_fields = ["booking_number", "booking_date", "actual_start_datetime", "actual_return_datetime",
            "rental_start_datetime", "expected_return_datetime",
            "start_odometer", "return_odometer", "total_amount", "balance_amount", "status", "attention_required", "attention_note", "created_by", "created_at", "updated_at"]
    def validate(self, attrs):
        if self.instance:
            raise serializers.ValidationError("Use rental actions to change a booking.")
        for field in ("total_price", "amount_paid"):
            if attrs.get(field, Decimal("0")) < 0:
                raise serializers.ValidationError({field: "Cannot be negative."})
        if attrs["rental_start_datetime"] >= attrs["expected_return_datetime"]:
            raise serializers.ValidationError({"expected_return_date": "Must be after the start date."})
        return attrs

class StartSerializer(serializers.Serializer):
    start_datetime = serializers.DateTimeField()
    start_odometer = serializers.IntegerField(min_value=0)

class ExtendSerializer(serializers.Serializer):
    new_return_datetime = serializers.DateTimeField()
    additional_amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    reason = serializers.CharField(required=False, allow_blank=True, default="")

class ReturnSerializer(serializers.Serializer):
    actual_return_datetime = serializers.DateTimeField()
    ending_odometer = serializers.IntegerField(min_value=0)
    late_fee = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, default=0)
    additional_charge = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, default=0)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    next_vehicle_state = serializers.ChoiceField(choices=RentalReturn.NextState.choices, default=RentalReturn.NextState.AVAILABLE)
