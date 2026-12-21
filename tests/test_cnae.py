import csv
import io
import sqlite3
import tempfile
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from cnae import atividades_resposta, buscar_empresas, codigo_cnae, consultar_atividades
from importar_cnae import criar_indice


class TestCnae(unittest.TestCase):
    def test_codigos(self):
        self.assertEqual(codigo_cnae("4711-3/02"), "4711302")
        self.assertEqual(codigo_cnae(4711302), "4711302")
        self.assertEqual(codigo_cnae("abc"), "")

    def test_atividades(self):
        dados = {"cnae_fiscal": 4711302, "cnae_fiscal_descricao": "Comércio",
                 "cnaes_secundarios": [{"codigo": 5611201, "descricao": "Restaurantes"}]}
        linhas = atividades_resposta(dados)
        self.assertEqual([r["Tipo"] for r in linhas], ["Principal", "Secundária"])
        self.assertEqual(linhas[1]["Código"], "5611201")
        self.assertEqual(atividades_resposta({}), [])
        with self.assertRaises(ValueError):
            atividades_resposta({"cnaes_secundarios": "inválido"})

    @patch("cnae.urlopen")
    def test_consulta_api(self, abrir):
        abrir.return_value.__enter__.return_value = io.BytesIO(
            b'{"cnae_fiscal":4711302,"cnaes_secundarios":[]}')
        self.assertEqual(consultar_atividades("12345678000190")[0]["Código"], "4711302")
        with self.assertRaises(ValueError):
            consultar_atividades("abc")

    def test_indice_e_busca(self):
        # Dados sintéticos usados exclusivamente nos testes.
        with tempfile.TemporaryDirectory() as pasta:
            p = Path(pasta)
            (p / "cnaes.csv").write_text("4711302;Comércio\n5611201;Restaurantes\n", encoding="latin-1")
            (p / "empresas.csv").write_text("12345678;Empresa de teste\n", encoding="latin-1")
            r = ["12345678", "0001", "90", "", "", "02", "", "", "", "", "", "4711302", "5611201"]
            buffer = io.StringIO()
            csv.writer(buffer, delimiter=";").writerow(r)
            with zipfile.ZipFile(p / "est.zip", "w") as z:
                z.writestr("est.csv", buffer.getvalue().encode("latin-1"))
            db = p / "indice.sqlite3"
            criar_indice(db, p / "cnaes.csv", [p / "est.zip"], [p / "empresas.csv"])
            principal = buscar_empresas(db, "4711-3/02")
            self.assertEqual(principal[0]["tipo"], "Principal")
            self.assertEqual(principal[0]["nome"], "Empresa de teste")
            self.assertEqual(buscar_empresas(db, "restaurantes")[0]["tipo"], "Secundária")
            self.assertEqual(buscar_empresas(db, "comercio")[0]["cnpj"], "12345678000190")
            self.assertEqual(buscar_empresas(db, "inexistente"), [])
            with self.assertRaises(ValueError):
                buscar_empresas(db, "123")
            with self.assertRaises(FileExistsError):
                criar_indice(db, p / "cnaes.csv", [], [])
            with closing(sqlite3.connect(db)) as conexao:
                self.assertEqual(conexao.execute("SELECT count(*) FROM estabelecimentos").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
