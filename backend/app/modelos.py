from enum import Enum
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field as SchemaField, model_validator
from sqlalchemy import Index
from sqlmodel import Field, Relationship, SQLModel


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
    capacete = "sem_capacete"


class PapelAcesso(str, Enum):
    administrador = "administrador"
    operador = "operador"
    trabalhador = "trabalhador"


class Trabalhador(SQLModel, table=True):
    __tablename__ = "trabalhadores"

    id: str = Field(primary_key=True)
    nome: str
    email: str = Field(index=True, unique=True)
    embeddings: str
    consentimento_em: str
    criado_em: str
    ativo: bool = True
    acesso_sistema: bool = False
    papel: str = PapelAcesso.trabalhador.value
    senha_hash: str | None = None


class SessaoAcesso(SQLModel, table=True):
    __tablename__ = "sessoes_acesso"

    token_hash: str = Field(primary_key=True)
    trabalhador_id: str = Field(foreign_key="trabalhadores.id", index=True)
    criado_em: str
    expira_em: str
    revogada: bool = False


class Analise(SQLModel, table=True):
    __tablename__ = "analises"
    __table_args__ = (Index("fila", "status", "criado_em"),)

    id: str = Field(primary_key=True)
    nome: str = ""
    arquivo: str
    extensao: str
    setor: str
    local: str
    gravado_em: str | None = None
    gravado_hora: str | None = None
    criado_em: str
    atualizado_em: str
    status: str = EstadoAnalise.pendente.value
    erro: str | None = None
    relatorio: str | None = None
    ocorrencias: list["Ocorrencia"] = Relationship(back_populates="analise")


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
    trabalhador_id: str | None = None
    trabalhador_nome: str | None = None
    trabalhador_email: str | None = None
    similaridade_facial: float | None = None
    numero: int | None = None
    evidencia: str | None = None
    analise: Analise | None = Relationship(back_populates="ocorrencias")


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
    nome: str
    arquivo: str
    setor: str
    local: str
    gravado_em: str | None
    gravado_hora: str | None = None
    criado_em: str
    atualizado_em: str
    status: EstadoAnalise
    erro: str | None
    total_ocorrencias: int = 0
    epis_ausentes: list[ClasseAusencia] = []


class Sinal(BaseModel):
    classe: ClasseAusencia
    quadros_com_sinal: int = SchemaField(ge=2)
    confianca: float = SchemaField(ge=0, le=1)
    instante_segundos: float = SchemaField(ge=0)
    caixa_xyxy: tuple[int, int, int, int]
    trabalhador_id: str | None = None
    trabalhador_nome: str | None = None
    trabalhador_email: str | None = None
    similaridade_facial: float | None = SchemaField(default=None, ge=-1, le=1)


class Janela(BaseModel):
    inicio_segundos: int = SchemaField(ge=0)
    fim_segundos: float = SchemaField(gt=0, allow_inf_nan=False)
    quadros_analisados: int = SchemaField(ge=0)
    possiveis_ausencias: list[Sinal]

    @model_validator(mode="after")
    def validar_sinais(self):
        classes = set()
        for sinal in self.possiveis_ausencias:
            chave = (sinal.classe, sinal.trabalhador_id or "desconhecido")
            if (
                chave in classes or sinal.quadros_com_sinal > self.quadros_analisados
                or not self.inicio_segundos <= sinal.instante_segundos <= self.fim_segundos
            ):
                raise ValueError("Sinal incompatível com a janela")
            classes.add(chave)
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
    nome_analise: str
    arquivo: str
    gravado_em: str | None
    gravado_hora: str | None = None
    numero: int | None = None
    notificado: bool = False
    evidencia_url: str | None = None
    trabalhador_id: str | None
    trabalhador_nome: str | None
    similaridade_facial: float | None


class TrabalhadorPublico(BaseModel):
    id: str
    nome: str
    email: str
    consentimento_em: str
    criado_em: str
    ativo: bool
    acesso_sistema: bool
    papel: PapelAcesso
    tem_senha: bool
    referencias: int


class TrabalhadorAtualizacao(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nome: str | None = SchemaField(default=None, min_length=2, max_length=100)
    email: str | None = SchemaField(default=None, min_length=3, max_length=254)
    ativo: bool | None = None
    acesso_sistema: bool | None = None
    papel: PapelAcesso | None = None
    senha: str | None = SchemaField(default=None, min_length=8, max_length=128)

    @model_validator(mode="after")
    def pelo_menos_um_campo(self):
        if not self.model_fields_set:
            raise ValueError("Informe ao menos um campo para atualizar.")
        return self


class AnaliseAtualizacao(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nome: str | None = SchemaField(default=None, min_length=2, max_length=150)
    arquivo: str | None = SchemaField(default=None, min_length=1, max_length=255)
    setor: str | None = SchemaField(default=None, min_length=2, max_length=100)
    local: str | None = SchemaField(default=None, min_length=2, max_length=150)
    gravado_em: str | None = SchemaField(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    gravado_hora: str | None = SchemaField(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")

    @model_validator(mode="after")
    def pelo_menos_um_campo(self):
        if not self.model_fields_set:
            raise ValueError("Informe ao menos um campo para atualizar.")
        return self


class SessaoPublica(BaseModel):
    token: str
    token_type: Literal["bearer"] = "bearer"
    expira_em: str
    trabalhador: TrabalhadorPublico


class LoginSenha(BaseModel):
    email: str = SchemaField(min_length=3, max_length=254)
    senha: str = SchemaField(min_length=8, max_length=128)


class ConfiguracaoInicial(LoginSenha):
    nome: str = SchemaField(min_length=2, max_length=100)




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
    unidade_de_contagem: Literal["sinal_por_classe_por_janela", "analise_por_classe"]
    total_de_sinais: int
    por_classe: list[TotalPorChave]
    por_setor: list[TotalPorChave]
    por_dia: list[TotalPorChave]
    analises_por_status: list[TotalPorEstado]
    analises_em_aberto: int = 0


class ErroPublico(BaseModel):
    detail: str
    erro: str
