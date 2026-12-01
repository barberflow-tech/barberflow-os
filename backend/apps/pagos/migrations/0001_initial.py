import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [("citas", "0009_cita_espera_abono")]

    operations = [
        migrations.CreateModel(
            name="Abono",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("amount", models.DecimalField(decimal_places=2, max_digits=10)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("PENDING", "Pendiente"),
                            ("APPROVED", "Aprobado"),
                            ("REJECTED", "Rechazado"),
                            ("EXPIRED", "Expirado"),
                        ],
                        default="PENDING",
                        max_length=8,
                    ),
                ),
                ("reference", models.CharField(max_length=64, unique=True)),
                ("expires_at", models.DateTimeField()),
                (
                    "cita",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="abono",
                        to="citas.cita",
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(amount__gt=0), name="abono_monto_positivo"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            status__in=["PENDING", "APPROVED", "REJECTED", "EXPIRED"]
                        ),
                        name="abono_estado_valido",
                    ),
                ],
                "indexes": [
                    models.Index(fields=["status", "expires_at"], name="abono_expira_idx")
                ],
            },
        ),
        migrations.RunSQL(
            sql="ALTER TABLE pagos_abono ENABLE ROW LEVEL SECURITY",
            reverse_sql="ALTER TABLE pagos_abono DISABLE ROW LEVEL SECURITY",
        ),
    ]
