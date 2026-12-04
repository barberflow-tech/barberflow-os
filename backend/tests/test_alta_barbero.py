"""El administrador da de alta como barbero a un usuario con ese rol."""

import pytest

from apps.barberias.models import Membresia
from apps.barberos.models import Barbero

pytestmark = pytest.mark.django_db

ALTA = "/api/v1/barbers"
CANDIDATOS = "/api/v1/barbers/candidates"


@pytest.fixture
def personal(make_user):
    """Crea un usuario con rol y, si se pide, vinculado a una barbería."""

    def _crear(rol, barberia, correo, nombre=""):
        usuario = make_user(rol, email=correo)
        usuario.perfil.full_name = nombre
        usuario.perfil.save()
        if barberia is not None:
            Membresia.objects.create(user=usuario, barberia=barberia)
        return usuario

    return _crear


def test_candidatos_son_los_barberos_de_la_barberia_sin_ficha(
    escenario_cobro, otra_barberia, personal, api_de
):
    e = escenario_cobro
    nuevo = personal("barbero", e.barberia, "nuevo@barberflow.test", "Ana Nueva")
    con_ficha = personal("barbero", e.barberia, "ya@barberflow.test")
    e.barbero.user = con_ficha
    e.barbero.save(update_fields=["user"])
    personal("cliente", e.barberia, "cliente2@barberflow.test")
    personal("barbero", otra_barberia.barberia, "ajeno@barberflow.test")

    respuesta = api_de(e.admin).get(CANDIDATOS)

    assert respuesta.status_code == 200
    assert respuesta.json() == [
        {"user_id": nuevo.pk, "name": "Ana Nueva", "email": nuevo.email}
    ]


def test_admin_da_de_alta_y_el_barbero_aparece_en_la_lista(
    escenario_cobro, personal, api_de
):
    e = escenario_cobro
    nuevo = personal("barbero", e.barberia, "nuevo@barberflow.test", "Ana Nueva")

    respuesta = api_de(e.admin).post(ALTA, {"user_id": nuevo.pk}, format="json")

    assert respuesta.status_code == 201
    barbero = Barbero.objects.get(user=nuevo)
    assert (barbero.name, barbero.barberia, barbero.is_active) == (
        "Ana Nueva",
        e.barberia,
        True,
    )
    assert respuesta.json()["id"] == barbero.pk
    assert barbero.pk in [b["id"] for b in api_de().get(ALTA).json()]
    assert api_de(e.admin).get(CANDIDATOS).json() == []


@pytest.mark.parametrize(
    "enviado,esperado", [("  Anita  ", "Anita"), ("", "sin.nombre")]
)
def test_nombre_publico_elegido_o_derivado_del_correo(
    escenario_cobro, personal, api_de, enviado, esperado
):
    e = escenario_cobro
    nuevo = personal("barbero", e.barberia, "sin.nombre@barberflow.test")

    respuesta = api_de(e.admin).post(
        ALTA, {"user_id": nuevo.pk, "name": enviado}, format="json"
    )

    assert respuesta.status_code == 201
    assert respuesta.json()["name"] == esperado


@pytest.mark.parametrize("caso", ["cliente", "ajeno", "con_ficha", "inexistente"])
def test_rechaza_a_quien_no_puede_darse_de_alta(
    escenario_cobro, otra_barberia, personal, api_de, caso
):
    e = escenario_cobro
    if caso == "cliente":
        pk = personal("cliente", e.barberia, "c@barberflow.test").pk
    elif caso == "ajeno":
        pk = personal("barbero", otra_barberia.barberia, "a@barberflow.test").pk
    elif caso == "con_ficha":
        usuario = personal("barbero", e.barberia, "f@barberflow.test")
        e.barbero.user = usuario
        e.barbero.save(update_fields=["user"])
        pk = usuario.pk
    else:
        pk = 999999
    antes = Barbero.objects.count()

    respuesta = api_de(e.admin).post(ALTA, {"user_id": pk}, format="json")

    assert respuesta.status_code == 400
    assert Barbero.objects.count() == antes


@pytest.mark.parametrize(
    "rol,codigo", [(None, 401), ("cliente", 403), ("barbero", 403), ("admin", 403)]
)
def test_alta_y_candidatos_exigen_admin_con_barberia(
    escenario_cobro, personal, make_user, api_de, rol, codigo
):
    e = escenario_cobro
    nuevo = personal("barbero", e.barberia, "nuevo@barberflow.test")
    # El admin de este caso no tiene barbería.
    actor = make_user(rol, email=f"actor-{rol}@barberflow.test") if rol else None
    api = api_de(actor)

    assert api.get(CANDIDATOS).status_code == codigo
    assert api.post(ALTA, {"user_id": nuevo.pk}, format="json").status_code == codigo
    assert not Barbero.objects.filter(user=nuevo).exists()
