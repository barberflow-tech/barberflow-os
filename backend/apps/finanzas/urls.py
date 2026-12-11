from django.urls import re_path

from .views import (
    CierreCajaView,
    ComisionesBarberoView,
    DashboardAnaliticoView,
    FinanzasView,
    MiSaldoBarberoView,
    MisPagosView,
    NominaView,
    PagosPendientesView,
    PagosView,
    ReciboView,
    ResumenDiarioView,
)

app_name = "finanzas"

urlpatterns = [
    re_path(r"^payroll/?$", NominaView.as_view(), name="nomina"),
    re_path(
        r"^payroll/(?P<barbero_id>\d{1,18})/commissions/?$",
        ComisionesBarberoView.as_view(),
        name="comisiones-barbero",
    ),
    re_path(
        r"^barbers/me/balance/?$", MiSaldoBarberoView.as_view(), name="mi-saldo-barbero"
    ),
    # Acepta /admin/finanzas y /admin/finanzas/ (mismo criterio que citas).
    re_path(r"^admin/finanzas/?$", FinanzasView.as_view(), name="finanzas"),
    # POST con barra final: APPEND_SLASH no puede redirigir un POST sin perder
    # el cuerpo, asi que la barra es opcional (igual que /appointments).
    re_path(r"^payments/?$", PagosView.as_view(), name="pagos"),
    re_path(
        r"^payments/daily-summary/?$",
        ResumenDiarioView.as_view(),
        name="resumen-diario",
    ),
    re_path(
        r"^payments/pending/?$", PagosPendientesView.as_view(), name="pagos-pendientes"
    ),
    re_path(r"^cash-closings/?$", CierreCajaView.as_view(), name="cierre-caja"),
    re_path(
        r"^analytics/dashboard/?$",
        DashboardAnaliticoView.as_view(),
        name="dashboard-analitico",
    ),
    re_path(r"^payments/mine/?$", MisPagosView.as_view(), name="pagos-mios"),
    # \d{1,18} cabe en un BigAutoField: un ID mayor es 404 en la ruta.
    re_path(
        r"^payments/(?P<pago_id>\d{1,18})/receipt/?$",
        ReciboView.as_view(),
        name="recibo",
    ),
]
