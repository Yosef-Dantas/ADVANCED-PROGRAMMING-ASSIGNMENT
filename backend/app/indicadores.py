"""Indicadores agregados por período."""

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlmodel import select

from .dependencias import DB, DIA, Periodo
from .modelos import Analise, EstadoOcorrencia, IndicadoresPublicos, NotificacaoEmail, Ocorrencia
from .ocorrencias import ESTADOS_NOTIFICADO
from .usuarios import usuario_ativo

router = APIRouter(tags=["Indicadores"], dependencies=[Depends(usuario_ativo)])

@router.get("/api/indicadores", response_model=IndicadoresPublicos)
def indicadores(db: DB, condicoes: Periodo):
    # Uma gravação conta no máximo uma vez em cada classe, ainda que o mesmo
    # sinal apareça em várias janelas de dez segundos.
    total = func.count(func.distinct(Ocorrencia.analise_id))

    def agrupar(coluna, ranking=False):
        consulta = select(coluna, total).select_from(Ocorrencia).join(Analise).where(
            *condicoes, Ocorrencia.status != EstadoOcorrencia.falso_positivo.value
        ).group_by(coluna).order_by(total.desc() if ranking else coluna, coluna)
        return [{"chave": chave, "total": quantidade} for chave, quantidade in db.exec(consulta)]

    classes = agrupar(Ocorrencia.classe)
    estados = select(Analise.status, func.count()).where(*condicoes).group_by(
        Analise.status
    ).order_by(Analise.status)
    # Análise em aberto: tem ocorrências (sem falsos positivos) e o alerta por e-mail ainda não foi enviado.
    com_ocorrencia = select(Ocorrencia.analise_id).where(Ocorrencia.status != EstadoOcorrencia.falso_positivo.value)
    notificadas = select(NotificacaoEmail.analise_id).where(NotificacaoEmail.estado.in_(ESTADOS_NOTIFICADO))
    em_aberto = select(func.count()).select_from(Analise).where(
        *condicoes, Analise.id.in_(com_ocorrencia), Analise.id.not_in(notificadas))
    return {
        "unidade_de_contagem": "analise_por_classe",
        "total_de_sinais": sum(item["total"] for item in classes),
        "por_classe": classes, "por_setor": agrupar(Analise.setor, ranking=True), "por_dia": agrupar(DIA),
        "analises_por_status": [{"status": estado, "total": n} for estado, n in db.exec(estados)],
        "analises_em_aberto": db.exec(em_aberto).one(),
    }
