"""Revisões lineares do esquema SQLite. Acrescente novas revisões ao final."""

# As revisões têm SQL fixo para que mudanças futuras nos modelos não alterem o
# histórico. As tabelas anteriores a este mecanismo já têm estas colunas.
REVISOES = (
    (
        """CREATE TABLE IF NOT EXISTS analises (
            id TEXT PRIMARY KEY NOT NULL, arquivo TEXT NOT NULL, extensao TEXT NOT NULL,
            setor TEXT NOT NULL, local TEXT NOT NULL, gravado_em TEXT,
            criado_em TEXT NOT NULL, atualizado_em TEXT NOT NULL, status TEXT NOT NULL,
            erro TEXT, relatorio TEXT
        )""",
        """CREATE TABLE IF NOT EXISTS ocorrencias (
            id TEXT PRIMARY KEY NOT NULL, analise_id TEXT NOT NULL REFERENCES analises(id),
            classe TEXT NOT NULL, instante REAL NOT NULL, inicio REAL NOT NULL, fim REAL NOT NULL,
            confianca REAL NOT NULL, caixa TEXT NOT NULL, quadros INTEGER NOT NULL,
            status TEXT NOT NULL, observacao TEXT, revisado_em TEXT
        )""",
        "CREATE INDEX IF NOT EXISTS fila ON analises(status, criado_em)",
        "CREATE INDEX IF NOT EXISTS ocorrencias_analise ON ocorrencias(analise_id)",
    ),
    (
        """CREATE TABLE IF NOT EXISTS notificacoes_email (
            analise_id TEXT PRIMARY KEY NOT NULL REFERENCES analises(id),
            estado TEXT NOT NULL, atualizado_em TEXT NOT NULL, motivo TEXT
        )""",
        "CREATE INDEX IF NOT EXISTS idx_notificacoes_pendentes ON notificacoes_email(estado, atualizado_em, analise_id)",
    ),
    (
        """CREATE TABLE IF NOT EXISTS trabalhadores (
            id TEXT PRIMARY KEY NOT NULL, nome TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
            embeddings TEXT NOT NULL, consentimento_em TEXT NOT NULL, criado_em TEXT NOT NULL,
            ativo INTEGER NOT NULL DEFAULT 1
        )""",
        "ALTER TABLE ocorrencias ADD COLUMN trabalhador_id TEXT",
        "ALTER TABLE ocorrencias ADD COLUMN trabalhador_nome TEXT",
        "ALTER TABLE ocorrencias ADD COLUMN trabalhador_email TEXT",
        "ALTER TABLE ocorrencias ADD COLUMN similaridade_facial REAL",
        "CREATE INDEX IF NOT EXISTS idx_trabalhadores_email ON trabalhadores(email)",
        "CREATE INDEX IF NOT EXISTS idx_ocorrencias_trabalhador ON ocorrencias(trabalhador_id)",
    ),
    (),  # revisão reservada: o CRUD experimental de câmeras foi removido
    (
        "ALTER TABLE trabalhadores ADD COLUMN acesso_sistema INTEGER NOT NULL DEFAULT 0",
        """CREATE TABLE IF NOT EXISTS sessoes_acesso (
            token_hash TEXT PRIMARY KEY NOT NULL,
            trabalhador_id TEXT NOT NULL REFERENCES trabalhadores(id),
            criado_em TEXT NOT NULL, expira_em TEXT NOT NULL,
            revogada INTEGER NOT NULL DEFAULT 0
        )""",
        "CREATE INDEX IF NOT EXISTS idx_sessoes_trabalhador ON sessoes_acesso(trabalhador_id)",
    ),
    (
        "ALTER TABLE trabalhadores ADD COLUMN papel TEXT NOT NULL DEFAULT 'trabalhador'",
        "ALTER TABLE trabalhadores ADD COLUMN senha_hash TEXT",
    ),
    (
        # Horário da gravação e número sequencial do caso (os casos antigos seguem a ordem de inserção).
        "ALTER TABLE analises ADD COLUMN gravado_hora TEXT",
        "ALTER TABLE ocorrencias ADD COLUMN numero INTEGER",
        "UPDATE ocorrencias SET numero = rowid WHERE numero IS NULL",
        "CREATE INDEX IF NOT EXISTS idx_ocorrencias_numero ON ocorrencias(numero)",
    ),
    (
        # Título humano da análise; registros anteriores preservam o nome do arquivo.
        "ALTER TABLE analises ADD COLUMN nome TEXT",
        "UPDATE analises SET nome = arquivo WHERE nome IS NULL OR trim(nome) = ''",
    ),
    (
        # Quadro marcado persistido para consulta na interface.
        "ALTER TABLE ocorrencias ADD COLUMN evidencia TEXT",
    ),
)

COLUNAS = {
    "analises": {"id", "nome", "arquivo", "extensao", "setor", "local", "gravado_em", "gravado_hora",
                 "criado_em", "atualizado_em", "status", "erro", "relatorio"},
    "ocorrencias": {"id", "analise_id", "classe", "instante", "inicio", "fim", "confianca",
                    "caixa", "quadros", "status", "observacao", "revisado_em",
                    "trabalhador_id", "trabalhador_nome", "trabalhador_email",
                    "similaridade_facial", "numero", "evidencia"},
    "notificacoes_email": {"analise_id", "estado", "atualizado_em", "motivo"},
    "trabalhadores": {"id", "nome", "email", "embeddings", "consentimento_em", "criado_em",
                      "ativo", "acesso_sistema", "papel", "senha_hash"},
    "sessoes_acesso": {"token_hash", "trabalhador_id", "criado_em", "expira_em", "revogada"},
}


def migrar(conexao):
    versao = conexao.exec_driver_sql("PRAGMA user_version").scalar_one()
    if versao > len(REVISOES) or versao < 0:
        raise RuntimeError(f"Versão do SQLite incompatível: {versao}.")

    for numero, scripts in enumerate(REVISOES[versao:], start=versao + 1):
        for sql in scripts:
            conexao.exec_driver_sql(sql)
        conexao.exec_driver_sql(f"PRAGMA user_version={numero}")

    for tabela, esperadas in COLUNAS.items():
        colunas = {linha.name for linha in conexao.exec_driver_sql(f"PRAGMA table_info({tabela})")}
        if not esperadas.issubset(colunas):
            raise RuntimeError(f"Esquema incompatível na tabela {tabela}. Verifique o banco existente.")
