from rest_framework import serializers
from .models import Expense

class ExpenseSerializer(serializers.ModelSerializer):
    vehicle_registration = serializers.CharField(source="vehicle.registration_number", read_only=True)
    class Meta:
        model = Expense
        fields = ["id", "vehicle", "vehicle_registration", "expense_type", "amount", "expense_date",
            "description", "created_by", "created_at", "updated_at"]
        read_only_fields = ["created_by", "created_at", "updated_at"]
    def validate_amount(self, value):
        if value < 0:
            raise serializers.ValidationError("Cannot be negative.")
        return value
