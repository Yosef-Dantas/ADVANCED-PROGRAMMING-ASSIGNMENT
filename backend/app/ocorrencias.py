"""Consulta e revisão das sinalizações."""

import json
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlmodel import select

from .banco import agora
from .dependencias import DB, Limite, Pagina, Periodo, paginar
from .modelos import (
    Analise, ClasseAusencia, EstadoOcorrencia, Ocorrencia, OcorrenciaPublica, PaginaPublica, Revisao,
)
from .usuarios import usuario_ativo

router = APIRouter(tags=["Ocorrências"], dependencies=[Depends(usuario_ativo)])

def ocorrencia_publica(item, analise):
    dados = item.model_dump(exclude={"caixa"})
    return OcorrenciaPublica(**dados, caixa=json.loads(item.caixa), setor=analise.setor,
                             local=analise.local, arquivo=analise.arquivo, gravado_em=analise.gravado_em)


@router.get("/api/ocorrencias", response_model=PaginaPublica[OcorrenciaPublica])
def ocorrencias(
    db: DB, condicoes: Periodo, status: EstadoOcorrencia | None = None,
    classe: ClasseAusencia | None = None, analise_id: UUID | None = None,
    pagina: Pagina = 1, limite: Limite = 20,
):
    if status:
        condicoes.append(Ocorrencia.status == status.value)
    if classe:
        condicoes.append(Ocorrencia.classe == classe.value)
    if analise_id:
        condicoes.append(Ocorrencia.analise_id == str(analise_id))
    consulta = select(Ocorrencia, Analise).join(Analise).where(*condicoes).order_by(
        Analise.criado_em.desc(), Ocorrencia.instante, Ocorrencia.id
    )
    total = select(func.count()).select_from(Ocorrencia).join(Analise).where(*condicoes)
    return paginar(db, consulta, total, pagina, limite, lambda row: ocorrencia_publica(*row))

def obter_ocorrencia(db, identificador):
    item = db.get(Ocorrencia, identificador)
    if item is None:
        raise HTTPException(404, "Ocorrência não encontrada.")
    return item, db.get(Analise, item.analise_id)

@router.get("/api/ocorrencias/{identificador}", response_model=OcorrenciaPublica)
def ocorrencia(identificador: str, db: DB):
    return ocorrencia_publica(*obter_ocorrencia(db, identificador))

@router.patch("/api/ocorrencias/{identificador}", response_model=OcorrenciaPublica)
def revisar(identificador: str, revisao: Revisao, db: DB):
    item, vinculo = obter_ocorrencia(db, identificador)
    item.status = revisao.status.value
    item.observacao = revisao.observacao
    item.revisado_em = agora()
    resposta = ocorrencia_publica(item, vinculo)
    db.commit()
    return resposta
