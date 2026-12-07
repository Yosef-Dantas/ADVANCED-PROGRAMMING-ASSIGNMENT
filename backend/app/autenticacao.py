"""Autenticação facial demonstrativa com sessões opacas revogáveis."""

from secrets import token_urlsafe
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from sqlmodel import select
from starlette.concurrency import run_in_threadpool

from .banco import agora
from .biometria import ErroBiometria, identificar, normalizar_email
from .dependencias import DB
from .modelos import ConfiguracaoInicial, LoginSenha, PapelAcesso, SessaoAcesso, SessaoPublica, Trabalhador
from .trabalhadores import LIMITE_FOTO, TIPOS
from .usuarios import hash_senha, hash_token, publico, senha_confere, sessao_ativa, token_bearer


router = APIRouter(prefix="/api/autenticacao", tags=["Autenticação"])
EXPIRACAO_PERSISTENTE = "9999-12-31T23:59:59.999Z"


def servicos(request):
    cofre = request.app.state.cofre_biometrico
    reconhecedor = request.app.state.reconhecedor
    if cofre is None or reconhecedor is None:
        raise HTTPException(
            503,
            "A biometria está indisponível porque a chave de proteção não foi configurada.",
        )
    return cofre, reconhecedor


def criar_sessao(db, trabalhador):
    token = token_urlsafe(32)
    expira_em = EXPIRACAO_PERSISTENTE
    db.add(SessaoAcesso(
        token_hash=hash_token(token), trabalhador_id=trabalhador.id,
        criado_em=agora(), expira_em=expira_em,
    ))
    db.commit()
    return token, expira_em


@router.get("/configuracao")
def configuracao(db: DB):
    existe = db.exec(select(Trabalhador).where(
        Trabalhador.papel == PapelAcesso.administrador.value,
    )).first()
    return {"configurado": existe is not None}


@router.post("/configuracao-inicial", response_model=SessaoPublica, status_code=201)
def configuracao_inicial(dados: ConfiguracaoInicial, request: Request, db: DB):
    existente_admin = db.exec(select(Trabalhador).where(
        Trabalhador.papel == PapelAcesso.administrador.value,
    )).first()
    if existente_admin:
        raise HTTPException(409, "O primeiro administrador já foi configurado.")
    cofre, _ = servicos(request)
    try:
        email = normalizar_email(dados.email)
    except ErroBiometria as erro:
        raise HTTPException(400, str(erro)) from None
    trabalhador = db.exec(select(Trabalhador).where(Trabalhador.email == email)).first()
    if trabalhador is None:
        trabalhador = Trabalhador(
            id=str(uuid4()), nome=dados.nome.strip(), email=email,
            embeddings=cofre.cifrar([]), consentimento_em=agora(), criado_em=agora(),
        )
    trabalhador.nome = dados.nome.strip()
    trabalhador.senha_hash = hash_senha(dados.senha)
    trabalhador.papel = PapelAcesso.administrador.value
    trabalhador.ativo = True
    trabalhador.acesso_sistema = True
    db.add(trabalhador)
    db.commit()
    db.refresh(trabalhador)
    token, expira_em = criar_sessao(db, trabalhador)
    return SessaoPublica(token=token, expira_em=expira_em,
                         trabalhador=publico(trabalhador, cofre))


@router.post("/senha", response_model=SessaoPublica)
def entrar_senha(dados: LoginSenha, request: Request, db: DB):
    try:
        email = normalizar_email(dados.email)
    except ErroBiometria:
        raise HTTPException(401, "E-mail ou senha inválidos.") from None
    trabalhador = db.exec(select(Trabalhador).where(Trabalhador.email == email)).first()
    if (trabalhador is None or not trabalhador.ativo or not trabalhador.acesso_sistema
            or not senha_confere(dados.senha, trabalhador.senha_hash)):
        raise HTTPException(401, "E-mail ou senha inválidos.")
    cofre, _ = servicos(request)
    token, expira_em = criar_sessao(db, trabalhador)
    return SessaoPublica(token=token, expira_em=expira_em,
                         trabalhador=publico(trabalhador, cofre))


@router.post("/facial", response_model=SessaoPublica)
async def entrar(
    request: Request, foto: Annotated[UploadFile, File(description="Foto atual do rosto")], db: DB,
):
    tipo = (foto.content_type or "").split(";")[0].casefold()
    if tipo not in TIPOS:
        raise HTTPException(415, "Formato de imagem inválido. Formatos aceitos: JPEG, PNG e WebP.")
    try:
        conteudo = await foto.read(LIMITE_FOTO + 1)
    finally:
        await foto.close()
    if not conteudo:
        raise HTTPException(400, "O arquivo de imagem está vazio.")
    if len(conteudo) > LIMITE_FOTO:
        raise HTTPException(413, "A imagem excede o limite de 8 MiB.")

    cofre, reconhecedor = servicos(request)
    try:
        vetor = await run_in_threadpool(reconhecedor.extrair_autenticacao, conteudo)
    except ErroBiometria as erro:
        raise HTTPException(422, str(erro)) from None
    trabalhadores = db.exec(select(Trabalhador).where(
        Trabalhador.ativo.is_(True), Trabalhador.acesso_sistema.is_(True),
    )).all()
    galeria = [{"id": item.id, "embeddings": cofre.decifrar(item.embeddings)}
               for item in trabalhadores]
    config = request.app.state.config.biometria
    resultado = identificar(vetor, galeria, config.limiar, config.margem)
    if resultado is None:
        raise HTTPException(401, "A identidade facial não foi confirmada. Ajuste a posição e a iluminação.")
    trabalhador = next(item for item in trabalhadores if item.id == resultado["id"])

    token, expira_em = criar_sessao(db, trabalhador)
    return SessaoPublica(
        token=token, expira_em=expira_em, trabalhador=publico(trabalhador, cofre),
    )


@router.get("/eu")
def eu(request: Request, db: DB, token: Annotated[str, Depends(token_bearer)]):
    cofre, _ = servicos(request)
    _, trabalhador = sessao_ativa(db, token)
    return publico(trabalhador, cofre)


@router.post("/sair", status_code=204)
def sair(db: DB, token: Annotated[str, Depends(token_bearer)]):
    sessao, _ = sessao_ativa(db, token)
    sessao.revogada = True
    db.add(sessao)
    db.commit()
    return Response(status_code=204)
