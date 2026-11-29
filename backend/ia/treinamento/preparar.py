"""Seleciona 4.000 imagens de treino, 800 de validação e 800 de teste."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import re
import shutil
from tempfile import TemporaryDirectory

CLASSES = {
    "mask": "mascara", "goggles": "oculos", "safetyvest": "colete", "gloves": "luva",
    "nomask": "sem_mascara", "nogoggles": "sem_oculos", "nosafetyvest": "sem_colete",
    "nogloves": "sem_luva", "person": "pessoa",
}
NOMES = list(CLASSES.values())
LIMITES = {"test": 800, "val": 800, "train": 4000}
EXTENSOES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def mapear_classes(origem):
    import yaml

    config = yaml.safe_load((origem / "data.yaml").read_text(encoding="utf-8-sig"))
    nomes = config["names"]
    pares = nomes.items() if isinstance(nomes, dict) else enumerate(nomes)
    mapa = {}
    for indice, nome in pares:
        classe = CLASSES.get(re.sub("[^a-z0-9]", "", nome.lower()))
        if classe:
            destino = NOMES.index(classe)
            if destino in mapa.values():
                raise ValueError(f"Mais de um rótulo de origem corresponde à classe {classe}.")
            mapa[int(indice)] = destino
    faltam = [nome for i, nome in enumerate(NOMES) if i not in mapa.values()]
    if faltam:
        raise ValueError(f"Classes ausentes no data.yaml: {', '.join(faltam)}.")
    return mapa


def ler_amostras(pasta, mapa):
    imagens = sorted(
        arquivo for arquivo in (pasta / "images").iterdir()
        if arquivo.is_file() and arquivo.suffix.lower() in EXTENSOES
    )
    if len({arquivo.stem.casefold() for arquivo in imagens}) != len(imagens):
        raise ValueError(f"Imagens com nomes-base duplicados em {pasta}.")
    amostras = []
    for imagem in imagens:
        rotulo = pasta / "labels" / f"{imagem.stem}.txt"
        caixas = []
        if rotulo.is_file():
            for linha in rotulo.read_text(encoding="utf-8-sig").splitlines():
                campos = linha.split()
                if not campos:
                    continue
                if len(campos) != 5:
                    raise ValueError(f"Esperava uma caixa de detecção YOLO em {rotulo}.")
                indice = mapa.get(int(campos[0]))
                if indice is None:
                    continue
                coordenadas = tuple(map(float, campos[1:]))
                if not all(0 <= n <= 1 for n in coordenadas) or min(coordenadas[2:]) <= 0:
                    raise ValueError(f"Caixa YOLO inválida em {rotulo}.")
                caixas.append((indice, *campos[1:]))
        amostras.append((imagem, caixas, {caixa[0] for caixa in caixas}))
    return amostras


def selecionar(amostras, limite, minimo, ocupados):
    """Prioriza classes raras e evita imagens idênticas em divisões diferentes."""
    selecionadas = {}
    contagem = Counter()
    hashes = {}

    def incluir(amostra):
        imagem, _, classes = amostra
        if imagem in selecionadas or len(selecionadas) == limite:
            return
        if imagem not in hashes:
            hashes[imagem] = sha256(imagem.read_bytes()).digest()
        assinatura = hashes[imagem]
        if assinatura in ocupados:
            return
        ocupados.add(assinatura)
        selecionadas[imagem] = amostra
        contagem.update(classes)

    disponibilidade = Counter(classe for _, _, classes in amostras for classe in classes)
    for classe in sorted(range(len(NOMES)), key=lambda i: disponibilidade[i]):
        for amostra in amostras:
            if contagem[classe] >= minimo:
                break
            if classe in amostra[2]:
                incluir(amostra)
    for amostra in amostras:
        if len(selecionadas) == limite:
            break
        incluir(amostra)

    if len(selecionadas) != limite:
        raise ValueError(f"Esperava {limite} imagens únicas, encontrei {len(selecionadas)}.")
    sem_exemplo = [NOMES[i] for i in range(len(NOMES)) if contagem[i] == 0]
    if sem_exemplo:
        raise ValueError(f"Classes sem exemplos no recorte: {', '.join(sem_exemplo)}.")
    return selecionadas.values(), contagem


def preparar(origem, saida, seed):
    origem, saida = origem.resolve(), saida.resolve()
    if saida.exists():
        raise ValueError(f"O destino já existe: {saida}. Use outro caminho.")
    mapa = mapear_classes(origem)
    saida.parent.mkdir(parents=True, exist_ok=True)
    auditoria = {"seed": seed, "divisoes": {}}
    ocupados = set()
    with TemporaryDirectory(dir=saida.parent, prefix="vigia-") as temporario:
        destino = Path(temporario) / "recorte"
        for divisao, limite in LIMITES.items():
            pasta = origem / divisao
            if divisao == "val" and (origem / "valid").is_dir():
                pasta = origem / "valid"
            amostras = ler_amostras(pasta, mapa)
            Random(seed).shuffle(amostras)
            minimo = 50 if divisao == "train" else 20
            selecionadas, contagens = selecionar(amostras, limite, minimo, ocupados)
            imagens, rotulos = destino / divisao / "images", destino / divisao / "labels"
            imagens.mkdir(parents=True)
            rotulos.mkdir()
            for imagem, caixas, _ in selecionadas:
                shutil.copyfile(imagem, imagens / imagem.name)
                conteudo = "".join(" ".join(map(str, caixa)) + "\n" for caixa in caixas)
                (rotulos / f"{imagem.stem}.txt").write_text(conteudo, encoding="utf-8")
            auditoria["divisoes"][divisao] = {
                "imagens": limite,
                "imagens_por_classe": {nome: contagens[i] for i, nome in enumerate(NOMES)},
                "classes_abaixo_da_meta": [nome for i, nome in enumerate(NOMES) if contagens[i] < minimo],
            }
        config = {"path": saida.as_posix(), "train": "train/images", "val": "val/images",
                  "test": "test/images", "names": NOMES}
        # JSON é um subconjunto de YAML e evita formatação ambígua de caminhos Windows.
        (destino / "data.yaml").write_text(json.dumps(config, indent=2), encoding="utf-8")
        (destino / "auditoria.json").write_text(json.dumps(auditoria, indent=2), encoding="utf-8")
        destino.rename(saida)
    return auditoria


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--origem", type=Path, default=Path("ia/dados/original"))
    cli.add_argument("--saida", type=Path, default=Path("ia/dados/recorte"))
    cli.add_argument("--seed", type=int, default=42)
    args = cli.parse_args()
    try:
        print(json.dumps(preparar(args.origem, args.saida, args.seed), indent=2))
    except (ValueError, OSError, ImportError) as erro:
        cli.exit(1, f"Erro: {erro}\n")
