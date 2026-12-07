"""Cadastro consentido de trabalhadores e referências faciais."""

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from sqlalchemy import delete, update
from sqlmodel import Session, select
from starlette.concurrency import run_in_threadpool

from .banco import agora
from .biometria import ErroBiometria, normalizar_email, referencias_consistentes
from .dependencias import DB
from .modelos import (
    Ocorrencia, PapelAcesso, SessaoAcesso, Trabalhador, TrabalhadorAtualizacao, TrabalhadorPublico,
)
from .usuarios import Administrador, hash_senha, publico


router = APIRouter(prefix="/api/trabalhadores", tags=["Trabalhadores"])
TIPOS = {"image/jpeg", "image/png", "image/webp"}
LIMITE_FOTO = 8 * 1024 * 1024


def texto(valor, campo, limite):
    valor = valor.strip()
    if not valor or len(valor) > limite or any(ord(c) < 32 for c in valor):
        raise HTTPException(400, f"{campo} inválido.")
    return valor


def servicos(request):
    if request.app.state.cofre_biometrico is None or request.app.state.reconhecedor is None:
        raise HTTPException(
            503,
            "A biometria está indisponível porque a chave de proteção não foi configurada.",
        )
    return request.app.state.cofre_biometrico, request.app.state.reconhecedor


async def extrair_referencias(fotos, reconhecedor):
    if not 3 <= len(fotos) <= 5:
        raise HTTPException(400, "Envie de três a cinco imagens da mesma pessoa.")
    vetores = []
    try:
        for numero, foto in enumerate(fotos, 1):
            tipo = (foto.content_type or "").split(";")[0].casefold()
            if tipo not in TIPOS:
                raise HTTPException(415, f"Imagem {numero}: formato inválido. Utilize JPEG, PNG ou WebP.")
            conteudo = await foto.read(LIMITE_FOTO + 1)
            if not conteudo:
                raise HTTPException(400, f"A imagem {numero} está vazia.")
            if len(conteudo) > LIMITE_FOTO:
                raise HTTPException(413, f"A imagem {numero} excede o limite de 8 MiB.")
            try:
                vetor = await run_in_threadpool(reconhecedor.extrair_referencia, conteudo)
            except ErroBiometria as erro:
                raise HTTPException(422, f"Imagem {numero}: {erro}") from None
            vetores.append(vetor)
    finally:
        for foto in fotos:
            await foto.close()
    try:
        referencias_consistentes(vetores)
    except ErroBiometria as erro:
        raise HTTPException(422, str(erro)) from None
    return vetores


@router.post("", status_code=201, response_model=TrabalhadorPublico)
async def cadastrar(
    request: Request,
    response: Response,
    nome: Annotated[str, Form(min_length=2, max_length=100)],
    email: Annotated[str, Form(min_length=3, max_length=254)],
    consentimento: Annotated[bool, Form()],
    admin: Administrador,
    fotos: Annotated[
        list[UploadFile],
        File(
            description="De 3 a 5 fotos do mesmo rosto",
            json_schema_extra={
                "items": {"type": "string", "format": "binary"},
            },
        ),
    ],
    acesso_sistema: Annotated[bool, Form()] = False,
    papel: Annotated[PapelAcesso, Form()] = PapelAcesso.trabalhador,
    senha: Annotated[str | None, Form(min_length=8, max_length=128)] = None,
):
    if not consentimento:
        raise HTTPException(400, "O consentimento biométrico deve ser específico e afirmativo.")
    nome = texto(nome, "Nome", 100)
    try:
        email = normalizar_email(email)
    except ErroBiometria as erro:
        raise HTTPException(400, str(erro)) from None
    cofre, reconhecedor = servicos(request)
    vetores = await extrair_referencias(fotos, reconhecedor)
    token = cofre.cifrar(vetores)

    instante = agora()
    with Session(request.app.state.engine) as db:
        if db.exec(select(Trabalhador).where(Trabalhador.email == email)).first():
            raise HTTPException(409, "Já existe um trabalhador com este e-mail.")
        item = Trabalhador(
            id=str(uuid4()), nome=nome, email=email, embeddings=token,
            consentimento_em=instante, criado_em=instante,
            acesso_sistema=acesso_sistema, papel=papel.value,
            senha_hash=hash_senha(senha) if senha else None,
        )
        db.add(item)
        db.commit()
        db.refresh(item)
    response.headers["Location"] = f"/api/trabalhadores/{item.id}"
    return publico(item, cofre)


