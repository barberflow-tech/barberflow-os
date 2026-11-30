from decimal import Decimal

import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("barberos", "0007_horario_updated_at_y_descanso_en_turno")]

    operations = [
        migrations.AddField(
            model_name="barbero",
            name="commission_percent",
            field=models.DecimalField(
                max_digits=5,
                decimal_places=2,
                default=Decimal("0.00"),
                validators=[
                    django.core.validators.MinValueValidator(Decimal("0")),
                    django.core.validators.MaxValueValidator(Decimal("100")),
                ],
            ),
        ),
        migrations.AddConstraint(
            model_name="barbero",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    commission_percent__gte=0, commission_percent__lte=100
                ),
                name="barbero_porcentaje_comision_valido",
            ),
        ),
    ]
