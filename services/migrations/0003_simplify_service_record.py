from django.db import migrations, models
from django.db.models import F


def preserve_totals(apps, schema_editor):
    ServiceRecord = apps.get_model("services", "ServiceRecord")
    ServiceRecord.objects.using(schema_editor.connection.alias).update(
        total_amount=F("labour_amount") + F("parts_amount") + F("other_amount"),
    )


class Migration(migrations.Migration):
    dependencies = [
        ("services", "0002_servicerecord_invoice_number"),
        ("expenses", "0002_remove_expense_document_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="servicerecord", name="total_amount",
            field=models.DecimalField(max_digits=12, decimal_places=2, null=True),
        ),
        migrations.RunPython(preserve_totals),
        migrations.AlterField(
            model_name="servicerecord", name="total_amount",
            field=models.DecimalField(max_digits=12, decimal_places=2),
        ),
        migrations.RemoveConstraint(model_name="servicerecord", name="service_nonnegative_amounts"),
        migrations.RemoveField(model_name="servicerecord", name="odometer_reading"),
        migrations.RemoveField(model_name="servicerecord", name="service_center"),
        migrations.RemoveField(model_name="servicerecord", name="invoice_number"),
        migrations.RemoveField(model_name="servicerecord", name="parts_replaced"),
        migrations.RemoveField(model_name="servicerecord", name="labour_amount"),
        migrations.RemoveField(model_name="servicerecord", name="parts_amount"),
        migrations.RemoveField(model_name="servicerecord", name="other_amount"),
        migrations.RemoveField(model_name="servicerecord", name="next_service_odometer"),
        migrations.RemoveField(model_name="servicerecord", name="document"),
        migrations.AddConstraint(
            model_name="servicerecord",
            constraint=models.CheckConstraint(
                condition=models.Q(total_amount__gte=0), name="service_nonnegative_total_amount",
            ),
        ),
    ]
