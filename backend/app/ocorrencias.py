"""Consulta e revisão das sinalizações."""

import json
from uuid import UUID

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_
from sqlmodel import select

from .banco import agora
from .dependencias import DB, Limite, Pagina, Periodo, paginar
from .modelos import (
    Analise, ClasseAusencia, EstadoOcorrencia, NotificacaoEmail, Ocorrencia, OcorrenciaPublica, PaginaPublica, Revisao,
)
from .usuarios import usuario_ativo

router = APIRouter(tags=["Ocorrências"], dependencies=[Depends(usuario_ativo)])
Hora = Annotated[str | None, Query(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]

# Notificado = o alerta por e-mail da análise foi enviado (total ou parcialmente). Caso contrário, Em Aberto.
ESTADOS_NOTIFICADO = ("enviada", "parcial")
FiltroNotificacao = Literal["notificado", "em_aberto"]


def ocorrencia_publica(item, analise, db=None):
    dados = item.model_dump(exclude={"caixa"})
    notificacao = db.get(NotificacaoEmail, analise.id) if db is not None else None
    return OcorrenciaPublica(**dados, caixa=json.loads(item.caixa), setor=analise.setor,
                             local=analise.local, arquivo=analise.arquivo, gravado_em=analise.gravado_em,
                             gravado_hora=analise.gravado_hora,
                             notificado=bool(notificacao and notificacao.estado in ESTADOS_NOTIFICADO))


@router.get("/api/ocorrencias", response_model=PaginaPublica[OcorrenciaPublica])
def ocorrencias(
    db: DB, condicoes: Periodo, status: EstadoOcorrencia | None = None,
    classe: ClasseAusencia | None = None, analise_id: UUID | None = None,
    hora_inicio: Hora = None, hora_fim: Hora = None, notificacao: FiltroNotificacao | None = None,
    pagina: Pagina = 1, limite: Limite = 20,
):
    if status:
        condicoes.append(Ocorrencia.status == status.value)
    if classe:
        condicoes.append(Ocorrencia.classe == classe.value)
    if analise_id:
        condicoes.append(Ocorrencia.analise_id == str(analise_id))
    if notificacao == "notificado":
        condicoes.append(NotificacaoEmail.estado.in_(ESTADOS_NOTIFICADO))
    elif notificacao == "em_aberto":
        condicoes.append(or_(NotificacaoEmail.estado.is_(None), NotificacaoEmail.estado.not_in(ESTADOS_NOTIFICADO)))
    if hora_inicio:
        condicoes.append(Analise.gravado_hora >= hora_inicio)
    if hora_fim:
        condicoes.append(Analise.gravado_hora <= hora_fim)
    # Casos mais recentes primeiro (o número do caso cresce a cada ocorrência registrada).
    consulta = select(Ocorrencia, Analise).join(Analise).outerjoin(
        NotificacaoEmail, NotificacaoEmail.analise_id == Analise.id
    ).where(*condicoes).order_by(
        Ocorrencia.numero.desc(), Ocorrencia.id
    )
    total = select(func.count()).select_from(Ocorrencia).join(Analise).outerjoin(
        NotificacaoEmail, NotificacaoEmail.analise_id == Analise.id
    ).where(*condicoes)
    return paginar(db, consulta, total, pagina, limite, lambda row: ocorrencia_publica(*row, db=db))

def obter_ocorrencia(db, identificador):
    item = db.get(Ocorrencia, identificador)
    if item is None:
        raise HTTPException(404, "Ocorrência não encontrada.")
    return item, db.get(Analise, item.analise_id)

@router.get("/api/ocorrencias/{identificador}", response_model=OcorrenciaPublica)
def ocorrencia(identificador: str, db: DB):
    return ocorrencia_publica(*obter_ocorrencia(db, identificador), db=db)

@router.patch("/api/ocorrencias/{identificador}", response_model=OcorrenciaPublica)
def revisar(identificador: str, revisao: Revisao, db: DB):
    item, vinculo = obter_ocorrencia(db, identificador)
    item.status = revisao.status.value
    item.observacao = revisao.observacao
    item.revisado_em = agora()
    resposta = ocorrencia_publica(item, vinculo, db=db)
    db.commit()
    return resposta
