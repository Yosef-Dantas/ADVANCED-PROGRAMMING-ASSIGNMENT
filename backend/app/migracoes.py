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
)

COLUNAS = {
    "analises": {"id", "arquivo", "extensao", "setor", "local", "gravado_em", "criado_em",
                 "atualizado_em", "status", "erro", "relatorio"},
    "ocorrencias": {"id", "analise_id", "classe", "instante", "inicio", "fim", "confianca",
                    "caixa", "quadros", "status", "observacao", "revisado_em"},
    "notificacoes_email": {"analise_id", "estado", "atualizado_em", "motivo"},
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
