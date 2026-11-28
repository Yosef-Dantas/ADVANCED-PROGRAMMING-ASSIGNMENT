"""Gera um relatório JSON de possíveis ausências em janelas de 10 segundos."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path

JANELA_SEGUNDOS = 10
AUSENCIAS = {"sem_mascara", "sem_oculos", "sem_colete", "sem_luva"}


def analisar(video, modelo, amostras_por_segundo, limiar, device):
    import av

    indices = [int(indice) for indice, nome in modelo.names.items() if nome in AUSENCIAS]
    if len(indices) != len(AUSENCIAS):
        raise ValueError("O checkpoint deve conter as quatro classes sem_* geradas por preparar.py.")
    janelas = {}
    inicio = None
    ultimo_tempo = 0.0
    proxima_amostra = 0.0
    with av.open(str(video)) as arquivo:
        if not arquivo.streams.video:
            raise ValueError("O arquivo não contém uma faixa de vídeo.")
        faixa = arquivo.streams.video[0]
        intervalo = 1 / float(faixa.average_rate or 30)
        for quadro in arquivo.decode(faixa):
            if quadro.time is None:
                raise ValueError("O vídeo contém quadros sem timestamp.")
            if inicio is None:
                inicio = quadro.time
            tempo = quadro.time - inicio
            if tempo < ultimo_tempo:
                raise ValueError("O vídeo contém timestamps fora de ordem.")
            ultimo_tempo = tempo
            if quadro.duration and quadro.time_base:
                intervalo = float(quadro.duration * quadro.time_base)
            if tempo + 1e-7 < proxima_amostra:
                continue
            proxima_amostra = (math.floor((tempo + 1e-7) * amostras_por_segundo) + 1) / amostras_por_segundo
            janela = janelas.setdefault(int(tempo // JANELA_SEGUNDOS),
                                        {"quadros_analisados": 0, "indicadores": {}})
            janela["quadros_analisados"] += 1
            imagem = quadro.to_ndarray(format="bgr24")
            resultado = modelo.predict(imagem, classes=indices, conf=limiar, device=device, verbose=False)[0]
            melhores = {}
            for caixa in resultado.boxes:
                nome = modelo.names[int(caixa.cls.item())]
                confianca = float(caixa.conf.item())
                if nome not in melhores or confianca > melhores[nome][0]:
                    melhores[nome] = (confianca, caixa.xyxy[0].tolist())
            for nome, (confianca, coordenadas) in melhores.items():
                indicador = janela["indicadores"].setdefault(nome, {"quadros_com_sinal": 0})
                indicador["quadros_com_sinal"] += 1
                if confianca > indicador.get("confianca", -1):
                    indicador.update(confianca=confianca, instante_segundos=round(tempo, 3),
                                     caixa_xyxy=[round(valor) for valor in coordenadas])

    if inicio is None:
        raise ValueError("O vídeo não contém quadros decodificáveis.")
    duracao = ultimo_tempo + intervalo
    saida, totais = [], Counter()
    for indice in range(math.ceil(duracao / JANELA_SEGUNDOS)):
        janela = janelas.get(indice, {"quadros_analisados": 0, "indicadores": {}})
        indicadores = []
        for nome, sinal in sorted(janela["indicadores"].items()):
            if sinal["quadros_com_sinal"] >= 2:
                indicadores.append({"classe": nome, **sinal})
                totais[nome] += 1
        saida.append({
            "inicio_segundos": indice * JANELA_SEGUNDOS,
            "fim_segundos": round(min((indice + 1) * JANELA_SEGUNDOS, duracao), 3),
            "quadros_analisados": janela["quadros_analisados"],
            "possiveis_ausencias": indicadores,
        })
    return {"video": video.name, "duracao_segundos": round(duracao, 3),
            "janelas_com_sinal_por_classe": dict(sorted(totais.items())), "janelas": saida}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("video", type=Path)
    cli.add_argument("--pesos", type=Path, required=True)
    cli.add_argument("--saida", type=Path, required=True)
    cli.add_argument("--device", choices=("0", "cpu"), default="0")
    cli.add_argument("--amostras-por-segundo", type=int, default=2)
    cli.add_argument("--confianca", type=float, default=0.4)
    args = cli.parse_args()
    if not args.pesos.is_file() or not args.video.is_file():
        cli.error("Informe um vídeo local e o checkpoint treinado best.pt.")
    if args.saida.exists():
        cli.error("O relatório de destino já existe. Use outro caminho.")
    if args.amostras_por_segundo < 1 or not 0 < args.confianca <= 1:
        cli.error("Use amostragem positiva e confiança entre 0 (exclusivo) e 1.")

    import av
    from ultralytics import YOLO

    try:
        relatorio = analisar(args.video, YOLO(str(args.pesos.resolve())),
                             args.amostras_por_segundo, args.confianca, args.device)
        args.saida.parent.mkdir(parents=True, exist_ok=True)
        with args.saida.open("x", encoding="utf-8") as arquivo:
            json.dump(relatorio, arquivo, indent=2, ensure_ascii=False)
    except (ValueError, OSError, av.error.FFmpegError) as erro:
        cli.exit(1, f"Erro: {erro}\n")
    print(f"Relatório: {args.saida}")


if __name__ == "__main__":
    main()
