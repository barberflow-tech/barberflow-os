import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [
        ("barberias", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name="PuntajeCliente",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("valor", models.PositiveSmallIntegerField(default=0, validators=[django.core.validators.MaxValueValidator(100)])),
                ("nivel", models.CharField(choices=[("Bajo", "Bajo"), ("Medio", "Medio"), ("Alto", "Alto")], default="Bajo", max_length=5)),
                ("fecha_calculo", models.DateTimeField(default=django.utils.timezone.now)),
                ("barberia", models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, to="barberias.barberia")),
                ("cliente", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(condition=models.Q(valor__gte=0, valor__lte=100), name="puntaje_cliente_valor_valido"),
                    models.CheckConstraint(condition=models.Q(nivel__in=["Bajo", "Medio", "Alto"]), name="puntaje_cliente_nivel_valido"),
                    models.UniqueConstraint(fields=("cliente", "barberia"), name="puntaje_cliente_barberia_unico"),
                    models.UniqueConstraint(fields=("cliente",), condition=models.Q(barberia__isnull=True), name="puntaje_cliente_global_unico"),
                ],
            },
        ),
        migrations.RunSQL(
            sql="ALTER TABLE puntajes_puntajecliente ENABLE ROW LEVEL SECURITY",
            reverse_sql="ALTER TABLE puntajes_puntajecliente DISABLE ROW LEVEL SECURITY",
        ),
    ]
