from datetime import datetime, timezone
import json

from sqlalchemy import URL, event, func
from sqlmodel import Session, create_engine, select

from .migracoes import migrar
from .evidencias import id_ocorrencia
from .modelos import Analise, EstadoAnalise, NotificacaoEmail, Ocorrencia, Relatorio


def agora():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def abrir_banco(caminho):
    engine = create_engine(
        URL.create("sqlite", database=str(caminho)),
        connect_args={"check_same_thread": False, "timeout": 10},
    )

    @event.listens_for(engine, "connect")
    def preparar_conexao(conexao, _):
        with conexao:
            conexao.execute("PRAGMA foreign_keys=ON")

    try:
        with engine.connect() as conexao:
            conexao.exec_driver_sql("PRAGMA journal_mode=WAL")
            conexao.commit()
            conexao.exec_driver_sql("BEGIN IMMEDIATE")
            migrar(conexao)
            conexao.commit()
    except Exception:
        engine.dispose()
        raise
    return engine


def recuperar_fila(engine):
    with Session(engine) as db:
        interrompidas = db.exec(select(Analise).where(Analise.status == EstadoAnalise.processando.value))
        for item in interrompidas:
            item.status = EstadoAnalise.pendente.value
            item.atualizado_em = agora()
        db.commit()


def concluir(db, analise: Analise, relatorio: Relatorio, notificar=False, evidencias=None):
    relatorio.video = analise.arquivo
    numero = db.exec(select(func.max(Ocorrencia.numero))).one() or 0
    for janela in relatorio.janelas:
        for sinal in janela.possiveis_ausencias:
            nome = sinal.classe.value
            numero += 1
            identificador = id_ocorrencia(analise.id, janela.inicio_segundos, sinal)
            db.add(Ocorrencia(
                id=identificador, analise_id=analise.id,
                classe=nome, instante=sinal.instante_segundos, inicio=janela.inicio_segundos,
                fim=janela.fim_segundos, confianca=sinal.confianca,
                caixa=json.dumps(sinal.caixa_xyxy), quadros=sinal.quadros_com_sinal,
                trabalhador_id=sinal.trabalhador_id, trabalhador_nome=sinal.trabalhador_nome,
                trabalhador_email=sinal.trabalhador_email,
                similaridade_facial=sinal.similaridade_facial, numero=numero,
                evidencia=(evidencias or {}).get(identificador),
            ))
    analise.relatorio = relatorio.model_dump_json()
    analise.status = EstadoAnalise.concluida.value
    analise.atualizado_em = agora()
    if notificar and any(janela.possiveis_ausencias for janela in relatorio.janelas):
        db.add(NotificacaoEmail(analise_id=analise.id, atualizado_em=analise.atualizado_em))
    db.commit()
