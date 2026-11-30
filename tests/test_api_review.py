from datetime import datetime, time, timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from rentals.models import Rental
from tests.test_workflows import actor, customer, vehicle


@pytest.fixture
def client(actor):
    client = APIClient()
    client.force_authenticate(actor)
    return client


@pytest.mark.django_db
@pytest.mark.parametrize("endpoint", ["rentals", "expenses", "challans"])
@pytest.mark.parametrize("query", [{"start": "invalid"}, {"end": "2026-99-99"},
                                   {"start": "2026-11-09", "end": "2026-11-08"}])
def test_date_filter_errors_are_bad_requests(client, endpoint, query):
    response = client.get(f"/api/{endpoint}/", query)
    assert response.status_code == 400, response.data


@pytest.mark.django_db
@pytest.mark.parametrize("action,body", [
    ("start", {"start_datetime": "2026-11-08T10:00:00+05:30", "start_odometer": 0}),
    ("extend", {"new_return_datetime": "2026-11-10T10:00:00+05:30", "additional_amount": "100"}),
    ("return", {"actual_return_datetime": "2026-11-08T10:00:00+05:30", "ending_odometer": 0}),
    ("cancel", {}),
])
def test_missing_rental_actions_return_not_found(client, action, body):
    response = client.post(f"/api/rentals/999999/{action}/", body, format="json")
    assert response.status_code == 404, response.data


@pytest.mark.django_db
def test_booking_actions_dashboard_and_overdue_return(client, vehicle, customer):
    today = timezone.localdate()
    moment = timezone.make_aware(datetime.combine(today, time(12)))
    with patch("django.utils.timezone.now", return_value=moment) as clock:
        created = client.post("/api/rentals/", {
            "vehicle": vehicle.pk, "customer": customer.pk,
            "rental_start_date": today.isoformat(),
            "expected_return_date": (today + timedelta(days=1)).isoformat(),
            "total_price": "2000.00", "amount_paid": "500.00",
        }, format="json")
        assert created.status_code == 201, created.data
        rental_id = created.data["id"]
        started = client.post(f"/api/rentals/{rental_id}/start/", {
            "start_datetime": (moment - timedelta(hours=1)).isoformat(), "start_odometer": 100,
        }, format="json")
        assert started.status_code == 200, started.data
        assert started.data["status"] == "ACTIVE"
        extended = client.post(f"/api/rentals/{rental_id}/extend/", {
            "new_return_datetime": (moment + timedelta(days=2)).isoformat(),
            "additional_amount": "500.00", "reason": "Requested",
        }, format="json")
        assert extended.status_code == 201, extended.data
        extensions = client.get(f"/api/rentals/{rental_id}/extensions/")
        assert extensions.status_code == 200, extensions.data
        assert len(extensions.data) == 1

        # The return action must still serialize a rental that no longer
        # matches the overdue filter after its state changes.
        clock.return_value = moment + timedelta(days=3)
        overdue = client.get("/api/rentals/", {"overdue": "true"})
        assert overdue.status_code == 200, overdue.data
        assert overdue.data["count"] == 1
        returned = client.post(f"/api/rentals/{rental_id}/return/?overdue=true", {
            "actual_return_datetime": clock.return_value.isoformat(), "ending_odometer": 150,
            "late_fee": "100.00", "additional_charge": "50.00",
        }, format="json")
        assert returned.status_code == 200, returned.data
        assert returned.data["status"] == "COMPLETED"
        assert returned.data["total_amount"] == "2650.00"
        assert returned.data["balance_amount"] == "2150.00"
        for endpoint in ["summary", "recent", "due-today", "overdue", "expense-summary"]:
            response = client.get(f"/api/dashboard/{endpoint}/")
            assert response.status_code == 200, (endpoint, response.data)
        recent = client.get("/api/dashboard/recent/")
        assert recent.data[0]["total_price"] == "2000.00"
        assert recent.data[0]["rental_start_date"] == today.isoformat()


