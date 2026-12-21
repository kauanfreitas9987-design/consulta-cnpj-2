"""Importa arquivos oficiais em PostgreSQL fora do processo Streamlit."""

import argparse
import os
import re
import uuid

from cnae import codigo_cnae, texto_busca
from importar_cnae import linhas


def importar(dsn, competencia, cnaes, estabelecimentos, empresas):
    import psycopg
    from psycopg import sql

    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", competencia):
        raise ValueError("Competência deve usar o formato AAAA-MM.")
    versao = "cnae_v_" + uuid.uuid4().hex
    tabelas = ("atividades", "empresas", "estabelecimentos", "estabelecimento_atividade")
    with psycopg.connect(dsn) as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(versao)))
        db.execute(sql.SQL("SET LOCAL search_path TO {}").format(sql.Identifier(versao)))
        db.execute("""
            CREATE TABLE atividades(codigo TEXT PRIMARY KEY, descricao TEXT, busca TEXT);
            CREATE TABLE empresas(raiz TEXT PRIMARY KEY, nome TEXT);
            CREATE TABLE estabelecimentos(cnpj TEXT PRIMARY KEY, situacao TEXT, principal TEXT);
            CREATE TABLE estabelecimento_atividade(
                cnpj TEXT, codigo TEXT, PRIMARY KEY(cnpj, codigo));
            CREATE TABLE metadados(competencia TEXT NOT NULL);
        """)
        db.execute("INSERT INTO metadados VALUES (%s)", (competencia,))
        with db.cursor() as cur:
            with cur.copy("COPY atividades (codigo, descricao, busca) FROM STDIN") as copia:
                with linhas(cnaes) as registros:
                    for r in registros:
                        if len(r) < 2 or not codigo_cnae(r[0]):
                            raise ValueError("Registro inválido em CNAEs.")
                        copia.write_row((codigo_cnae(r[0]), r[1], texto_busca(r[1])))
            with cur.copy("COPY empresas (raiz, nome) FROM STDIN") as copia:
                for arquivo in empresas:
                    with linhas(arquivo) as registros:
                        for r in registros:
                            if len(r) < 2 or not re.fullmatch(r"[A-Z0-9]{8}", r[0]):
                                raise ValueError("Registro inválido em Empresas.")
                            copia.write_row((r[0], r[1]))
            # Dois passes evitam manter os estabelecimentos na memória.
            with cur.copy("COPY estabelecimentos (cnpj, situacao, principal) FROM STDIN") as copia:
                for arquivo in estabelecimentos:
                    with linhas(arquivo) as registros:
                        for r in registros:
                            cnpj = "".join(r[:3])
                            if len(r) < 13 or not re.fullmatch(r"[A-Z0-9]{12}\d{2}", cnpj):
                                raise ValueError("Registro inválido em Estabelecimentos.")
                            copia.write_row((cnpj, r[5], codigo_cnae(r[11])))
            with cur.copy("COPY estabelecimento_atividade (cnpj, codigo) FROM STDIN") as copia:
                for arquivo in estabelecimentos:
                    with linhas(arquivo) as registros:
                        for r in registros:
                            codigos = {codigo_cnae(r[11])}
                            codigos.update(codigo_cnae(c) for c in r[12].split(","))
                            for codigo in codigos - {""}:
                                copia.write_row(("".join(r[:3]), codigo))
        for tabela in ("atividades", "estabelecimentos", "estabelecimento_atividade"):
            existe = db.execute(sql.SQL("SELECT EXISTS (SELECT 1 FROM {})").format(
                sql.Identifier(tabela))).fetchone()[0]
            if not existe:
                raise ValueError(f"Carga vazia em {tabela}; publicação cancelada.")
        db.execute("CREATE INDEX ON estabelecimento_atividade (codigo)")
        for tabela in tabelas:
            db.execute(sql.SQL("ANALYZE {}").format(sql.Identifier(tabela)))
        # As views só mudam após a carga completa, na mesma transação.
        db.execute("CREATE SCHEMA IF NOT EXISTS cnae_live")
        for tabela in (*tabelas, "metadados"):
            db.execute(sql.SQL("CREATE OR REPLACE VIEW {} AS SELECT * FROM {}").format(
                sql.Identifier("cnae_live", tabela), sql.Identifier(versao, tabela)))
    return versao


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--competencia", required=True)
    parser.add_argument("--cnaes", required=True)
    parser.add_argument("--estabelecimentos", nargs="+", required=True)
    parser.add_argument("--empresas", nargs="+", default=[])
    args = parser.parse_args()
    dsn = os.environ.get("CNPJ_CNAE_IMPORT_DATABASE_URL")
    if not dsn:
        parser.error("Configure CNPJ_CNAE_IMPORT_DATABASE_URL no ambiente de importação.")
    print("Versão publicada:", importar(dsn, args.competencia, args.cnaes,
                                        args.estabelecimentos, args.empresas))
