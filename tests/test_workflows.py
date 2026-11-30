from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.auth.models import Group
from django.db import close_old_connections, connections
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from challans.models import Challan
from customers.models import Customer
from expenses.models import Expense
from rentals.models import Rental
from rentals.services import BookingConflict, create_booking, start_rental, extend_rental, complete_rental
from vehicles.models import Vehicle


@pytest.fixture
def actor(db):
    user = User.objects.create_user(username="manager", email="manager@example.test", password="safe-password-123")
    user.groups.add(Group.objects.get_or_create(name="Manager")[0])
    return user


@pytest.fixture
def staff(db):
    user = User.objects.create_user(username="staff", email="staff@example.test", password="safe-password-123")
    user.groups.add(Group.objects.get_or_create(name="Staff")[0])
    return user


@pytest.fixture
def vehicle(db):
    return Vehicle.objects.create(registration_number="KA 01 AB 1234", vehicle_type="CAR", manufacturer="Tata", model="Nexon",
        manufacturing_year=2024, fuel_type="PETROL", transmission_type="MANUAL")


@pytest.fixture
def customer(db):
    return Customer.objects.create(name="A Customer", phone="9876543210")


def booking_data(vehicle, customer, start=None, end=None):
    start = start or timezone.now() + timedelta(minutes=2)
    end = end or start + timedelta(days=2)
    return {"vehicle": vehicle, "customer": customer, "rental_start_datetime": start, "expected_return_datetime": end,
        "total_price": Decimal("2000.00"), "amount_paid": Decimal("500.00")}


@pytest.mark.django_db
def test_vehicle_registration_normalization_and_uniqueness(actor, vehicle):
    assert vehicle.registration_number == "KA01AB1234"
    client = APIClient()
    client.force_authenticate(actor)
    response = client.post("/api/vehicles/", {"registration_number": "ka 01 ab 1234", "vehicle_type": "CAR",
        "manufacturer": "Tata", "model": "Nexon", "manufacturing_year": 2024,
        "fuel_type": "PETROL", "transmission_type": "MANUAL"}, format="json")
    assert response.status_code == 400
    assert "registration_number" in response.data


@pytest.mark.django_db
def test_vehicle_creation(actor):
    client = APIClient()
    client.force_authenticate(actor)
    response = client.post("/api/vehicles/", {"registration_number": "DL 01 AA 0001", "vehicle_type": "CAR",
        "manufacturer": "Maruti", "model": "Swift", "manufacturing_year": 2023,
        "fuel_type": "PETROL", "transmission_type": "MANUAL"}, format="json")
    assert response.status_code == 201
    assert response.data["registration_number"] == "DL01AA0001"


@pytest.mark.django_db
def test_booking_overlap_and_adjacent_window(actor, vehicle, customer):
    first = create_booking(booking_data(vehicle, customer), actor)
    with pytest.raises(BookingConflict):
        create_booking(booking_data(vehicle, customer, first.rental_start_datetime + timedelta(hours=1),
            first.expected_return_datetime + timedelta(hours=1)), actor)
    adjacent = create_booking(booking_data(vehicle, customer, first.expected_return_datetime,
        first.expected_return_datetime + timedelta(days=1)), actor)
    assert first.status == Rental.Status.RESERVED
    assert adjacent.pk != first.pk


@pytest.mark.django_db
def test_start_extend_return_and_vehicle_state(actor, vehicle, customer):
    rental = create_booking(booking_data(vehicle, customer), actor)
    start_rental(rental.pk, start_datetime=rental.rental_start_datetime, start_odometer=120)
    rental.refresh_from_db()
    assert rental.status == Rental.Status.ACTIVE
    old_end = rental.expected_return_datetime
    extension = extend_rental(rental.pk, new_return_datetime=old_end + timedelta(days=1),
        additional_amount=Decimal("500"), reason="Customer request", actor=actor)
    assert extension.previous_return_datetime == old_end
    assert rental.extensions.count() == 1
    complete_rental(rental.pk, actual_return_datetime=rental.rental_start_datetime + timedelta(minutes=1),
        ending_odometer=165, late_fee=Decimal("100"), additional_charge=Decimal("50"),
        notes="Needs service", next_vehicle_state=Vehicle.State.SERVICE, actor=actor)
    rental.refresh_from_db()
    vehicle.refresh_from_db()
    assert rental.status == Rental.Status.COMPLETED
    assert rental.total_amount == Decimal("2650.00")
    assert rental.balance_amount == Decimal("2150.00")
    assert vehicle.operational_state == Vehicle.State.SERVICE
    assert vehicle.current_odometer == 165


