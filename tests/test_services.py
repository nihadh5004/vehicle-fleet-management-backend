from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.urls import Resolver404, resolve
from django.utils import timezone
from rest_framework.test import APIClient

from expenses.models import Expense
from services.models import ServiceRecord
from tests.test_workflows import actor, vehicle


REMOVED_FIELDS = {
    "odometer_reading", "service_center", "invoice_number", "parts_replaced",
    "labour_amount", "parts_amount", "other_amount", "next_service_odometer",
    "document", "has_document", "next_service_date",
}


@pytest.fixture
def client(actor):
    client = APIClient()
    client.force_authenticate(actor)
    return client


def service_data(vehicle, **overrides):
    return {
        "vehicle": vehicle.pk, "service_date": timezone.localdate().isoformat(),
        "service_type": "ROUTINE", "work_done": "Oil change",
        "total_amount": "1250.75", **overrides,
    }


@pytest.mark.django_db
def test_create_and_update_service_sync_expense(client, actor, vehicle):
    response = client.post("/api/services/", service_data(vehicle), format="json")
    assert response.status_code == 201, response.data
    assert response.data["total_amount"] == "1250.75"
    assert not REMOVED_FIELDS.intersection(response.data)
    assert not REMOVED_FIELDS.intersection(field.name for field in ServiceRecord._meta.fields)
    expense = Expense.objects.get(pk=response.data["expense"])
    assert expense.amount == Decimal("1250.75")
    assert expense.expense_type == Expense.Type.SERVICE
    assert expense.created_by == actor
    assert expense.description == "Oil change"
    assert expense.vehicle == vehicle
    assert expense.expense_date == timezone.localdate()

    other_vehicle = type(vehicle).objects.create(
        registration_number="KA01BB4321", vehicle_type="CAR", manufacturer="Tata",
        model="Punch", manufacturing_year=2024, fuel_type="PETROL", transmission_type="MANUAL",
    )
    next_date = timezone.localdate() + timedelta(days=1)
    updated = client.patch(f"/api/services/{response.data['id']}/", {
        "vehicle": other_vehicle.pk, "total_amount": "1500.25",
        "service_date": next_date.isoformat(), "work_done": "Oil and filter change",
        "notes": "Completed",
    }, format="json")
    assert updated.status_code == 200, updated.data
    assert updated.data["total_amount"] == "1500.25"
    assert updated.data["expense"] == expense.pk
    expense.refresh_from_db()
    assert expense.amount == Decimal("1500.25")
    assert expense.vehicle == other_vehicle
    assert expense.expense_date == next_date
    assert expense.description == "Oil and filter change"
    assert Expense.objects.count() == 1

    metadata_update = client.patch(f"/api/services/{response.data['id']}/", {"notes": "Checked"}, format="json")
    assert metadata_update.status_code == 200, metadata_update.data
    assert metadata_update.data["total_amount"] == "1500.25"
    results = client.get("/api/services/", {"search": "filter change"})
    assert results.status_code == 200, results.data
    assert results.data["count"] == 1
    assert not REMOVED_FIELDS.intersection(results.data["results"][0])


@pytest.mark.django_db
def test_service_requires_total_amount(client, vehicle):
    data = service_data(vehicle)
    del data["total_amount"]
    response = client.post("/api/services/", data, format="json")
    assert response.status_code == 400, response.data
    assert "total_amount" in response.data
    assert not Expense.objects.exists()
    assert not ServiceRecord.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("amount", ["-0.01", None, "", "10000000000.00", "1.234"])
def test_invalid_service_amount_on_create_and_update(client, vehicle, amount):
    invalid = client.post("/api/services/", service_data(vehicle, total_amount=amount), format="json")
    assert invalid.status_code == 400, invalid.data
    assert "total_amount" in invalid.data
    assert not Expense.objects.exists()

    created = client.post("/api/services/", service_data(vehicle), format="json")
    assert created.status_code == 201, created.data
    invalid = client.patch(f"/api/services/{created.data['id']}/", {"total_amount": amount}, format="json")
    assert invalid.status_code == 400, invalid.data
    assert "total_amount" in invalid.data
    assert ServiceRecord.objects.get(pk=created.data["id"]).total_amount == Decimal("1250.75")
    assert Expense.objects.get(pk=created.data["expense"]).amount == Decimal("1250.75")


@pytest.mark.django_db
def test_zero_service_total_and_database_constraint(client, vehicle):
    response = client.post("/api/services/", service_data(vehicle, total_amount="0"), format="json")
    assert response.status_code == 201, response.data
    assert response.data["total_amount"] == "0.00"
    assert Expense.objects.get(pk=response.data["expense"]).amount == Decimal("0.00")
    with pytest.raises(IntegrityError), transaction.atomic():
        ServiceRecord.objects.filter(pk=response.data["id"]).update(total_amount=Decimal("-0.01"))


@pytest.mark.django_db
def test_service_and_expense_changes_roll_back_together(client, vehicle):
    with patch("services.serializers.ServiceRecordSerializer.create", side_effect=RuntimeError("Save failed")):
        with pytest.raises(RuntimeError, match="Save failed"):
            client.post("/api/services/", service_data(vehicle), format="json")
    assert not Expense.objects.exists()
    assert not ServiceRecord.objects.exists()

    created = client.post("/api/services/", service_data(vehicle), format="json")
    assert created.status_code == 201, created.data
    with patch("services.views.Expense.save", side_effect=RuntimeError("Sync failed")):
        with pytest.raises(RuntimeError, match="Sync failed"):
            client.patch(f"/api/services/{created.data['id']}/", {"total_amount": "2000.00"}, format="json")
    assert ServiceRecord.objects.get(pk=created.data["id"]).total_amount == Decimal("1250.75")
    assert Expense.objects.get(pk=created.data["expense"]).amount == Decimal("1250.75")


@pytest.mark.django_db
def test_only_challan_document_support_remains(client, vehicle, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    with pytest.raises(Resolver404):
        resolve("/api/services/1/document/")
    contents = b"%PDF-1.4\nTest challan document\n%%EOF"
    response = client.post("/api/challans/", {
        "vehicle": vehicle.pk, "challan_date": timezone.localdate().isoformat(),
        "amount": "100.00", "document": SimpleUploadedFile("challan.pdf", contents, content_type="application/pdf"),
    }, format="multipart")
    assert response.status_code == 201, response.data
    assert response.data["has_document"] is True
    download = client.get(f"/api/challans/{response.data['id']}/document/")
    assert download.status_code == 200
    assert b"".join(download.streaming_content) == contents
    download.close()
