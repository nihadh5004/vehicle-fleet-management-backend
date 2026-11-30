from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("rentals", "0002_rental_attention_note_rental_attention_required")]

    operations = [
        migrations.RemoveConstraint(model_name="rental", name="rental_nonnegative_money"),
        migrations.RenameField(model_name="rental", old_name="agreed_amount", new_name="total_price"),
        migrations.RemoveField(model_name="rental", name="rental_rate"),
        migrations.RemoveField(model_name="rental", name="rate_type"),
        migrations.RemoveField(model_name="rental", name="security_deposit"),
        migrations.RemoveField(model_name="rental", name="pickup_location"),
        migrations.RemoveField(model_name="rental", name="return_location"),
        migrations.AddConstraint(
            model_name="rental",
            constraint=models.CheckConstraint(
                condition=models.Q(total_price__gte=0, amount_paid__gte=0),
                name="rental_nonnegative_money",
            ),
        ),
    ]
