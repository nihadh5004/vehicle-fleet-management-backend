from datetime import timedelta
from decimal import Decimal
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from vehicles.models import Vehicle
from .models import Rental, RentalExtension, RentalReturn

class BookingConflict(ValidationError):
    status_code = 409
    default_detail = "The vehicle is not available for this period."

def _overlap(vehicle, start, end, exclude_id=None):
    qs = Rental.objects.filter(vehicle=vehicle, status__in=[Rental.Status.RESERVED, Rental.Status.ACTIVE],
                               allocation_start_datetime__lt=end, expected_return_datetime__gt=start)
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    return qs.exists()

def _overdue_active(vehicle, exclude_id=None):
    qs = Rental.objects.filter(vehicle=vehicle, status=Rental.Status.ACTIVE, expected_return_datetime__lt=timezone.now())
    if exclude_id:
        qs = qs.exclude(pk=exclude_id)
    return qs.exists()

def _validate_window(start, end):
    if not start or not end or timezone.is_naive(start) or timezone.is_naive(end) or start >= end:
        raise ValidationError({"expected_return_datetime": "Provide timezone-aware dates with end after start."})

def create_booking(data, actor):
    _validate_window(data["rental_start_datetime"], data["expected_return_datetime"])
    if timezone.localtime(data["rental_start_datetime"]).date() < timezone.localdate():
        raise ValidationError({"rental_start_date": "Cannot create a past booking."})
    try:
        with transaction.atomic():
            vehicle = Vehicle.objects.select_for_update().get(pk=data["vehicle"].pk)
            if vehicle.operational_state != Vehicle.State.AVAILABLE:
                raise BookingConflict("Vehicle is not operationally available.")
            if _overdue_active(vehicle) or _overlap(vehicle, data["rental_start_datetime"], data["expected_return_datetime"]):
                raise BookingConflict()
            return Rental.objects.create(**data, allocation_start_datetime=data["rental_start_datetime"], created_by=actor)
    except IntegrityError as error:
        raise BookingConflict() from error

def start_rental(rental_id, *, start_datetime, start_odometer):
    if not start_datetime or timezone.is_naive(start_datetime):
        raise ValidationError({"start_datetime": "Timezone-aware start datetime is required."})
    with transaction.atomic():
        vehicle_id = Rental.objects.only("vehicle_id").get(pk=rental_id).vehicle_id
        vehicle = Vehicle.objects.select_for_update().get(pk=vehicle_id)
        rental = Rental.objects.select_for_update().get(pk=rental_id)
        if rental.status != Rental.Status.RESERVED:
            raise ValidationError("Only reserved rentals can be started.")
        if vehicle.operational_state != Vehicle.State.AVAILABLE:
            raise BookingConflict("Vehicle is not operationally available.")
        if start_datetime < rental.rental_start_datetime or start_datetime >= rental.expected_return_datetime:
            raise ValidationError({"start_datetime": "Start must be within the reserved period. Reschedule an early pickup first."})
        if start_datetime > timezone.now() + timedelta(minutes=5):
            raise ValidationError({"start_datetime": "Cannot record a future pickup."})
        if start_odometer < vehicle.current_odometer:
            raise ValidationError({"start_odometer": "Cannot be below the vehicle's current odometer."})
        if Rental.objects.filter(vehicle=vehicle, status=Rental.Status.ACTIVE).exclude(pk=rental.pk).exists():
            raise BookingConflict("Another rental is active for this vehicle.")
        rental.actual_start_datetime = start_datetime
        rental.start_odometer = start_odometer
        rental.status = Rental.Status.ACTIVE
        rental.save(update_fields=["actual_start_datetime", "start_odometer", "status", "updated_at"])
        vehicle.current_odometer = start_odometer
        vehicle.save(update_fields=["current_odometer", "updated_at"])
        return rental

