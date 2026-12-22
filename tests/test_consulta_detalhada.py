import io
import unittest
from unittest.mock import Mock

import requests
from openpyxl import load_workbook

from consulta_detalhada import (
    comparar, consultar_fontes, gerar_excel_detalhado, normalizar_entrada, normalizar_fonte,
)

CNPJ = "12345678000190"


def resposta(dados, status=200):
    return Mock(status_code=status, json=Mock(return_value=dados))


def exemplos():
    brasil = {"cnpj": CNPJ, "razao_social": "Empresa Exemplo", "descricao_situacao_cadastral": "ATIVA",
              "cnae_fiscal": 6201501, "cnae_fiscal_descricao": "Desenvolvimento",
              "cnaes_secundarios": [{"codigo": 6202300, "descricao": "Consultoria"}],
              "nome_fantasia": "Não incluir"}
    opencnpj = {"cnpj": CNPJ, "razaoSocial": "EMPRESA EXEMPLO", "situacaoCadastral": "Ativa",
                "cnaes": [{"cnae": "6202300", "descricao": "Consultoria"},
                          {"cnae": "6201501", "descricao": "Desenvolvimento"}]}
    return brasil, opencnpj


class TestConsultaDetalhada(unittest.TestCase):
    def test_comparacao_e_classificacao(self):
        brasil, open_data = exemplos()
        obter = Mock(side_effect=[resposta(brasil), resposta({"success": True, "data": open_data})])
        resultado = consultar_fontes(CNPJ, obter)
        campos = {r["Campo"]: r["Situação"] for r in resultado["conferencia"]}
        self.assertEqual(campos["CNPJ"], "CONFERIDO")
        self.assertEqual(campos["Razão social"], "CONFERIDO")
        self.assertEqual(campos["Situação cadastral"], "CONFERIDO")
        self.assertEqual(campos["CNAEs informados — códigos"], "CONFERIDO")
        self.assertEqual(campos["CNAE principal — código"], "FONTE ÚNICA")
        self.assertEqual([r["Tipo"] for r in resultado["atividades"]], ["Principal", "Secundária"])
        self.assertEqual(obter.call_count, 2)

    def test_divergencia_e_ausencia(self):
        self.assertEqual(comparar("ATIVA", "BAIXADA"), "DIVERGÊNCIA")
        self.assertEqual(comparar(None, "ATIVA"), "FONTE ÚNICA")
        self.assertEqual(comparar(None, None), "SEM DADOS")
        brasil, open_data = exemplos()
        open_data["razaoSocial"] = "Outra empresa"
        resultado = consultar_fontes(CNPJ, Mock(side_effect=[
            resposta(brasil), resposta({"success": True, "data": open_data})]))
        self.assertEqual(resultado["conferencia"][1]["Situação"], "DIVERGÊNCIA")

    def test_falhas_nao_significam_inexistencia(self):
        _, open_data = exemplos()
        resultado = consultar_fontes(CNPJ, Mock(side_effect=[
            requests.Timeout(), resposta({"success": True, "data": open_data})]))
        self.assertIn("BrasilAPI", resultado["avisos"])
        self.assertEqual(resultado["conferencia"][0]["Situação"], "FONTE ÚNICA")
        self.assertTrue(all(r["Tipo"] == "Não informado" for r in resultado["atividades"]))
        vazio = consultar_fontes(CNPJ, Mock(side_effect=[resposta({}, 404), resposta({}, 429)]))
        self.assertTrue(all(r["Situação"] == "SEM DADOS" for r in vazio["conferencia"]))

    def test_documento_diferente_descartado(self):
        brasil, _ = exemplos()
        brasil["cnpj"] = "99999999000199"
        self.assertEqual(normalizar_fonte("BrasilAPI", brasil, CNPJ), {})
        self.assertEqual(normalizar_entrada("12.345.678/0001-90"), CNPJ)
        with self.assertRaises(ValueError):
            normalizar_entrada("abc123")
        self.assertEqual(normalizar_entrada("ab.123.456/0001-90"), "AB123456000190")

    def test_cnae_numerico_com_zero_inicial(self):
        brasil, _ = exemplos()
        brasil["cnae_fiscal"] = 111301
        brasil["cnae_fiscal_descricao"] = "Cultivo de arroz"
        fonte = normalizar_fonte("BrasilAPI", brasil, CNPJ)
        self.assertEqual(fonte["principal"]["codigo"], "0111301")

    def test_excel_tres_abas_e_todas_atividades(self):
        brasil, open_data = exemplos()
        brasil["cnaes_secundarios"] = [
            {"codigo": str(1000000 + i), "descricao": f"Atividade {i}"} for i in range(500)]
        resultado = consultar_fontes(CNPJ, Mock(side_effect=[
            resposta(brasil), resposta({"success": True, "data": open_data})]))
        wb = load_workbook(io.BytesIO(gerar_excel_detalhado(resultado)))
        self.assertEqual(wb.sheetnames, ["Resumo", "Atividades", "Conferência"])
        self.assertGreaterEqual(wb["Atividades"].max_row, 502)
        self.assertEqual(wb["Atividades"].max_column, 4)
        self.assertEqual(wb["Conferência"].max_column, 4)
        self.assertNotIn("Não incluir", str(list(wb["Resumo"].values)))
