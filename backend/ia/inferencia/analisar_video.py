"""Analisa ausências de EPI e, opcionalmente, associa trabalhadores cadastrados."""

import argparse
from collections import Counter
import json
import math
from os import getenv
from pathlib import Path
import sqlite3
import sys

JANELA_SEGUNDOS = 10
# Máscara permanece fora do escopo da apresentação. A V5 unificada cobre
# óculos, colete, luvas, capacete, pessoa e os rótulos positivos de EPI.
AUSENCIAS = {"sem_oculos", "sem_colete", "sem_luva", "sem_capacete"}
AUSENCIAS_PRINCIPAIS = AUSENCIAS - {"sem_capacete"}
PRESENTES_PRINCIPAIS = {
    "oculos": "sem_oculos",
    "colete": "sem_colete",
    "luva": "sem_luva",
}
ROTULOS_AUXILIARES = {
    "person without safety goggles": "sem_oculos",
    "person without a safety vest": "sem_colete",
    "person without safety gloves": "sem_luva",
    "person without a hard hat": "sem_capacete",
}
ROTULOS_PRESENTES = {
    "safety goggles": "sem_oculos",
    "safety vest": "sem_colete",
    "safety gloves": "sem_luva",
    "safety helmet": "sem_capacete",
}
LIMIARES_CALIBRADOS = {
    "sem_oculos": 0.70,
    "sem_colete": 0.70,
    "sem_luva": 0.56,
    "sem_capacete": 0.70,
}
RAIZ = Path(__file__).resolve().parents[2]


def classe_auxiliar(rotulo):
    if rotulo in AUSENCIAS:
        return rotulo
    return ROTULOS_AUXILIARES.get(rotulo) or ROTULOS_PRESENTES.get(rotulo)


def carregar_biometria(banco, chave, modelo, device, reconhecedor=None):
    sys.path.insert(0, str(RAIZ))
    from app.biometria import CofreBiometrico, ReconhecedorFacial

    cofre = CofreBiometrico(chave)
    with sqlite3.connect(banco) as db:
        linhas = db.execute(
            "SELECT id, nome, email, embeddings FROM trabalhadores WHERE ativo = 1 ORDER BY id"
        ).fetchall()
    galeria = [
        {
            "id": identificador,
            "nome": nome,
            "email": email,
            "embeddings": cofre.decifrar(embeddings),
        }
        for identificador, nome, email, embeddings in linhas
    ]
    if not galeria:
        return None, []
    return reconhecedor or ReconhecedorFacial(modelo, device), galeria


