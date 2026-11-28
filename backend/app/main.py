"""Configuração e ciclo de vida da API Vigia EPI."""

from contextlib import asynccontextmanager
import json

from fastapi import FastAPI, HTTPException
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from . import analises, indicadores, ocorrencias
from .banco import abrir_banco, recuperar_fila
from .configuracao import Config
from .notificacoes import recuperar_envios
from .processamento import Processador, inferir


def criar_app(config: Config | None = None, analisar=inferir):
    config = config or Config.ambiente()

    @asynccontextmanager
    async def lifespan(app):
        (config.dados / "videos").mkdir(parents=True, exist_ok=True)
        engine = abrir_banco(config.dados / "vigia.sqlite")
        try:
            recuperar_fila(engine)
            recuperar_envios(engine)
            app.state.engine = engine
            app.state.config = config
            app.state.uploads = 0
            worker = Processador(engine, config, analisar)
            app.state.worker = worker
            worker.iniciar()
            try:
                yield
            finally:
                await run_in_threadpool(worker.parar)
        finally:
            engine.dispose()

    api = FastAPI(title="Vigia EPI", version="1.0.0", lifespan=lifespan)

    @api.exception_handler(HTTPException)
    async def erro_http(request, erro):
        return JSONResponse(status_code=erro.status_code, headers=erro.headers,
                            content={"detail": erro.detail, "erro": erro.detail})

    @api.exception_handler(RequestValidationError)
    async def erro_validacao(request, erro):
        resposta = await request_validation_exception_handler(request, erro)
        corpo = json.loads(resposta.body)
        return JSONResponse(status_code=resposta.status_code,
                            content={**corpo, "erro": "Dados de entrada inválidos."})

    if config.origem:
        api.add_middleware(
            CORSMiddleware, allow_origins=[config.origem], allow_methods=["GET", "POST", "PATCH"],
            allow_headers=["Content-Type"], expose_headers=["Location", "Content-Disposition"],
        )

    @api.get("/api/saude")
    def saude():
        return {"status": "ok"}

    api.include_router(analises.router)
    api.include_router(ocorrencias.router)
    api.include_router(indicadores.router)
    return api


app = criar_app()
