"""SCRUM-119 / HU-17: QA del historial del cliente y de la privacidad de las notas.

Prueba lo que entrego SUB-17-B (SCRUM-117): la ficha del cliente
GET /api/v1/barbers/me/clients/{id}/history y POST .../notes, con JWT real.
Cubre los tres puntos de la subtarea:

1. Permisos por rol: el barbero que atiende al cliente y el administrador de la
   barberia si; el cliente, un barbero que no lo atiende y las cuentas sin
   barberia activa no.
2. Aislamiento entre barberias: ni las visitas ni las notas cruzan de negocio.
3. Notas fuera de las respuestas del cliente: ninguna ruta que el cliente
   puede consultar devuelve el texto de una nota.

Tambien revisa el contenido del historial (que solo cuenten las visitas
realizadas, con fecha de Bogota y servicio) y la validacion de las notas.
Las rutas y los nombres de campos viven en CONTRATO.
"""

from datetime import datetime, timedelta

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.barberias.models import Barberia, Membresia
from apps.barberos.jornada import ZONA_HORARIA_BARBERIA
from apps.barberos.models import Barbero
from apps.citas.models import Cita, NotaCliente
from apps.finanzas import services as finanzas
from conftest import DEFAULT_PASSWORD

pytestmark = pytest.mark.django_db

CONTRATO = {
    "historial": "/api/v1/barbers/me/clients/{id}/history",
    "notas": "/api/v1/barbers/me/clients/{id}/notes",
    "login": "/api/v1/auth/login",
    # Rutas que el cliente si puede consultar: ninguna debe traer notas.
    "rutas_del_cliente": [
        "/api/v1/appointments",
        "/api/v1/appointments/history",
        "/api/v1/payments/mine",
        "/api/v1/scores/me",
    ],
    "recibo": "/api/v1/payments/{id}/receipt",
    "max_nota": 500,
}

CLAVE = "NOTA-QA-119-ALERGIA-LOCION-X"


@pytest.fixture(autouse=True)
def limpiar_throttle():
    cache.clear()
    yield
    cache.clear()


def api_jwt(usuario=None):
    api = APIClient()
    if usuario is not None:
        token = AccessToken.for_user(usuario)
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return api


def historial(usuario, cliente_id):
    return api_jwt(usuario).get(CONTRATO["historial"].format(id=cliente_id))


def anotar(usuario, cliente_id, texto=CLAVE, **extra):
    return api_jwt(usuario).post(
        CONTRATO["notas"].format(id=cliente_id), {"text": texto, **extra}, format="json"
    )


@pytest.fixture
def ficha(escenario_cobro, make_user):
    """Barberia del catalogo: Juan (con cuenta) atiende al cliente; Pedro no."""
    e = escenario_cobro
    e.cuenta_juan = make_user("barbero", email="juan-scrum119@barberflow.test")
    Membresia.objects.create(user=e.cuenta_juan, barberia=e.barberia)
    e.barbero.user = e.cuenta_juan
    e.barbero.save(update_fields=["user"])

    e.cuenta_pedro = make_user("barbero", email="pedro-scrum119@barberflow.test")
    Membresia.objects.create(user=e.cuenta_pedro, barberia=e.barberia)
    e.pedro = Barbero.objects.create(
        barberia=e.barberia, name="Pedro", user=e.cuenta_pedro
    )
    return e


def agendar(e, inicio, estado=Cita.Estado.COMPLETED, *, barbero=None, servicio=None):
    barbero = barbero or e.barbero
    return Cita.objects.create(
        barberia=barbero.barberia,
        barber=barbero,
        service=servicio or e.servicio,
        client=e.cliente,
        status=estado,
        start_at=inicio,
        end_at=inicio + timedelta(minutes=30),
        price=e.servicio.price,
    )


def hace(dias, hora=10):
    dia = timezone.localdate(timezone=ZONA_HORARIA_BARBERIA) - timedelta(days=dias)
    return datetime(dia.year, dia.month, dia.day, hora, tzinfo=ZONA_HORARIA_BARBERIA)


