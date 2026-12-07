from email.headerregistry import Address
from email.message import EmailMessage
from html import escape
from smtplib import SMTP_SSL
from ssl import create_default_context
from unicodedata import combining, normalize

from sqlmodel import Session, select

from .banco import agora
from .evidencias import capturar
from .modelos import Analise, NotificacaoEmail, Relatorio


NOMES = {"sem_mascara": "Máscara", "sem_oculos": "Óculos de proteção",
         "sem_colete": "Colete", "sem_luva": "Luva", "sem_capacete": "Capacete"}
APLICACAO = "Curiosus"


def html_email(titulo, introducao, detalhes, sinais, destinatario=None):
    """Template compatível com clientes de e-mail, usando apenas estilos inline."""
    saudacao = f"<p style='margin:0 0 16px'>Olá, {escape(destinatario)}.</p>" if destinatario else ""
    linhas = "".join(
        "<tr><td style='padding:7px 0;color:#71717a;width:155px'>"
        f"{escape(campo)}</td><td style='padding:7px 0;color:#18181b;font-weight:600'>"
        f"{escape(str(valor))}</td></tr>"
        for campo, valor in detalhes
    )
    itens = "".join(
        "<li style='margin:0 0 8px;color:#27272a'>" + escape(sinal) + "</li>"
        for sinal in sinais
    )
    return (
        "<!doctype html><html><body style='margin:0;background:#f4f4f5;font-family:Arial,sans-serif'>"
        "<table role='presentation' width='100%' cellspacing='0' cellpadding='0' "
        "style='background:#f4f4f5;padding:28px 12px'><tr><td align='center'>"
        "<table role='presentation' width='600' cellspacing='0' cellpadding='0' "
        "style='max-width:600px;width:100%;background:#fff;border:1px solid #e4e4e7;border-radius:12px;overflow:hidden'>"
        "<tr><td style='background:#09090b;padding:22px 28px;color:#fff'>"
        f"<b style='font-size:22px'>{APLICACAO}</b>"
        "<span style='display:block;margin-top:5px;color:#f59e0b;font-size:12px;letter-spacing:.08em'>"
        "SEGURANÇA OPERACIONAL</span></td></tr>"
        "<tr><td style='padding:28px;color:#27272a;font-size:14px;line-height:1.55'>"
        f"{saudacao}<h1 style='margin:0 0 12px;font-size:22px;color:#18181b'>{escape(titulo)}</h1>"
        f"<p style='margin:0 0 22px;color:#52525b'>{escape(introducao)}</p>"
        "<div style='border-left:4px solid #f59e0b;background:#fffbeb;padding:14px 16px;margin-bottom:22px'>"
        "<b style='color:#92400e'>Atenção necessária</b>"
        "<ul style='padding-left:20px;margin:10px 0 0'>" + itens + "</ul></div>"
        "<table role='presentation' width='100%' cellspacing='0' cellpadding='0' "
        "style='border-top:1px solid #e4e4e7;border-bottom:1px solid #e4e4e7'>" + linhas + "</table>"
        "<p style='margin:22px 0 0;color:#71717a;font-size:12px'>"
        "As evidências visuais estão anexadas a esta mensagem. A sinalização automática deve ser "
        "confirmada por uma pessoa responsável.</p></td></tr>"
        "<tr><td style='padding:16px 28px;background:#fafafa;color:#a1a1aa;font-size:11px'>"
        f"Mensagem automática enviada pelo {APLICACAO}. Não responda a este e-mail."
        "</td></tr></table></td></tr></table></body></html>"
    )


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
    email["Subject"] = f"[{APLICACAO}] Ocorrência de EPI para revisão — {item.setor}"
    email["Message-ID"] = f"<curiosus-{item.id}@{email['From'].addresses[0].domain}>"
    sinais = [
        f"{NOMES[classe]}: sinalização no instante {sinal.instante_segundos:.3f} s do vídeo"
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
    email.add_alternative(
        html_email(
            "Ocorrência de EPI para revisão",
            "A análise automática identificou possíveis ausências de equipamentos de proteção. "
            "Revise as evidências antes de concluir a ocorrência.",
            detalhes, sinais,
        ),
        subtype="html",
    )
    for classe, quadro in extrair(video, melhores.values()):
        email.add_attachment(quadro, maintype="image", subtype="jpeg", filename=f"{classe}.jpg")
    return email


def montar_email_trabalhador(remetente, item, nome, endereco, sinais, video, extrair=capturar):
    sinais = list(sinais)
    email = EmailMessage()
    email["From"] = remetente
    email["To"] = Address(display_name=nome, addr_spec=endereco)
    email["Subject"] = f"[{APLICACAO}] Verifique seus equipamentos de proteção"
    descricoes = [
        f"{NOMES[sinal.classe.value]}: sinalização no instante "
        f"{sinal.instante_segundos:.3f} s do vídeo"
        for sinal in sinais
    ]
    lista = "\n".join(
        f"- {NOMES[sinal.classe.value]}: sinalização no instante "
        f"{sinal.instante_segundos:.3f} s do vídeo"
        for sinal in sinais
    )
    email.set_content(
        f"Olá, {nome}.\n\n"
        "A análise automática sinalizou uma possível ausência de EPI associada a você. "
        "Confira o equipamento antes de continuar a atividade.\n\n"
        f"Local: {item.local}\nData da gravação: {item.gravado_em or 'não informada'}\n"
        f"Análise: {item.id}\n\n{lista}\n\n"
        "As evidências estão anexadas. Este aviso é automático e deve ser confirmado "
        "por uma pessoa responsável."
    )
    detalhes = (
        ("Ocorrência", item.nome), ("Setor", item.setor), ("Local", item.local),
        ("Vídeo", item.arquivo),
        ("Data da gravação", item.gravado_em or "não informada"),
    )
    email.add_alternative(
        html_email(
            "Verifique seus equipamentos de proteção",
            "A análise automática associou a você uma possível ausência de EPI. "
            "Confira as evidências e regularize os equipamentos antes de continuar a atividade.",
            detalhes, descricoes, destinatario=nome,
        ),
        subtype="html",
    )
    for classe, quadro in extrair(video, sinais):
        email.add_attachment(
            quadro, maintype="image", subtype="jpeg", filename=f"evidencia-{classe}.jpg",
        )
    return email


def emails_dos_trabalhadores(remetente, item, video):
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
            remetente, item, grupo["nome"], grupo["email"],
            grupo["sinais"].values(), video,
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
            video = dados / "videos" / (item.id + item.extensao)
            mensagens = emails_dos_trabalhadores(config.remetente, item, video)
            if destinatarios:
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