@router.get("", response_model=list[TrabalhadorPublico])
def listar(
    request: Request, db: DB,
    admin: Administrador,
    ativo: bool | None = None, acesso_sistema: bool | None = None,
):
    cofre, _ = servicos(request)
    consulta = select(Trabalhador)
    if ativo is not None:
        consulta = consulta.where(Trabalhador.ativo == ativo)
    if acesso_sistema is not None:
        consulta = consulta.where(Trabalhador.acesso_sistema == acesso_sistema)
    itens = db.exec(consulta.order_by(Trabalhador.nome, Trabalhador.id)).all()
    return [publico(item, cofre) for item in itens]


def obter(db, identificador):
    item = db.get(Trabalhador, str(identificador))
    if item is None:
        raise HTTPException(404, "Trabalhador não encontrado.")
    return item


@router.get("/{identificador}", response_model=TrabalhadorPublico)
def consultar(identificador: UUID, request: Request, db: DB, admin: Administrador):
    cofre, _ = servicos(request)
    return publico(obter(db, identificador), cofre)


@router.patch("/{identificador}", response_model=TrabalhadorPublico)
def atualizar(
    identificador: UUID, dados: TrabalhadorAtualizacao, request: Request, db: DB,
    admin: Administrador,
):
    cofre, _ = servicos(request)
    item = obter(db, identificador)
    alteracoes = dados.model_dump(exclude_unset=True)
    if item.id == admin.id and (
        alteracoes.get("ativo") is False
        or alteracoes.get("acesso_sistema") is False
        or ("papel" in alteracoes and alteracoes["papel"] != PapelAcesso.administrador)
    ):
        raise HTTPException(400, "O administrador conectado não pode remover o próprio acesso.")
    senha = alteracoes.pop("senha", None)
    if senha:
        alteracoes["senha_hash"] = hash_senha(senha)
    if "nome" in alteracoes:
        alteracoes["nome"] = texto(alteracoes["nome"], "Nome", 100)
    if "email" in alteracoes:
        try:
            email = normalizar_email(alteracoes["email"])
        except ErroBiometria as erro:
            raise HTTPException(400, str(erro)) from None
        existente = db.exec(select(Trabalhador).where(
            Trabalhador.email == email, Trabalhador.id != item.id,
        )).first()
        if existente:
            raise HTTPException(409, "Já existe um trabalhador com este e-mail.")
        alteracoes["email"] = email
    if "papel" in alteracoes:
        alteracoes["papel"] = alteracoes["papel"].value
    for campo, valor in alteracoes.items():
        setattr(item, campo, valor)
    if alteracoes.get("acesso_sistema") is False or alteracoes.get("ativo") is False:
        db.exec(update(SessaoAcesso).where(
            SessaoAcesso.trabalhador_id == item.id,
        ).values(revogada=True))
    db.add(item)
    db.commit()
    db.refresh(item)
    return publico(item, cofre)


@router.delete("/{identificador}", status_code=204)
def excluir(identificador: UUID, request: Request, db: DB, admin: Administrador):
    servicos(request)
    item = obter(db, identificador)
    if item.id == admin.id:
        raise HTTPException(400, "O administrador conectado não pode excluir o próprio cadastro.")
    ocorrencias = db.exec(select(Ocorrencia).where(Ocorrencia.trabalhador_id == item.id))
    for ocorrencia in ocorrencias:
        ocorrencia.trabalhador_id = None
        ocorrencia.trabalhador_nome = None
        ocorrencia.trabalhador_email = None
        ocorrencia.similaridade_facial = None
    db.exec(delete(SessaoAcesso).where(SessaoAcesso.trabalhador_id == item.id))
    db.delete(item)
    db.commit()
    return Response(status_code=204)


@router.put("/{identificador}/fotos", response_model=TrabalhadorPublico)
async def substituir_fotos(
    identificador: UUID, request: Request, db: DB, admin: Administrador,
    fotos: Annotated[list[UploadFile], File(description="De 3 a 5 novas fotos")],
):
    cofre, reconhecedor = servicos(request)
    item = obter(db, identificador)
    vetores = await extrair_referencias(fotos, reconhecedor)
    item.embeddings = cofre.cifrar(vetores)
    item.consentimento_em = agora()
    db.add(item)
    db.commit()
    db.refresh(item)
    return publico(item, cofre)
