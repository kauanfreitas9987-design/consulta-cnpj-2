import io
import unittest

from openpyxl import load_workbook

from consulta_detalhada import gerar_excel_detalhado, montar_resultado, resumo_apresentacao
from consulta_individual_ui import tabela_resultado_html


class TestApresentacao(unittest.TestCase):
    def resultado(self):
        principal = {"codigo": "6201501", "descricao": "Desenvolvimento <web>"}
        secundarias = [{"codigo": "0111301", "descricao": "Cultivo de arroz"},
                       {"codigo": "6202300", "descricao": "Consultoria"}]
        return montar_resultado("12345678000190", {"BrasilAPI": {
            "cnpj": "12345678000190", "situacao": "ATIVA", "razao": "Empresa & Cia",
            "principal": principal, "secundarios": secundarias, "todos": [principal] + secundarias,
        }})

    def test_tabela_responsiva_com_quatro_colunas(self):
        resultado = self.resultado()
        html = tabela_resultado_html(resultado)
        self.assertEqual(html.count('scope="col"'), 4)
        self.assertIn("6201-5/01 — Desenvolvimento &lt;web&gt;", html)
        self.assertIn("0111-3/01 — Cultivo de arroz", html)
        self.assertIn("6202-3/00 — Consultoria", html)
        self.assertIn("Empresa &amp; Cia", html)
        self.assertIn("@media", html)
        self.assertNotIn("Conferência entre fontes", html)

    def test_excel_mesma_organizacao(self):
        resultado = self.resultado()
        wb = load_workbook(io.BytesIO(gerar_excel_detalhado(resultado)))
        resumo = list(wb["Resumo"].values)
        self.assertEqual(resumo[0], ("CNPJ", "Situação cadastral", "Razão social", "CNAEs"))
        self.assertEqual(resumo[1][:3], ("12345678000190", "ATIVA", "Empresa & Cia"))
        self.assertEqual(resumo[1][3], resumo_apresentacao(resultado)["CNAEs"])
        self.assertIn("6201-5/01 — Desenvolvimento <web>", resumo[1][3])
        self.assertIn("0111-3/01 — Cultivo de arroz", resumo[1][3])
        self.assertEqual(wb.sheetnames, ["Resumo", "Atividades", "Conferência"])

    def test_lista_sem_classificacao(self):
        resultado = montar_resultado("12345678000190", {"OpenCNPJ": {
            "cnpj": "12345678000190", "todos": [{"codigo": "6201501", "descricao": "Atividade"}],
        }})
        self.assertIn("Sem classificação", resumo_apresentacao(resultado)["CNAEs"])
        self.assertIn("6201-5/01 — Atividade", tabela_resultado_html(resultado))
