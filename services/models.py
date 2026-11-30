from django.conf import settings
from django.db import models
from django.db.models import Q

class ServiceRecord(models.Model):
    class Type(models.TextChoices):
        ROUTINE = "ROUTINE", "Routine"
        REPAIR = "REPAIR", "Repair"
        INSPECTION = "INSPECTION", "Inspection"
        OTHER = "OTHER", "Other"
    vehicle = models.ForeignKey("vehicles.Vehicle", on_delete=models.PROTECT, related_name="services")
    expense = models.OneToOneField("expenses.Expense", on_delete=models.PROTECT, related_name="service_record")
    service_date = models.DateField()
    service_type = models.CharField(max_length=16, choices=Type.choices)
    work_done = models.TextField()
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ["-service_date", "-id"]
        constraints = [models.CheckConstraint(condition=Q(total_amount__gte=0), name="service_nonnegative_total_amount")]
        indexes = [models.Index(fields=["vehicle", "service_date"])]
