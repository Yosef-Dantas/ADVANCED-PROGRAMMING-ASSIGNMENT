from enum import Enum
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field as SchemaField, model_validator
from sqlalchemy import Index
from sqlmodel import Field, SQLModel


class EstadoAnalise(str, Enum):
    pendente = "pendente"
    processando = "processando"
    concluida = "concluida"
    falhou = "falhou"


class EstadoOcorrencia(str, Enum):
    aberta = "aberta"
    em_revisao = "em_revisao"
    resolvida = "resolvida"
    falso_positivo = "falso_positivo"


class ClasseAusencia(str, Enum):
    mascara = "sem_mascara"
    oculos = "sem_oculos"
    colete = "sem_colete"
    luva = "sem_luva"


class Analise(SQLModel, table=True):
    __tablename__ = "analises"
    __table_args__ = (Index("fila", "status", "criado_em"),)

    id: str = Field(primary_key=True)
    arquivo: str
    extensao: str
    setor: str
    local: str
    gravado_em: str | None = None
    criado_em: str
    atualizado_em: str
    status: str = EstadoAnalise.pendente.value
    erro: str | None = None
    relatorio: str | None = None


class Ocorrencia(SQLModel, table=True):
    __tablename__ = "ocorrencias"
    __table_args__ = (Index("ocorrencias_analise", "analise_id"),)

    id: str = Field(primary_key=True)
    analise_id: str = Field(foreign_key="analises.id")
    classe: str
    instante: float
    inicio: float
    fim: float
    confianca: float
    caixa: str
    quadros: int
    status: str = EstadoOcorrencia.aberta.value
    observacao: str | None = None
    revisado_em: str | None = None


class NotificacaoEmail(SQLModel, table=True):
    __tablename__ = "notificacoes_email"

    analise_id: str = Field(primary_key=True, foreign_key="analises.id")
    estado: str = "pendente"
    atualizado_em: str
    motivo: str | None = None


class NotificacaoPublica(BaseModel):
    estado: str
    atualizado_em: str
    motivo: str | None = None


class AnalisePublica(BaseModel):
    id: str
    arquivo: str
    setor: str
    local: str
    gravado_em: str | None
    criado_em: str
    atualizado_em: str
    status: EstadoAnalise
    erro: str | None


class Sinal(BaseModel):
    classe: ClasseAusencia
    quadros_com_sinal: int = SchemaField(ge=2)
    confianca: float = SchemaField(ge=0, le=1)
    instante_segundos: float = SchemaField(ge=0)
    caixa_xyxy: tuple[int, int, int, int]


class Janela(BaseModel):
    inicio_segundos: int = SchemaField(ge=0)
    fim_segundos: float = SchemaField(gt=0, allow_inf_nan=False)
    quadros_analisados: int = SchemaField(ge=0)
    possiveis_ausencias: list[Sinal]

    @model_validator(mode="after")
    def validar_sinais(self):
        classes = set()
        for sinal in self.possiveis_ausencias:
            if (
                sinal.classe in classes or sinal.quadros_com_sinal > self.quadros_analisados
                or not self.inicio_segundos <= sinal.instante_segundos <= self.fim_segundos
            ):
                raise ValueError("Sinal incompatível com a janela")
            classes.add(sinal.classe)
        return self


class Relatorio(BaseModel):
    video: str
    duracao_segundos: float = SchemaField(gt=0, allow_inf_nan=False)
    janelas_com_sinal_por_classe: dict[str, int]
    janelas: list[Janela] = SchemaField(min_length=1)

    @model_validator(mode="after")
    def validar_janelas(self):
        for indice, janela in enumerate(self.janelas):
            inicio = indice * 10
            fim = min(inicio + 10, self.duracao_segundos)
            if janela.inicio_segundos != inicio or janela.fim_segundos != fim or fim <= inicio:
                raise ValueError("Janelas fora da sequência esperada")
        if self.janelas[-1].fim_segundos != self.duracao_segundos:
            raise ValueError("As janelas não cobrem a duração informada")
        return self


class RelatorioPublico(AnalisePublica):
    relatorio: Relatorio


class OcorrenciaPublica(BaseModel):
    id: str
    analise_id: str
    classe: ClasseAusencia
    instante: float
    inicio: float
    fim: float
    confianca: float
    caixa: tuple[int, int, int, int]
    quadros: int
    status: EstadoOcorrencia
    observacao: str | None
    revisado_em: str | None
    setor: str
    local: str
    arquivo: str
    gravado_em: str | None


class Revisao(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: EstadoOcorrencia
    observacao: str | None = SchemaField(default=None, max_length=500)

    @model_validator(mode="after")
    def validar_observacao(self):
        self.observacao = self.observacao.strip() if self.observacao else None
        if self.status == EstadoOcorrencia.falso_positivo and not self.observacao:
            raise ValueError("Informe o motivo do falso positivo")
        return self


Item = TypeVar("Item")


class PaginaPublica(BaseModel, Generic[Item]):
    pagina: int
    limite: int
    total: int
    itens: list[Item]


class TotalPorChave(BaseModel):
    chave: str
    total: int


class TotalPorEstado(BaseModel):
    status: EstadoAnalise
    total: int


class IndicadoresPublicos(BaseModel):
    unidade_de_contagem: Literal["sinal_por_classe_por_janela"]
    total_de_sinais: int
    por_classe: list[TotalPorChave]
    por_setor: list[TotalPorChave]
    por_dia: list[TotalPorChave]
    analises_por_status: list[TotalPorEstado]


class ErroPublico(BaseModel):
    detail: str
    erro: str
