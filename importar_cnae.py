"""Cria um índice SQLite a partir dos arquivos oficiais da Receita Federal."""

import argparse
import csv
import io
import re
import sqlite3
import tempfile
import zipfile
from contextlib import closing, contextmanager
from pathlib import Path

from cnae import codigo_cnae, texto_busca


@contextmanager
def linhas(caminho):
    caminho = Path(caminho)
    if zipfile.is_zipfile(caminho):
        with zipfile.ZipFile(caminho) as arquivo:
            nomes = [n for n in arquivo.namelist() if not n.endswith("/")]
            if len(nomes) != 1:
                raise ValueError(f"{caminho}: esperado um arquivo por ZIP")
            with arquivo.open(nomes[0]) as bruto:
                with io.TextIOWrapper(bruto, encoding="latin-1", newline="") as texto:
                    yield csv.reader(texto, delimiter=";")
    else:
        with caminho.open(encoding="latin-1", newline="") as texto:
            yield csv.reader(texto, delimiter=";")


def criar_indice(destino, cnaes, estabelecimentos, empresas):
    destino = Path(destino).resolve()
    if destino.exists():
        raise FileExistsError(f"O destino já existe: {destino}")
    # O índice parcial fica em diretório temporário até a importação terminar.
    with tempfile.TemporaryDirectory(dir=destino.parent) as temporario:
        parcial = Path(temporario) / "indice.sqlite3"
        with closing(sqlite3.connect(parcial)) as db, db:
            db.executescript("""
                CREATE TABLE atividades(codigo TEXT PRIMARY KEY, descricao TEXT, busca TEXT);
                CREATE TABLE empresas(raiz TEXT PRIMARY KEY, nome TEXT);
                CREATE TABLE estabelecimentos(cnpj TEXT PRIMARY KEY, situacao TEXT, principal TEXT);
                CREATE TABLE estabelecimento_atividade(
                    cnpj TEXT, codigo TEXT, PRIMARY KEY(cnpj, codigo));
            """)
            with linhas(cnaes) as registros:
                for r in registros:
                    if len(r) < 2 or not codigo_cnae(r[0]):
                        raise ValueError("Registro inválido na tabela CNAE.")
                    db.execute("INSERT INTO atividades VALUES (?, ?, ?)",
                               (codigo_cnae(r[0]), r[1], texto_busca(r[1])))
            for arquivo in empresas:
                with linhas(arquivo) as registros:
                    for r in registros:
                        if len(r) < 2 or not re.fullmatch(r"[A-Z0-9]{8}", r[0]):
                            raise ValueError("Registro inválido em Empresas.")
                        db.execute("INSERT INTO empresas VALUES (?, ?)", (r[0], r[1]))
            for arquivo in estabelecimentos:
                with linhas(arquivo) as registros:
                    for r in registros:
                        cnpj = "".join(r[:3])
                        if len(r) < 13 or not re.fullmatch(r"[A-Z0-9]{12}\d{2}", cnpj):
                            raise ValueError("Registro inválido em Estabelecimentos.")
                        principal = codigo_cnae(r[11])
                        db.execute("INSERT INTO estabelecimentos VALUES (?, ?, ?)",
                                   (cnpj, r[5], principal))
                        codigos = {principal}
                        codigos.update(codigo_cnae(c) for c in r[12].split(","))
                        db.executemany("INSERT INTO estabelecimento_atividade VALUES (?, ?)",
                                       [(cnpj, c) for c in codigos if c])
            db.execute("CREATE INDEX idx_atividade_codigo ON estabelecimento_atividade(codigo)")
        parcial.replace(destino)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destino", required=True)
    parser.add_argument("--cnaes", required=True, help="CNAECSV.zip ou CSV oficial")
    parser.add_argument("--estabelecimentos", nargs="+", required=True)
    parser.add_argument("--empresas", nargs="+", default=[])
    args = parser.parse_args()
    criar_indice(args.destino, args.cnaes, args.estabelecimentos, args.empresas)
    print("Índice criado.")
