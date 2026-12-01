from django.urls import path

from .views import MiPuntajeView, PuntajesClientesView

app_name = "puntajes"

urlpatterns = [
    path("scores/me", MiPuntajeView.as_view(), name="mi-puntaje"),
    path("scores/clients", PuntajesClientesView.as_view(), name="puntajes-clientes"),
]
