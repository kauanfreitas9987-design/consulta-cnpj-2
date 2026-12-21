import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from apifordevs import ApiIndisponivel, buscar_pagina, interpretar_pagina, parametros_busca
from cota_api import CotaAPI, CotaIndisponivel, DIA


class TestApi(unittest.TestCase):
    def test_parametros(self):
        self.assertEqual(parametros_busca("6201-5/01", "SP", "7107", "2", 20, "abc"),
                         {"cnae": "6201501", "uf": "SP", "municipio": "7107",
                          "situacao": "2", "limit": 20, "cursor": "abc"})
        for args in [("123",), ("6201501", "XX"), ("6201501", "", "abc")]:
            with self.assertRaises(ValueError):
                parametros_busca(*args)
        with self.assertRaises(ValueError):
            parametros_busca("6201501", limite=101)

    @patch("apifordevs.requests.get")
    def test_pagina_e_cursor(self, get):
        get.return_value.status_code = 200
        get.return_value.headers = {}
        get.return_value.json.return_value = {"success": True, "data": [{
            "reference_month": "2026-12", "extracted_at": None, "next_cursor": "123",
            "results": [{"cnpj": "12345678000190", "cnae_principal": 6201501}]}]}
        cota = Mock()
        pagina = buscar_pagina("6201501", cursor="anterior", cota=cota)
        self.assertEqual(pagina["reference_month"], "2026-12")
        self.assertEqual(pagina["next_cursor"], "123")
        self.assertEqual(get.call_args.kwargs["params"]["cursor"], "anterior")
        cota.reservar.assert_called_once()
        self.assertFalse(get.call_args.kwargs["allow_redirects"])

    @patch("apifordevs.requests.get")
    def test_429_bloqueia_sem_repetir(self, get):
        get.return_value.status_code = 429
        get.return_value.headers = {"Retry-After": "60"}
        cota = Mock()
        with self.assertRaises(ApiIndisponivel):
            buscar_pagina("6201501", cota=cota)
        get.assert_called_once()
        cota.bloquear.assert_called_once()

    def test_resposta_invalida(self):
        with self.assertRaises(ApiIndisponivel):
            interpretar_pagina({"success": True, "data": []})


class TestCota(unittest.TestCase):
    def test_inicio_desconhecido_e_limites(self):
        with tempfile.TemporaryDirectory() as pasta:
            agora = [100000.0]
            cota = CotaAPI(Path(pasta) / "cota.sqlite3", relogio=lambda: agora[0])
            with self.assertRaises(CotaIndisponivel):
                cota.reservar()
            agora[0] += DIA + 2
            for _ in range(15):
                for _ in range(20):
                    cota.reservar()
                with self.assertRaises(CotaIndisponivel):
                    cota.reservar()
                agora[0] += 62
            with self.assertRaises(CotaIndisponivel):
                cota.reservar()
            agora[0] += DIA
            cota.reservar()

    def test_bloqueio_compartilhado(self):
        with tempfile.TemporaryDirectory() as pasta:
            agora = [100000.0]
            caminho = Path(pasta) / "cota.sqlite3"
            primeira = CotaAPI(caminho, lambda: agora[0])
            primeira.espera()
            agora[0] += DIA + 2
            primeira.bloquear(60)
            with self.assertRaises(CotaIndisponivel):
                CotaAPI(caminho, lambda: agora[0]).reservar()

    def test_restauracao_preserva_reservas_e_bloqueio(self):
        with tempfile.TemporaryDirectory() as pasta:
            agora = [100000.0]
            origem = CotaAPI(Path(pasta) / "origem.sqlite3", lambda: agora[0])
            origem.espera()
            agora[0] += DIA + 2
            origem.reservar()
            origem.bloquear(60)
            copia = origem.exportar()
            destino = CotaAPI(Path(pasta) / "novo.sqlite3", lambda: agora[0])
            destino.restaurar(copia)
            self.assertGreater(destino.espera(), 0)
            with self.assertRaises(ValueError):
                destino.restaurar(copia)
            agora[0] += 62
            destino.reservar()
