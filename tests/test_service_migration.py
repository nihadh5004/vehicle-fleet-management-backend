from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor


@pytest.mark.django_db(transaction=True)
def test_service_migration_preserves_existing_totals():
    # Use an isolated schema in the test database to exercise the complete
    # forward migration without reversing destructive migrations in public.
    schema = "test_service_migration_" + uuid4().hex
    quoted_schema = connection.ops.quote_name(schema)
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_setting('search_path')")
        original_search_path = cursor.fetchone()[0]
        cursor.execute(f"CREATE SCHEMA {quoted_schema}")
        cursor.execute("SELECT set_config('search_path', %s, false)", [schema])
    try:
        old_targets = [
            ("services", "0002_servicerecord_invoice_number"),
            ("expenses", "0002_remove_expense_document_and_more"),
        ]
        executor = MigrationExecutor(connection)
        executor.migrate(old_targets)
        old_apps = executor.loader.project_state(old_targets).apps
        User = old_apps.get_model("accounts", "User")
        Vehicle = old_apps.get_model("vehicles", "Vehicle")
        Expense = old_apps.get_model("expenses", "Expense")
        ServiceRecord = old_apps.get_model("services", "ServiceRecord")
        user = User.objects.create(username="migration", email="migration@example.test")
        vehicle = Vehicle.objects.create(
            registration_number="KA01MG0001", vehicle_type="CAR", manufacturer="Tata",
            model="Nexon", manufacturing_year=2024, fuel_type="PETROL", transmission_type="MANUAL",
        )
        expected_totals = {}
        for labour, parts, other in [
            ("200.25", "300.50", "10.05"), ("0", "0", "0"),
            ("9999999998.00", "0.99", "1.00"),
        ]:
            total = sum(map(Decimal, (labour, parts, other)))
            expense = Expense.objects.create(
                vehicle_id=vehicle.pk, expense_type="SERVICE", amount=total,
                expense_date=date(2026, 11, 8), created_by_id=user.pk,
            )
            service = ServiceRecord.objects.create(
                vehicle_id=vehicle.pk, expense_id=expense.pk, service_date=date(2026, 11, 8),
                odometer_reading=250, service_type="ROUTINE", service_center="Garage",
                invoice_number="OLD-001", work_done="Oil change", parts_replaced="Filter",
                labour_amount=Decimal(labour), parts_amount=Decimal(parts), other_amount=Decimal(other),
                next_service_date=date(2027, 2, 8), next_service_odometer=1000,
                notes="Keep these notes", created_by_id=user.pk,
            )
            expected_totals[service.pk] = (total, expense.pk, service.created_at)

        target = [("services", "0003_simplify_service_record")]
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        apps = executor.loader.project_state(target).apps
        ServiceRecord = apps.get_model("services", "ServiceRecord")
        Expense = apps.get_model("expenses", "Expense")
        for service in ServiceRecord.objects.all():
            total, expense_id, created_at = expected_totals[service.pk]
            assert service.total_amount == total
            assert service.expense_id == expense_id
            assert Expense.objects.get(pk=expense_id).amount == total
            assert service.created_at == created_at
            assert service.vehicle_id == vehicle.pk
            assert service.created_by_id == user.pk
            assert service.work_done == "Oil change"
            assert service.notes == "Keep these notes"
            assert service.next_service_date == date(2027, 2, 8)
        field = ServiceRecord._meta.get_field("total_amount")
        assert not field.null
        assert field.max_digits == 12
        assert field.decimal_places == 2
        assert not field.has_default()
        assert {constraint.name for constraint in ServiceRecord._meta.constraints} == {
            "service_nonnegative_total_amount",
        }
        with pytest.raises(IntegrityError), transaction.atomic():
            ServiceRecord.objects.update(total_amount=Decimal("-0.01"))

        target = [("services", "0004_remove_servicerecord_next_service_date")]
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        apps = executor.loader.project_state(target).apps
        ServiceRecord = apps.get_model("services", "ServiceRecord")
        assert "next_service_date" not in {field.name for field in ServiceRecord._meta.fields}
        assert ServiceRecord.objects.count() == len(expected_totals)
        for service in ServiceRecord.objects.all():
            total, expense_id, created_at = expected_totals[service.pk]
            assert service.total_amount == total
            assert service.expense_id == expense_id
            assert service.created_at == created_at
    finally:
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('search_path', %s, false)", [original_search_path])
            cursor.execute(f"DROP SCHEMA {quoted_schema} CASCADE")
