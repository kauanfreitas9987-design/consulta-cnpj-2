"""Cliente paginado da listagem de pessoas jurídicas da ApiForDevs."""

import re
import sqlite3
import time
from email.utils import parsedate_to_datetime

import requests

from cnae import codigo_cnae
from cota_api import CotaAPI

URL = "https://api.apifordevs.com/api/v1/cnpj"
UFS = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()


class ApiIndisponivel(Exception):
    pass


def parametros_busca(cnae, uf="", municipio="", situacao="", limite=20, cursor=None):
    codigo = codigo_cnae(cnae)
    if not codigo:
        raise ValueError("Informe um CNAE de 7 dígitos.")
    if uf and uf not in UFS:
        raise ValueError("UF inválida.")
    if municipio and not re.fullmatch(r"[0-9]{1,7}", str(municipio)):
        raise ValueError("Informe o código do município na tabela da Receita.")
    if situacao and str(situacao) not in {"1", "2", "3", "4", "8"}:
        raise ValueError("Situação cadastral inválida.")
    if not 1 <= int(limite) <= 100:
        raise ValueError("O tamanho da página deve estar entre 1 e 100.")
    params = {"cnae": codigo, "limit": int(limite)}
    for chave, valor in (("uf", uf), ("municipio", municipio), ("situacao", situacao), ("cursor", cursor)):
        if valor:
            params[chave] = valor
    return params


def segundos_reset(cabecalhos, padrao):
    valor = cabecalhos.get("Retry-After") or cabecalhos.get("x-ratelimit-reset")
    if valor:
        try:
            numero = float(valor)
            return max(1, int(numero - time.time() if numero > 1_000_000_000 else numero) + 1)
        except ValueError:
            try:
                return max(1, int(parsedate_to_datetime(valor).timestamp() - time.time()) + 1)
            except (ValueError, TypeError, OverflowError):
                pass
    return padrao


def interpretar_pagina(dados):
    if not isinstance(dados, dict) or dados.get("success") is not True:
        raise ApiIndisponivel("Resposta inesperada da ApiForDevs.")
    blocos = dados.get("data")
    if not isinstance(blocos, list) or len(blocos) != 1 or not isinstance(blocos[0], dict):
        raise ApiIndisponivel("Formato de resposta inesperado.")
    bloco = blocos[0]
    resultados = bloco.get("results")
    if not isinstance(resultados, list) or any(not isinstance(r, dict) for r in resultados):
        raise ApiIndisponivel("Lista de resultados inválida.")
    cursor = bloco.get("next_cursor")
    if cursor is not None and not isinstance(cursor, str):
        raise ApiIndisponivel("Cursor inválido na resposta.")
    return {"results": resultados, "reference_month": bloco.get("reference_month"),
            "extracted_at": bloco.get("extracted_at"), "next_cursor": cursor}


def buscar_pagina(cnae, uf="", municipio="", situacao="", limite=20, cursor=None, cota=None):
    params = parametros_busca(cnae, uf, municipio, situacao, limite, cursor)
    cota = cota or CotaAPI()
    try:
        cota.reservar()
    except (sqlite3.Error, OSError):
        raise ApiIndisponivel("Não foi possível registrar a cota. A busca foi suspensa.") from None
    try:
        resposta = requests.get(URL, params=params, timeout=30, allow_redirects=False)
    except requests.RequestException:
        raise ApiIndisponivel("ApiForDevs indisponível. Tente novamente mais tarde.") from None
    try:
        if resposta.status_code == 429:
            # Sem indicação clara da janela, aguarda um dia inteiro.
            espera = segundos_reset(resposta.headers, 86400) if resposta.headers.get("Retry-After") else 86400
            cota.bloquear(espera)
            raise ApiIndisponivel("A API informou limite atingido. A busca foi pausada.")
        if resposta.headers.get("x-ratelimit-remaining") == "0":
            cota.bloquear(segundos_reset(resposta.headers, 60))
        if resposta.status_code != 200:
            raise ApiIndisponivel(f"ApiForDevs indisponível (HTTP {resposta.status_code}).")
        try:
            return interpretar_pagina(resposta.json())
        except ValueError:
            raise ApiIndisponivel("A API retornou uma resposta inválida.") from None
    except (sqlite3.Error, OSError):
        raise ApiIndisponivel("Não foi possível atualizar a cota. A busca foi suspensa.") from None
