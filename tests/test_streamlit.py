import unittest
import os
from pathlib import Path
from unittest.mock import Mock, patch
from postgres_cnae import BancoIndisponivel

from streamlit.testing.v1 import AppTest


class TestAplicativo(unittest.TestCase):
    def test_sem_banco_mantem_consulta_cnae(self):
        app = Path(__file__).resolve().parents[1] / "app.py"
        with patch.dict(os.environ, {"STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false"}), \
             patch("cnae_ui.configuracao_busca", return_value=(None, None)), \
             patch("cnae_ui.consultar_atividades", return_value=[
                 {"Tipo": "Principal", "Código": "4711302", "Descrição": "Comércio"}
             ]):
            teste = AppTest.from_file(str(app)).run(timeout=90)
            self.assertFalse(teste.exception)
            self.assertTrue(any("indisponível" in item.value for item in teste.info))
            teste.text_input(key="cnpj_detalhe_cnae").set_value("12345678000190")
            next(b for b in teste.button if b.label == "Consultar atividades").click().run(timeout=90)
            self.assertFalse(teste.exception)
            self.assertEqual(teste.dataframe[0].value.iloc[0]["Código"], "4711302")

    def test_banco_remoto_falha_sem_quebrar_app(self):
        app = Path(__file__).resolve().parents[1] / "app.py"
        with patch.dict(os.environ, {"STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false"}), \
             patch("cnae_ui.configuracao_busca", return_value=("postgres", "dsn-de-teste")), \
             patch("cnae_ui.buscar_postgres", side_effect=BancoIndisponivel()):
            teste = AppTest.from_file(str(app)).run(timeout=90)
            teste.text_input(key="termo_busca_cnae").set_value("comércio")
            next(b for b in teste.button if b.label == "Buscar empresas").click().run(timeout=90)
            self.assertFalse(teste.exception)
            self.assertTrue(any("indisponível" in item.value for item in teste.warning))
            self.assertNotIn("resultados_busca_cnae", teste.session_state)

    def test_detalhe_cnae(self):
        app = Path(__file__).resolve().parents[1] / "app.py"
        atividades = [{"Tipo": "Principal", "Código": "4711302", "Descrição": "Comércio"}]
        with patch.dict(os.environ, {"STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false"}), \
             patch("cnae_ui.consultar_atividades", return_value=atividades) as consulta:
            teste = AppTest.from_file(str(app)).run(timeout=90)
            teste.text_input(key="cnpj_detalhe_cnae").set_value("12.345.678/0001-90")
            teste.button[1].click().run(timeout=90)
            self.assertFalse(teste.exception)
            consulta.assert_called_once_with("12345678000190")
            self.assertEqual(teste.dataframe[0].value.iloc[0]["Código"], "4711302")

    def test_consulta_em_lote_e_interface(self):
        resposta = Mock(status_code=200)
        resposta.json.return_value = {"success": True, "data": {"situacaoCadastral": "02"}}
        app = Path(__file__).resolve().parents[1] / "app.py"
        with patch.dict(os.environ, {"STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false"}), \
             patch("requests.get", return_value=resposta):
            teste = AppTest.from_file(str(app)).run(timeout=90)
            self.assertFalse(teste.exception)
            teste.text_area[0].set_value("12345678000190\n12345678000190").run(timeout=90)
            teste.button[0].click().run(timeout=90)
            self.assertFalse(teste.exception)
            self.assertEqual(teste.session_state["resultados_cnpjs"],
                             [{"CNPJ": "12345678000190", "Status": "ATIVO"}])
            self.assertEqual(teste.metric[0].value, "1")


if __name__ == "__main__":
    unittest.main()
