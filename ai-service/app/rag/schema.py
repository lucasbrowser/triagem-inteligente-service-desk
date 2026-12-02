"""Schema da busca lexical (idempotente): config de texto pt sem acento, coluna gerada e índice GIN.

A coluna `document_tsv` é GERADA a partir de `document` na tabela do PGVector: todo insert/upsert
a mantém em sincronia (RF-10) e o ADD COLUMN preenche as linhas já existentes (reindexação).
"""
import logging
import re

from sqlalchemy import text

from app.config import settings
from app.rag.store import sql_engine, vector_store

log = logging.getLogger("triagem.rag")

TSV_COLUMN = "document_tsv"
TSV_INDEX = "ix_embedding_document_tsv"
_IDENT = re.compile(r"^[a-z_][a-z0-9_]*$")


def fts_regconfig() -> str:
    """Nome qualificado da configuração de texto (validado: entra em DDL)."""
    name = settings.fts_config
    if not _IDENT.match(name):
        raise ValueError(f"FTS_CONFIG inválido: {name!r}")
    return f"public.{name}"


def ensure_lexical_schema() -> None:
    cfg = fts_regconfig()
    name = cfg.split(".", 1)[1]
    vector_store()  # garante que as tabelas do PGVector existem
    with sql_engine().begin() as conn:
        # Serializa execuções concorrentes (startup + CLI ao mesmo tempo).
        conn.execute(text("SELECT pg_advisory_xact_lock(hashtext('triagem_lexical_schema'))"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS unaccent"))
        exists = conn.execute(
            text(
                "SELECT 1 FROM pg_ts_config c JOIN pg_namespace n ON n.oid = c.cfgnamespace "
                "WHERE n.nspname = 'public' AND c.cfgname = :name"
            ),
            {"name": name},
        ).first()
        if not exists:
            conn.execute(text(f"CREATE TEXT SEARCH CONFIGURATION {cfg} (COPY = pg_catalog.portuguese)"))
            conn.execute(
                text(
                    f"ALTER TEXT SEARCH CONFIGURATION {cfg} "
                    "ALTER MAPPING FOR hword, hword_part, word WITH unaccent, portuguese_stem"
                )
            )
        conn.execute(
            text(
                f"ALTER TABLE langchain_pg_embedding ADD COLUMN IF NOT EXISTS {TSV_COLUMN} tsvector "
                f"GENERATED ALWAYS AS (to_tsvector('{cfg}'::regconfig, coalesce(document, ''))) STORED"
            )
        )
        conn.execute(
            text(f"CREATE INDEX IF NOT EXISTS {TSV_INDEX} ON langchain_pg_embedding USING gin ({TSV_COLUMN})")
        )
    log.info("schema lexical verificado (config=%s)", cfg)
