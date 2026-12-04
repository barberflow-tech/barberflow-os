from django.urls import re_path

from .views import CalificarCitaView, MiReputacionView, PuntajesBarberosView

app_name = "calificaciones"

urlpatterns = [
    # \d{1,18} cabe en un BigAutoField: un ID mayor es 404 en la ruta.
    re_path(
        r"^appointments/(?P<cita_id>\d{1,18})/rating/?$",
        CalificarCitaView.as_view(),
        name="calificar-cita",
    ),
    re_path(
        r"^scores/barbers/?$", PuntajesBarberosView.as_view(), name="puntajes-barberos"
    ),
    re_path(r"^barbers/me/score/?$", MiReputacionView.as_view(), name="mi-reputacion"),
]
