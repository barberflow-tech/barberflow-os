from django.urls import re_path

from .views import WebhookAbonoView

app_name = "pagos"

urlpatterns = [
    re_path(r"^deposits/webhook/?$", WebhookAbonoView.as_view(), name="webhook-abono"),
]
