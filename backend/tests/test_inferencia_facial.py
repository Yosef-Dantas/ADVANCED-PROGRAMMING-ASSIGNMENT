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


def test_epi_presente_prevalece_sobre_ausencia_da_mesma_pessoa():
    pessoa = {"caixa": [0, 0, 200, 400]}
    outra_pessoa = {"caixa": [300, 0, 500, 400]}
    ausencia = {"classe": "sem_luva", "caixa": [20, 250, 80, 360]}
    presente = {"classe": "sem_luva", "caixa": [140, 220, 185, 300]}

    assert MODULO.confirmado_presente(ausencia, [presente], [pessoa, outra_pessoa])
    assert MODULO.pessoa_do_sinal(ausencia["caixa"], [pessoa, outra_pessoa]) is pessoa

    presente_de_outra_pessoa = {
        "classe": "sem_luva", "caixa": [420, 220, 470, 300],
    }
    assert not MODULO.confirmado_presente(
        ausencia, [presente_de_outra_pessoa], [pessoa, outra_pessoa],
    )


def test_persistencia_exige_sinal_estavel_na_janela():
    assert MODULO.minimo_persistencia(10) == 4
    assert MODULO.minimo_persistencia(5) == 2
    assert MODULO.minimo_persistencia(3) == 2


def test_pessoa_sintetica_une_regioes_de_ausencia():
    ausencias = [
        {"caixa": [80, 20, 140, 90], "confianca": .91},
        {"caixa": [40, 150, 110, 360], "confianca": .84},
    ]
    pessoa = MODULO.pessoa_sintetica(ausencias, 200, 400)

    assert pessoa["sintetica"] is True
    assert pessoa["caixa"][0] < 40
    assert pessoa["caixa"][1] < 20
    assert pessoa["caixa"][2] > 140
    assert pessoa["caixa"][3] > 360
    assert MODULO.pessoa_sintetica(ausencias[:1], 200, 400) is None
