"""Consulta de atividades e pesquisa no índice local de dados da Receita."""

import json
import re
import sqlite3
import unicodedata
from contextlib import closing
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen


def texto_busca(valor):
    return "".join(
        c for c in unicodedata.normalize("NFKD", str(valor))
        if not unicodedata.combining(c)
    ).casefold().strip()


def codigo_cnae(valor):
    texto = str(valor or "").strip()
    if re.fullmatch(r"\d{7}", texto):
        return texto
    if re.fullmatch(r"\d{4}-\d/\d{2}", texto):
        return re.sub(r"\D", "", texto)
    return ""


def atividades_resposta(dados):
    """Converte os campos da BrasilAPI, preservando descrições ausentes."""
    principal = codigo_cnae(dados.get("cnae_fiscal"))
    secundarios = dados.get("cnaes_secundarios") or []
    if not isinstance(secundarios, list):
        raise ValueError("Lista de CNAEs secundários inválida.")
    linhas = []
    if principal:
        linhas.append({"Tipo": "Principal", "Código": principal,
                       "Descrição": dados.get("cnae_fiscal_descricao") or ""})
    for item in secundarios:
        if isinstance(item, dict):
            codigo = codigo_cnae(item.get("codigo"))
            if codigo:
                linhas.append({"Tipo": "Secundária", "Código": codigo,
                               "Descrição": item.get("descricao") or ""})
    return linhas


def consultar_atividades(cnpj):
    if not re.fullmatch(r"\d{14}", cnpj):
        raise ValueError("Informe um CNPJ numérico com 14 dígitos.")
    url = "https://brasilapi.com.br/api/cnpj/v1/" + quote(cnpj)
    requisicao = Request(url, headers={"User-Agent": "ConsultaCNPJ/1.0"})
    with urlopen(requisicao, timeout=20) as resposta:
        dados = json.load(resposta)
    if not isinstance(dados, dict):
        raise ValueError("Resposta inesperada da BrasilAPI.")
    return atividades_resposta(dados)


def buscar_empresas(caminho, termo, limite=200):
    """Pesquisa CNAE principal ou secundário. Abre o índice somente para leitura."""
    termo = termo.strip()
    if not termo:
        return []
    codigo = codigo_cnae(termo)
    if not codigo and re.fullmatch(r"[\d\s./-]+", termo):
        raise ValueError("Informe um código CNAE de 7 dígitos.")
    uri = Path(caminho).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conexao:
        conexao.row_factory = sqlite3.Row
        if codigo:
            filtro, parametros = "a.codigo = ?", [codigo]
        else:
            filtro, parametros = "instr(a.busca, ?) > 0", [texto_busca(termo)]
        consulta = """
            SELECT DISTINCT e.cnpj, COALESCE(emp.nome, '') AS nome,
                e.situacao, a.codigo, a.descricao,
                CASE WHEN e.principal = a.codigo THEN 'Principal'
                     ELSE 'Secundária' END AS tipo
            FROM atividades a
            JOIN estabelecimento_atividade ea ON ea.codigo = a.codigo
            JOIN estabelecimentos e ON e.cnpj = ea.cnpj
            LEFT JOIN empresas emp ON emp.raiz = substr(e.cnpj, 1, 8)
            WHERE """ + filtro + " ORDER BY e.cnpj, a.codigo LIMIT ?"
        return [dict(linha) for linha in conexao.execute(
            consulta, parametros + [max(1, min(int(limite), 1000))]
        )]
