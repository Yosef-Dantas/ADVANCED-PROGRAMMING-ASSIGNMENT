"""Senhas, sessões e autorização dos usuários do painel."""

from hashlib import scrypt, sha256
from hmac import compare_digest
from secrets import token_bytes
from typing import Annotated

from fastapi import Depends, Header, HTTPException

from .banco import agora
from .dependencias import DB
from .modelos import PapelAcesso, SessaoAcesso, Trabalhador, TrabalhadorPublico


def hash_token(token):
    return sha256(token.encode("utf8")).hexdigest()


def hash_senha(senha):
    sal = token_bytes(16)
    derivada = scrypt(senha.encode("utf8"), salt=sal, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${sal.hex()}${derivada.hex()}"


def senha_confere(senha, armazenada):
    try:
        algoritmo, sal, esperada = armazenada.split("$", 2)
        if algoritmo != "scrypt":
            return False
        obtida = scrypt(senha.encode("utf8"), salt=bytes.fromhex(sal),
                        n=2**14, r=8, p=1, dklen=32)
        return compare_digest(obtida, bytes.fromhex(esperada))
    except (AttributeError, ValueError):
        return False


def publico(item, cofre):
    return TrabalhadorPublico(
        id=item.id, nome=item.nome, email=item.email,
        consentimento_em=item.consentimento_em, criado_em=item.criado_em,
        ativo=item.ativo, acesso_sistema=item.acesso_sistema, papel=item.papel,
        tem_senha=bool(item.senha_hash), referencias=len(cofre.decifrar(item.embeddings)),
    )


def token_bearer(authorization: Annotated[str | None, Header()] = None):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "A sessão de acesso não foi informada.", headers={"WWW-Authenticate": "Bearer"})
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(401, "A sessão de acesso é inválida.", headers={"WWW-Authenticate": "Bearer"})
    return token


def sessao_ativa(db, token):
    sessao = db.get(SessaoAcesso, hash_token(token))
    if sessao is None or sessao.revogada or sessao.expira_em <= agora():
        raise HTTPException(401, "A sessão expirou. Autentique-se novamente.",
                            headers={"WWW-Authenticate": "Bearer"})
    trabalhador = db.get(Trabalhador, sessao.trabalhador_id)
    if trabalhador is None or not trabalhador.ativo or not trabalhador.acesso_sistema:
        raise HTTPException(403, "O acesso deste usuário foi revogado ou está inativo.")
    return sessao, trabalhador


def usuario_ativo(db: DB, token: Annotated[str, Depends(token_bearer)]):
    return sessao_ativa(db, token)[1]


def administrador(usuario: Annotated[Trabalhador, Depends(usuario_ativo)]):
    if usuario.papel != PapelAcesso.administrador.value:
        raise HTTPException(403, "Esta operação requer perfil de administrador.")
    return usuario


Usuario = Annotated[Trabalhador, Depends(usuario_ativo)]
Administrador = Annotated[Trabalhador, Depends(administrador)]
