from django.conf import settings
from django.db import models
from django.db.models import Q

class Expense(models.Model):
    class Type(models.TextChoices):
        SERVICE = "SERVICE", "Service"
        REPAIR = "REPAIR", "Repair"
        TYRES = "TYRES", "Tyres"
        INSURANCE = "INSURANCE", "Insurance"
        FUEL = "FUEL", "Fuel"
        CLEANING = "CLEANING", "Cleaning"
        ACCESSORIES = "ACCESSORIES", "Accessories"
        REGISTRATION = "REGISTRATION", "Registration"
        FINE = "FINE", "Fine"
        MISC = "MISC", "Miscellaneous"
    vehicle = models.ForeignKey("vehicles.Vehicle", on_delete=models.PROTECT, related_name="expenses")
    expense_type = models.CharField(max_length=16, choices=Type.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    expense_date = models.DateField()
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ["-expense_date", "-id"]
        constraints = [models.CheckConstraint(condition=Q(amount__gte=0), name="expense_nonnegative_amount")]
        indexes = [models.Index(fields=["vehicle", "expense_date"]), models.Index(fields=["expense_type", "expense_date"])]

