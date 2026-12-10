from django.urls import re_path

from .views import InsumosServicioView, ProductosView, ProductoView

app_name = "inventario"

urlpatterns = [
    re_path(r"^inventory/products/?$", ProductosView.as_view(), name="productos"),
    # \d{1,18} cabe en un BigAutoField: un ID mayor es 404 en la ruta.
    re_path(
        r"^inventory/products/(?P<producto_id>\d{1,18})/?$",
        ProductoView.as_view(),
        name="producto",
    ),
    re_path(
        r"^inventory/service-supplies/?$",
        InsumosServicioView.as_view(),
        name="insumos-servicio",
    ),
]
