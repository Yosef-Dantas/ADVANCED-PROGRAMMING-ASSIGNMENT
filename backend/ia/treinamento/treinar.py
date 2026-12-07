"""Treina o YOLO26n ou avalia um checkpoint no conjunto de teste."""

import argparse
import json
from pathlib import Path


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dados", type=Path, default=Path("ia/dados/recorte/data.yaml"))
    cli.add_argument("--modelo", default="yolo26n.pt")
    cli.add_argument("--epochs", type=int, default=10)
    cli.add_argument("--imgsz", type=int, default=640)
    cli.add_argument("--batch", type=int, default=8)
    cli.add_argument("--device", choices=("0", "cpu"), default="0")
    cli.add_argument("--workers", type=int, default=2)
    cli.add_argument("--seed", type=int, default=42)
    cli.add_argument("--name", default="treino")
    cli.add_argument("--patience", type=int, default=10)
    cli.add_argument("--optimizer", default="auto")
    cli.add_argument("--cache", choices=("false", "disk", "ram"), default="false")
    cli.add_argument("--project", type=Path, default=Path("backend/ia/resultados"))
    cli.add_argument("--avaliar", type=Path, metavar="BEST.PT")
    cli.add_argument("--avaliar-name", default="teste")
    args = cli.parse_args()

    if not args.dados.is_file():
        cli.error("Execute preparar.py primeiro ou informe --dados.")
    if args.avaliar and not args.avaliar.is_file():
        cli.error("Checkpoint informado em --avaliar não encontrado.")

    import torch
    from ultralytics import YOLO

    if args.device == "0" and not torch.cuda.is_available():
        cli.error("CUDA indisponível. Instale o PyTorch para a GPU ou use --device cpu.")
    cache = False if args.cache == "false" else args.cache
    opcoes = dict(data=str(args.dados.resolve()), imgsz=args.imgsz, batch=args.batch,
                  device=args.device, workers=args.workers, cache=cache,
                  project=str(args.project.resolve()))
    if args.avaliar:
        modelo = YOLO(str(args.avaliar.resolve()))
        metricas = modelo.val(split="test", name=args.avaliar_name, plots=True, **opcoes)
        classes = {}
        for posicao, indice in enumerate(metricas.box.ap_class_index):
            precisao, recall, map50, map95 = metricas.box.class_result(posicao)
            classes[modelo.names[int(indice)]] = dict(
                precisao=float(precisao), recall=float(recall),
                map50=float(map50), map50_95=float(map95),
            )
        caminho = Path(metricas.save_dir) / "metricas_por_classe.json"
        caminho.write_text(json.dumps(classes, indent=2), encoding="utf-8")
        print(f"Métricas: {caminho}")
        return

    modelo = YOLO(args.modelo)
    modelo.train(epochs=args.epochs, seed=args.seed, patience=args.patience,
                 optimizer=args.optimizer, name=args.name, **opcoes)
    print(f"Melhores pesos: {modelo.trainer.best}")


if __name__ == "__main__":
    main()
