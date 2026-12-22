import os
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests
from streamlit.testing.v1 import AppTest
from consulta_detalhada import consultar_fontes

APP = str(Path(__file__).resolve().parents[1] / "app.py")
CNPJ = "12345678000190"
BRASIL = {"cnpj": CNPJ, "razao_social": "Empresa Teste",
          "descricao_situacao_cadastral": "ATIVA", "cnae_fiscal": 6201501,
          "cnae_fiscal_descricao": "Principal",
          "cnaes_secundarios": [{"codigo": 6202300, "descricao": "Secundária"}]}
OPEN = {"cnpj": CNPJ, "razaoSocial": "Empresa Teste", "situacaoCadastral": "Ativa",
        "cnaes": [{"cnae": "6202300", "descricao": "Secundária"},
                  {"cnae": "6201501", "descricao": "Principal"}]}


def resposta(dados):
    return Mock(status_code=200, json=Mock(return_value=dados))


class TestFluxoIndividual(unittest.TestCase):
    @patch.dict(os.environ, {"STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false"})
    def test_uma_entrada_duas_fontes(self):
        obter = Mock(side_effect=[resposta(BRASIL), resposta({"success": True, "data": OPEN})])
        with patch("consulta_individual_ui.consultar_fontes", side_effect=lambda c: consultar_fontes(c, obter)):
            tela = AppTest.from_file(APP).run(timeout=90)
            self.assertFalse(tela.exception)
            self.assertEqual(len(tela.text_input), 1)
            self.assertEqual(len(tela.text_area), 0)
            tela.text_input(key="cnpj_individual").set_value(CNPJ)
            next(b for b in tela.button if b.label == "Consultar").click().run(timeout=90)
            self.assertFalse(tela.exception)
            self.assertEqual(obter.call_count, 2)
            self.assertEqual([c.args[0] for c in obter.call_args_list],
                             [f"https://brasilapi.com.br/api/cnpj/v1/{CNPJ}",
                              f"https://kitana.opencnpj.com/cnpj/{CNPJ}"])
            resultado = tela.session_state["consulta_individual_resultado"]
            self.assertIn("6201501", resultado["resumo"]["CNAE principal"])
            self.assertIn("6202300", resultado["resumo"]["CNAEs secundários"])
            campos = {r["Campo"]: r["Situação"] for r in resultado["conferencia"]}
            self.assertEqual(campos["CNAEs informados — códigos"], "CONFERIDO")
            self.assertEqual(campos["CNAE 6202300 — descrição"], "CONFERIDO")
            self.assertEqual(len(tela.dataframe), 1)

    @patch.dict(os.environ, {"STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false"})
    def test_fonte_indisponivel_mantem_outra(self):
        for respostas, fonte in (
            ([requests.Timeout(), resposta({"success": True, "data": OPEN})], "OpenCNPJ"),
            ([resposta(BRASIL), requests.Timeout()], "BrasilAPI"),
        ):
            with self.subTest(fonte=fonte):
                obter = Mock(side_effect=respostas)
                with patch("consulta_individual_ui.consultar_fontes", side_effect=lambda c: consultar_fontes(c, obter)):
                    tela = AppTest.from_file(APP).run(timeout=90)
                    tela.text_input(key="cnpj_individual").set_value(CNPJ)
                    next(b for b in tela.button if b.label == "Consultar").click().run(timeout=90)
                    self.assertFalse(tela.exception)
                    self.assertEqual(obter.call_count, 2)
                    resultado = tela.session_state["consulta_individual_resultado"]
                    self.assertEqual(resultado["resumo"]["Razão social"], "Empresa Teste")
                    self.assertTrue(resultado["atividades"])
                    self.assertEqual(resultado["conferencia"][0]["Situação"], "FONTE ÚNICA")
                    self.assertTrue(resultado["avisos"])
