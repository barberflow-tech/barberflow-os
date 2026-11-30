from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("citas", "0008_cita_estado_pagada")]

    operations = [
        migrations.AlterField(
            model_name="cita",
            name="status",
            field=models.CharField(
                choices=[
                    ("PENDING", "Pendiente"),
                    ("AWAITING_DEPOSIT", "En espera de abono"),
                    ("CONFIRMED", "Confirmada"),
                    ("CANCELLED", "Cancelada"),
                    ("COMPLETED", "Completada"),
                    ("NO_SHOW", "No asistio"),
                    ("PAID", "Pagada"),
                ],
                default="PENDING",
                max_length=16,
            ),
        ),
    ]