@pytest.fixture
def atendido(ficha):
    """El cliente ya tuvo una visita con Juan hace 10 dias."""
    ficha.visita = agendar(ficha, hace(10))
    return ficha


# ---------------------------------------------------------------------------
# Contenido del historial
# ---------------------------------------------------------------------------


def test_solo_cuentan_las_visitas_realizadas(ficha):
    completada = agendar(ficha, hace(30))
    pagada = agendar(ficha, hace(20), Cita.Estado.PAID)
    agendar(ficha, hace(15), Cita.Estado.CANCELLED)
    agendar(ficha, hace(12), Cita.Estado.NO_SHOW)
    agendar(ficha, hace(-3), Cita.Estado.CONFIRMED)  # futura
    agendar(ficha, hace(-4), Cita.Estado.PENDING)  # futura

    respuesta = historial(ficha.cuenta_juan, ficha.cliente.pk)

    assert respuesta.status_code == 200
    visitas = respuesta.json()["history"]
    assert [v["id"] for v in visitas] == [pagada.pk, completada.pk]


def test_cada_visita_trae_fecha_y_servicio(atendido):
    (visita,) = historial(atendido.cuenta_juan, atendido.cliente.pk).json()["history"]

    assert visita["id"] == atendido.visita.pk
    assert visita["service_name"] == atendido.servicio.name
    assert visita["date"] == hace(10).date().isoformat()


def test_la_fecha_de_una_visita_de_noche_es_la_de_bogota(ficha):
    """Una cita a las 8 p. m. ya es del dia siguiente en UTC."""
    noche = hace(5, hora=20)
    agendar(ficha, noche)

    (visita,) = historial(ficha.cuenta_juan, ficha.cliente.pk).json()["history"]

    assert visita["date"] == noche.date().isoformat()


def test_las_visitas_van_de_la_mas_reciente_a_la_mas_antigua(ficha):
    vieja = agendar(ficha, hace(60))
    reciente = agendar(ficha, hace(2))
    media = agendar(ficha, hace(30))

    visitas = historial(ficha.cuenta_juan, ficha.cliente.pk).json()["history"]

    assert [v["id"] for v in visitas] == [reciente.pk, media.pk, vieja.pk]


def test_el_historial_trae_el_id_y_nombre_del_cliente(atendido):
    perfil = atendido.cliente.perfil
    perfil.full_name = "Carlos Cliente"
    perfil.save(update_fields=["full_name"])

    datos = historial(atendido.cuenta_juan, atendido.cliente.pk).json()

    assert datos["client_id"] == atendido.cliente.pk
    assert datos["client_name"] == "Carlos Cliente"


def test_cliente_con_cita_futura_y_sin_visitas_tiene_historial_vacio(ficha):
    agendar(ficha, hace(-2), Cita.Estado.CONFIRMED)

    respuesta = historial(ficha.cuenta_juan, ficha.cliente.pk)

    assert respuesta.status_code == 200
    assert respuesta.json()["history"] == []
    assert respuesta.json()["notes"] == []


def test_el_barbero_ve_tambien_las_visitas_con_sus_companeros(atendido):
    """La ficha es de la barberia: el historial no se limita al barbero."""
    con_pedro = agendar(atendido, hace(3), barbero=atendido.pedro)

    visitas = historial(atendido.cuenta_juan, atendido.cliente.pk).json()["history"]

    assert {v["id"] for v in visitas} == {con_pedro.pk, atendido.visita.pk}


# ---------------------------------------------------------------------------
# Notas internas
# ---------------------------------------------------------------------------


def test_el_barbero_agrega_una_nota_y_aparece_en_la_ficha(atendido):
    respuesta = anotar(atendido.cuenta_juan, atendido.cliente.pk)

    assert respuesta.status_code == 201
    nota = respuesta.json()
    assert nota["text"] == CLAVE
    assert {"id", "text", "created_at"} <= set(nota)
    notas = historial(atendido.cuenta_juan, atendido.cliente.pk).json()["notes"]
    assert [n["text"] for n in notas] == [CLAVE]


