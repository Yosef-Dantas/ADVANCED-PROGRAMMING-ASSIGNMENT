from email.headerregistry import Address
from email.message import EmailMessage
from html import escape
from io import BytesIO
from smtplib import SMTP_SSL
from ssl import create_default_context
from unicodedata import combining, normalize

from sqlmodel import Session, select

from .banco import agora
from .modelos import Analise, NotificacaoEmail, Relatorio


NOMES = {"sem_mascara": "Máscara", "sem_oculos": "Óculos de proteção",
         "sem_colete": "Colete", "sem_luva": "Luva"}


def chave_setor(setor):
    sem_acentos = "".join(c for c in normalize("NFD", setor) if not combining(c))
    return " ".join(sem_acentos.casefold().split())


def emails_do_setor(arquivo, setor):
    procurado = chave_setor(setor)
    setores = {}
    for numero, linha in enumerate(arquivo.read_text(encoding="utf-8-sig").splitlines(), 1):
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        nome, separador, enderecos = linha.partition("=")
        chave = chave_setor(nome)
        if not separador or not chave or chave in setores or not enderecos.strip():
            raise ValueError(f"Linha inválida ou setor repetido: {numero}")
        try:
            lista = [Address(addr_spec=parte.strip()) for parte in enderecos.split(",")]
            if any(not endereco.username or not endereco.domain for endereco in lista):
                raise ValueError("Endereço incompleto")
        except ValueError:
            raise ValueError(f"Endereço inválido na linha {numero}") from None
        setores[chave] = list(dict.fromkeys(endereco.addr_spec for endereco in lista))
    return setores.get(procurado, [])


def jpg_com_marcacao(quadro, sinal):
    from PIL import ImageDraw

    imagem = quadro.to_image()
    desenho = ImageDraw.Draw(imagem)
    x1, y1, x2, y2 = sinal.caixa_xyxy
    x1, x2 = sorted((min(max(x1, 0), imagem.width - 1), min(max(x2, 0), imagem.width - 1)))
    y1, y2 = sorted((min(max(y1, 0), imagem.height - 1), min(max(y2, 0), imagem.height - 1)))
    desenho.rectangle((x1, y1, x2, y2), outline="#ff3b30", width=3)
    imagem.thumbnail((1280, 720))
    saida = BytesIO()
    imagem.save(saida, "JPEG", quality=85)
    return saida.getvalue()


def capturar(video, sinais):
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
                if anterior and abs(anterior[0] - sinal.instante_segundos) < abs(tempo - sinal.instante_segundos):
                    escolhido = anterior[1]
                if abs(escolhido.time - origem - sinal.instante_segundos) > 0.01:
                    raise ValueError("Quadro do alerta não encontrado no instante registrado.")
                yield sinal.classe.value, jpg_com_marcacao(escolhido, sinal)
                sinal = next(pendentes, None)
            if sinal is None:
                return
            anterior = tempo, quadro
    if sinal is not None:
        raise ValueError("Fim do vídeo antes do quadro do alerta.")


def montar_email(remetente, item, destinatarios, video, extrair=capturar):
    relatorio = Relatorio.model_validate_json(item.relatorio)
    melhores = {}
    for janela in relatorio.janelas:
        for sinal in janela.possiveis_ausencias:
            classe = sinal.classe.value
            if classe not in melhores or sinal.confianca > melhores[classe].confianca:
                melhores[classe] = sinal

    email = EmailMessage()
    email["From"] = remetente
    email["To"] = tuple(Address(addr_spec=endereco) for endereco in destinatarios)
    email["Subject"] = f"[Vigia EPI] Possível ausência de EPI — {item.setor}"
    email["Message-ID"] = f"<vigia-{item.id}@{email['From'].addresses[0].domain}>"
    sinais = [
        f"{NOMES[classe]}: {sinal.instante_segundos:.3f} s do vídeo; confiança {sinal.confianca:.0%}"
        for classe, sinal in melhores.items()
    ]
    lista = "\n".join(f"- {sinal}" for sinal in sinais)
    email.set_content(
        "A análise automática sinalizou uma possível ausência de EPI. "
        "Confira os quadros anexos antes de registrar a conclusão.\n\n"
        f"Setor: {item.setor}\nLocal: {item.local}\nVídeo: {item.arquivo}\n"
        f"Data da gravação: {item.gravado_em or 'não informada'}\n"
        f"Envio do vídeo (UTC): {item.criado_em}\nAnálise: {item.id}\n\n{lista}\n"
    )
    detalhes = (
        ("Setor", item.setor), ("Local", item.local), ("Vídeo", item.arquivo),
        ("Data da gravação", item.gravado_em or "não informada"),
        ("Envio do vídeo (UTC)", item.criado_em), ("Análise", item.id),
    )
    metadados = "".join(f"<li><b>{campo}</b> {escape(valor)}</li>" for campo, valor in detalhes)
    evidencias = "".join(f"<li>{escape(sinal)}</li>" for sinal in sinais)
    email.add_alternative(
        "<h1>Vigia EPI</h1><h2>Possível ausência de EPI</h2>"
        "<p>A análise automática sinalizou uma possível ausência de EPI. "
        "Confira os quadros anexos antes de registrar a conclusão.</p>"
        f"<ul>{metadados}</ul><h3>Sinalizações</h3><ul>{evidencias}</ul>",
        subtype="html",
    )
    for classe, quadro in extrair(video, melhores.values()):
        email.add_attachment(quadro, maintype="image", subtype="jpeg", filename=f"{classe}.jpg")
    return email


