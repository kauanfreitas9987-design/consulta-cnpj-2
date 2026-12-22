import os
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest
from consulta_detalhada import montar_resultado

APP = str(Path(__file__).resolve().parents[1] / "app.py")


class TestAplicativo(unittest.TestCase):
    @patch.dict(os.environ, {"STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false"})
    def test_lote_e_consulta_cnae_independente(self):
        resposta = Mock(status_code=200)
        resposta.json.return_value = {"success": True, "data": {"situacaoCadastral": "02"}}
        with patch("requests.get", return_value=resposta), patch("cota_api.CotaAPI.espera", return_value=0), \
             patch("cota_api.CotaAPI.desconhecido", return_value=False), \
             patch("cota_api.CotaAPI.exportar", return_value=b"{}"), \
             patch("consulta_individual_ui.consultar_fontes", return_value=montar_resultado(
                 "12345678000190", {"BrasilAPI": {"cnpj": "12345678000190", "razao": "Empresa de teste",
                 "situacao": "ATIVA", "principal": {"codigo": "4711302", "descricao": "Comércio"},
                 "secundarios": [], "todos": [{"codigo": "4711302", "descricao": "Comércio"}]}})):
            teste = AppTest.from_file(APP).run(timeout=90)
            self.assertFalse(teste.exception)
            teste.radio(key="modo_consulta").set_value("Em lote").run(timeout=90)
            teste.text_area[0].set_value("12345678000190\n12345678000190").run(timeout=90)
            next(b for b in teste.button if b.label == "Consultar CNPJs").click().run(timeout=90)
            self.assertEqual(teste.session_state["resultados_cnpjs"][0]["Status"], "ATIVO")
            teste.radio(key="modo_consulta").set_value("Individual").run(timeout=90)
            teste.text_input(key="cnpj_individual").set_value("12345678000190")
            next(b for b in teste.button if b.label == "Consultar").click().run(timeout=90)
            self.assertFalse(teste.exception)
            self.assertEqual(teste.session_state["consulta_individual_resultado"]["resumo"]["Razão social"],
                             "Empresa de teste")

    @patch.dict(os.environ, {"STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false"})
    def test_busca_manual_e_paginacao(self):
        pagina = {"results": [{"cnpj": "12345678000190"}], "reference_month": "2026-12",
                  "extracted_at": None, "next_cursor": "cursor1"}
        ultima = {"results": [], "reference_month": "2026-12", "next_cursor": None}
        with patch("cota_api.CotaAPI.espera", return_value=0), \
             patch("cota_api.CotaAPI.desconhecido", return_value=False), \
             patch("cota_api.CotaAPI.exportar", return_value=b"{}"), \
             patch("cnae_ui.buscar_pagina", side_effect=[pagina, ultima]) as buscar:
            teste = AppTest.from_file(APP).run(timeout=90)
            buscar.assert_not_called()
            teste.radio(key="modo_consulta").set_value("Busca por CNAE").run(timeout=90)
            teste.text_input(key="termo_busca_cnae").set_value("6201501").run(timeout=90)
            next(b for b in teste.button if b.label == "Buscar empresas").click().run(timeout=90)
            self.assertFalse(teste.exception)
            self.assertEqual(teste.session_state["busca_cnae"]["numero"], 1)
            next(b for b in teste.button if b.label == "Próxima página").click().run(timeout=90)
            self.assertFalse(teste.exception)
            self.assertEqual(teste.session_state["busca_cnae"]["numero"], 2)
            self.assertEqual(buscar.call_args.kwargs["cursor"], "cursor1")