def test_barbero_y_admin_comparten_las_notas_de_la_barberia(atendido):
    agendar(atendido, hace(4), barbero=atendido.pedro)
    anotar(atendido.cuenta_juan, atendido.cliente.pk, "nota de Juan")
    anotar(atendido.admin, atendido.cliente.pk, "nota del admin")
    anotar(atendido.cuenta_pedro, atendido.cliente.pk, "nota de Pedro")

    for cuenta in (atendido.cuenta_juan, atendido.cuenta_pedro, atendido.admin):
        textos = [
            n["text"] for n in historial(cuenta, atendido.cliente.pk).json()["notes"]
        ]
        assert textos == ["nota de Pedro", "nota del admin", "nota de Juan"]


def test_la_nota_queda_con_el_autor_y_cliente_reales(atendido, make_user):
    """Mandar client, barberia o author en el cuerpo no cambia a quien pertenece."""
    intruso = make_user("cliente", email="otro-119@barberflow.test")
    otra = Barberia.objects.create(name="Otra 119")

    respuesta = anotar(
        atendido.cuenta_juan,
        atendido.cliente.pk,
        client=intruso.pk,
        barberia=otra.pk,
        author=intruso.pk,
    )

    assert respuesta.status_code == 201
    nota = NotaCliente.objects.get(pk=respuesta.json()["id"])
    assert nota.client_id == atendido.cliente.pk
    assert nota.barberia_id == atendido.barberia.pk
    assert nota.author_id == atendido.cuenta_juan.pk


def test_nota_de_500_caracteres_se_acepta(atendido):
    texto = "x" * CONTRATO["max_nota"]

    assert anotar(atendido.cuenta_juan, atendido.cliente.pk, texto).status_code == 201


@pytest.mark.parametrize(
    "texto",
    ["", "x" * (CONTRATO["max_nota"] + 1)],
    ids=["vacia", "501-caracteres"],
)
def test_nota_vacia_o_larga_se_rechaza(atendido, texto):
    respuesta = anotar(atendido.cuenta_juan, atendido.cliente.pk, texto)

    assert respuesta.status_code == 400
    assert "text" in respuesta.json()
    assert not NotaCliente.objects.exists()


def test_nota_sin_campo_text_se_rechaza(atendido):
    respuesta = api_jwt(atendido.cuenta_juan).post(
        CONTRATO["notas"].format(id=atendido.cliente.pk), {}, format="json"
    )

    assert respuesta.status_code == 400
    assert not NotaCliente.objects.exists()


@pytest.mark.parametrize("metodo", ["get", "put", "patch", "delete"])
def test_las_notas_no_se_editan_ni_se_borran(atendido, metodo):
    anotar(atendido.cuenta_juan, atendido.cliente.pk)

    respuesta = getattr(api_jwt(atendido.admin), metodo)(
        CONTRATO["notas"].format(id=atendido.cliente.pk),
        {"text": "cambiada"},
        format="json",
    )

    assert respuesta.status_code == 405
    assert list(NotaCliente.objects.values_list("text", flat=True)) == [CLAVE]


# ---------------------------------------------------------------------------
# 1. Permisos por rol
# ---------------------------------------------------------------------------


def test_visitante_sin_sesion_recibe_401(atendido):
    assert historial(None, atendido.cliente.pk).status_code == 401
    assert anotar(None, atendido.cliente.pk).status_code == 401


def test_token_invalido_recibe_401(atendido):
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION="Bearer token-que-no-existe")
    url = CONTRATO["historial"].format(id=atendido.cliente.pk)

    assert api.get(url).status_code == 401


