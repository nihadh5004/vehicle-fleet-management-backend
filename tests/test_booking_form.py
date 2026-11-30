from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from rentals.models import Rental
from rentals.serializers import BookingDateField
from tests.test_workflows import actor, customer, vehicle


@pytest.mark.django_db
def test_date_only_booking_with_total_price(actor, customer, vehicle):
    client = APIClient()
    client.force_authenticate(actor)
    today = timezone.localdate()
    end = today + timedelta(days=2)
    response = client.post("/api/rentals/", {
        "customer": customer.pk, "vehicle": vehicle.pk,
        "rental_start_date": today.isoformat(), "expected_return_date": end.isoformat(),
        "total_price": "2000.00", "amount_paid": "500.00",
    }, format="json")
    assert response.status_code == 201, response.data
    assert response.data["rental_start_date"] == today.isoformat()
    assert response.data["expected_return_date"] == end.isoformat()
    assert response.data["total_price"] == "2000.00"
    assert response.data["balance_amount"] == "1500.00"
    assert not {"rate_type", "rental_rate", "agreed_amount", "security_deposit",
                "pickup_location", "return_location"}.intersection(response.data)
    rental = Rental.objects.get(pk=response.data["id"])
    assert rental.total_price == Decimal("2000.00")
    assert timezone.localtime(rental.rental_start_datetime).time() == time.min
    available = client.get("/api/vehicles/available/", {"start": today.isoformat(), "end": end.isoformat()})
    assert available.status_code == 200, available.data
    assert available.data["count"] == 0
    adjacent = client.get("/api/vehicles/available/", {
        "start": end.isoformat(), "end": (end + timedelta(days=1)).isoformat(),
    })
    assert adjacent.status_code == 200, adjacent.data
    assert adjacent.data["count"] == 1


@pytest.mark.django_db
@pytest.mark.parametrize("changes,field", [
    ({"total_price": "-1"}, "total_price"),
    ({"amount_paid": "-1"}, "amount_paid"),
    ({"rental_start_date": "2000-01-01"}, "rental_start_date"),
    ({"expected_return_date": "2000-01-01"}, "expected_return_date"),
    ({"rental_start_date": "2026-11-08T12:30:00+05:30"}, "rental_start_date"),
])
def test_invalid_date_only_booking(actor, customer, vehicle, changes, field):
    client = APIClient()
    client.force_authenticate(actor)
    today = timezone.localdate()
    data = {
        "customer": customer.pk, "vehicle": vehicle.pk,
        "rental_start_date": today.isoformat(),
        "expected_return_date": (today + timedelta(days=2)).isoformat(),
        "total_price": "2000.00",
    }
    response = client.post("/api/rentals/", {**data, **changes}, format="json")
    assert response.status_code == 400, response.data
    assert field in response.data
    assert not Rental.objects.exists()


def test_booking_dates_use_server_timezone():
    with timezone.override("Asia/Kolkata"):
        field = BookingDateField()
        start = field.run_validation("2026-11-08")
        assert start == timezone.make_aware(datetime(2026, 11, 8))
        assert field.to_representation(start) == "2026-11-08"
