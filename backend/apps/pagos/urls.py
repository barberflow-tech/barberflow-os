from django.urls import re_path

from .views import RegistrarAbonoManualView, WebhookAbonoView

app_name = "pagos"

urlpatterns = [
    re_path(r"^deposits/webhook/?$", WebhookAbonoView.as_view(), name="webhook-abono"),
    re_path(
        r"^deposits/(?P<referencia>[\w-]+)/register/?$",
        RegistrarAbonoManualView.as_view(),
        name="registrar-abono",
    ),
]