@pytest.mark.django_db
@pytest.mark.parametrize("date_parameter", ["incident_at", "challan_date"])
def test_challan_rental_suggestions_cover_whole_date(client, vehicle, customer, date_parameter):
    today = timezone.localdate()
    midnight = timezone.make_aware(datetime.combine(today, time.min))
    created = client.post("/api/rentals/", {
        "vehicle": vehicle.pk, "customer": customer.pk,
        "rental_start_date": today.isoformat(),
        "expected_return_date": (today + timedelta(days=1)).isoformat(), "total_price": "1000.00",
    }, format="json")
    assert created.status_code == 201, created.data
    Rental.objects.filter(pk=created.data["id"]).update(
        status=Rental.Status.COMPLETED, actual_start_datetime=midnight + timedelta(hours=9),
        actual_return_datetime=midnight + timedelta(hours=11),
    )
    value = midnight.isoformat() if date_parameter == "incident_at" else today.isoformat()
    suggestions = client.get("/api/challans/rental-suggestions/", {
        "vehicle": vehicle.pk, date_parameter: value,
    })
    assert suggestions.status_code == 200, suggestions.data
    assert [item["id"] for item in suggestions.data] == [created.data["id"]]
    assert suggestions.data[0]["customer_id"] == customer.pk
    outside = client.get("/api/challans/rental-suggestions/", {
        "vehicle": vehicle.pk, date_parameter: (
            (midnight + timedelta(days=1)).isoformat() if date_parameter == "incident_at"
            else (today + timedelta(days=1)).isoformat()
        ),
    })
    assert outside.status_code == 200, outside.data
    assert outside.data == []


@pytest.mark.django_db
def test_suggestion_vehicle_validation(client):
    response = client.get("/api/challans/rental-suggestions/", {
        "vehicle": "invalid", "incident_at": "2026-11-08T00:00:00+05:30",
    })
    assert response.status_code == 400, response.data


@pytest.mark.django_db
@pytest.mark.parametrize("endpoint,extra,filter_key,filter_value,removed", [
    ("expenses", {"expense_type": "FUEL", "amount": "100.50", "description": "Audit expense"},
     "expense_type", "FUEL", {"odometer_reading", "vendor", "invoice_number", "document", "has_document"}),
    ("services", {"service_type": "ROUTINE", "total_amount": "250.50", "work_done": "Audit service"},
     "service_type", "ROUTINE", {"odometer_reading", "service_center", "invoice_number", "parts_replaced",
     "labour_amount", "parts_amount", "other_amount", "next_service_odometer", "next_service_date", "document", "has_document"}),
    ("challans", {"amount": "50.00", "notes": "Audit challan"},
     "payment_status", "PENDING", {"incident_time"}),
])
def test_updated_resources_multipart_crud_and_filters(client, vehicle, endpoint, extra,
                                                    filter_key, filter_value, removed):
    date_field = {"expenses": "expense_date", "services": "service_date", "challans": "challan_date"}[endpoint]
    today = timezone.localdate().isoformat()
    created = client.post(f"/api/{endpoint}/", {
        "vehicle": str(vehicle.pk), date_field: today, **extra,
    }, format="multipart")
    assert created.status_code == 201, created.data
    assert not removed.intersection(created.data)
    record_id = created.data["id"]
    detail = client.get(f"/api/{endpoint}/{record_id}/")
    assert detail.status_code == 200, detail.data
    assert detail.data == created.data

    amount_field = "total_amount" if endpoint == "services" else "amount"
    updated = client.patch(f"/api/{endpoint}/{record_id}/", {amount_field: "300.25"}, format="multipart")
    assert updated.status_code == 200, updated.data
    assert updated.data[amount_field] == "300.25"
    assert not removed.intersection(updated.data)
    queries = [
        {"search": vehicle.registration_number, filter_key: filter_value, "vehicle": vehicle.pk},
        {"ordering": f"-{date_field}", "start": today, "end": today},
        {"start": "", "end": ""},
    ]
    for query in queries:
        response = client.get(f"/api/{endpoint}/", query)
        assert response.status_code == 200, response.data
        assert response.data["count"] == 1
        assert not removed.intersection(response.data["results"][0])
    metadata = client.options(f"/api/{endpoint}/")
    assert metadata.status_code == 200, metadata.data
    fields = metadata.data["actions"]["POST"]
    assert not removed.intersection(fields)
    if endpoint == "services":
        assert fields["total_amount"]["required"] is True
        assert fields["total_amount"]["read_only"] is False
        expense = client.get(f"/api/expenses/{updated.data['expense']}/")
        assert expense.status_code == 200, expense.data
        assert expense.data["amount"] == "300.25"
        guarded = client.patch(f"/api/expenses/{updated.data['expense']}/", {"amount": "1.00"}, format="multipart")
        assert guarded.status_code == 400, guarded.data
