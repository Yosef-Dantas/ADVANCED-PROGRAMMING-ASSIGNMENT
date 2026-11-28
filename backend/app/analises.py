"""Envio e consulta dos vídeos analisados."""

from datetime import date
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response
from sqlalchemy import func
from sqlmodel import Session, select
from starlette.concurrency import run_in_threadpool

from .banco import agora
from .dependencias import DB, Limite, Pagina, Periodo, paginar
from .modelos import (
    Analise, AnalisePublica, ErroPublico, EstadoAnalise, NotificacaoEmail,
    NotificacaoPublica, PaginaPublica, Relatorio, RelatorioPublico,
)

router = APIRouter(tags=["Análises"])
VIDEOS = {"video/mp4": ".mp4", "video/quicktime": ".mov", "video/webm": ".webm"}
def publica(item):
    return AnalisePublica.model_validate(item, from_attributes=True)


def texto(valor):
    if not valor.strip() or any(ord(caractere) < 32 for caractere in valor):
        raise HTTPException(400, "Arquivo, setor e local devem conter texto válido.")
    return valor.strip()


async def gravar_video(request, destino, limite_bytes):
    tamanho = 0
    arquivo = await run_in_threadpool(destino.open, "xb")
    try:
        async for bloco in request.stream():
            tamanho += len(bloco)
            if tamanho > limite_bytes:
                raise HTTPException(413, "Vídeo acima do limite.")
            if bloco:
                await run_in_threadpool(arquivo.write, bloco)
        if not tamanho:
            raise HTTPException(400, "Corpo da requisição vazio.")
    finally:
        await run_in_threadpool(arquivo.close)


@router.post("/api/analises", status_code=202, response_model=AnalisePublica,
             responses={400: {"model": ErroPublico}, 413: {"model": ErroPublico},
                        415: {"model": ErroPublico}, 429: {"model": ErroPublico}},
             openapi_extra={
    "requestBody": {"required": True, "content": {
        tipo: {"schema": {"type": "string", "format": "binary"}} for tipo in VIDEOS
    }}
})
async def enviar(
    request: Request, response: Response,
    arquivo: Annotated[str, Query(min_length=1, max_length=255)],
    setor: Annotated[str, Query(min_length=1, max_length=100)],
    local: Annotated[str, Query(min_length=1, max_length=150)],
    gravado_em: date | None = None,
):
    config = request.app.state.config
    extensao = VIDEOS.get(request.headers.get("content-type", "").split(";")[0].strip().lower())
    if not extensao:
        raise HTTPException(415, "Envie MP4, MOV ou WebM no corpo da requisição.")
    tamanho = request.headers.get("content-length")
    if tamanho and tamanho.isdecimal() and int(tamanho) > config.limite_bytes:
        raise HTTPException(413, "Vídeo acima do limite.")
    arquivo, setor, local = (texto(v) for v in (arquivo, setor, local))
    with Session(request.app.state.engine) as db:
        pendentes = db.exec(select(func.count()).select_from(Analise).where(
            Analise.status.in_([EstadoAnalise.pendente.value, EstadoAnalise.processando.value])
        )).one()
    if pendentes + request.app.state.uploads >= config.limite_fila:
        raise HTTPException(429, "Fila cheia. Tente novamente em instantes.")
    request.app.state.uploads += 1
    identificador = str(uuid4())
    destino = config.dados / "videos" / (identificador + extensao)
    try:
        await gravar_video(request, destino, config.limite_bytes)
        instante = agora()
        with Session(request.app.state.engine) as db:
            item = Analise(
                id=identificador, arquivo=arquivo, extensao=extensao, setor=setor, local=local,
                gravado_em=gravado_em.isoformat() if gravado_em else None,
                criado_em=instante, atualizado_em=instante,
            )
            db.add(item)
            dados_publicos = publica(item)
            db.commit()
    except BaseException:
        destino.unlink(missing_ok=True)
        raise
    finally:
        request.app.state.uploads -= 1
    request.app.state.worker.acordar()
    response.headers["Location"] = f"/api/analises/{identificador}"
    return dados_publicos

@router.get("/api/analises", response_model=PaginaPublica[AnalisePublica])
def analises(db: DB, condicoes: Periodo, pagina: Pagina = 1, limite: Limite = 20):
    consulta = select(Analise).where(*condicoes).order_by(Analise.criado_em.desc(), Analise.id)
    total = select(func.count()).select_from(Analise).where(*condicoes)
    return paginar(db, consulta, total, pagina, limite, publica)

def obter_analise(db, identificador):
    item = db.get(Analise, str(identificador))
    if item is None:
        raise HTTPException(404, "Análise não encontrada.")
    return item

@router.get("/api/analises/{identificador}", response_model=AnalisePublica)
def analise(identificador: UUID, db: DB):
    return publica(obter_analise(db, identificador))

@router.get("/api/analises/{identificador}/notificacao", response_model=NotificacaoPublica)
def notificacao(identificador: UUID, db: DB):
    obter_analise(db, identificador)
    item = db.get(NotificacaoEmail, str(identificador))
    if item is None:
        raise HTTPException(404, "Nenhum alerta de e-mail registrado para esta análise.")
    return NotificacaoPublica.model_validate(item, from_attributes=True)

@router.get("/api/analises/{identificador}/relatorio", response_model=RelatorioPublico,
            responses={404: {"model": ErroPublico}, 409: {"model": ErroPublico}})
def relatorio(identificador: UUID, db: DB, response: Response, baixar: bool = False):
    item = obter_analise(db, identificador)
    if item.status != EstadoAnalise.concluida.value or not item.relatorio:
        raise HTTPException(409, "Relatório indisponível para este status.")
    if baixar:
        response.headers["Content-Disposition"] = f'attachment; filename="relatorio-{identificador}.json"'
    return RelatorioPublico(**publica(item).model_dump(), relatorio=Relatorio.model_validate_json(item.relatorio))