def extend_rental(rental_id, *, new_return_datetime, additional_amount, reason, actor):
    try:
        with transaction.atomic():
            vehicle_id = Rental.objects.only("vehicle_id").get(pk=rental_id).vehicle_id
            vehicle = Vehicle.objects.select_for_update().get(pk=vehicle_id)
            rental = Rental.objects.select_for_update().get(pk=rental_id)
            if rental.status != Rental.Status.ACTIVE:
                raise ValidationError("Only active rentals can be extended.")
            if not new_return_datetime or timezone.is_naive(new_return_datetime) or new_return_datetime <= rental.expected_return_datetime:
                raise ValidationError({"new_return_datetime": "Must be later than the current expected return."})
            if additional_amount < 0:
                raise ValidationError({"additional_amount": "Cannot be negative."})
            if _overlap(vehicle, rental.expected_return_datetime, new_return_datetime, rental.pk):
                raise BookingConflict("A future booking conflicts with this extension.")
            extension = RentalExtension.objects.create(rental=rental, previous_return_datetime=rental.expected_return_datetime,
                new_return_datetime=new_return_datetime, additional_amount=additional_amount, reason=reason, extended_by=actor)
            rental.expected_return_datetime = new_return_datetime
            rental.save(update_fields=["expected_return_datetime", "updated_at"])
            return extension
    except IntegrityError as error:
        raise BookingConflict() from error

def complete_rental(rental_id, *, actual_return_datetime, ending_odometer, late_fee, additional_charge, notes, next_vehicle_state, actor):
    if not actual_return_datetime or timezone.is_naive(actual_return_datetime):
        raise ValidationError({"actual_return_datetime": "Timezone-aware return datetime is required."})
    with transaction.atomic():
        vehicle_id = Rental.objects.only("vehicle_id").get(pk=rental_id).vehicle_id
        vehicle = Vehicle.objects.select_for_update().get(pk=vehicle_id)
        rental = Rental.objects.select_for_update().get(pk=rental_id)
        if rental.status != Rental.Status.ACTIVE:
            raise ValidationError("Only active rentals can be returned.")
        if actual_return_datetime < rental.actual_start_datetime or actual_return_datetime > timezone.now() + timedelta(minutes=5):
            raise ValidationError({"actual_return_datetime": "Return must be after pickup and cannot be in the future."})
        if ending_odometer < (rental.start_odometer or 0) or ending_odometer < vehicle.current_odometer:
            raise ValidationError({"ending_odometer": "Cannot be below the recorded odometer."})
        if late_fee < 0 or additional_charge < 0:
            raise ValidationError("Return charges cannot be negative.")
        record = RentalReturn.objects.create(rental=rental, actual_return_datetime=actual_return_datetime,
            ending_odometer=ending_odometer, late_fee=late_fee, additional_charge=additional_charge,
            notes=notes, next_vehicle_state=next_vehicle_state, received_by=actor)
        rental.actual_return_datetime = actual_return_datetime
        rental.return_odometer = ending_odometer
        rental.status = Rental.Status.COMPLETED
        rental.save(update_fields=["actual_return_datetime", "return_odometer", "status", "updated_at"])
        vehicle.current_odometer = ending_odometer
        vehicle.operational_state = next_vehicle_state
        vehicle.save(update_fields=["current_odometer", "operational_state", "updated_at"])
        Rental.objects.filter(vehicle=vehicle, status=Rental.Status.RESERVED,
            allocation_start_datetime__lt=actual_return_datetime,
            expected_return_datetime__gt=rental.actual_start_datetime).update(
                attention_required=True,
                attention_note=f"Previous rental {rental.booking_number} returned after this reservation began.")
        return record

def cancel_rental(rental_id):
    with transaction.atomic():
        vehicle_id = Rental.objects.only("vehicle_id").get(pk=rental_id).vehicle_id
        Vehicle.objects.select_for_update().get(pk=vehicle_id)
        rental = Rental.objects.select_for_update().get(pk=rental_id)
        if rental.status != Rental.Status.RESERVED:
            raise ValidationError("Only reserved rentals can be cancelled.")
        rental.status = Rental.Status.CANCELLED
        rental.save(update_fields=["status", "updated_at"])
        return rental
