"""Extração e armazenamento de quadros marcados das ocorrências."""

from hashlib import sha256
from io import BytesIO


NOMES = {
    "sem_oculos": "Óculos de proteção ausentes",
    "sem_colete": "Colete refletivo ausente",
    "sem_luva": "Luvas de proteção ausentes",
    "sem_capacete": "Capacete de segurança ausente",
}


def id_ocorrencia(analise_id, inicio, sinal):
    trabalhador = sinal.trabalhador_id or "desconhecido"
    return f"{analise_id}:{inicio}:{sinal.classe.value}:{trabalhador}"


def jpg_com_marcacao(quadro, sinal):
    from PIL import ImageDraw

    imagem = quadro.to_image()
    desenho = ImageDraw.Draw(imagem)
    x1, y1, x2, y2 = sinal.caixa_xyxy
    x1, x2 = sorted((min(max(x1, 0), imagem.width - 1), min(max(x2, 0), imagem.width - 1)))
    y1, y2 = sorted((min(max(y1, 0), imagem.height - 1), min(max(y2, 0), imagem.height - 1)))
    desenho.rectangle((x1, y1, x2, y2), outline="#dc2626", width=4)
    rotulo = NOMES.get(sinal.classe.value, sinal.classe.value)
    caixa_texto = desenho.textbbox((0, 0), rotulo)
    largura = caixa_texto[2] - caixa_texto[0] + 12
    altura = caixa_texto[3] - caixa_texto[1] + 8
    topo = max(0, y1 - altura)
    desenho.rectangle((x1, topo, min(imagem.width - 1, x1 + largura), y1), fill="#dc2626")
    desenho.text((x1 + 6, topo + 3), rotulo, fill="white")
    imagem.thumbnail((1280, 720))
    saida = BytesIO()
    imagem.save(saida, "JPEG", quality=88)
    return saida.getvalue()


def capturar_sinais(video, sinais):
    import av

    pendentes = iter(sorted(sinais, key=lambda sinal: sinal.instante_segundos))
    sinal = next(pendentes, None)
    origem, anterior = None, None
    with av.open(str(video)) as conteiner:
        for quadro in conteiner.decode(video=0):
            if quadro.time is None:
                continue
            if origem is None:
                origem = quadro.time
            tempo = quadro.time - origem
            while sinal is not None and tempo + 0.001 >= sinal.instante_segundos:
                escolhido = quadro
                if anterior and abs(anterior[0] - sinal.instante_segundos) < abs(
                    tempo - sinal.instante_segundos
                ):
                    escolhido = anterior[1]
                if abs(escolhido.time - origem - sinal.instante_segundos) > 0.01:
                    raise ValueError("Quadro da ocorrência não encontrado no instante registrado.")
                yield sinal, jpg_com_marcacao(escolhido, sinal)
                sinal = next(pendentes, None)
            if sinal is None:
                return
            anterior = tempo, quadro
    if sinal is not None:
        raise ValueError("O vídeo terminou antes do quadro da ocorrência.")


def capturar(video, sinais):
    for sinal, imagem in capturar_sinais(video, sinais):
        yield sinal.classe.value, imagem


def salvar_evidencias(video, analise_id, relatorio, dados):
    registros = []
    for janela in relatorio.janelas:
        for sinal in janela.possiveis_ausencias:
            registros.append((id_ocorrencia(analise_id, janela.inicio_segundos, sinal), sinal))
    if not registros:
        return {}
    destino = dados / "evidencias" / analise_id
    destino.mkdir(parents=True, exist_ok=True)
    identificadores = {id(sinal): ocorrencia_id for ocorrencia_id, sinal in registros}
    caminhos = {}
    for sinal, conteudo in capturar_sinais(video, [sinal for _, sinal in registros]):
        ocorrencia_id = identificadores[id(sinal)]
        nome = f"{sha256(ocorrencia_id.encode('utf-8')).hexdigest()}.jpg"
        caminho = destino / nome
        caminho.write_bytes(conteudo)
        caminhos[ocorrencia_id] = caminho.relative_to(dados).as_posix()
    return caminhos
