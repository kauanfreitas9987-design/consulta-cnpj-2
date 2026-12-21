import csv
import os
import tempfile
import unittest
from pathlib import Path

import psycopg

from importar_postgres import importar
from postgres_cnae import buscar_postgres


@unittest.skipUnless(os.environ.get("CNAE_TESTE_POSTGRES_LOCAL") == "1",
                     "Teste opcional com pgserver")
class TestPostgresLocal(unittest.TestCase):
    def test_publicacao_e_falha(self):
        import pgserver

        with tempfile.TemporaryDirectory() as pasta:
            p = Path(pasta)
            servidor = pgserver.get_server(str(p / "pgdata"), cleanup_mode="stop")
            try:
                (p / "cnaes.csv").write_text("4711302;Comércio\n5611201;Restaurantes\n", encoding="latin-1")
                (p / "empresas.csv").write_text("12345678;Empresa de teste\n", encoding="latin-1")
                (p / "vazio.csv").write_text("", encoding="latin-1")
                with (p / "est.csv").open("w", encoding="latin-1", newline="") as arquivo:
                    csv.writer(arquivo, delimiter=";").writerow(
                        ["12345678", "0001", "90", "", "", "02", "", "", "", "", "", "4711302", "5611201"])
                dsn = servidor.get_uri()
                importar(dsn, "2026-11", p / "cnaes.csv", [p / "est.csv"], [p / "empresas.csv"])
                self.assertEqual(buscar_postgres(dsn, "4711-3/02")[0]["tipo"], "Principal")
                self.assertEqual(buscar_postgres(dsn, "restaurantes")[0]["tipo"], "Secundária")
                self.assertEqual(buscar_postgres(dsn, "comercio")[0]["nome"], "Empresa de teste")
                with self.assertRaises(ValueError):
                    importar(dsn, "2026-12", p / "cnaes.csv", [p / "vazio.csv"], [])
                with psycopg.connect(dsn) as db:
                    self.assertEqual(db.execute("SELECT competencia FROM cnae_live.metadados").fetchone()[0],
                                     "2026-11")
                importar(dsn, "2026-12", p / "cnaes.csv", [p / "est.csv"], [])
                self.assertEqual(buscar_postgres(dsn, "comercio")[0]["nome"], "")
            finally:
                servidor.cleanup()
