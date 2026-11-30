import uuid
from decimal import Decimal
from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeBoundary, RangeOperators
from django.db import models
from django.db.models import F, Func, Q

def booking_number():
    return f"R-{uuid.uuid4().hex[:16].upper()}"

class TsTzRange(Func):
    function = "TSTZRANGE"
    output_field = DateTimeRangeField()

class Rental(models.Model):
    class Status(models.TextChoices):
        RESERVED = "RESERVED", "Reserved"
        ACTIVE = "ACTIVE", "Active"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"
    booking_number = models.CharField(max_length=20, unique=True, default=booking_number, editable=False)
    customer = models.ForeignKey("customers.Customer", on_delete=models.PROTECT, related_name="rentals")
    vehicle = models.ForeignKey("vehicles.Vehicle", on_delete=models.PROTECT, related_name="rentals")
    booking_date = models.DateTimeField(auto_now_add=True)
    rental_start_datetime = models.DateTimeField()
    allocation_start_datetime = models.DateTimeField()
    expected_return_datetime = models.DateTimeField()
    actual_start_datetime = models.DateTimeField(null=True, blank=True)
    actual_return_datetime = models.DateTimeField(null=True, blank=True)
    start_odometer = models.PositiveIntegerField(null=True, blank=True)
    return_odometer = models.PositiveIntegerField(null=True, blank=True)
    total_price = models.DecimalField(max_digits=12, decimal_places=2)
    amount_paid = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.RESERVED)
    notes = models.TextField(blank=True)
    attention_required = models.BooleanField(default=False)
    attention_note = models.CharField(max_length=250, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_rentals")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=Q(expected_return_datetime__gt=F("allocation_start_datetime")), name="rental_valid_window"),
            models.CheckConstraint(condition=Q(total_price__gte=0, amount_paid__gte=0), name="rental_nonnegative_money"),
            ExclusionConstraint(
                name="rental_no_vehicle_overlap",
                expressions=[("vehicle", RangeOperators.EQUAL), (TsTzRange("allocation_start_datetime", "expected_return_datetime", RangeBoundary()), RangeOperators.OVERLAPS)],
                condition=Q(status__in=["RESERVED", "ACTIVE"]),
            ),
        ]
        indexes = [models.Index(fields=["vehicle", "status", "expected_return_datetime"]),
                   models.Index(fields=["status", "expected_return_datetime"]),
                   models.Index(fields=["customer", "created_at"])]

    @property
    def total_amount(self):
        extension_amount = sum((x.additional_amount for x in self.extensions.all()), Decimal("0.00"))
        try:
            rental_return = self.return_record
            return_amount = rental_return.late_fee + rental_return.additional_charge
        except RentalReturn.DoesNotExist:
            return_amount = Decimal("0.00")
        return self.total_price + extension_amount + return_amount

    @property
    def balance_amount(self):
        return self.total_amount - self.amount_paid

class RentalExtension(models.Model):
    rental = models.ForeignKey(Rental, on_delete=models.PROTECT, related_name="extensions")
    previous_return_datetime = models.DateTimeField()
    new_return_datetime = models.DateTimeField()
    additional_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    reason = models.TextField(blank=True)
    extended_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["created_at"]

class RentalReturn(models.Model):
    class NextState(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Available"
        SERVICE = "SERVICE", "Service"
        UNAVAILABLE = "UNAVAILABLE", "Unavailable"
    rental = models.OneToOneField(Rental, on_delete=models.PROTECT, related_name="return_record")
    actual_return_datetime = models.DateTimeField()
    ending_odometer = models.PositiveIntegerField()
    late_fee = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    additional_charge = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    notes = models.TextField(blank=True)
    next_vehicle_state = models.CharField(max_length=12, choices=NextState.choices, default=NextState.AVAILABLE)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
