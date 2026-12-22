import pytest

import exceptions as ex
from repository.database.models import WorkModel
from service import rules
from utils.locations import state


def test_modelo_de_trabalho():
    assert rules.work_model("hibrido") == WorkModel.HYBRID
    assert rules.work_model(" Híbrido ") == WorkModel.HYBRID
    assert rules.work_model("") is None and rules.work_model(None) is None
    with pytest.raises(ex.Invalid):
        rules.work_model("home office")


@pytest.mark.parametrize("model", [WorkModel.ONSITE, WorkModel.HYBRID])
def test_local_obrigatorio_quando_nao_e_remota(model):
    with pytest.raises(ex.Invalid):
        rules.require_place(model, False)
    rules.require_place(model, True)


def test_remota_e_vaga_antiga_nao_exigem_local():
    rules.require_place(WorkModel.REMOTE, False)
    rules.require_place(None, False)


def test_partes_do_endereco():
    assert rules.address_part("  Rua   das Flores ", "A rua", 160) == "Rua das Flores"
    assert rules.address_part("  ", "A rua", 160) is None
    with pytest.raises(ex.Invalid):
        rules.address_part("x" * 161, "A rua", 160)


def test_cep_e_estado():
    assert rules.zip_code("01310100") == "01310-100" and rules.zip_code("01310-100") == "01310-100"
    assert rules.zip_code(None) is None
    with pytest.raises(ex.Invalid):
        rules.zip_code("123")
    assert state(" sp ") == "SP"
    with pytest.raises(ex.Invalid):
        state("XX")