def test_el_cliente_no_puede_ver_ni_escribir_su_propia_ficha(atendido):
    anotar(atendido.cuenta_juan, atendido.cliente.pk)

    lectura = historial(atendido.cliente, atendido.cliente.pk)
    escritura = anotar(atendido.cliente, atendido.cliente.pk, "me quito la nota")

    assert lectura.status_code == 403
    assert CLAVE.encode() not in lectura.content
    assert escritura.status_code == 403
    assert NotaCliente.objects.count() == 1


def test_un_cliente_no_puede_ver_la_ficha_de_otro(atendido, make_user):
    otro = make_user("cliente", email="curioso-119@barberflow.test")

    assert historial(otro, atendido.cliente.pk).status_code == 403


def test_barbero_que_no_atiende_al_cliente_recibe_404(atendido):
    """Pedro es de la misma barberia, pero nunca ha atendido a este cliente."""
    anotar(atendido.cuenta_juan, atendido.cliente.pk)

    lectura = historial(atendido.cuenta_pedro, atendido.cliente.pk)

    assert lectura.status_code == 404
    assert CLAVE.encode() not in lectura.content
    assert anotar(atendido.cuenta_pedro, atendido.cliente.pk).status_code == 404
    assert NotaCliente.objects.count() == 1


@pytest.mark.parametrize(
    "estado",
    [Cita.Estado.CANCELLED, Cita.Estado.AWAITING_DEPOSIT],
    ids=["cancelada", "esperando-abono"],
)
def test_una_cita_cancelada_o_sin_abono_no_abre_la_ficha(ficha, estado):
    agendar(ficha, hace(-2), estado)

    assert historial(ficha.cuenta_juan, ficha.cliente.pk).status_code == 404


@pytest.mark.parametrize(
    "estado",
    [Cita.Estado.PENDING, Cita.Estado.CONFIRMED, Cita.Estado.NO_SHOW],
)
def test_una_cita_vigente_o_no_asistida_si_abre_la_ficha(ficha, estado):
    agendar(ficha, hace(-2) if estado != Cita.Estado.NO_SHOW else hace(2), estado)

    assert historial(ficha.cuenta_juan, ficha.cliente.pk).status_code == 200


def test_el_admin_ve_la_ficha_de_cualquier_cliente_de_su_barberia(atendido):
    """Aunque el cliente solo haya ido con Juan."""
    respuesta = historial(atendido.admin, atendido.cliente.pk)

    assert respuesta.status_code == 200
    assert [v["id"] for v in respuesta.json()["history"]] == [atendido.visita.pk]


def test_cuenta_de_barbero_sin_ficha_de_barbero_recibe_403(atendido, make_user):
    suelto = make_user("barbero", email="suelto-119@barberflow.test")
    Membresia.objects.create(user=suelto, barberia=atendido.barberia)

    assert historial(suelto, atendido.cliente.pk).status_code == 403


@pytest.mark.parametrize("rol", ["barbero", "admin"])
def test_cuenta_sin_barberia_recibe_403(atendido, make_user, rol):
    sin_barberia = make_user(rol, email=f"sin-barberia-119-{rol}@barberflow.test")

    assert historial(sin_barberia, atendido.cliente.pk).status_code == 403


@pytest.mark.parametrize("quien", ["cuenta_juan", "admin"])
def test_barberia_inactiva_recibe_403(atendido, quien):
    Barberia.objects.filter(pk=atendido.barberia.pk).update(is_active=False)

    assert historial(getattr(atendido, quien), atendido.cliente.pk).status_code == 403


def test_cliente_que_no_existe_o_no_es_cliente_da_404(atendido):
    assert historial(atendido.admin, 999_999_999).status_code == 404
    # Un id que existe pero es de un barbero: no tiene citas como cliente.
    assert historial(atendido.admin, atendido.cuenta_pedro.pk).status_code == 404


# ---------------------------------------------------------------------------
# 2. Aislamiento entre barberias
# ---------------------------------------------------------------------------


