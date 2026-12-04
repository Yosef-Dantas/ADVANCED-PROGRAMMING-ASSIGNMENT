"""Prepara a v2 com todos os exemplos úteis e balanceamento das classes raras."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import shutil
from tempfile import TemporaryDirectory

from preparar import NOMES, ler_amostras, mapear_classes

DIVISOES = ("test", "val", "train")


def assinatura(imagem: Path) -> bytes:
    return sha256(imagem.read_bytes()).digest()


def selecionar(amostras, fracao_background, ocupados, seed):
    aleatorio = Random(seed)
    positivas = [amostra for amostra in amostras if amostra[2]]
    backgrounds = [amostra for amostra in amostras if not amostra[2]]
    aleatorio.shuffle(positivas)
    aleatorio.shuffle(backgrounds)

    selecionadas = []
    duplicatas_removidas = 0
    for grupo, limite in (
        (positivas, None),
        (backgrounds, round(len(positivas) * fracao_background)),
    ):
        incluidas = 0
        for amostra in grupo:
            if limite is not None and incluidas >= limite:
                break
            marca = assinatura(amostra[0])
            if marca in ocupados:
                duplicatas_removidas += 1
                continue
            ocupados.add(marca)
            selecionadas.append(amostra)
            incluidas += 1
    return selecionadas, duplicatas_removidas


def criar_exposicoes_extras(amostras, meta, seed):
    """Repete no máximo uma vez imagens com classes abaixo da meta."""
    contagem = Counter(classe for _, _, classes in amostras for classe in classes)
    candidatas = [amostra for amostra in amostras if amostra[2]]
    Random(seed).shuffle(candidatas)
    extras = []
    usadas = set()

    while True:
        deficits = {classe: max(0, meta - contagem[classe]) for classe in range(len(NOMES))}
        if not any(deficits.values()):
            break
        melhor = max(
            (amostra for amostra in candidatas if amostra[0] not in usadas),
            key=lambda amostra: sum(deficits[classe] for classe in amostra[2]),
            default=None,
        )
        if melhor is None or not any(deficits[classe] for classe in melhor[2]):
            break
        usadas.add(melhor[0])
        extras.append(melhor)
        contagem.update(melhor[2])
    return extras


def gravar_amostra(amostra, imagens: Path, rotulos: Path, sufixo=""):
    imagem, caixas, _ = amostra
    nome = f"{imagem.stem}{sufixo}{imagem.suffix.lower()}"
    shutil.copyfile(imagem, imagens / nome)
    conteudo = "".join(" ".join(map(str, caixa)) + "\n" for caixa in caixas)
    (rotulos / f"{Path(nome).stem}.txt").write_text(conteudo, encoding="utf-8")


def preparar(origem, saida, seed, fracao_background, meta_balanceamento):
    origem, saida = origem.resolve(), saida.resolve()
    if saida.exists():
        raise ValueError(f"O destino já existe: {saida}. Use outro caminho.")
    mapa = mapear_classes(origem)
    saida.parent.mkdir(parents=True, exist_ok=True)
    ocupados = set()
    auditoria = {
        "versao": 2,
        "seed": seed,
        "fracao_background": fracao_background,
        "meta_balanceamento_treino": meta_balanceamento,
        "divisoes": {},
    }

    with TemporaryDirectory(dir=saida.parent, prefix="vigia-v2-") as temporario:
        destino = Path(temporario) / "recorte_v2"
        for posicao, divisao in enumerate(DIVISOES):
            pasta = origem / ("valid" if divisao == "val" else divisao)
            amostras = ler_amostras(pasta, mapa)
            selecionadas, duplicatas = selecionar(
                amostras, fracao_background, ocupados, seed + posicao
            )
            extras = (
                criar_exposicoes_extras(selecionadas, meta_balanceamento, seed)
                if divisao == "train"
                else []
            )
            imagens = destino / divisao / "images"
            rotulos = destino / divisao / "labels"
            imagens.mkdir(parents=True)
            rotulos.mkdir()
            for amostra in selecionadas:
                gravar_amostra(amostra, imagens, rotulos)
            for indice, amostra in enumerate(extras, 1):
                gravar_amostra(amostra, imagens, rotulos, f"_balance_{indice:05d}")

            base_classes = Counter(
                classe for _, _, classes in selecionadas for classe in classes
            )
            exposicoes_classes = base_classes.copy()
            exposicoes_classes.update(
                classe for _, _, classes in extras for classe in classes
            )
            instancias = Counter(
                caixa[0]
                for _, caixas, _ in (*selecionadas, *extras)
                for caixa in caixas
            )
            auditoria["divisoes"][divisao] = {
                "imagens_unicas": len(selecionadas),
                "imagens_positivas": sum(bool(classes) for _, _, classes in selecionadas),
                "imagens_background": sum(not classes for _, _, classes in selecionadas),
                "exposicoes_extras_balanceamento": len(extras),
                "duplicatas_removidas": duplicatas,
                "imagens_unicas_por_classe": {
                    nome: base_classes[indice] for indice, nome in enumerate(NOMES)
                },
                "exposicoes_por_classe": {
                    nome: exposicoes_classes[indice]
                    for indice, nome in enumerate(NOMES)
                },
                "instancias_por_classe": {
                    nome: instancias[indice] for indice, nome in enumerate(NOMES)
                },
            }

        config = {
            "path": saida.as_posix(),
            "train": "train/images",
            "val": "val/images",
            "test": "test/images",
            "names": NOMES,
        }
        (destino / "data.yaml").write_text(json.dumps(config, indent=2), encoding="utf-8")
        (destino / "auditoria.json").write_text(
            json.dumps(auditoria, indent=2), encoding="utf-8"
        )
        destino.rename(saida)
    return auditoria


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--origem", type=Path, default=Path("ia/dados/original"))
    cli.add_argument("--saida", type=Path, default=Path("ia/dados/recorte_v2"))
    cli.add_argument("--seed", type=int, default=84)
    cli.add_argument("--fracao-background", type=float, default=0.10)
    cli.add_argument("--meta-balanceamento", type=int, default=1400)
    args = cli.parse_args()
    if not 0 <= args.fracao_background <= 1:
        cli.error("--fracao-background deve estar entre 0 e 1.")
    try:
        print(
            json.dumps(
                preparar(
                    args.origem,
                    args.saida,
                    args.seed,
                    args.fracao_background,
                    args.meta_balanceamento,
                ),
                indent=2,
            )
        )
    except (ValueError, OSError, ImportError) as erro:
        cli.exit(1, f"Erro: {erro}\n")
