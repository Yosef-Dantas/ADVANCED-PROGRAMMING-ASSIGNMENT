"""Resume a disponibilidade das classes usadas pelo Vigia EPI no dataset original."""

from collections import Counter
from pathlib import Path
import json

from preparar import NOMES, ler_amostras, mapear_classes


def analisar(origem: Path) -> dict:
    mapa = mapear_classes(origem)
    resultado = {"classes": NOMES, "divisoes": {}}
    for divisao in ("train", "valid", "test"):
        amostras = ler_amostras(origem / divisao, mapa)
        imagens = Counter(classe for _, _, classes in amostras for classe in classes)
        instancias = Counter(
            caixa[0] for _, caixas, _ in amostras for caixa in caixas
        )
        resultado["divisoes"][divisao] = {
            "imagens": len(amostras),
            "imagens_positivas": sum(bool(classes) for _, _, classes in amostras),
            "imagens_background": sum(not classes for _, _, classes in amostras),
            "imagens_por_classe": {
                nome: imagens[indice] for indice, nome in enumerate(NOMES)
            },
            "instancias_por_classe": {
                nome: instancias[indice] for indice, nome in enumerate(NOMES)
            },
        }
    return resultado


if __name__ == "__main__":
    print(json.dumps(analisar(Path("ia/dados/original")), indent=2))
