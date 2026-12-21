import io
import unittest
from unittest.mock import patch

from cnae import atividades_resposta, codigo_cnae, consultar_atividades, encontrar_codigos


class TestCnae(unittest.TestCase):
    def test_codigos_e_descricao(self):
        self.assertEqual(codigo_cnae("4711-3/02"), "4711302")
        self.assertEqual(codigo_cnae("abc"), "")
        self.assertIn("6201501", [c for c, _ in encontrar_codigos("desenvolvimento programas computador")])

    def test_atividades(self):
        linhas = atividades_resposta({"cnae_fiscal": 4711302, "cnaes_secundarios": [
            {"codigo": 5611201, "descricao": "Restaurantes"}]})
        self.assertEqual([r["Tipo"] for r in linhas], ["Principal", "Secundária"])
        self.assertTrue(linhas[0]["Descrição"])
        self.assertEqual(atividades_resposta({}), [])
        with self.assertRaises(ValueError):
            atividades_resposta({"cnaes_secundarios": "inválido"})

    @patch("cnae.urlopen")
    def test_consulta_independente(self, abrir):
        abrir.return_value.__enter__.return_value = io.BytesIO(
            b'{"cnae_fiscal":4711302,"cnaes_secundarios":[]}')
        self.assertEqual(consultar_atividades("12345678000190")[0]["Código"], "4711302")
        with self.assertRaises(ValueError):
            consultar_atividades("abc")