@pytest.mark.django_db
def test_extension_collision_with_future_booking(actor, vehicle, customer):
    first = create_booking(booking_data(vehicle, customer), actor)
    later = create_booking(booking_data(vehicle, customer, first.expected_return_datetime,
        first.expected_return_datetime + timedelta(days=1)), actor)
    start_rental(first.pk, start_datetime=first.rental_start_datetime, start_odometer=0)
    with pytest.raises(BookingConflict):
        extend_rental(first.pk, new_return_datetime=later.rental_start_datetime + timedelta(hours=1),
            additional_amount=Decimal("100"), reason="", actor=actor)
    first.refresh_from_db()
    assert first.expected_return_datetime == later.rental_start_datetime
    assert first.extensions.count() == 0


@pytest.mark.django_db
def test_availability_search(actor, vehicle, customer):
    rental = create_booking(booking_data(vehicle, customer), actor)
    client = APIClient()
    client.force_authenticate(actor)
    response = client.get("/api/vehicles/available/", {"start": rental.rental_start_datetime.isoformat(),
        "end": rental.expected_return_datetime.isoformat()})
    assert response.status_code == 200
    assert response.data["count"] == 0
    response = client.get("/api/vehicles/available/", {"start": rental.expected_return_datetime.isoformat(),
        "end": (rental.expected_return_datetime + timedelta(days=1)).isoformat()})
    assert response.data["count"] == 1


@pytest.mark.django_db
def test_expense_challan_service_and_permissions(actor, staff, vehicle, customer):
    manager = APIClient()
    manager.force_authenticate(actor)
    expense = manager.post("/api/expenses/", {"vehicle": vehicle.pk, "expense_type": "FUEL", "amount": "850.00",
        "expense_date": timezone.localdate().isoformat()}, format="json")
    assert expense.status_code == 201
    challan = manager.post("/api/challans/", {"vehicle": vehicle.pk, "challan_date": timezone.localdate().isoformat(),
        "violation_type": "Parking", "amount": "500.00"}, format="json")
    assert challan.status_code == 201
    service = manager.post("/api/services/", {"vehicle": vehicle.pk, "service_date": timezone.localdate().isoformat(),
        "service_type": "ROUTINE", "work_done": "Oil change", "total_amount": "500.00"}, format="json")
    assert service.status_code == 201
    assert Expense.objects.get(pk=service.data["expense"]).amount == Decimal("500.00")
    assert Challan.objects.count() == 1
    limited = APIClient()
    limited.force_authenticate(staff)
    assert limited.post("/api/expenses/", {"vehicle": vehicle.pk}, format="json").status_code == 403
    assert limited.get("/api/dashboard/summary/").status_code == 200


