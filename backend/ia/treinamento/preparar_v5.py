"""Combina o recorte PPE V2 com a calibração CFTV em um dataset unificado."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import yaml


CLASSES = (
    "mascara", "oculos", "colete", "luva", "sem_mascara",
    "sem_oculos", "sem_colete", "sem_luva", "pessoa", "sem_capacete",
)
DIVISOES = ("train", "val", "test")


def nomes(config):
    dados = yaml.safe_load(config.read_text(encoding="utf-8-sig"))
    valores = dados["names"]
    if isinstance(valores, dict):
        return [valores[indice] for indice in sorted(valores)]
    return list(valores)


def vincular(origem, destino):
    try:
        os.link(origem, destino)
    except OSError:
        shutil.copyfile(origem, destino)


def preparar(base, calibracao, saida, repeticoes):
    base, calibracao, saida = base.resolve(), calibracao.resolve(), saida.resolve()
    if saida.exists():
        raise ValueError(f"O destino já existe: {saida}")
    nomes_base = nomes(base / "data.yaml")
    nomes_calibracao = nomes(calibracao / "data.yaml")
    if nomes_base != list(CLASSES[:-1]):
        raise ValueError("O dataset base não possui as nove classes esperadas da V2.")
    mapa = {indice: CLASSES.index(nome) for indice, nome in enumerate(nomes_calibracao)}
    auditoria = {"classes": CLASSES, "repeticoes_calibracao": repeticoes, "divisoes": {}}

    saida.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=saida.parent, prefix="vigia-v5-") as temporario:
        destino = Path(temporario) / "dataset_v5"
        for divisao in DIVISOES:
            imagens = destino / divisao / "images"
            rotulos = destino / divisao / "labels"
            imagens.mkdir(parents=True)
            rotulos.mkdir()
            contagem = Counter()

            for imagem in sorted((base / divisao / "images").iterdir()):
                if not imagem.is_file():
                    continue
                vincular(imagem, imagens / imagem.name)
                origem_rotulo = base / divisao / "labels" / f"{imagem.stem}.txt"
                destino_rotulo = rotulos / f"{imagem.stem}.txt"
                if origem_rotulo.is_file():
                    vincular(origem_rotulo, destino_rotulo)
                    for linha in origem_rotulo.read_text(encoding="utf-8-sig").splitlines():
                        if linha.strip():
                            contagem[CLASSES[int(linha.split()[0])]] += 1
                else:
                    destino_rotulo.touch()

            vezes = repeticoes if divisao == "train" else 1
            for imagem in sorted((calibracao / divisao / "images").iterdir()):
                if not imagem.is_file() or imagem.suffix.lower() == ".npy":
                    continue
                origem_rotulo = calibracao / divisao / "labels" / f"{imagem.stem}.txt"
                linhas = []
                for linha in origem_rotulo.read_text(encoding="utf-8-sig").splitlines():
                    campos = linha.split()
                    classe = mapa[int(campos[0])]
                    linhas.append(" ".join([str(classe), *campos[1:]]))
                    contagem[CLASSES[classe]] += vezes
                for copia in range(vezes):
                    sufixo = f"_r{copia + 1:02d}" if vezes > 1 else ""
                    nome = f"cftv_{imagem.stem}{sufixo}{imagem.suffix.lower()}"
                    vincular(imagem, imagens / nome)
                    (rotulos / f"{Path(nome).stem}.txt").write_text(
                        "\n".join(linhas) + "\n", encoding="utf-8",
                    )

            auditoria["divisoes"][divisao] = {
                "imagens": len(list(imagens.iterdir())),
                "instancias_por_classe": dict(sorted(contagem.items())),
            }

        config = {
            "path": saida.as_posix(), "train": "train/images",
            "val": "val/images", "test": "test/images", "names": list(CLASSES),
        }
        (destino / "data.yaml").write_text(
            json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8",
        )
        (destino / "auditoria.json").write_text(
            json.dumps(auditoria, indent=2, ensure_ascii=False), encoding="utf-8",
        )
        destino.rename(saida)
    return auditoria


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--base", type=Path, required=True)
    cli.add_argument("--calibracao", type=Path, required=True)
    cli.add_argument("--saida", type=Path, required=True)
    cli.add_argument("--repeticoes-calibracao", type=int, default=6)
    args = cli.parse_args()
    if args.repeticoes_calibracao < 1:
        cli.error("Use ao menos uma repetição da calibração.")
    try:
        print(json.dumps(preparar(
            args.base, args.calibracao, args.saida, args.repeticoes_calibracao,
        ), indent=2, ensure_ascii=False))
    except (ValueError, OSError, KeyError) as erro:
        cli.exit(1, f"Erro: {erro}\n")


if __name__ == "__main__":
    main()
