import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.seed import pwd_context, seed_database
from app.models.models import AlcanceSala, Departamento, Usuario


def test_seed_produccion_sin_cuentas_demo(db):
    db.query(Usuario).delete()
    db.commit()
    with pytest.raises(RuntimeError, match="SISCAP_ADMIN_PASSWORD"):
        seed_database(db, production=True)
    assert db.query(Usuario).count() == 0
    clave = "solo-para-esta-prueba"
    seed_database(db, production=True, admin_password=clave)
    admin = db.query(Usuario).one()
    assert (admin.usuario, admin.rol) == ("admin", "ADMIN")
    assert pwd_context.verify(clave, admin.password)
    anterior = admin.password
    db.query(AlcanceSala).delete()
    db.commit()
    seed_database(db, production=True)
    assert db.query(Usuario).one().password == anterior
    assert db.query(AlcanceSala).count() == 0
    assert {d.codigo for d in db.query(Departamento)} == {"DPP", "SS", "CENTRAL"}


@pytest.mark.parametrize("cambio", [{"SECRET_KEY": "corta"}, {"DEBUG": True}, {"DATABASE_URL": "sqlite://"}])
def test_validacion_produccion(cambio):
    datos = dict(ENVIRONMENT="production", DEBUG=False, SECRET_KEY="x" * 32, DATABASE_URL="postgresql://db/prueba")
    with pytest.raises(ValidationError) as exc:
        Settings(**{**datos, **cambio})
    assert "input_value" not in str(exc.value)
