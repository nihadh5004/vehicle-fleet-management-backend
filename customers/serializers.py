from rest_framework import serializers
from .models import Customer

class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = "__all__"
    def validate_phone(self, value):
        normalized = "".join(ch for ch in value if ch.isdigit() or ch == "+")
        if len(normalized.replace("+", "")) < 10:
            raise serializers.ValidationError("Enter a valid phone number.")
        return normalized

