from django.urls import re_path

from .views import (
    AgendaBarberoView,
    BloqueoAgendaDetalleView,
    BloqueosAgendaView,
    CancelarCitaView,
    CompletarCitaBarberoView,
    CrearCitaView,
    DisponibilidadView,
    HistorialCitasView,
    HistorialClienteView,
    NoAsistioCitaBarberoView,
    NotasClienteView,
    ReprogramarCitaView,
)

app_name = "citas"

urlpatterns = [
    re_path(r"^blocks/?$", BloqueosAgendaView.as_view(), name="bloqueos"),
    re_path(
        r"^blocks/(?P<pk>[0-9]+)/?$",
        BloqueoAgendaDetalleView.as_view(),
        name="bloqueo-detalle",
    ),
    # Acepta /appointments y /appointments/: APPEND_SLASH no puede redirigir
    # un POST sin perder el cuerpo.
    re_path(r"^appointments/?$", CrearCitaView.as_view(), name="crear"),
    re_path(
        r"^appointments/history/?$",
        HistorialCitasView.as_view(),
        name="historial",
    ),
    # \d{1,18} cabe en un BigAutoField: un ID mayor es 404 en la ruta, no un
    # desbordamiento de entero en la consulta.
    re_path(
        r"^appointments/(?P<cita_id>\d{1,18})/cancel/?$",
        CancelarCitaView.as_view(),
        name="cancelar",
    ),
    re_path(
        r"^appointments/(?P<cita_id>\d{1,18})/reschedule/?$",
        ReprogramarCitaView.as_view(),
        name="reprogramar",
    ),
    re_path(
        r"^appointments/mine/?$", AgendaBarberoView.as_view(), name="agenda-barbero"
    ),
    re_path(
        r"^appointments/(?P<cita_id>\d{1,18})/complete/?$",
        CompletarCitaBarberoView.as_view(),
        name="completar-barbero",
    ),
    re_path(
        r"^appointments/(?P<cita_id>\d{1,18})/no-show/?$",
        NoAsistioCitaBarberoView.as_view(),
        name="no-asistio-barbero",
    ),
    re_path(
        r"^barbers/me/clients/(?P<cliente_id>\d{1,18})/history/?$",
        HistorialClienteView.as_view(),
        name="historial-cliente",
    ),
    re_path(
        r"^barbers/me/clients/(?P<cliente_id>\d{1,18})/notes/?$",
        NotasClienteView.as_view(),
        name="notas-cliente",
    ),
    re_path(r"^availability/?$", DisponibilidadView.as_view(), name="disponibilidad"),
]
