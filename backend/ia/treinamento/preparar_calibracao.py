"""Cria um dataset multirrótulo de calibração a partir de vídeos controlados."""

import argparse
from collections import Counter
import json
from pathlib import Path


CLASSES = ("sem_oculos", "sem_colete", "sem_luva", "sem_capacete")


def regioes_epi(classe, x1, y1, x2, y2, largura, altura):
    """Gera caixas distintas para que classes simultâneas não disputem a mesma âncora."""
    w, h = x2 - x1, y2 - y1
    proporcoes = {
        "sem_capacete": ((0.12, 0.00, 0.88, 0.27),),
        "sem_oculos": ((0.18, 0.16, 0.82, 0.39),),
        "sem_colete": ((0.08, 0.24, 0.92, 0.73),),
        "sem_luva": (
            (0.00, 0.32, 0.38, 0.92),
            (0.62, 0.32, 1.00, 0.92),
        ),
    }
    caixas = []
    for rx1, ry1, rx2, ry2 in proporcoes[classe]:
        ax1, ay1 = max(0, x1 + w * rx1), max(0, y1 + h * ry1)
        ax2, ay2 = min(largura, x1 + w * rx2), min(altura, y1 + h * ry2)
        caixas.append((
            ((ax1 + ax2) / 2) / largura,
            ((ay1 + ay2) / 2) / altura,
            (ax2 - ax1) / largura,
            (ay2 - ay1) / altura,
        ))
    return caixas


def ler_caso(valor):
    caminho, separador, classes = valor.partition("::")
    ausencias = tuple(item.strip() for item in classes.split(",") if item.strip())
    invalidas = sorted(set(ausencias).difference(CLASSES))
    if not separador or not caminho or not ausencias or invalidas:
        raise argparse.ArgumentTypeError(
            "Use VIDEO::classe,classe com classes válidas: " + ", ".join(CLASSES)
        )
    video = Path(caminho)
    if not video.is_file():
        raise argparse.ArgumentTypeError(f"Vídeo não encontrado: {video}")
    return video, ausencias


def divisao(indice):
    resto = indice % 10
    if resto == 0:
        return "test"
    if resto == 1:
        return "val"
    return "train"


def preparar(casos, detector, saida, amostras_por_segundo, confianca, device):
    import av
    from PIL import Image
    from ultralytics import YOLO

    if saida.exists():
        raise ValueError(f"O destino já existe: {saida}")
    saida.mkdir(parents=True)
    modelo = YOLO(str(detector))
    indice_pessoa = next(
        (int(indice) for indice, nome in modelo.names.items()
         if nome in {"person", "pessoa"}),
        None,
    )
    if indice_pessoa is None:
        modelo.set_classes(["person"])
        indice_pessoa = 0
    contagens = Counter()
    auditoria = {"classes": CLASSES, "videos": [], "divisoes": {}}

    for numero_video, (video, ausencias) in enumerate(casos):
        proxima_amostra = 0.0
        amostra = 0
        aproveitadas = 0
        with av.open(str(video)) as arquivo:
            faixa = arquivo.streams.video[0]
            origem = None
            for quadro in arquivo.decode(faixa):
                if quadro.time is None:
                    continue
                origem = quadro.time if origem is None else origem
                tempo = quadro.time - origem
                if tempo + 1e-7 < proxima_amostra:
                    continue
                proxima_amostra = (amostra + 1) / amostras_por_segundo
                amostra += 1
                imagem = quadro.to_ndarray(format="rgb24")
                altura, largura = imagem.shape[:2]
                resultado = modelo.predict(
                    imagem, classes=[indice_pessoa], conf=confianca,
                    device=device, verbose=False,
                )[0]
                pessoas = sorted(
                    resultado.boxes,
                    key=lambda caixa: float(caixa.conf.item()), reverse=True,
                )
                if not pessoas:
                    continue
                # Os vídeos de calibração têm uma pessoa por vez.
                x1, y1, x2, y2 = pessoas[0].xyxy[0].tolist()
                grupo = divisao(amostra + numero_video)
                imagens = saida / grupo / "images"
                rotulos = saida / grupo / "labels"
                imagens.mkdir(parents=True, exist_ok=True)
                rotulos.mkdir(parents=True, exist_ok=True)
                nome = f"v{numero_video + 1:02d}_{amostra:04d}"
                Image.fromarray(imagem).save(imagens / f"{nome}.jpg", quality=92)
                linhas = []
                for classe in ausencias:
                    for x, y, w, h in regioes_epi(
                        classe, x1, y1, x2, y2, largura, altura
                    ):
                        linhas.append(
                            f"{CLASSES.index(classe)} {x:.8f} {y:.8f} {w:.8f} {h:.8f}"
                        )
                (rotulos / f"{nome}.txt").write_text(
                    "\n".join(linhas) + "\n", encoding="utf-8",
                )
                contagens[(grupo, "imagens")] += 1
                for classe in ausencias:
                    contagens[(grupo, classe)] += len(regioes_epi(
                        classe, x1, y1, x2, y2, largura, altura
                    ))
                aproveitadas += 1
        auditoria["videos"].append({
            "arquivo": video.name,
            "ausencias": ausencias,
            "quadros_aproveitados": aproveitadas,
        })

    config = {
        "path": saida.resolve().as_posix(),
        "train": "train/images", "val": "val/images", "test": "test/images",
        "names": list(CLASSES),
    }
    (saida / "data.yaml").write_text(json.dumps(config, indent=2), encoding="utf-8")
    for grupo in ("train", "val", "test"):
        auditoria["divisoes"][grupo] = {
            "imagens": contagens[(grupo, "imagens")],
            "instancias_por_classe": {
                classe: contagens[(grupo, classe)] for classe in CLASSES
            },
        }
    (saida / "auditoria.json").write_text(
        json.dumps(auditoria, indent=2, ensure_ascii=False), encoding="utf-8",
    )
    return auditoria


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--caso", action="append", required=True, type=ler_caso)
    cli.add_argument("--detector", type=Path, required=True)
    cli.add_argument("--saida", type=Path, required=True)
    cli.add_argument("--amostras-por-segundo", type=int, default=2)
    cli.add_argument("--confianca", type=float, default=0.45)
    cli.add_argument("--device", choices=("0", "cpu"), default="0")
    args = cli.parse_args()
    if not args.detector.is_file():
        cli.error("O detector de pessoas não foi encontrado.")
    if args.amostras_por_segundo < 1 or not 0 < args.confianca <= 1:
        cli.error("Amostragem e confiança inválidas.")
    try:
        resultado = preparar(
            args.caso, args.detector, args.saida, args.amostras_por_segundo,
            args.confianca, args.device,
        )
    except (ValueError, OSError) as erro:
        cli.exit(1, f"Erro: {erro}\n")
    print(json.dumps(resultado, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
