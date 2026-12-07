"""Consulta e revisão das sinalizações."""

import json
from uuid import UUID

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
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
                             local=analise.local, nome_analise=analise.nome, arquivo=analise.arquivo,
                             gravado_em=analise.gravado_em,
                             gravado_hora=analise.gravado_hora,
                             notificado=bool(notificacao and notificacao.estado in ESTADOS_NOTIFICADO),
                             evidencia_url=(f"/api/ocorrencias/{item.id}/evidencia"
                                            if item.evidencia else None))


@router.get("/api/ocorrencias", response_model=PaginaPublica[OcorrenciaPublica])
def ocorrencias(
    db: DB, condicoes: Periodo, status: EstadoOcorrencia | None = None,
    classe: ClasseAusencia | None = None, analise_id: UUID | None = None,
    nome: Annotated[str | None, Query(min_length=1, max_length=150)] = None,
    hora_inicio: Hora = None, hora_fim: Hora = None, notificacao: FiltroNotificacao | None = None,
    pagina: Pagina = 1, limite: Limite = 20,
):
    if status:
        condicoes.append(Ocorrencia.status == status.value)
    if classe:
        condicoes.append(Ocorrencia.classe == classe.value)
    if analise_id:
        condicoes.append(Ocorrencia.analise_id == str(analise_id))
    if nome:
        condicoes.append(Analise.nome.contains(nome.strip(), autoescape=True))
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
    resposta = paginar(
        db, consulta, total, pagina, limite,
        lambda row: ocorrencia_publica(*row, db=db),
    )

    # Quando apenas uma pessoa foi reconhecida em qualquer trecho do vídeo,
    # ela também identifica os sinais em que o rosto ficou temporariamente
    # pequeno ou oculto. A consulta considera a análise inteira, não somente
    # a classe selecionada no filtro.
    analises = {item.analise_id for item in resposta["itens"]}
    if analises:
        reconhecidos = db.exec(select(
            Ocorrencia.analise_id, Ocorrencia.trabalhador_id,
            Ocorrencia.trabalhador_nome, Ocorrencia.similaridade_facial,
        ).where(
            Ocorrencia.analise_id.in_(analises),
            Ocorrencia.trabalhador_id.is_not(None),
        )).all()
        por_analise = {}
        for analise, trabalhador, nome_trabalhador, similaridade in reconhecidos:
            pessoas = por_analise.setdefault(analise, {})
            anterior = pessoas.get(trabalhador)
            if anterior is None or (similaridade or -1) > (anterior[1] or -1):
                pessoas[trabalhador] = (nome_trabalhador, similaridade)
        for item in resposta["itens"]:
            pessoas = por_analise.get(item.analise_id, {})
            if not item.trabalhador_id and len(pessoas) == 1:
                trabalhador, (nome_trabalhador, similaridade) = next(iter(pessoas.items()))
                item.trabalhador_id = trabalhador
                item.trabalhador_nome = nome_trabalhador
                item.similaridade_facial = similaridade
    return resposta

def obter_ocorrencia(db, identificador):
    item = db.get(Ocorrencia, identificador)
    if item is None:
        raise HTTPException(404, "Ocorrência não encontrada.")
    return item, db.get(Analise, item.analise_id)

@router.get("/api/ocorrencias/{identificador}", response_model=OcorrenciaPublica)
def ocorrencia(identificador: str, db: DB):
    return ocorrencia_publica(*obter_ocorrencia(db, identificador), db=db)


@router.get("/api/ocorrencias/{identificador}/evidencia")
def evidencia(identificador: str, request: Request, db: DB):
    item, _ = obter_ocorrencia(db, identificador)
    if not item.evidencia:
        raise HTTPException(404, "A evidência visual não está disponível para esta ocorrência.")
    raiz = (request.app.state.config.dados / "evidencias").resolve()
    caminho = (request.app.state.config.dados / item.evidencia).resolve()
    if not caminho.is_relative_to(raiz) or not caminho.is_file():
        raise HTTPException(404, "O arquivo da evidência visual não foi encontrado.")
    return FileResponse(
        caminho, media_type="image/jpeg", filename=f"ocorrencia-{item.numero}.jpg",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )

@router.patch("/api/ocorrencias/{identificador}", response_model=OcorrenciaPublica)
def revisar(identificador: str, revisao: Revisao, db: DB):
    item, vinculo = obter_ocorrencia(db, identificador)
    item.status = revisao.status.value
    item.observacao = revisao.observacao
    item.revisado_em = agora()
    resposta = ocorrencia_publica(item, vinculo, db=db)
    db.commit()
    return resposta
