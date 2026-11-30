from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

class Vehicle(models.Model):
    class Type(models.TextChoices):
        CAR = "CAR", "Car"
        BIKE = "BIKE", "Bike"
        SCOOTER = "SCOOTER", "Scooter"
        VAN = "VAN", "Van"
        OTHER = "OTHER", "Other"
    class Fuel(models.TextChoices):
        PETROL = "PETROL", "Petrol"
        DIESEL = "DIESEL", "Diesel"
        ELECTRIC = "ELECTRIC", "Electric"
        HYBRID = "HYBRID", "Hybrid"
        CNG = "CNG", "CNG"
        OTHER = "OTHER", "Other"
    class Transmission(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        AUTOMATIC = "AUTOMATIC", "Automatic"
        OTHER = "OTHER", "Other"
    class State(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Available"
        SERVICE = "SERVICE", "Service"
        UNAVAILABLE = "UNAVAILABLE", "Unavailable"
        RETIRED = "RETIRED", "Retired"
    registration_number = models.CharField(max_length=32, unique=True)
    vehicle_type = models.CharField(max_length=12, choices=Type.choices)
    manufacturer = models.CharField(max_length=100)
    model = models.CharField(max_length=100)
    variant = models.CharField(max_length=100, blank=True)
    color = models.CharField(max_length=40, blank=True)
    manufacturing_year = models.PositiveSmallIntegerField(validators=[MinValueValidator(1900), MaxValueValidator(2100)])
    fuel_type = models.CharField(max_length=12, choices=Fuel.choices)
    transmission_type = models.CharField(max_length=12, choices=Transmission.choices)
    current_odometer = models.PositiveIntegerField(default=0)
    operational_state = models.CharField(max_length=12, choices=State.choices, default=State.AVAILABLE)
    purchase_date = models.DateField(null=True, blank=True)
    purchase_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    insurance_expiry_date = models.DateField(null=True, blank=True)
    pollution_expiry_date = models.DateField(null=True, blank=True)
    registration_expiry_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ["registration_number"]
        indexes = [models.Index(fields=["operational_state", "vehicle_type"]), models.Index(fields=["manufacturer", "model"])]

    def save(self, *args, **kwargs):
        self.registration_number = "".join(self.registration_number.upper().split())
        super().save(*args, **kwargs)

    def __str__(self):
        return self.registration_number

