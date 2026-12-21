"""Interface Streamlit para consulta e busca de CNAEs."""

import io
import os
import re
import sqlite3
from urllib.error import URLError

import pandas as pd
import streamlit as st

from cnae import buscar_empresas, consultar_atividades
from postgres_cnae import BancoIndisponivel, buscar_postgres


def configuracao_busca():
    dsn = os.environ.get("CNPJ_CNAE_DATABASE_URL")
    if not dsn:
        try:
            dsn = st.secrets.get("CNPJ_CNAE_DATABASE_URL")
        except FileNotFoundError:
            pass
    if dsn:
        return "postgres", dsn
    caminho = os.environ.get("CNPJ_CNAE_DB", "cnpj_cnae.sqlite3")
    if os.path.isfile(caminho):
        return "sqlite", caminho
    return None, None


def mostrar_cnae():
    st.divider()
    st.header("CNAEs")
    detalhe, busca = st.tabs(["Consultar por CNPJ", "Buscar empresas"])
    with detalhe:
        with st.form("form_detalhe_cnae"):
            entrada = st.text_input("CNPJ", key="cnpj_detalhe_cnae")
            consultar = st.form_submit_button("Consultar atividades")
        if consultar:
            cnpj = re.sub(r"[./\-\s]", "", entrada)
            if not re.fullmatch(r"\d{14}", cnpj):
                st.error("Informe um CNPJ numérico com 14 dígitos.")
            else:
                try:
                    with st.spinner("Consultando BrasilAPI..."):
                        atividades = consultar_atividades(cnpj)
                    if atividades:
                        st.dataframe(pd.DataFrame(atividades), hide_index=True)
                    else:
                        st.info("A fonte não retornou atividades para este CNPJ.")
                except (URLError, TimeoutError, ValueError, OSError):
                    st.error("Não foi possível consultar a BrasilAPI. Verifique o CNPJ e tente novamente.")
    with busca:
        tipo, destino = configuracao_busca()
        st.caption("Busca nos dados abertos da Receita Federal.")
        if tipo is None:
            st.session_state.pop("resultados_busca_cnae", None)
            st.info("Busca por CNAE indisponível. Configure o banco conforme o README. "
                    "A consulta por CNPJ continua disponível.")
        else:
            with st.form("form_busca_cnae"):
                termo = st.text_input("Código CNAE ou descrição", key="termo_busca_cnae")
                pesquisar = st.form_submit_button("Buscar empresas")
            if pesquisar:
                try:
                    if tipo == "postgres":
                        resultados = buscar_postgres(destino, termo)
                    else:
                        resultados = buscar_empresas(destino, termo)
                    st.session_state["resultados_busca_cnae"] = resultados
                except ValueError:
                    st.session_state.pop("resultados_busca_cnae", None)
                    st.error("Informe um código CNAE de 7 dígitos ou uma descrição.")
                except (BancoIndisponivel, sqlite3.Error, OSError):
                    st.session_state.pop("resultados_busca_cnae", None)
                    st.warning("Banco de busca indisponível. Tente novamente mais tarde. "
                               "A consulta por CNPJ continua disponível.")
            if "resultados_busca_cnae" in st.session_state:
                resultados = st.session_state["resultados_busca_cnae"]
                if resultados:
                    st.caption("Até 200 correspondências, incluindo atividades secundárias.")
                    df = pd.DataFrame(resultados)
                    st.dataframe(df, hide_index=True)
                    arquivo = io.BytesIO()
                    df.to_excel(arquivo, index=False, engine="openpyxl")
                    st.download_button("Baixar busca em Excel", arquivo.getvalue(),
                                       file_name="busca_cnae.xlsx",
                                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                else:
                    st.info("Nenhuma correspondência no índice.")
