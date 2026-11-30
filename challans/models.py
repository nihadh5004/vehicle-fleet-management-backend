from django.db import models
from django.db.models import Q
from common.uploads import document_path, validate_document

class Challan(models.Model):
    class PaymentStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PAID = "PAID", "Paid"
        DISPUTED = "DISPUTED", "Disputed"
    vehicle = models.ForeignKey("vehicles.Vehicle", on_delete=models.PROTECT, related_name="challans")
    rental = models.ForeignKey("rentals.Rental", on_delete=models.PROTECT, null=True, blank=True, related_name="challans")
    customer = models.ForeignKey("customers.Customer", on_delete=models.PROTECT, null=True, blank=True, related_name="challans")
    challan_number = models.CharField(max_length=100, blank=True)
    challan_date = models.DateField()
    location = models.CharField(max_length=200, blank=True)
    violation_type = models.CharField(max_length=160, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_status = models.CharField(max_length=12, choices=PaymentStatus.choices, default=PaymentStatus.PENDING)
    paid_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    document = models.FileField(upload_to=document_path, validators=[validate_document], blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ["-challan_date", "-id"]
        constraints = [models.CheckConstraint(condition=Q(amount__gte=0), name="challan_nonnegative_amount")]
        indexes = [models.Index(fields=["vehicle", "challan_date"]), models.Index(fields=["payment_status", "challan_date"])]

