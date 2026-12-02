"""Indicadores agregados por período."""

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlmodel import select

from .dependencias import DB, DIA, Periodo
from .modelos import Analise, EstadoOcorrencia, IndicadoresPublicos, Ocorrencia
from .usuarios import usuario_ativo

router = APIRouter(tags=["Indicadores"], dependencies=[Depends(usuario_ativo)])

@router.get("/api/indicadores", response_model=IndicadoresPublicos)
def indicadores(db: DB, condicoes: Periodo):
    total = func.count()

    def agrupar(coluna, ranking=False):
        consulta = select(coluna, total).select_from(Ocorrencia).join(Analise).where(
            *condicoes, Ocorrencia.status != EstadoOcorrencia.falso_positivo.value
        ).group_by(coluna).order_by(total.desc() if ranking else coluna, coluna)
        return [{"chave": chave, "total": quantidade} for chave, quantidade in db.exec(consulta)]

    classes = agrupar(Ocorrencia.classe)
    estados = select(Analise.status, total).where(*condicoes).group_by(Analise.status).order_by(Analise.status)
    return {
        "unidade_de_contagem": "sinal_por_classe_por_janela",
        "total_de_sinais": sum(item["total"] for item in classes),
        "por_classe": classes, "por_setor": agrupar(Analise.setor, ranking=True), "por_dia": agrupar(DIA),
        "analises_por_status": [{"status": estado, "total": n} for estado, n in db.exec(estados)],
    }
