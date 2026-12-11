"""Métricas del dashboard analítico de los últimos 30 días (HU-16, SCRUM-113).

Se prueban sobre el servicio con un `ahora` fijo: así los límites del periodo
y el mes en hora de Bogotá no dependen del reloj de la máquina.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal

from django.utils import timezone

from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.citas.models import Cita
from apps.finanzas import metricas, services
from apps.finanzas.models import Pago
from apps.pagos.models import Abono, EstadoAbono

AHORA = datetime(2026, 12, 10, 15, 0, tzinfo=ZONA_HORARIA_BARBERIA)
INICIO = AHORA - timedelta(days=30)
AYER = AHORA - timedelta(days=1)


def resumen(e):
    return metricas.resumir_dashboard(e.barberia, ahora=AHORA)


def servicios(datos):
    return [
        (fila["servicio"], fila["ventas"], fila["ingresos"])
        for fila in datos["servicios_mas_vendidos"]
    ]


def barberos(datos):
    return [
        (fila["barbero"], fila["servicios"], fila["ingresos"])
        for fila in datos["productividad_de_barberos"]
    ]


def abonar(cita, referencia):
    Abono.objects.create(
        cita=cita,
        amount=Decimal("12500.00"),
        status=EstadoAbono.APPROVED,
        reference=referencia,
        expires_at=AHORA,
    )


def test_un_cobro_del_periodo_suma_y_uno_de_hace_31_dias_no(escenario_metricas):
    e = escenario_metricas
    e.cobrar_en(AYER)
    e.cobrar_en(AHORA - timedelta(days=31))

    assert resumen(e)["ingresos_totales"] == Decimal("25000.00")


def test_los_dos_limites_del_periodo_se_incluyen(escenario_metricas):
    e = escenario_metricas
    e.cobrar_en(INICIO)
    e.cobrar_en(AHORA)
    e.cobrar_en(INICIO - timedelta(seconds=1))

    datos = resumen(e)

    assert datos["ingresos_totales"] == Decimal("50000.00")
    assert datos["dias"] == 30
    assert datos["periodo"] == {
        "inicio": INICIO,
        "fin": AHORA,
        "zona_horaria": "America/Bogota",
    }


def test_el_mes_se_cuenta_en_hora_de_bogota(escenario_metricas):
    e = escenario_metricas
    # 23:30 del 30 de noviembre en Bogotá ya es 1 de diciembre en UTC.
    e.cobrar_en(datetime(2026, 11, 30, 23, 30, tzinfo=ZONA_HORARIA_BARBERIA))

    assert resumen(e)["ingresos_por_mes"] == [
        {
            "mes": "Noviembre 2026",
            "inicio_del_mes": date(2026, 11, 1),
            "total": Decimal("25000.00"),
        }
    ]


def test_la_medianoche_de_bogota_abre_el_mes_siguiente(escenario_metricas):
    e = escenario_metricas
    e.cobrar_en(datetime(2026, 11, 30, 23, 59, 59, tzinfo=ZONA_HORARIA_BARBERIA))
    e.cobrar_en(datetime(2026, 12, 1, 0, 0, tzinfo=ZONA_HORARIA_BARBERIA))

    assert [fila["mes"] for fila in resumen(e)["ingresos_por_mes"]] == [
        "Noviembre 2026",
        "Diciembre 2026",
    ]


def test_un_periodo_entre_dos_meses_da_dos_filas_en_orden(escenario_metricas):
    e = escenario_metricas
    e.cobrar_en(AYER, servicio=e.nuevo_servicio("Barba", "15000.00"))
    e.cobrar_en(AHORA - timedelta(days=20))

    datos = resumen(e)

    assert [(fila["mes"], fila["total"]) for fila in datos["ingresos_por_mes"]] == [
        ("Noviembre 2026", Decimal("25000.00")),
        ("Diciembre 2026", Decimal("15000.00")),
    ]
    assert datos["ingresos_totales"] == Decimal("40000.00")


def test_el_abono_cobrado_no_se_suma_dos_veces_y_el_no_cobrado_no_cuenta(
    escenario_metricas,
):
    e = escenario_metricas
    cobrada = e.crear_cita()
    abonar(cobrada, "ABONO-COBRADO")
    e.cobrar_cita(cobrada, AYER)
    abonar(e.crear_cita(estado=Cita.Estado.CONFIRMED), "ABONO-SIN-COBRO")

    assert resumen(e)["ingresos_totales"] == Decimal("25000.00")


def test_sin_cobros_la_estructura_queda_vacia_aunque_haya_citas_sin_cobrar(
    escenario_metricas,
):
    e = escenario_metricas
    for estado in (
        Cita.Estado.COMPLETED,
        Cita.Estado.CANCELLED,
        Cita.Estado.NO_SHOW,
    ):
        e.crear_cita(estado=estado)

    datos = resumen(e)

    assert datos["ingresos_totales"] == Decimal("0")
    assert datos["ingresos_por_mes"] == []
    assert datos["servicios_mas_vendidos"] == []
    assert datos["productividad_de_barberos"] == []
    assert datos["barbero_mas_productivo"] is None


def test_los_servicios_se_ordenan_por_ventas_luego_ingresos_y_luego_id(
    escenario_metricas,
):
    e = escenario_metricas
    barba = e.nuevo_servicio("Barba", "15000.00")
    tinte = e.nuevo_servicio("Tinte", "15000.00")
    color = e.nuevo_servicio("Color", "40000.00")
    for servicio in (tinte, barba, color, e.servicio, e.servicio):
        e.cobrar_en(AYER, servicio=servicio)

    assert servicios(resumen(e)) == [
        ("Corte Clasico", 2, Decimal("50000.00")),
        ("Color", 1, Decimal("40000.00")),
        ("Barba", 1, Decimal("15000.00")),
        ("Tinte", 1, Decimal("15000.00")),
    ]


def test_un_servicio_renombrado_e_inactivo_sigue_en_una_sola_fila(escenario_metricas):
    e = escenario_metricas
    e.cobrar_en(AHORA - timedelta(days=2))
    e.servicio.name = "Corte Premium"
    e.servicio.is_active = False
    e.servicio.save(update_fields=["name", "is_active"])
    e.barbero.is_active = False
    e.barbero.save(update_fields=["is_active"])
    e.cobrar_en(AYER)

    datos = resumen(e)

    assert datos["servicios_mas_vendidos"] == [
        {
            "servicio_id": e.servicio.pk,
            "servicio": "Corte Premium",
            "ventas": 2,
            "ingresos": Decimal("50000.00"),
        }
    ]
    assert barberos(datos) == [("Juan", 2, Decimal("50000.00"))]


def test_el_mas_productivo_es_el_de_mas_ingresos_no_el_de_mas_servicios(
    escenario_metricas,
):
    e = escenario_metricas
    pedro = e.nuevo_barbero("Pedro")
    e.cobrar_en(AYER)
    e.cobrar_en(AYER)
    e.cobrar_en(AYER, barbero=pedro, servicio=e.nuevo_servicio("Color", "90000.00"))

    datos = resumen(e)

    assert datos["barbero_mas_productivo"] == {
        "barbero_id": pedro.pk,
        "barbero": "Pedro",
        "servicios": 1,
        "ingresos": Decimal("90000.00"),
    }
    assert barberos(datos) == [
        ("Pedro", 1, Decimal("90000.00")),
        ("Juan", 2, Decimal("50000.00")),
    ]


def test_el_empate_lo_gana_el_de_mas_servicios_y_luego_el_de_menor_id(
    escenario_metricas,
):
    e = escenario_metricas
    pedro = e.nuevo_barbero("Pedro")
    luis = e.nuevo_barbero("Luis")
    doble = e.nuevo_servicio("Doble", "50000.00")
    e.cobrar_en(AYER, barbero=luis, servicio=doble)
    e.cobrar_en(AYER, barbero=pedro, servicio=doble)
    e.cobrar_en(AYER)
    e.cobrar_en(AYER)

    assert barberos(resumen(e)) == [
        ("Juan", 2, Decimal("50000.00")),
        ("Pedro", 1, Decimal("50000.00")),
        ("Luis", 1, Decimal("50000.00")),
    ]


def test_los_cobros_de_otra_barberia_no_aparecen(escenario_metricas, otra_barberia):
    e = escenario_metricas
    ajena = e.crear_cita(
        barberia=otra_barberia.barberia,
        barbero=otra_barberia.barbero,
        servicio=otra_barberia.servicio,
    )
    services.registrar_pago(
        cita_id=ajena.pk,
        barberia=otra_barberia.barberia,
        administrador=otra_barberia.admin,
        metodo=Pago.Metodo.CASH,
        ahora=AYER,
    )
    e.cobrar_en(AYER)

    datos = resumen(e)

    assert datos["ingresos_totales"] == Decimal("25000.00")
    assert servicios(datos) == [("Corte Clasico", 1, Decimal("25000.00"))]
    assert barberos(datos) == [("Juan", 1, Decimal("25000.00"))]


def test_el_total_cuadra_con_la_caja_diaria_y_entre_indicadores(escenario_metricas):
    e = escenario_metricas
    pedro = e.nuevo_barbero("Pedro")
    barba = e.nuevo_servicio("Barba", "15000.50")
    momentos = [AHORA - timedelta(days=dias) for dias in (1, 10, 20)]
    for momento in momentos:
        e.cobrar_en(momento)
        e.cobrar_en(momento, barbero=pedro, servicio=barba)

    datos = resumen(e)
    dias = {timezone.localdate(momento, ZONA_HORARIA_BARBERIA) for momento in momentos}
    caja = sum(
        services.resumir_pagos_del_dia(e.barberia, dia)["summary"]["total_amount"]
        for dia in dias
    )

    assert datos["ingresos_totales"] == caja == Decimal("120001.50")
    assert sum(fila["total"] for fila in datos["ingresos_por_mes"]) == caja
    assert sum(fila["ingresos"] for fila in datos["servicios_mas_vendidos"]) == caja
    assert sum(fila["ingresos"] for fila in datos["productividad_de_barberos"]) == caja


def test_un_cobro_por_cero_pesos_cuenta_como_venta_sin_ingreso(escenario_metricas):
    e = escenario_metricas
    e.cobrar_en(AYER, servicio=e.nuevo_servicio("Cortesia", "0.00"))

    datos = resumen(e)

    assert servicios(datos) == [("Cortesia", 1, Decimal("0.00"))]
    assert datos["ingresos_totales"] == Decimal("0.00")


def test_el_calculo_usa_tres_consultas_sin_importar_cuantos_cobros_haya(
    escenario_metricas, django_assert_num_queries
):
    e = escenario_metricas
    for numero in range(4):
        barbero = e.nuevo_barbero(f"Barbero {numero}")
        servicio = e.nuevo_servicio(f"Servicio {numero}")
        e.cobrar_en(AYER, barbero=barbero, servicio=servicio)
        e.cobrar_en(AHORA - timedelta(days=25), barbero=barbero, servicio=servicio)

    with django_assert_num_queries(3):
        datos = resumen(e)

    assert len(datos["servicios_mas_vendidos"]) == 4
    assert len(datos["productividad_de_barberos"]) == 4