@pytest.mark.django_db
def test_expense_without_invoice_fields_and_service_sync(actor, vehicle):
    client = APIClient()
    client.force_authenticate(actor)
    today = timezone.localdate().isoformat()
    response = client.post("/api/expenses/", {
        "vehicle": vehicle.pk, "expense_type": "FUEL", "amount": "100.00",
        "expense_date": today, "description": "Fuel refill",
    }, format="json")
    assert response.status_code == 201, response.data
    removed = {"odometer_reading", "vendor", "invoice_number", "document", "has_document"}
    assert not removed.intersection(response.data)
    assert not removed.intersection(field.name for field in Expense._meta.fields)
    results = client.get("/api/expenses/", {"search": "Fuel refill"})
    assert results.status_code == 200, results.data
    assert results.data["count"] == 1
    assert client.get(f"/api/expenses/{response.data['id']}/document/").status_code == 404

    service = client.post("/api/services/", {
        "vehicle": vehicle.pk, "service_date": today,
        "service_type": "ROUTINE", "work_done": "Oil change", "total_amount": "500.00",
    }, format="json")
    assert service.status_code == 201, service.data
    updated = client.patch(f"/api/services/{service.data['id']}/", {
        "total_amount": "600.00", "work_done": "Oil and filter change",
    }, format="json")
    assert updated.status_code == 200, updated.data
    expense = Expense.objects.get(pk=service.data["expense"])
    assert expense.amount == Decimal("600.00")
    assert expense.description == "Oil and filter change"
    assert updated.data["total_amount"] == "600.00"


@pytest.mark.django_db
@pytest.mark.parametrize("violation", [{}, {"violation_type": ""}])
def test_challan_violation_type_is_optional(actor, vehicle, violation):
    client = APIClient()
    client.force_authenticate(actor)
    response = client.post("/api/challans/", {
        "vehicle": vehicle.pk,
        "challan_date": timezone.localdate().isoformat(),
        "amount": "500.00",
        **violation,
    }, format="json")
    assert response.status_code == 201, response.data
    assert response.data["violation_type"] == ""
    assert "incident_time" not in response.data
    challan = Challan.objects.get(pk=response.data["id"])
    assert challan.violation_type == ""
    assert "incident_time" not in {field.name for field in Challan._meta.fields}


@pytest.mark.django_db
def test_late_return_flags_affected_reservation(actor, vehicle, customer):
    first = create_booking(booking_data(vehicle, customer), actor)
    later = create_booking(booking_data(vehicle, customer, first.expected_return_datetime,
        first.expected_return_datetime + timedelta(days=1)), actor)
    start_rental(first.pk, start_datetime=first.rental_start_datetime, start_odometer=100)
    returned_at = later.rental_start_datetime + timedelta(hours=1)
    with patch("rentals.services.timezone.now", return_value=returned_at):
        complete_rental(first.pk, actual_return_datetime=returned_at, ending_odometer=110,
            late_fee=Decimal("0"), additional_charge=Decimal("0"), notes="",
            next_vehicle_state=Vehicle.State.AVAILABLE, actor=actor)
    later.refresh_from_db()
    assert later.attention_required
    assert first.booking_number in later.attention_note


@pytest.mark.django_db
def test_duplicate_customer_lookup_and_invalid_document(actor, vehicle, customer):
    client = APIClient()
    client.force_authenticate(actor)
    matches = client.get("/api/customers/duplicates/", {"phone": customer.phone})
    assert matches.status_code == 200
    assert matches.data[0]["id"] == customer.pk
    bad_file = SimpleUploadedFile("invoice.pdf", b"not a pdf", content_type="application/pdf")
    response = client.post("/api/challans/", {"vehicle": vehicle.pk,
        "amount": "100.00", "challan_date": timezone.localdate().isoformat(), "document": bad_file}, format="multipart")
    assert response.status_code == 400
    assert "document" in response.data


@pytest.mark.django_db(transaction=True)
def test_concurrent_bookings_only_one_wins():
    actor = User.objects.create_user(username="concurrent", email="concurrent@example.test", password="safe-password-123")
    vehicle = Vehicle.objects.create(registration_number="KA01CC0001", vehicle_type="CAR", manufacturer="Tata",
        model="Punch", manufacturing_year=2024, fuel_type="PETROL", transmission_type="MANUAL")
    customer = Customer.objects.create(name="Concurrent", phone="9999999999")
    def attempt(_):
        close_old_connections()
        try:
            create_booking(booking_data(vehicle, customer), actor)
            return "created"
        except BookingConflict:
            return "conflict"
        finally:
            connections.close_all()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, range(2)))
    assert sorted(results) == ["conflict", "created"]
    assert Rental.objects.count() == 1
