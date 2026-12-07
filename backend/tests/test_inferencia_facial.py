import importlib.util
from pathlib import Path


CAMINHO = Path(__file__).parents[1] / "ia" / "inferencia" / "analisar_video.py"
SPEC = importlib.util.spec_from_file_location("analisar_video", CAMINHO)
MODULO = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULO)


def test_classes_e_associacao_da_identidade():
    assert MODULO.AUSENCIAS == {
        "sem_oculos", "sem_colete", "sem_luva", "sem_capacete",
    }
    pessoa = {"caixa": [0, 0, 200, 400]}
    identidade = {"id": "ana", "similaridade": .82}
    rosto = {"caixa": [50, 20, 150, 130], "identidade": identidade}
    MODULO.associar_rostos([rosto], [pessoa])

    assert MODULO.identidade_do_sinal(
        "sem_oculos", [60, 40, 140, 115], [rosto], [pessoa]
    ) is rosto
    assert MODULO.identidade_do_sinal(
        "sem_colete", [40, 130, 160, 330], [rosto], [pessoa]
    ) is rosto
    assert MODULO.identidade_do_sinal(
        "sem_capacete", [40, 0, 160, 150], [rosto], [pessoa]
    ) is rosto
    assert MODULO.identidade_do_sinal(
        "sem_oculos", [400, 400, 500, 500], [rosto], [pessoa]
    ) is None