@pytest.fixture
def dos_barberias(atendido, otra_barberia, make_user):
    """El mismo cliente va a las dos barberias; cada una escribe su nota."""
    cuenta = make_user("barbero", email="barbero-otra-119@barberflow.test")
    Membresia.objects.create(user=cuenta, barberia=otra_barberia.barberia)
    otra_barberia.barbero.user = cuenta
    otra_barberia.barbero.save(update_fields=["user"])
    otra_barberia.cuenta_barbero = cuenta
    otra_barberia.visita = agendar(
        atendido,
        hace(5),
        barbero=otra_barberia.barbero,
        servicio=otra_barberia.servicio,
    )

    anotar(atendido.cuenta_juan, atendido.cliente.pk, "nota de la barberia A")
    anotar(otra_barberia.admin, atendido.cliente.pk, "nota de la barberia B")
    return atendido, otra_barberia


def test_cada_barberia_ve_solo_sus_visitas_y_notas(dos_barberias):
    a, b = dos_barberias

    de_a = historial(a.admin, a.cliente.pk).json()
    de_b = historial(b.admin, a.cliente.pk).json()

    assert [v["id"] for v in de_a["history"]] == [a.visita.pk]
    assert [n["text"] for n in de_a["notes"]] == ["nota de la barberia A"]
    assert [v["id"] for v in de_b["history"]] == [b.visita.pk]
    assert [n["text"] for n in de_b["notes"]] == ["nota de la barberia B"]


def test_el_barbero_de_otra_barberia_no_ve_las_notas_de_esta(dos_barberias):
    a, b = dos_barberias

    respuesta = historial(b.cuenta_barbero, a.cliente.pk)

    assert respuesta.status_code == 200
    assert b"nota de la barberia A" not in respuesta.content


def test_admin_ajeno_sin_relacion_con_el_cliente_recibe_404(atendido, otra_barberia):
    anotar(atendido.cuenta_juan, atendido.cliente.pk)

    lectura = historial(otra_barberia.admin, atendido.cliente.pk)
    escritura = anotar(otra_barberia.admin, atendido.cliente.pk, "intruso")

    assert lectura.status_code == 404
    assert CLAVE.encode() not in lectura.content
    assert escritura.status_code == 404
    assert NotaCliente.objects.count() == 1


# ---------------------------------------------------------------------------
# 3. Notas fuera de las respuestas del cliente
# ---------------------------------------------------------------------------


@pytest.fixture
def cliente_con_todo(atendido):
    """Cliente con cita futura, cita cancelada, visita cobrada y una nota."""
    agendar(atendido, hace(-3), Cita.Estado.CONFIRMED)
    agendar(atendido, hace(8), Cita.Estado.CANCELLED)
    atendido.pago = finanzas.registrar_pago(
        cita_id=atendido.visita.pk,
        barberia=atendido.barberia,
        administrador=atendido.admin,
        metodo="CASH",
    )
    assert anotar(atendido.cuenta_juan, atendido.cliente.pk).status_code == 201
    return atendido


@pytest.mark.parametrize("ruta", CONTRATO["rutas_del_cliente"])
def test_ninguna_ruta_del_cliente_devuelve_las_notas(cliente_con_todo, ruta):
    respuesta = api_jwt(cliente_con_todo.cliente).get(ruta)

    assert respuesta.status_code == 200, (ruta, respuesta.status_code)
    assert CLAVE.encode() not in respuesta.content
    assert b'"notes"' not in respuesta.content


def test_el_recibo_del_cliente_no_trae_las_notas(cliente_con_todo):
    url = CONTRATO["recibo"].format(id=cliente_con_todo.pago.pk)

    respuesta = api_jwt(cliente_con_todo.cliente).get(url)

    assert respuesta.status_code == 200
    assert CLAVE.encode() not in respuesta.content


def test_el_login_del_cliente_no_trae_las_notas(cliente_con_todo):
    respuesta = APIClient().post(
        CONTRATO["login"],
        {"email": cliente_con_todo.cliente.email, "password": DEFAULT_PASSWORD},
        format="json",
    )

    assert respuesta.status_code == 200
    assert CLAVE.encode() not in respuesta.content
