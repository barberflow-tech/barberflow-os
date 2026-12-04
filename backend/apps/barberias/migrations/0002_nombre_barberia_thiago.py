"""Da a la barbería de demostración el nombre real del negocio.

Renombra la fila existente para que conserve servicios, barberos y citas. Los
recibos ya emitidos guardan su propia copia del nombre y no se modifican.
"""

from django.db import migrations

ANTERIOR = "BarberFlow Demo (contexto temporal)"
NUEVO = "Thiago Barber"


def _renombrar(apps, desde, hasta):
    barberias = apps.get_model("barberias", "Barberia").objects
    # El catálogo la busca por nombre: dos con el mismo lo romperían.
    if not barberias.filter(name=hasta).exists():
        barberias.filter(name=desde).update(name=hasta)


def aplicar(apps, schema_editor):
    _renombrar(apps, ANTERIOR, NUEVO)


def revertir(apps, schema_editor):
    _renombrar(apps, NUEVO, ANTERIOR)


class Migration(migrations.Migration):
    dependencies = [("barberias", "0001_initial")]

    operations = [migrations.RunPython(aplicar, revertir)]