def montar_email_trabalhador(remetente, item, nome, endereco, sinais):
    email = EmailMessage()
    email["From"] = remetente
    email["To"] = Address(display_name=nome, addr_spec=endereco)
    email["Subject"] = "[Vigia EPI] Verifique seu equipamento de proteção"
    lista = "\n".join(
        f"- {NOMES[sinal.classe.value]}: {sinal.instante_segundos:.3f} s do vídeo; "
        f"confiança {sinal.confianca:.0%}"
        for sinal in sinais
    )
    email.set_content(
        f"Olá, {nome}.\n\n"
        "A análise automática sinalizou uma possível ausência de EPI associada a você. "
        "Confira o equipamento antes de continuar a atividade.\n\n"
        f"Local: {item.local}\nData da gravação: {item.gravado_em or 'não informada'}\n"
        f"Análise: {item.id}\n\n{lista}\n\n"
        "Este aviso é automático e deve ser confirmado por uma pessoa responsável."
    )
    return email


def emails_dos_trabalhadores(remetente, item):
    relatorio = Relatorio.model_validate_json(item.relatorio)
    grupos = {}
    for janela in relatorio.janelas:
        for sinal in janela.possiveis_ausencias:
            if not sinal.trabalhador_id or not sinal.trabalhador_email:
                continue
            grupo = grupos.setdefault(
                sinal.trabalhador_id,
                {"nome": sinal.trabalhador_nome or "Trabalhador",
                 "email": sinal.trabalhador_email, "sinais": {}},
            )
            classe = sinal.classe.value
            anterior = grupo["sinais"].get(classe)
            if anterior is None or sinal.confianca > anterior.confianca:
                grupo["sinais"][classe] = sinal
    return [
        montar_email_trabalhador(
            remetente, item, grupo["nome"], grupo["email"], grupo["sinais"].values()
        )
        for grupo in grupos.values()
    ]


def enviar_smtp(config, mensagem):
    smtp = SMTP_SSL(config.host, config.porta, context=create_default_context(), timeout=20)
    try:
        if config.usuario:
            smtp.login(config.usuario, config.senha)
        recusados = smtp.send_message(mensagem)
    finally:
        smtp.close()
    return bool(recusados)


def recuperar_envios(engine):
    with Session(engine) as db:
        for tarefa in db.exec(select(NotificacaoEmail).where(NotificacaoEmail.estado == "enviando")):
            tarefa.estado = "incerto"
            tarefa.motivo = "Envio interrompido após iniciar a tentativa SMTP."
            tarefa.atualizado_em = agora()
        db.commit()


def enviar_proxima(engine, dados, config, transportar=enviar_smtp):
    with Session(engine) as db:
        tarefa = db.exec(select(NotificacaoEmail).where(NotificacaoEmail.estado == "pendente")
                        .order_by(NotificacaoEmail.atualizado_em, NotificacaoEmail.analise_id).limit(1)).first()
        if tarefa is None:
            return False
        item = db.get(Analise, tarefa.analise_id)
        try:
            destinatarios = (
                emails_do_setor(config.destinatarios, item.setor)
                if config.destinatarios.is_file() else []
            )
            mensagens = emails_dos_trabalhadores(config.remetente, item)
            if destinatarios:
                video = dados / "videos" / (item.id + item.extensao)
                mensagens.insert(0, montar_email(config.remetente, item, destinatarios, video))
            if not mensagens:
                tarefa.estado = "sem_destinatario"
                tarefa.motivo = "Setor sem destinatário e nenhum trabalhador reconhecido."
            else:
                tarefa.estado = "enviando"
                tarefa.atualizado_em = agora()
                db.commit()
                resultados = [transportar(config, mensagem) for mensagem in mensagens]
                parcial = any(resultados)
                tarefa.estado = "parcial" if parcial else "enviada"
                tarefa.motivo = "SMTP recusou ao menos um destinatário." if parcial else None
        except Exception as erro:
            if tarefa.estado == "enviando":
                tarefa.estado = "incerto"
                tarefa.motivo = f"Tentativa SMTP sem confirmação ({type(erro).__name__})."
            else:
                tarefa.estado = "falhou"
                tarefa.motivo = f"Falha ao preparar o alerta ({type(erro).__name__})."
        tarefa.atualizado_em = agora()
        db.commit()
    return True