def centro(caixa):
    return ((caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2)


def contem(caixa, ponto):
    return caixa[0] <= ponto[0] <= caixa[2] and caixa[1] <= ponto[1] <= caixa[3]


def pessoa_do_sinal(caixa, pessoas):
    ponto = centro(caixa)
    candidatas = [pessoa for pessoa in pessoas if contem(pessoa["caixa"], ponto)]
    return min(
        candidatas,
        key=lambda item: (item["caixa"][2] - item["caixa"][0])
        * (item["caixa"][3] - item["caixa"][1]),
        default=None,
    )


def confirmado_presente(ausencia, presentes, pessoas=()):
    pessoa_ausencia = pessoa_do_sinal(ausencia["caixa"], pessoas)
    for presente in presentes:
        if presente["classe"] != ausencia["classe"]:
            continue
        if contem(ausencia["caixa"], centro(presente["caixa"])):
            return True
        pessoa_presente = pessoa_do_sinal(presente["caixa"], pessoas)
        if pessoa_ausencia is not None and pessoa_presente is pessoa_ausencia:
            return True
    return False


def regiao_ausencia(classe, caixa):
    x1, y1, x2, y2 = caixa
    altura = y2 - y1
    if classe == "sem_capacete":
        return [x1, y1, x2, y1 + altura * 0.28]
    if classe == "sem_oculos":
        return [x1, y1, x2, y1 + altura * 0.38]
    if classe == "sem_colete":
        return [x1, y1 + altura * 0.18, x2, y1 + altura * 0.72]
    return caixa


def minimo_persistencia(quadros_analisados):
    """Exige um sinal estável em 40% da janela, com ao menos dois quadros."""
    return max(2, math.ceil(quadros_analisados * 0.40))


def pessoa_sintetica(ausencias, largura, altura):
    """Delimita a pessoa única pela união de duas ou mais regiões de ausência."""
    if len(ausencias) < 2:
        return None
    caixas = [item["caixa"] for item in ausencias]
    x1, y1 = min(c[0] for c in caixas), min(c[1] for c in caixas)
    x2, y2 = max(c[2] for c in caixas), max(c[3] for c in caixas)
    margem_x = max((x2 - x1) * 0.08, 8)
    margem_y = max((y2 - y1) * 0.05, 8)
    return {
        "classe": "pessoa", "confianca": min(i["confianca"] for i in ausencias),
        "caixa": [max(0, x1 - margem_x), max(0, y1 - margem_y),
                  min(largura - 1, x2 + margem_x), min(altura - 1, y2 + margem_y)],
        "sintetica": True,
    }


def associar_rostos(rostos, pessoas):
    for rosto in rostos:
        ponto = centro(rosto["caixa"])
        candidatas = [pessoa for pessoa in pessoas if contem(pessoa["caixa"], ponto)]
        rosto["pessoa"] = min(
            candidatas,
            key=lambda item: (item["caixa"][2] - item["caixa"][0])
            * (item["caixa"][3] - item["caixa"][1]),
            default=None,
        )


def identidade_do_sinal(classe, caixa, rostos, pessoas):
    if not rostos:
        return None
    rostos_identificados = [rosto for rosto in rostos if rosto.get("identidade")]
    ponto = centro(caixa)
    if classe in {"sem_colete", "sem_luva", "sem_capacete"}:
        pessoa = pessoa_do_sinal(caixa, pessoas)
        if pessoa is None:
            # Os vídeos da apresentação contêm uma pessoa por vez. A caixa
            # regional do EPI pode existir mesmo quando o detector geral não
            # produz uma caixa de pessoa; nesse caso, a única face reconhecida
            # é uma associação inequívoca.
            return rostos_identificados[0] if len(rostos_identificados) == 1 else None
        return max(
            (
                rosto
                for rosto in rostos
                if rosto.get("pessoa") is pessoa and rosto.get("identidade")
            ),
            key=lambda item: item["identidade"]["similaridade"],
            default=None,
        )

    # A caixa de sem_oculos deve se sobrepor ou estar próxima do rosto.
    candidatos = []
    for rosto in rostos:
        if not rosto.get("identidade"):
            continue
        face = rosto["caixa"]
        face_centro = centro(face)
        largura = max(face[2] - face[0], 1)
        altura = max(face[3] - face[1], 1)
        distancia = ((ponto[0] - face_centro[0]) / largura) ** 2 + (
            (ponto[1] - face_centro[1]) / altura
        ) ** 2
        if contem(caixa, face_centro) or contem(face, ponto) or distancia <= 2.25:
            candidatos.append((distancia, rosto))
    return min(candidatos, key=lambda item: item[0], default=(None, None))[1]


def analisar(
    video,
    modelo,
    amostras_por_segundo,
    limiar,
    device,
    reconhecedor=None,
    galeria=None,
    limiar_facial=0.48,
    margem_facial=0.05,
    modelo_auxiliar=None,
    limiar_auxiliar=0.12,
):
    import av

    nomes = dict(modelo.names)
    # A V5 contém as quatro ausências. A compatibilidade opcional com modelos
    # anteriores é mantida para relatórios já existentes.
    ausencias_do_modelo = (
        AUSENCIAS if AUSENCIAS.issubset(nomes.values()) else AUSENCIAS_PRINCIPAIS
    )
    indices_ausencias = [
        int(indice) for indice, nome in nomes.items() if nome in ausencias_do_modelo
    ]
    indices_presentes = [
        int(indice) for indice, nome in nomes.items() if nome in PRESENTES_PRINCIPAIS
    ]
    if not AUSENCIAS_PRINCIPAIS.issubset(nomes.values()):
        faltantes = sorted(AUSENCIAS_PRINCIPAIS.difference(nomes.values()))
        raise ValueError(
            f"Checkpoint sem as classes configuradas: {', '.join(faltantes)}."
        )
    if modelo_auxiliar:
        classes_auxiliares = {
            classe_auxiliar(nome) for nome in modelo_auxiliar.names.values()
        }
        if "sem_capacete" not in classes_auxiliares:
            raise ValueError(
                "O modelo auxiliar não contém a classe de ausência de capacete."
            )
    indice_pessoa = next(
        (int(indice) for indice, nome in nomes.items() if nome == "pessoa"), None
    )
    if reconhecedor and indice_pessoa is None:
        raise ValueError("O reconhecimento facial exige a classe pessoa no checkpoint.")
    indices = (
        indices_ausencias
        + indices_presentes
        + ([indice_pessoa] if indice_pessoa is not None else [])
    )
    identificar = None
    if reconhecedor:
        sys.path.insert(0, str(RAIZ))
        from app.biometria import identificar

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
            proxima_amostra = (
                math.floor((tempo + 1e-7) * amostras_por_segundo) + 1
            ) / amostras_por_segundo
            janela = janelas.setdefault(
                int(tempo // JANELA_SEGUNDOS),
                {"quadros_analisados": 0, "indicadores": {}, "presencas": {}},
            )
            janela["quadros_analisados"] += 1
            imagem = quadro.to_ndarray(format="bgr24")
            resultado = modelo.predict(
                imagem,
                classes=indices,
                conf=min(limiar, 0.05),
                device=device,
                verbose=False,
            )[0]
            ausencias, pessoas, presentes = [], [], []
            for caixa in resultado.boxes:
                nome = nomes[int(caixa.cls.item())]
                dados = {
                    "classe": nome,
                    "confianca": float(caixa.conf.item()),
                    "caixa": caixa.xyxy[0].tolist(),
                }
                if nome == "pessoa":
                    pessoas.append(dados)
                elif nome in PRESENTES_PRINCIPAIS:
                    presentes.append({**dados, "classe": PRESENTES_PRINCIPAIS[nome]})
                elif nome in ausencias_do_modelo and dados["confianca"] >= limiar:
                    ausencias.append(dados)
            # O checkpoint unificado pode retornar simultaneamente uma classe
            # positiva e sua ausência. A evidência positiva da mesma pessoa
            # prevalece para evitar alertas contraditórios.
            ausencias = [
                ausencia
                for ausencia in ausencias
                if not confirmado_presente(ausencia, presentes, pessoas)
            ]
            if modelo_auxiliar:
                resultado_auxiliar = modelo_auxiliar.predict(
                    imagem,
                    conf=min(limiar_auxiliar, 0.05),
                    device=device,
                    verbose=False,
                )[0]
                nomes_auxiliares = dict(modelo_auxiliar.names)
                candidatas_auxiliares = []
                for caixa in resultado_auxiliar.boxes:
                    rotulo = nomes_auxiliares[int(caixa.cls.item())]
                    classe = classe_auxiliar(rotulo)
                    if not classe:
                        continue
                    dados = {
                        "classe": classe,
                        "confianca": float(caixa.conf.item()),
                        "caixa": caixa.xyxy[0].tolist(),
                    }
                    if rotulo in ROTULOS_PRESENTES:
                        presentes.append(dados)
                    elif dados["confianca"] >= max(
                        limiar_auxiliar,
                        (
                            LIMIARES_CALIBRADOS.get(classe, limiar_auxiliar)
                            if rotulo in AUSENCIAS
                            else limiar_auxiliar
                        ),
                    ):
                        candidatas_auxiliares.append(
                            {
                                **dados,
                                "regional": rotulo in AUSENCIAS,
                            }
                        )
                for dados in candidatas_auxiliares:
                    if confirmado_presente(dados, presentes, pessoas):
                        continue
                    regional = dados.pop("regional")
                    if regional:
                        # O checkpoint calibrado já retorna a região específica do EPI.
                        ausencias.append(dados)
                    else:
                        pessoa = {**dados, "classe": "pessoa"}
                        ausencias.append(
                            {
                                **dados,
                                "caixa": regiao_ausencia(
                                    dados["classe"], dados["caixa"]
                                ),
                            }
                        )
                        # As classes abertas representam a pessoa inteira e também
                        # ajudam a associar o rosto quando o principal não detecta pessoa.
                        pessoas.append(pessoa)
            if not pessoas:
                sintetica = pessoa_sintetica(
                    ausencias, imagem.shape[1], imagem.shape[0],
                )
                if sintetica:
                    pessoas.append(sintetica)
            for classe in {
                item["classe"] for item in presentes if item["confianca"] >= 0.10
            }:
                janela["presencas"][classe] = janela["presencas"].get(classe, 0) + 1
            if not ausencias:
                continue

            rostos = reconhecedor.observar_video(imagem) if reconhecedor else []
            if rostos:
                associar_rostos(rostos, pessoas)
                for rosto in rostos:
                    rosto["identidade"] = identificar(
                        rosto["embedding"], galeria, limiar_facial, margem_facial
                    )

            vistos_no_quadro = set()
            for ausencia in sorted(
                ausencias, key=lambda item: item["confianca"], reverse=True
            ):
                pessoa = pessoa_do_sinal(ausencia["caixa"], pessoas)
                caixa_evidencia = pessoa["caixa"] if pessoa else ausencia["caixa"]
                rosto = identidade_do_sinal(
                    ausencia["classe"], ausencia["caixa"], rostos, pessoas
                )
                identidade = rosto.get("identidade") if rosto else None
                chave = (
                    ausencia["classe"],
                    identidade["id"] if identidade else "desconhecido",
                )
                if chave in vistos_no_quadro:
                    continue
                vistos_no_quadro.add(chave)
                indicador = janela["indicadores"].setdefault(
                    chave, {"classe": ausencia["classe"], "quadros_com_sinal": 0}
                )
                indicador["quadros_com_sinal"] += 1
                if ausencia["confianca"] > indicador.get("confianca", -1):
                    indicador.update(
                        confianca=ausencia["confianca"],
                        instante_segundos=round(tempo, 3),
                        # Uma ausência não é um objeto que possa ser delimitado.
                        # A evidência destaca o trabalhador ao qual o alerta se
                        # refere, evitando caixas arbitrárias em braços/pernas.
                        caixa_xyxy=[round(valor) for valor in caixa_evidencia],
                    )
                if identidade and identidade["similaridade"] > indicador.get(
                    "similaridade_facial", -1
                ):
                    indicador.update(
                        trabalhador_id=identidade["id"],
                        trabalhador_nome=identidade["nome"],
                        trabalhador_email=identidade["email"],
                        similaridade_facial=identidade["similaridade"],
                    )

    if inicio is None:
        raise ValueError("O vídeo não contém quadros decodificáveis.")
    duracao = ultimo_tempo + intervalo
    saida, totais = [], Counter()
    for indice in range(math.ceil(duracao / JANELA_SEGUNDOS)):
        janela = janelas.get(
            indice,
            {"quadros_analisados": 0, "indicadores": {}, "presencas": {}},
        )
        indicadores = []
        por_classe = {}
        for sinal in janela["indicadores"].values():
            por_classe.setdefault(sinal["classe"], []).append(sinal)
        consolidados = []
        for classe, sinais in por_classe.items():
            minimo_presenca = max(2, round(janela["quadros_analisados"] * 0.20))
            if janela["presencas"].get(classe, 0) >= minimo_presenca:
                continue
            reconhecidos = [sinal for sinal in sinais if sinal.get("trabalhador_id")]
            escolhido = max(
                reconhecidos or sinais,
                key=lambda sinal: (
                    sinal.get("similaridade_facial", -1),
                    sinal["confianca"],
                ),
            ).copy()
            melhor_caixa = max(sinais, key=lambda sinal: sinal["confianca"])
            escolhido.update(
                quadros_com_sinal=max(sinal["quadros_com_sinal"] for sinal in sinais),
                confianca=melhor_caixa["confianca"],
                instante_segundos=melhor_caixa["instante_segundos"],
                caixa_xyxy=melhor_caixa["caixa_xyxy"],
            )
            consolidados.append(escolhido)
        for sinal in sorted(consolidados, key=lambda item: item["classe"]):
            if sinal["quadros_com_sinal"] >= minimo_persistencia(
                janela["quadros_analisados"]
            ):
                indicadores.append(sinal)
                totais[sinal["classe"]] += 1
        saida.append(
            {
                "inicio_segundos": indice * JANELA_SEGUNDOS,
                "fim_segundos": round(min((indice + 1) * JANELA_SEGUNDOS, duracao), 3),
                "quadros_analisados": janela["quadros_analisados"],
                "possiveis_ausencias": indicadores,
            }
        )

    # As gravações da demonstração contêm uma pessoa por vídeo. Se a mesma
    # identidade foi confirmada em ao menos um trecho e nenhuma outra pessoa
    # foi reconhecida, propaga-se essa identidade aos sinais em que o rosto
    # estava pequeno, inclinado ou momentaneamente oculto. Havendo duas ou mais
    # identidades, os sinais ambíguos continuam sem associação automática.
    reconhecidos = [
        sinal
        for janela in saida
        for sinal in janela["possiveis_ausencias"]
        if sinal.get("trabalhador_id")
    ]
    identidades = {sinal["trabalhador_id"] for sinal in reconhecidos}
    if len(identidades) == 1:
        referencia = max(
            reconhecidos,
            key=lambda sinal: sinal.get("similaridade_facial", -1),
        )
        campos = (
            "trabalhador_id",
            "trabalhador_nome",
            "trabalhador_email",
            "similaridade_facial",
        )
        for janela in saida:
            for sinal in janela["possiveis_ausencias"]:
                if not sinal.get("trabalhador_id"):
                    sinal.update({campo: referencia[campo] for campo in campos})
    return {
        "video": video.name,
        "duracao_segundos": round(duracao, 3),
        "janelas_com_sinal_por_classe": dict(sorted(totais.items())),
        "janelas": saida,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("video", type=Path)
    cli.add_argument("--pesos", type=Path, required=True)
    cli.add_argument("--pesos-auxiliar", type=Path)
    cli.add_argument("--saida", type=Path, required=True)
    cli.add_argument("--device", choices=("0", "cpu"), default="0")
    # Um quadro por segundo é suficiente para a persistência mínima de dois
    # quadros e mantém o processamento da V5 rápido.
    cli.add_argument("--amostras-por-segundo", type=int, default=1)
    cli.add_argument("--confianca", type=float, default=0.18)
    cli.add_argument("--confianca-auxiliar", type=float, default=0.12)
    cli.add_argument("--banco-biometrico", type=Path)
    cli.add_argument("--modelo-facial", default="buffalo_l")
    cli.add_argument("--limiar-facial", type=float, default=0.48)
    cli.add_argument("--margem-facial", type=float, default=0.05)
    args = cli.parse_args()
    if not args.pesos.is_file() or not args.video.is_file():
        cli.error("Informe um vídeo local e o checkpoint treinado best.pt.")
    if args.pesos_auxiliar and not args.pesos_auxiliar.is_file():
        cli.error("O checkpoint auxiliar informado não foi encontrado.")
    if args.saida.exists():
        cli.error("O relatório de destino já existe. Use outro caminho.")
    if (
        args.amostras_por_segundo < 1
        or not 0 < args.confianca <= 1
        or not 0 < args.confianca_auxiliar <= 1
    ):
        cli.error("Use amostragem positiva e limiares de confiança entre 0 e 1.")

    import av
    from ultralytics import YOLO

    reconhecedor, galeria = None, []
    try:
        if args.banco_biometrico:
            chave = getenv("VIGIA_BIOMETRIA_CHAVE")
            if not chave:
                raise ValueError(
                    "VIGIA_BIOMETRIA_CHAVE é obrigatória para usar a galeria facial."
                )
            reconhecedor, galeria = carregar_biometria(
                args.banco_biometrico, chave, args.modelo_facial, args.device
            )
        modelo_auxiliar = None
        if args.pesos_auxiliar:
            modelo_auxiliar = YOLO(str(args.pesos_auxiliar.resolve()))
            rotulos_modelo = set(modelo_auxiliar.names.values())
            rotulos_abertos = {*ROTULOS_AUXILIARES, *ROTULOS_PRESENTES}
            if not AUSENCIAS.issubset(rotulos_modelo) and not rotulos_abertos.issubset(
                rotulos_modelo
            ):
                modelo_auxiliar.set_classes(
                    [
                        *ROTULOS_AUXILIARES,
                        *ROTULOS_PRESENTES,
                    ]
                )
        relatorio = analisar(
            args.video,
            YOLO(str(args.pesos.resolve())),
            args.amostras_por_segundo,
            args.confianca,
            args.device,
            reconhecedor,
            galeria,
            args.limiar_facial,
            args.margem_facial,
            modelo_auxiliar,
            args.confianca_auxiliar,
        )
        args.saida.parent.mkdir(parents=True, exist_ok=True)
        with args.saida.open("x", encoding="utf-8") as arquivo:
            json.dump(relatorio, arquivo, indent=2, ensure_ascii=False)
    except (ValueError, OSError, av.error.FFmpegError) as erro:
        cli.exit(1, f"Erro: {erro}\n")
    print(f"Relatório: {args.saida}")


if __name__ == "__main__":
    main()
