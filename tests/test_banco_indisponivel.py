import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import psycopg

from cnae import buscar_empresas, preparar_busca
from postgres_cnae import BancoIndisponivel, buscar_postgres


class TestBancoIndisponivel(unittest.TestCase):
    def test_sqlite_ausente_nao_cria_arquivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "ausente.sqlite3"
            with self.assertRaises(sqlite3.Error):
                buscar_empresas(caminho, "comércio")
            self.assertFalse(caminho.exists())

    @patch("psycopg.connect", side_effect=psycopg.OperationalError("conexão indisponível"))
    def test_postgres_indisponivel(self, conectar):
        with self.assertRaises(BancoIndisponivel):
            buscar_postgres("dsn-de-teste", "4711302")
        conectar.assert_called_once()

    @patch("psycopg.connect")
    def test_busca_vazia_nao_conecta(self, conectar):
        self.assertEqual(buscar_postgres("dsn-de-teste", ""), [])
        conectar.assert_not_called()

    def test_consulta_postgres_parametrizada(self):
        sql, parametros = preparar_busca("comércio", 200, postgres=True)
        self.assertIn("cnae_live.atividades", sql)
        self.assertNotIn("comércio", sql)
        self.assertEqual(parametros, ["comercio", 200])


if __name__ == "__main__":
    unittest.main()
