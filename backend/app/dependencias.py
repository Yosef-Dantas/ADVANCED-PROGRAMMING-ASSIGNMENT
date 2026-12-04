from datetime import date
from typing import Annotated

from fastapi import Depends, HTTPException, Query, Request
from sqlalchemy import func
from sqlmodel import Session

from .modelos import Analise

DIA = func.date(func.coalesce(Analise.gravado_em, Analise.criado_em))


def sessao(request: Request):
    with Session(request.app.state.engine) as db:
        yield db


def periodo(
    setor: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    inicio: date | None = None,
    fim: date | None = None,
):
    if inicio and fim and inicio > fim:
        raise HTTPException(400, "O início deve preceder o fim.")
    condicoes = []
    if setor:
        condicoes.append(Analise.setor == setor)
    if inicio:
        condicoes.append(DIA >= inicio.isoformat())
    if fim:
        condicoes.append(DIA <= fim.isoformat())
    return condicoes


def paginar(db, consulta, total, pagina, limite, serializar):
    itens = db.exec(consulta.offset((pagina - 1) * limite).limit(limite)).all()
    return {"pagina": pagina, "limite": limite, "total": db.exec(total).one(),
            "itens": [serializar(item) for item in itens]}


DB = Annotated[Session, Depends(sessao)]
Periodo = Annotated[list, Depends(periodo)]
Pagina = Annotated[int, Query(ge=1, le=1000000)]
Limite = Annotated[int, Query(ge=1, le=100)]
