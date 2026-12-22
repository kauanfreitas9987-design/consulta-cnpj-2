"""Consulta de atividades por CNPJ e catálogo local de subclasses CNAE."""

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from urllib.request import Request, urlopen


def texto_busca(valor):
    return "".join(c for c in unicodedata.normalize("NFKD", str(valor))
                   if not unicodedata.combining(c)).casefold().strip()


def codigo_cnae(valor):
    texto = str(valor or "").strip()
    if re.fullmatch(r"[0-9]{7}", texto):
        return texto
    if re.fullmatch(r"[0-9]{6}", texto) and ("0" + texto) in catalogo():
        return "0" + texto
    if re.fullmatch(r"[0-9]{4}-[0-9]/[0-9]{2}", texto):
        return re.sub(r"\D", "", texto)
    return ""


@lru_cache(maxsize=1)
def catalogo():
    with Path(__file__).with_name("cnae_subclasses_ibge.json").open(encoding="utf-8") as arquivo:
        return json.load(arquivo)["subclasses"]


def encontrar_codigos(termo):
    codigo = codigo_cnae(termo)
    if codigo:
        return [(codigo, catalogo().get(codigo, ""))]
    palavras = texto_busca(termo).split()
    if not palavras:
        return []
    return [(codigo, descricao) for codigo, descricao in catalogo().items()
            if all(p in texto_busca(descricao) for p in palavras)]


def atividades_resposta(dados):
    principal = codigo_cnae(dados.get("cnae_fiscal"))
    secundarios = dados.get("cnaes_secundarios") or []
    if not isinstance(secundarios, list):
        raise ValueError("Lista de CNAEs secundários inválida.")
    linhas = []
    if principal:
        linhas.append({"Tipo": "Principal", "Código": principal,
                       "Descrição": dados.get("cnae_fiscal_descricao") or catalogo().get(principal, "")})
    for item in secundarios:
        if isinstance(item, dict):
            codigo = codigo_cnae(item.get("codigo"))
            if codigo:
                linhas.append({"Tipo": "Secundária", "Código": codigo,
                               "Descrição": item.get("descricao") or catalogo().get(codigo, "")})
    return linhas


def consultar_atividades(cnpj):
    if not re.fullmatch(r"[0-9]{14}", cnpj):
        raise ValueError("Informe um CNPJ numérico com 14 dígitos.")
    requisicao = Request("https://brasilapi.com.br/api/cnpj/v1/" + cnpj,
                         headers={"User-Agent": "ConsultaCNPJ/1.0"})
    with urlopen(requisicao, timeout=20) as resposta:
        dados = json.load(resposta)
    if not isinstance(dados, dict):
        raise ValueError("Resposta inesperada da BrasilAPI.")
    return atividades_resposta(dados)
